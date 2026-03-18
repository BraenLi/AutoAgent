"""Semantic Search MCP Server - 基于 LLM 的中文语义代码检索.

Run directly:
    python -m src.semantic_search.server stdio
    python -m src.semantic_search.server http --port 8081
"""
import asyncio
import logging
import sys
import os
import json
from pathlib import Path
from typing import Any
from contextlib import asynccontextmanager

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.server.sse import SseServerTransport
from starlette.applications import Starlette
from starlette.routing import Route

logger = logging.getLogger("semantic-search")


# ========== Tool Definition Classes ==========

class ToolError(Exception):
    """Tool execution error."""
    pass


def json_schema(**fields):
    """Build JSON schema for tool input."""
    properties = {}
    required = []

    for name, field in fields.items():
        if isinstance(field, dict):
            properties[name] = {k: v for k, v in field.items() if k != 'required'}
            if field.get('required'):
                required.append(name)
        else:
            properties[name] = field

    return {
        "type": "object",
        "properties": properties,
        "required": required,
    }


def create_tool(name: str, description: str, input_schema: dict, handler):
    """Create a tool definition."""
    return {
        "name": name,
        "description": description,
        "inputSchema": input_schema,
        "handler": handler,
    }


# ========== Semantic Index Module ==========

import re
import ast
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime


@dataclass
class IndexMetadata:
    """Metadata about the semantic index."""
    version: str = "1.0"
    created_at: str = ""
    updated_at: str = ""
    indexed_files: int = 0
    total_entities: int = 0
    total_keywords: int = 0
    llm_enhanced: bool = False
    llm_calls: int = 0
    llm_zh_keywords_files: int = 0


class SemanticIndexModule:
    """Semantic Index module for Chinese semantic code search."""

    def __init__(self):
        self._index: dict[str, list[dict]] = {}
        self._concepts: dict[str, list[str]] = {}
        self._architecture: dict[str, set[str]] = {}
        self._modules: dict[str, list[dict]] = {}
        self._metadata = IndexMetadata()
        self._index_path: Path | None = None
        self._llm_client = None
        self._llm_model = None
        self._llm_enabled = False
        self._llm_confidence_threshold = 6.0
        self._llm_call_count = 0
        self._project_root: Path | None = None

    def set_project_root(self, path: str) -> None:
        """Set project root directory."""
        self._project_root = Path(path)

    def _get_project_root(self) -> Path:
        """Get project root directory."""
        if self._project_root:
            return self._project_root
        return Path(os.environ.get("MCP_PROJECT_ROOT", os.getcwd()))

    def _validate_path(self, filepath: str) -> Path:
        """Validate and resolve file path."""
        project_root = self._get_project_root()
        path = Path(filepath)
        if not path.is_absolute():
            path = project_root / path

        try:
            resolved = path.resolve()
            root_resolved = project_root.resolve()
            if not str(resolved).startswith(str(root_resolved)):
                raise ToolError(f"Access denied: '{filepath}' is outside project root")
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        return path

    def _detect_language(self, filepath: Path) -> str:
        """Detect programming language from file extension."""
        ext = filepath.suffix.lower()
        language_map = {
            '.py': 'python',
            '.js': 'javascript',
            '.ts': 'typescript',
            '.jsx': 'javascript',
            '.tsx': 'typescript',
            '.cpp': 'cpp',
            '.cc': 'cpp',
            '.cxx': 'cpp',
            '.c': 'c',
            '.h': 'cpp',
            '.hpp': 'cpp',
            '.java': 'java',
            '.go': 'go',
            '.rs': 'rust',
            '.rb': 'ruby',
            '.php': 'php',
        }
        return language_map.get(ext, 'unknown')

    def _split_camel_case(self, name: str) -> list[str]:
        """Split camel case name into words."""
        words = re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z]|$)', name)
        return [w.lower() for w in words if w]

    def _extract_keywords_from_name(self, name: str) -> list[str]:
        """Extract keywords from a name."""
        keywords = set()
        parts = re.split(r'[_\-.]', name)
        for part in parts:
            keywords.update(self._split_camel_case(part))
            keywords.add(part.lower())
        return [k for k in keywords if len(k) >= 2]

    def _init_llm_client(self, model: str = None) -> bool:
        """Initialize LLM client."""
        try:
            api_key = os.environ.get("ANTHROPIC_API_KEY")
            if not api_key:
                return False

            from anthropic import Anthropic
            self._llm_client = Anthropic(api_key=api_key)
            self._llm_model = model or 'claude-sonnet-4-6-20251101'
            self._llm_enabled = True
            return True
        except ImportError:
            return False
        except Exception:
            return False

    async def _analyze_file_semantic(self, filepath: Path, content: str) -> dict:
        """Use LLM to extract Chinese semantic information."""
        if not self._llm_client:
            return {'zh_keywords': [], 'zh_summary': '', 'zh_function': '', 'business_domain': ''}

        max_content_len = 8000
        if len(content) > max_content_len:
            content = content[:max_content_len] + '\n... (truncated)'

        prompt = f"""分析此代码文件，提取中文语义信息用于代码检索。

文件：{filepath.name}

代码:
```
{content}
```

请用 JSON 格式回复：
{{
    "zh_summary": "50 字以内的中文功能摘要",
    "zh_keywords": ["中文关键词 1", "中文关键词 2", "中文关键词 3", "中文关键词 4", "中文关键词 5"],
    "zh_function": "一句话描述文件的主要功能（中文）",
    "business_domain": "业务领域，如 '用户管理'、'订单处理'、'日志记录'"
}}

中文关键词要求：
- 提取 5-8 个能描述代码功能的中文关键词或短语
- 示例：["用户认证", "Token 验证", "JWT 解析", "权限检查", "会话管理"]
- 包含：业务领域词、功能词、操作词
"""

        try:
            response = self._llm_client.messages.create(
                model=self._llm_model,
                max_tokens=300,
                messages=[{"role": "user", "content": prompt}]
            )

            response_text = response.content[0].text.strip()
            json_match = re.search(r'\{[^}]+\}', response_text, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
                self._llm_call_count += 1
                return {
                    'zh_summary': result.get('zh_summary', ''),
                    'zh_keywords': result.get('zh_keywords', []),
                    'zh_function': result.get('zh_function', ''),
                    'business_domain': result.get('business_domain', '')
                }
        except Exception as e:
            pass

        return {'zh_keywords': [], 'zh_summary': '', 'zh_function': '', 'business_domain': ''}

    def _infer_architectural_role(self, filepath: Path, content: str) -> str | None:
        """Infer architectural role from file path and content."""
        name = filepath.stem.lower()
        parts = [p.lower() for p in filepath.parts]

        scores: dict[str, float] = {}

        # Test files
        if any(x in name for x in ['test', 'spec', 'unittest']):
            scores['test'] = 10.0

        # Config files
        if any(x in name for x in ['config', 'conf', 'param']):
            scores['config'] = 8.0

        # Utility
        if any(x in name for x in ['util', 'helper', 'common']):
            scores['utility'] = 7.0

        if scores:
            return max(scores, key=scores.get)
        return None

    def _infer_module(self, filepath: Path) -> str:
        """Infer module name from file path."""
        feature_dirs = ['src', 'lib', 'app', 'packages']
        parts = filepath.parts
        for i, part in enumerate(parts):
            if part in feature_dirs and i + 1 < len(parts):
                next_part = parts[i + 1]
                if next_part not in feature_dirs:
                    return next_part.lower()
        for part in reversed(parts[:-1]):
            if part not in ['', 'src', 'lib', 'app']:
                return part.lower()
        return 'unknown'

    def _extract_keywords(self, filepath: Path, content: str, language: str) -> list[str]:
        """Extract keywords from file."""
        keywords = set()

        # Keywords from name
        keywords.update(self._extract_keywords_from_name(filepath.stem))

        # Keywords from content (simple extraction)
        if language == 'python':
            # Extract docstrings
            for match in re.finditer(r'"""(.*?)"""', content, re.DOTALL):
                docstring = match.group(1)
                keywords.update(self._extract_keywords_from_name(docstring.split()[0] if docstring.split() else ''))

        return list(keywords)

    def _extract_code_entities(self, filepath: Path, content: str, language: str) -> list[dict]:
        """Extract code entities."""
        entities = []

        if language == 'python':
            try:
                tree = ast.parse(content)
                for node in ast.walk(tree):
                    if isinstance(node, ast.ClassDef):
                        entities.append({
                            'type': 'class',
                            'name': node.name,
                            'file': str(filepath),
                            'line': node.lineno,
                            'end_line': node.end_lineno or node.lineno,
                        })
                    elif isinstance(node, ast.FunctionDef):
                        entities.append({
                            'type': 'function',
                            'name': node.name,
                            'file': str(filepath),
                            'line': node.lineno,
                            'end_line': getattr(node, 'end_lineno', node.lineno),
                        })
            except SyntaxError:
                pass

        return entities

    def _get_files_to_index(self, scope: str | None = None) -> list[Path]:
        """Get files to index."""
        project_root = self._get_project_root()

        if scope:
            target_path = self._validate_path(scope)
            if target_path.is_file():
                return [target_path]
            paths_to_scan = [target_path]
        else:
            paths_to_scan = [project_root]

        files = []
        exclude_dirs = {
            '__pycache__', 'node_modules', 'venv', '.venv',
            'dist', 'build', '.git', '.tox', 'egg-info',
            '.claude', '.idea', '.vscode'
        }
        allowed_extensions = {
            '.py', '.js', '.ts', '.jsx', '.tsx',
            '.cpp', '.c', '.h', '.hpp', '.cc',
            '.java', '.go', '.rs', '.rb', '.php'
        }

        for base_path in paths_to_scan:
            for root, dirs, filenames in os.walk(base_path):
                dirs[:] = [d for d in dirs if d not in exclude_dirs]
                for filename in filenames:
                    filepath = Path(root) / filename
                    if filepath.suffix.lower() in allowed_extensions:
                        files.append(filepath)

        return files

    async def build_index(
        self,
        scope: str | None = None,
        incremental: bool = True,
        save_index: bool = True,
        llm_enhance: bool = False,
        llm_model: str = None,
    ) -> dict[str, Any]:
        """Build semantic index."""
        if not incremental:
            self._index = {}
            self._concepts = {}
            self._architecture = {}
            self._modules = {}

        if llm_enhance:
            if self._init_llm_client(llm_model):
                logger.info(f"LLM enhancement enabled (model: {self._llm_model})")
            else:
                logger.warning("LLM enhancement requested but not available")
                llm_enhance = False

        files = self._get_files_to_index(scope)
        indexed_count = 0
        entity_count = 0
        llm_zh_keywords_count = 0

        for filepath in files:
            try:
                content = filepath.read_text(encoding='utf-8', errors='ignore')
                language = self._detect_language(filepath)
                keywords = self._extract_keywords(filepath, content, language)
                entities = self._extract_code_entities(filepath, content, language)
                role = self._infer_architectural_role(filepath, content)
                module = self._infer_module(filepath)

                zh_keywords = []
                zh_summary = ''

                if llm_enhance:
                    semantic_result = await self._analyze_file_semantic(filepath, content)
                    zh_keywords = semantic_result.get('zh_keywords', [])
                    zh_summary = semantic_result.get('zh_summary', '')

                    if zh_keywords:
                        llm_zh_keywords_count += 1
                        for zh_kw in zh_keywords:
                            if zh_kw not in self._index:
                                self._index[zh_kw] = []
                            self._index[zh_kw].append({
                                'file': str(filepath),
                                'role': role,
                                'module': module,
                                'entities': entities,
                                'zh_summary': zh_summary,
                                'llm_generated': True,
                            })

                for kw in keywords:
                    if kw not in self._index:
                        self._index[kw] = []
                    self._index[kw].append({
                        'file': str(filepath),
                        'role': role,
                        'module': module,
                        'entities': entities,
                    })

                if role:
                    if role not in self._architecture:
                        self._architecture[role] = set()
                    self._architecture[role].add(str(filepath))

                if module not in self._modules:
                    self._modules[module] = []
                self._modules[module].append({
                    'file': str(filepath),
                    'role': role,
                    'entities': entities,
                })

                indexed_count += 1
                entity_count += len(entities)

            except Exception as e:
                logger.debug(f"Skip file {filepath}: {e}")

        now = datetime.now().isoformat()
        self._metadata.updated_at = now
        self._metadata.indexed_files = indexed_count
        self._metadata.total_entities = entity_count
        self._metadata.total_keywords = len(self._index)
        if llm_enhance:
            self._metadata.llm_enhanced = True
            self._metadata.llm_calls = self._llm_call_count
            self._metadata.llm_zh_keywords_files = llm_zh_keywords_count

        if save_index:
            await self._save_index()

        return {
            "status": "success",
            "indexed_files": indexed_count,
            "total_entities": entity_count,
            "unique_keywords": len(self._index),
            "llm_zh_keywords_files": llm_zh_keywords_count,
        }

    def _get_index_path(self) -> Path:
        """Get index file path."""
        if self._index_path:
            return self._index_path

        project_root = self._get_project_root()
        index_dir = project_root / ".semantic_search"
        index_dir.mkdir(exist_ok=True)
        self._index_path = index_dir / "index.json"
        return self._index_path

    async def _save_index(self) -> None:
        """Save index to disk."""
        index_path = self._get_index_path()
        data = {
            'index': self._index,
            'concepts': self._concepts,
            'architecture': {k: list(v) for k, v in self._architecture.items()},
            'modules': self._modules,
            'metadata': asdict(self._metadata),
        }
        with open(index_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    async def _load_index(self) -> bool:
        """Load index from disk."""
        index_path = self._get_index_path()
        if not index_path.exists():
            return False

        try:
            with open(index_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self._index = data.get('index', {})
            self._concepts = data.get('concepts', {})
            arch = data.get('architecture', {})
            self._architecture = {k: set(v) for k, v in arch.items()}
            self._modules = data.get('modules', {})

            meta = data.get('metadata', {})
            self._metadata = IndexMetadata(**meta) if meta else IndexMetadata()
            return True
        except Exception as e:
            logger.error(f"Failed to load index: {e}")
            return False

    def _deduplicate_results(self, results: list[dict]) -> list[dict]:
        """Remove duplicate results."""
        seen = set()
        unique = []
        for r in results:
            key = (r.get('file', ''), r.get('module', ''))
            if key not in seen:
                seen.add(key)
                unique.append(r)
        return unique

    def _get_matched_keywords(self, result: dict, concept: str) -> list[str]:
        """Get matched keywords for a result."""
        matched = []
        concept_lower = concept.lower()

        for entity in result.get('entities', []):
            entity_name = entity.get('name', '') if isinstance(entity, dict) else str(entity)
            if concept_lower in entity_name.lower():
                matched.append(entity_name)

        return matched

    def _relevance_score(self, result: dict, concept: str) -> float:
        """Calculate relevance score."""
        score = 0.0
        concept_lower = concept.lower()

        if result.get('llm_generated'):
            score += 2.0

        if result.get('zh_summary') and concept_lower in result.get('zh_summary', '').lower():
            score += 3.0

        return score

    async def search_by_concept(
        self,
        concept: str,
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Search code by abstract concept (Chinese or English)."""
        if not self._index and not await self._load_index():
            await self.build_index()

        results = []
        concept_lower = concept.lower()

        # Direct match
        if concept_lower in self._index:
            results.extend(self._index[concept_lower])

        # Partial match for Chinese
        for indexed_kw, items in self._index.items():
            if concept_lower in indexed_kw or indexed_kw in concept_lower:
                results.extend(items)
            elif any(c in indexed_kw for c in concept_lower) and len(concept_lower) >= 2:
                overlap = len(set(concept_lower) & set(indexed_kw)) / max(len(concept_lower), len(indexed_kw))
                if overlap >= 0.4:
                    results.extend(items)

        unique_results = self._deduplicate_results(results)

        for result in unique_results:
            result['keywords_matched'] = self._get_matched_keywords(result, concept)
            if result.get('zh_summary'):
                result['llm_summary'] = result.get('zh_summary')

        sorted_results = sorted(
            unique_results,
            key=lambda x: self._relevance_score(x, concept),
            reverse=True
        )[:top_k]

        return {
            "concept": concept,
            "total_matches": len(results),
            "results": [
                {
                    "file": r["file"],
                    "role": r.get("role"),
                    "module": r.get("module"),
                    "entities": [
                        {
                            "type": e["type"],
                            "name": e["name"],
                            "line": e["line"],
                        }
                        for e in r.get("entities", [])
                    ],
                    "matched_keywords": r.get("keywords_matched", []),
                    "llm_generated": r.get("llm_generated", False),
                    "llm_summary": r.get("llm_summary", ""),
                }
                for r in sorted_results
            ],
        }

    async def search_by_keyword(
        self,
        keyword: str,
        entity_type: str = "all",
        top_k: int = 10,
    ) -> dict[str, Any]:
        """Search by keyword."""
        if not self._index and not await self._load_index():
            await self.build_index()

        keyword_lower = keyword.lower()
        results = []

        for kw, items in self._index.items():
            if keyword_lower in kw or kw in keyword_lower:
                results.extend(items)

        if entity_type != "all":
            filtered = []
            for r in results:
                entities = r.get('entities', [])
                filtered_entities = [e for e in entities if e['type'] == entity_type]
                if filtered_entities or entity_type == 'file':
                    r_copy = r.copy()
                    r_copy['entities'] = filtered_entities
                    filtered.append(r_copy)
            results = filtered

        unique_results = self._deduplicate_results(results)[:top_k]

        return {
            "keyword": keyword,
            "total_matches": len(results),
            "results": [
                {
                    "file": r["file"],
                    "role": r.get("role"),
                    "entities": r.get("entities", []),
                }
                for r in unique_results
            ],
        }

    async def get_index_status(self) -> dict[str, Any]:
        """Get index status."""
        if not self._metadata.created_at and not await self._load_index():
            return {
                "status": "not_built",
                "message": "Index not built yet.",
            }

        return {
            "status": "ready",
            "metadata": asdict(self._metadata),
            "statistics": {
                "keywords": len(self._index),
                "architecture_roles": len(self._architecture),
                "modules": len(self._modules),
            },
        }

    async def get_semantic_summary(
        self,
        filepath: str,
    ) -> dict[str, Any]:
        """Get LLM-generated semantic summary for a file."""
        path = self._validate_path(filepath)

        if not path.exists():
            return {"status": "error", "message": f"File not found: {filepath}"}

        try:
            content = path.read_text(encoding='utf-8', errors='ignore')
        except Exception as e:
            return {"status": "error", "message": f"Failed to read file: {e}"}

        if not self._llm_client:
            if not self._init_llm_client():
                return {
                    "status": "error",
                    "message": "LLM not initialized. Set ANTHROPIC_API_KEY.",
                }

        semantic_result = await self._analyze_file_semantic(path, content)

        return {
            "status": "success",
            "file": str(path),
            "zh_summary": semantic_result.get("zh_summary", ""),
            "zh_keywords": semantic_result.get("zh_keywords", []),
            "zh_function": semantic_result.get("zh_function", ""),
            "business_domain": semantic_result.get("business_domain", ""),
        }

    async def list_indexed_concepts(
        self,
        prefix: str | None = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        """List indexed concepts."""
        if not self._index and not await self._load_index():
            return {"status": "not_built", "concepts": []}

        concepts = list(self._index.keys())

        if prefix:
            concepts = [c for c in concepts if c.startswith(prefix)]

        return {
            "total": len(concepts),
            "concepts": sorted(concepts)[:limit],
        }


# ========== Server Implementation ==========

class SemanticSearchServer:
    """MCP Server for Semantic Search."""

    def __init__(self, name: str = "semantic-search"):
        self.name = name
        self._server = Server(name)
        self._module = SemanticIndexModule()
        self._tools = {}

    def register_tools(self) -> None:
        """Register all tools."""
        tools = [
            create_tool(
                name="search_by_concept",
                description="Search code by abstract concept. Supports Chinese and English like '用户认证', 'database access'. Returns relevant files and functions.",
                input_schema=json_schema(
                    concept={"type": "string", "description": "Concept in Chinese or English", "required": True},
                    top_k={"type": "integer", "description": "Max results (default: 10)"},
                ),
                handler=self._module.search_by_concept,
            ),
            create_tool(
                name="search_by_keyword",
                description="Search code by keyword. Searches file names, function names, class names.",
                input_schema=json_schema(
                    keyword={"type": "string", "description": "Search keyword", "required": True},
                    entity_type={"type": "string", "description": "Filter by type", "enum": ["function", "class", "file", "all"]},
                    top_k={"type": "integer", "description": "Max results (default: 10)"},
                ),
                handler=self._module.search_by_keyword,
            ),
            create_tool(
                name="build_index",
                description="Build semantic index for codebase. Supports LLM enhancement for Chinese keyword extraction.",
                input_schema=json_schema(
                    scope={"type": "string", "description": "Scope to index (default: entire project)"},
                    incremental={"type": "boolean", "description": "Incremental update"},
                    save_index={"type": "boolean", "description": "Save to disk"},
                    llm_enhance={"type": "boolean", "description": "Enable LLM for Chinese keywords"},
                    llm_model={"type": "string", "description": "LLM model (default: claude-sonnet-4-6)"},
                ),
                handler=self._module.build_index,
            ),
            create_tool(
                name="get_index_status",
                description="Get index status and statistics.",
                input_schema=json_schema(),
                handler=self._module.get_index_status,
            ),
            create_tool(
                name="get_semantic_summary",
                description="Get LLM-generated Chinese semantic summary for a file.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "File path", "required": True},
                ),
                handler=self._module.get_semantic_summary,
            ),
            create_tool(
                name="list_indexed_concepts",
                description="List indexed concepts and keywords.",
                input_schema=json_schema(
                    prefix={"type": "string", "description": "Prefix filter"},
                    limit={"type": "integer", "description": "Max results (default: 50)"},
                ),
                handler=self._module.list_indexed_concepts,
            ),
        ]

        for tool in tools:
            self._tools[tool["name"]] = tool

    async def run_stdio(self) -> None:
        """Run in STDIO mode."""
        self.register_tools()

        @self._server.list_tools()
        async def list_tools() -> list[dict]:
            return [
                {
                    "name": t["name"],
                    "description": t["description"],
                    "inputSchema": t["inputSchema"],
                }
                for t in self._tools.values()
            ]

        @self._server.call_tool()
        async def call_tool(name: str, arguments: dict) -> list[dict]:
            if name not in self._tools:
                return [{"type": "text", "text": f"Unknown tool: {name}"}]

            tool = self._tools[name]
            handler = tool["handler"]

            try:
                result = await handler(**arguments)
                return [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]
            except Exception as e:
                return [{"type": "text", "text": f"Error: {e}"}]

        async with stdio_server() as streams:
            await self._server.run(
                streams[0],
                streams[1],
                self._server.create_initialization_options(),
            )

    async def run_http(self, host: str = "0.0.0.0", port: int = 8081) -> None:
        """Run in HTTP mode with SSE transport."""
        self.register_tools()

        sse = SseServerTransport("/messages/")

        @self._server.list_tools()
        async def list_tools() -> list[dict]:
            return [
                {
                    "name": t["name"],
                    "description": t["description"],
                    "inputSchema": t["inputSchema"],
                }
                for t in self._tools.values()
            ]

        @self._server.call_tool()
        async def call_tool(name: str, arguments: dict) -> list[dict]:
            if name not in self._tools:
                return [{"type": "text", "text": f"Unknown tool: {name}"}]

            tool = self._tools[name]
            handler = tool["handler"]

            try:
                result = await handler(**arguments)
                return [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2)}]
            except Exception as e:
                return [{"type": "text", "text": f"Error: {e}"}]

        starlette_app = Starlette(
            debug=True,
            routes=[
                Route("/sse", endpoint=sse.handle_sse),
                Route("/messages/{session_id}", endpoint=sse.handle_messages, methods=["POST"]),
            ],
        )

        logger.info(f"Starting HTTP server on {host}:{port}")

        import uvicorn
        uvicorn.run(starlette_app, host=host, port=port)


# ========== Entry Point ==========

def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Semantic Search MCP Server")
    parser.add_argument("mode", choices=["stdio", "http"], default="stdio",
                        help="Server mode: stdio or http")
    parser.add_argument("--host", default="0.0.0.0", help="HTTP host")
    parser.add_argument("--port", type=int, default=8081, help="HTTP port")
    parser.add_argument("--project-root", type=str, help="Project root directory")
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")

    args = parser.parse_args()

    if args.verbose:
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            stream=sys.stderr,
        )
    else:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            stream=sys.stderr,
        )

    if args.project_root:
        os.environ["MCP_PROJECT_ROOT"] = args.project_root

    server = SemanticSearchServer()

    if args.mode == "stdio":
        logger.info("Starting STDIO server")
        asyncio.run(server.run_stdio())
    else:
        asyncio.run(server.run_http(args.host, args.port))


if __name__ == "__main__":
    main()
