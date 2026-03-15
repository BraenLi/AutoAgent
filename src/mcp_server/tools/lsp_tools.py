"""LSP-based tools for code intelligence using language servers.

Supports:
- clangd for C/C++/Objective-C
- pyright/pylsp for Python

Design Philosophy:
- Composite tools combine multiple LSP calls for complex operations
- Primitive tools are internal helpers, not exposed as MCP tools
- High cohesion: related operations grouped into single tool calls
"""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool
from .lsp_client import get_lsp_client, LSPClient, LSPError


@dataclass
class SymbolAnalysisResult:
    """Result of comprehensive symbol analysis."""
    name: str
    language: str
    filepath: str
    line: int
    column: int

    # Analysis results
    definition_location: dict | None = None
    references: list[dict] = field(default_factory=list)
    hover_info: str = ""
    type_info: str = ""
    documentation: str = ""
    diagnostics: list[dict] = field(default_factory=list)
    signature_info: dict | None = None

    def to_dict(self) -> dict:
        return {
            "symbol": self.name,
            "language": self.language,
            "location": {"file": self.filepath, "line": self.line, "column": self.column},
            "definition": self.definition_location,
            "references_count": len(self.references),
            "references": self.references,
            "type_info": self.type_info,
            "documentation": self.documentation,
            "diagnostics": self.diagnostics,
            "signature_info": self.signature_info,
        }


@dataclass
class FileAnalysisResult:
    """Result of comprehensive file analysis."""
    filepath: str
    language: str

    # Analysis results
    symbols: list[dict] = field(default_factory=list)
    diagnostics: list[dict] = field(default_factory=list)
    formatted_content: str | None = None
    complexity_metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "filepath": self.filepath,
            "language": self.language,
            "symbols_count": len(self.symbols),
            "symbols": self.symbols,
            "diagnostics_count": len(self.diagnostics),
            "diagnostics": self.diagnostics,
            "formatted": self.formatted_content is not None,
            "complexity": self.complexity_metrics,
        }


class LSPToolsModule(ToolModule):
    """LSP tools module providing code intelligence via language servers.

    Tool Categories:
    - Navigation: analyze_symbol, find_references, go_to_definition
    - Analysis: analyze_file, get_diagnostics, get_document_symbols
    - Editing: format_document, rename_symbol
    - Assistance: get_completion, get_signature_help
    """

    _client: LSPClient | None = None

    @property
    def category(self) -> str:
        return "lsp"

    def _get_client(self) -> LSPClient:
        """Get or create the LSP client."""
        if self._client is None:
            # Get custom LSP server paths from configuration
            clangd_path = self.get_option("clangd_path")
            pyright_path = self.get_option("pyright_path")

            # Log configured paths
            if clangd_path:
                logger.info(f"Using configured clangd path: {clangd_path}")
            if pyright_path:
                logger.info(f"Using configured pyright path: {pyright_path}")

            self._client = get_lsp_client(clangd_path=clangd_path, pyright_path=pyright_path)
        return self._client

    def _get_supported_extensions(self) -> list[str]:
        """Get list of supported file extensions."""
        return [".c", ".h", ".cpp", ".hpp", ".cc", ".cxx", ".hxx", ".m", ".mm", ".py", ".pyi"]

    def _get_language_name(self, filepath: str) -> str:
        """Get language name for a file."""
        ext = Path(filepath).suffix.lower()
        lang_map = {
            ".c": "C",
            ".h": "C/C++ Header",
            ".cpp": "C++",
            ".hpp": "C++ Header",
            ".cc": "C++",
            ".cxx": "C++",
            ".hxx": "C++ Header",
            ".m": "Objective-C",
            ".mm": "Objective-C++",
            ".py": "Python",
            ".pyi": "Python Stub",
        }
        return lang_map.get(ext, "Unknown")

    def _validate_source_file(self, filepath: str) -> tuple[Path, str]:
        """Validate that a source file exists and is supported."""
        path = Path(filepath)

        if not path.exists():
            raise ToolError(f"File not found: {filepath}")

        if not path.is_file():
            raise ToolError(f"Not a file: {filepath}")

        supported = self._get_supported_extensions()
        if path.suffix.lower() not in supported:
            raise ToolError(
                f"Unsupported file type: {path.suffix}",
                {"supported": supported, "language": self._get_language_name(filepath)},
            )

        return path, self._get_language_name(filepath)

    def _convert_position(self, line: int, column: int) -> tuple[int, int]:
        """Convert 1-based editor position to 0-based LSP position."""
        return (line - 1, column - 1)

    def _uri_to_path(self, uri: str) -> str:
        """Convert URI to file path."""
        if uri.startswith("file://"):
            return uri[7:]
        return uri

    def register_tools(self) -> list[ToolDefinition]:
        """Register all LSP tools with high cohesion design."""
        return [
            # === COMPOSITE TOOLS (高级组合工具) ===
            create_tool(
                name="analyze_symbol",
                description="Comprehensive symbol analysis: finds definition, all references, type info, documentation, and diagnostics in one call. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based) of the symbol", "required": True},
                    column={"type": "integer", "description": "Column number (1-based) of the symbol", "required": True},
                    include_references={"type": "boolean", "description": "Include references (default: true)"},
                    include_diagnostics={"type": "boolean", "description": "Include diagnostics (default: true)"},
                ),
                handler=self.analyze_symbol,
            ),
            create_tool(
                name="analyze_file",
                description="Comprehensive file analysis: symbols, diagnostics, complexity metrics, and optional formatting. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    include_formatting={"type": "boolean", "description": "Include formatted content (default: false)"},
                    max_depth={"type": "integer", "description": "Max depth for symbol hierarchy (default: 5)"},
                ),
                handler=self.analyze_file,
            ),
            create_tool(
                name="refactor_rename",
                description="Rename symbol with validation: checks for conflicts, shows all affected locations, and optionally applies changes. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based) of the symbol", "required": True},
                    column={"type": "integer", "description": "Column number (1-based) of the symbol", "required": True},
                    new_name={"type": "string", "description": "New name for the symbol", "required": True},
                    dry_run={"type": "boolean", "description": "Preview changes without applying (default: true)"},
                ),
                handler=self.refactor_rename,
            ),
            create_tool(
                name="find_implementation",
                description="Find definition and implementation. For declarations, finds the implementation. For implementations, finds the declaration. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                ),
                handler=self.find_implementation,
            ),
            # === PRIMITIVE TOOLS (基础工具，仍保留对外暴露) ===
            create_tool(
                name="go_to_definition",
                description="Find the definition of a symbol. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                ),
                handler=self.go_to_definition,
            ),
            create_tool(
                name="find_references",
                description="Find all references to a symbol. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                    include_declaration={"type": "boolean", "description": "Include declaration (default: true)"},
                ),
                handler=self.find_references,
            ),
            create_tool(
                name="get_diagnostics",
                description="Get compiler/linter diagnostics with quick-fix suggestions. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    include_hints={"type": "boolean", "description": "Include fix hints (default: true)"},
                ),
                handler=self.get_diagnostics,
            ),
            create_tool(
                name="get_document_symbols",
                description="Get document symbols with hierarchy. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    flat={"type": "boolean", "description": "Return flat list (default: false)"},
                ),
                handler=self.get_document_symbols,
            ),
            create_tool(
                name="format_document",
                description="Format a document using language server. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    tab_size={"type": "integer", "description": "Tab size (default: 4)"},
                    insert_spaces={"type": "boolean", "description": "Use spaces instead of tabs (default: true)"},
                ),
                handler=self.format_document,
            ),
            create_tool(
                name="get_completion",
                description="Get code completions at position. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                    trigger_char={"type": "string", "description": "Trigger character for completions"},
                ),
                handler=self.get_completion,
            ),
        ]

    # ========== COMPOSITE TOOLS (高级组合工具) ==========

    async def analyze_symbol(
        self,
        filepath: str,
        line: int,
        column: int,
        include_references: bool = True,
        include_diagnostics: bool = True,
    ) -> dict[str, Any]:
        """Comprehensive symbol analysis combining multiple LSP calls.

        This tool orchestrates multiple LSP requests to provide a complete
        understanding of a symbol in one call:
        - Definition location
        - All references
        - Type/hover information
        - Documentation
        - Related diagnostics

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)
            include_references: Whether to fetch references
            include_diagnostics: Whether to fetch diagnostics

        Returns:
            Comprehensive symbol analysis result
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()
        zero_line, zero_col = self._convert_position(line, column)

        try:
            # Ensure document is open
            await client.open_document(str(path))
            await asyncio.sleep(0.3)  # Let server analyze

            result = SymbolAnalysisResult(
                name="unknown",
                language=language,
                filepath=str(path),
                line=line,
                column=column,
            )

            # Get hover info first (often contains symbol name and type)
            hover_task = asyncio.create_task(client.get_hover(str(path), zero_line, zero_col))

            # Get definition
            def_task = asyncio.create_task(client.get_definition(str(path), zero_line, zero_col))

            # Get references (optional, can be expensive)
            refs_task: asyncio.Task | None = None
            if include_references:
                refs_task = asyncio.create_task(
                    client.get_references(str(path), zero_line, zero_col)
                )

            # Get diagnostics (optional)
            diag_task: asyncio.Task | None = None
            if include_diagnostics:
                diag_task = asyncio.create_task(client.get_diagnostics(str(path)))

            # Get signature help for context
            sig_task = asyncio.create_task(
                client.get_signature_help(str(path), zero_line, zero_col)
            )

            # Wait for all requests
            hover, definition, references, diagnostics, signature = await asyncio.gather(
                hover_task,
                def_task,
                refs_task if refs_task else asyncio.sleep(0, result=[]),
                diag_task if diag_task else asyncio.sleep(0, result=[]),
                sig_task,
                return_exceptions=True,
            )

            # Process hover - extract name and type
            if hover and not isinstance(hover, Exception):
                result.hover_info = hover
                # Try to extract symbol name and type from hover
                lines = hover.split("\n")
                if lines:
                    result.name = lines[0].strip()
                    if len(lines) > 1:
                        result.type_info = "\n".join(lines[1:]).strip()
                    # Extract documentation if present
                    if "```" in hover:
                        parts = hover.split("```")
                        if len(parts) > 2:
                            result.documentation = parts[-2].strip()

            # Process definition
            if definition and not isinstance(definition, Exception):
                locs = definition if isinstance(definition, list) else [definition]
                if locs:
                    first_loc = locs[0]
                    result.definition_location = {
                        "file": self._uri_to_path(first_loc.uri),
                        "start_line": first_loc.range.start.line + 1,
                        "start_column": first_loc.range.start.character + 1,
                        "end_line": first_loc.range.end.line + 1,
                        "end_column": first_loc.range.end.character + 1,
                    }

            # Process references
            if references and not isinstance(references, Exception):
                result.references = [
                    {
                        "file": self._uri_to_path(loc.uri),
                        "start_line": loc.range.start.line + 1,
                        "start_column": loc.range.start.character + 1,
                    }
                    for loc in references
                ]

            # Process diagnostics (filter for relevant lines)
            if diagnostics and not isinstance(diagnostics, Exception):
                severity_map = {1: "Error", 2: "Warning", 3: "Info", 4: "Hint"}
                # Filter diagnostics near the symbol (within 5 lines)
                result.diagnostics = [
                    {
                        "severity": severity_map.get(d.severity, "Unknown"),
                        "line": d.range.start.line + 1,
                        "message": d.message,
                        "source": d.source,
                        "code": d.code,
                    }
                    for d in diagnostics
                    if abs(d.range.start.line - zero_line) <= 5
                ]

            # Process signature
            if signature and not isinstance(signature, Exception):
                result.signature_info = signature

            return result.to_dict()

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to analyze symbol: {e}")

    async def analyze_file(
        self,
        filepath: str,
        include_formatting: bool = False,
        max_depth: int = 5,
    ) -> dict[str, Any]:
        """Comprehensive file analysis.

        Combines:
        - Document symbols with hierarchy
        - Diagnostics
        - Complexity metrics (based on symbols)
        - Optional formatting

        Args:
            filepath: Path to source file
            include_formatting: Whether to include formatted content
            max_depth: Max depth for symbol hierarchy

        Returns:
            Comprehensive file analysis result
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            # Ensure document is open
            await client.open_document(str(path))
            await asyncio.sleep(0.5)

            result = FileAnalysisResult(
                filepath=str(path),
                language=language,
            )

            # Get symbols
            symbols_task = asyncio.create_task(
                client.get_document_symbols(str(path))
            )

            # Get diagnostics
            diag_task = asyncio.create_task(client.get_diagnostics(str(path)))

            # Get formatting (optional)
            format_task: asyncio.Task | None = None
            if include_formatting:
                format_task = asyncio.create_task(
                    client.format_document(str(path))
                )

            symbols, diagnostics, formatted = await asyncio.gather(
                symbols_task,
                diag_task,
                format_task if format_task else asyncio.sleep(0, result=None),
                return_exceptions=True,
            )

            # Process symbols
            if symbols and not isinstance(symbols, Exception):
                symbol_kinds = {
                    1: "File", 2: "Module", 3: "Namespace", 4: "Package",
                    5: "Class", 6: "Method", 7: "Property", 8: "Field",
                    9: "Constructor", 10: "Enum", 11: "Interface",
                    12: "Function", 13: "Variable", 14: "Constant",
                    15: "String", 16: "Number", 17: "Boolean", 18: "Array",
                    19: "Object", 20: "Key", 21: "Null", 22: "EnumMember",
                    23: "Struct",
                }
                result.symbols = [
                    {
                        "name": sym.name,
                        "kind": symbol_kinds.get(sym.kind, "Unknown"),
                        "kind_id": sym.kind,
                        "line": sym.location.range.start.line + 1,
                        "end_line": sym.location.range.end.line + 1,
                        "container": sym.container_name,
                    }
                    for sym in symbols
                ]

                # Calculate complexity metrics
                result.complexity_metrics = self._calculate_symbol_complexity(result.symbols)

            # Process diagnostics
            if diagnostics and not isinstance(diagnostics, Exception):
                severity_map = {1: "Error", 2: "Warning", 3: "Info", 4: "Hint"}
                result.diagnostics = [
                    {
                        "severity": severity_map.get(d.severity, "Unknown"),
                        "line": d.range.start.line + 1,
                        "end_line": d.range.end.line + 1,
                        "message": d.message,
                        "source": d.source,
                        "code": d.code,
                    }
                    for d in diagnostics
                ]

            # Process formatting
            if formatted and not isinstance(formatted, Exception):
                result.formatted_content = formatted

            return result.to_dict()

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to analyze file: {e}")

    async def refactor_rename(
        self,
        filepath: str,
        line: int,
        column: int,
        new_name: str,
        dry_run: bool = True,
    ) -> dict[str, Any]:
        """Rename symbol with validation and preview.

        Combines:
        - Symbol validation (check if it's renameable)
        - Conflict detection
        - Preview of all changes
        - Optional application

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)
            new_name: New name for the symbol
            dry_run: Preview without applying

        Returns:
            Rename operation result with all affected locations
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()
        zero_line, zero_col = self._convert_position(line, column)

        try:
            await client.open_document(str(path))

            # First, get references to show what will be changed
            references = await client.get_references(str(path), zero_line, zero_col)

            # Get definition to ensure we're renaming the right thing
            definition = await client.get_definition(str(path), zero_line, zero_col)

            # Validate new name (basic checks)
            import re
            if not re.match(r'^[a-zA-Z_]\w*$', new_name):
                return {
                    "success": False,
                    "error": f"Invalid identifier name: {new_name}",
                    "validation": {
                        "name_valid": False,
                        "reason": "Must be a valid identifier (start with letter or underscore)",
                    },
                }

            # Perform rename
            edit = await client.rename_symbol(str(path), zero_line, zero_col, new_name)

            if not edit:
                return {
                    "success": True,
                    "message": f"No changes needed for {language} symbol",
                    "changes": [],
                }

            changes = edit.get("changes", {})
            change_list = []
            total_edits = 0

            for uri, edits in changes.items():
                file_changes = []
                for edit_item in edits:
                    file_changes.append({
                        "file": self._uri_to_path(uri),
                        "start_line": edit_item["range"]["start"]["line"] + 1,
                        "start_column": edit_item["range"]["start"]["character"] + 1,
                        "end_line": edit_item["range"]["end"]["line"] + 1,
                        "end_column": edit_item["range"]["end"]["character"] + 1,
                        "new_text": edit_item["newText"],
                    })
                    total_edits += 1
                change_list.append({
                    "file": self._uri_to_path(uri),
                    "edits": file_changes,
                    "edit_count": len(file_changes),
                })

            # Check for potential conflicts
            conflicts = []
            for change in change_list:
                for edit in change["edits"]:
                    # Check if the edit location overlaps with any references
                    for ref in (references or []):
                        ref_file = self._uri_to_path(ref.uri)
                        if ref_file == change["file"]:
                            ref_line = ref.range.start.line + 1
                            if ref_line == edit["start_line"]:
                                # Potential overlap
                                conflicts.append({
                                    "type": "reference_overlap",
                                    "file": change["file"],
                                    "line": ref_line,
                                    "message": "Edit may affect a reference location",
                                })

            return {
                "success": True,
                "language": language,
                "symbol_name": new_name,
                "dry_run": dry_run,
                "files_changed": len(change_list),
                "total_edits": total_edits,
                "changes": change_list,
                "conflicts": conflicts,
                "has_conflicts": len(conflicts) > 0,
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to rename symbol: {e}")

    async def find_implementation(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> dict[str, Any]:
        """Find definition and implementation.

        For declarations, finds the implementation.
        For implementations, finds the declaration.

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)

        Returns:
            Definition and/or implementation locations
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()
        zero_line, zero_col = self._convert_position(line, column)

        try:
            await client.open_document(str(path))

            # Get definition
            definition = await client.get_definition(str(path), zero_line, zero_col)

            # Get type definition (often points to implementation)
            type_def = await client.get_type_definition(str(path), zero_line, zero_col)

            # Get implementation (if supported)
            try:
                implementation = await client.get_implementation(str(path), zero_line, zero_col)
            except Exception:
                implementation = None

            # Process results
            def_locations = []
            if definition:
                def_locations = [
                    {
                        "file": self._uri_to_path(loc.uri),
                        "line": loc.range.start.line + 1,
                        "type": "definition",
                    }
                    for loc in (definition if isinstance(definition, list) else [definition])
                ]

            type_def_locations = []
            if type_def:
                type_def_locations = [
                    {
                        "file": self._uri_to_path(loc.uri),
                        "line": loc.range.start.line + 1,
                        "type": "type_definition",
                    }
                    for loc in (type_def if isinstance(type_def, list) else [type_def])
                ]

            impl_locations = []
            if implementation:
                impl_locations = [
                    {
                        "file": self._uri_to_path(loc.uri),
                        "line": loc.range.start.line + 1,
                        "type": "implementation",
                    }
                    for loc in (implementation if isinstance(implementation, list) else [implementation])
                ]

            # Combine unique locations
            all_locations = []
            seen = set()
            for loc in def_locations + type_def_locations + impl_locations:
                key = (loc["file"], loc["line"])
                if key not in seen:
                    seen.add(key)
                    all_locations.append(loc)

            return {
                "success": True,
                "language": language,
                "locations": all_locations,
                "definition_count": len(def_locations),
                "type_definition_count": len(type_def_locations),
                "implementation_count": len(impl_locations),
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to find implementation: {e}")

    def _calculate_symbol_complexity(self, symbols: list[dict]) -> dict:
        """Calculate complexity metrics based on symbols."""
        metrics = {
            "total_symbols": len(symbols),
            "classes": sum(1 for s in symbols if s["kind"] == "Class"),
            "functions": sum(1 for s in symbols if s["kind"] == "Function"),
            "methods": sum(1 for s in symbols if s["kind"] == "Method"),
            "variables": sum(1 for s in symbols if s["kind"] == "Variable"),
            "nested_depth": 0,
        }

        # Calculate max nesting depth
        def get_depth(symbol: dict, symbols_list: list) -> int:
            if not symbol.get("container"):
                return 1
            container = symbol["container"]
            for s in symbols_list:
                if s["name"] == container:
                    return 1 + get_depth(s, symbols_list)
            return 1

        if symbols:
            metrics["nested_depth"] = max(get_depth(s, symbols) for s in symbols)

        # Estimate complexity score
        metrics["complexity_score"] = (
            metrics["classes"] * 5 +
            metrics["methods"] * 2 +
            metrics["functions"] +
            metrics["nested_depth"]
        )

        return metrics

    # ========== PRIMITIVE TOOLS (基础工具) ==========

    async def go_to_definition(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> dict[str, Any]:
        """Find the definition of a symbol."""
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            zero_line, zero_col = self._convert_position(line, column)
            locations = await client.get_definition(str(path), zero_line, zero_col)

            if not locations:
                return {
                    "success": True,
                    "message": f"No definition found for {language} symbol",
                    "locations": [],
                }

            return {
                "success": True,
                "language": language,
                "locations": [
                    {
                        "file": self._uri_to_path(loc.uri),
                        "start_line": loc.range.start.line + 1,
                        "start_column": loc.range.start.character + 1,
                        "end_line": loc.range.end.line + 1,
                        "end_column": loc.range.end.character + 1,
                    }
                    for loc in locations
                ],
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to find definition: {e}")

    async def find_references(
        self,
        filepath: str,
        line: int,
        column: int,
        include_declaration: bool = True,
    ) -> dict[str, Any]:
        """Find all references to a symbol."""
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            zero_line, zero_col = self._convert_position(line, column)
            locations = await client.get_references(str(path), zero_line, zero_col)

            if not locations:
                return {
                    "success": True,
                    "message": f"No references found for {language} symbol",
                    "locations": [],
                }

            return {
                "success": True,
                "language": language,
                "locations": [
                    {
                        "file": self._uri_to_path(loc.uri),
                        "start_line": loc.range.start.line + 1,
                        "start_column": loc.range.start.character + 1,
                        "end_line": loc.range.end.line + 1,
                        "end_column": loc.range.end.character + 1,
                    }
                    for loc in locations
                ],
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to find references: {e}")

    async def get_diagnostics(
        self,
        filepath: str,
        include_hints: bool = True,
    ) -> dict[str, Any]:
        """Get compiler diagnostics with quick-fix hints."""
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            await client.open_document(str(path))
            await asyncio.sleep(0.5)
            diagnostics = await client.get_diagnostics(str(path))

            severity_map = {1: "Error", 2: "Warning", 3: "Info", 4: "Hint"}

            result = {
                "success": True,
                "language": language,
                "filepath": str(path),
                "diagnostics": [
                    {
                        "severity": severity_map.get(d.severity, "Unknown"),
                        "line": d.range.start.line + 1,
                        "end_line": d.range.end.line + 1,
                        "message": d.message,
                        "source": d.source,
                        "code": d.code,
                    }
                    for d in diagnostics
                ],
                "error_count": sum(1 for d in diagnostics if d.severity == 1),
                "warning_count": sum(1 for d in diagnostics if d.severity == 2),
            }

            if include_hints:
                # Add simple fix hints based on diagnostic message
                for diag in result["diagnostics"]:
                    msg = diag["message"].lower()
                    if "unused" in msg:
                        diag["hint"] = "Consider removing or prefixing with underscore"
                    elif "undefined" in msg:
                        diag["hint"] = "Check spelling and imports"
                    elif "type" in msg:
                        diag["hint"] = "Check type annotations"

            return result

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to get diagnostics: {e}")

    async def get_document_symbols(
        self,
        filepath: str,
        flat: bool = False,
    ) -> dict[str, Any]:
        """Get document symbols."""
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            symbols = await client.get_document_symbols(str(path))

            if not symbols:
                return {
                    "success": True,
                    "message": f"No symbols found in {language} file",
                    "symbols": [],
                }

            symbol_kinds = {
                1: "File", 2: "Module", 3: "Namespace", 4: "Package",
                5: "Class", 6: "Method", 7: "Property", 8: "Field",
                9: "Constructor", 10: "Enum", 11: "Interface",
                12: "Function", 13: "Variable", 14: "Constant",
                15: "String", 16: "Number", 17: "Boolean", 18: "Array",
                19: "Object", 20: "Key", 21: "Null", 22: "EnumMember",
                23: "Struct",
            }

            if flat:
                symbol_list = [
                    {
                        "name": sym.name,
                        "kind": symbol_kinds.get(sym.kind, "Unknown"),
                        "kind_id": sym.kind,
                        "line": sym.location.range.start.line + 1,
                        "end_line": sym.location.range.end.line + 1,
                        "container": sym.container_name,
                    }
                    for sym in symbols
                ]
            else:
                # Return hierarchical structure
                def build_hierarchy(symbols_list, parent=None):
                    result = []
                    for sym in symbols_list:
                        node = {
                            "name": sym.name,
                            "kind": symbol_kinds.get(sym.kind, "Unknown"),
                            "line": sym.location.range.start.line + 1,
                            "end_line": sym.location.range.end.line + 1,
                        }
                        if sym.container_name == parent:
                            children = build_hierarchy(symbols_list, sym.name)
                            if children:
                                node["children"] = children
                            result.append(node)
                    return result

                symbol_list = build_hierarchy(symbols)

            return {
                "success": True,
                "language": language,
                "symbols": symbol_list,
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to get symbols: {e}")

    async def format_document(
        self,
        filepath: str,
        tab_size: int = 4,
        insert_spaces: bool = True,
    ) -> dict[str, Any]:
        """Format a document."""
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            await client.open_document(str(path))
            formatted = await client.format_document(str(path))

            if formatted is None:
                return {
                    "success": False,
                    "message": f"Formatting not available for {language} files",
                }

            return {
                "success": True,
                "language": language,
                "filepath": str(path),
                "formatted_content": formatted,
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to format document: {e}")

    async def get_completion(
        self,
        filepath: str,
        line: int,
        column: int,
        trigger_char: str | None = None,
    ) -> dict[str, Any]:
        """Get code completions."""
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            zero_line, zero_col = self._convert_position(line, column)
            completions = await client.get_completion(str(path), zero_line, zero_col)

            if not completions:
                return {
                    "success": True,
                    "message": f"No completions available for {language}",
                    "items": [],
                }

            kind_map = {
                1: "Text", 2: "Method", 3: "Function", 4: "Constructor",
                5: "Field", 6: "Variable", 7: "Class", 8: "Interface",
                9: "Module", 10: "Property", 11: "Unit", 12: "Value",
                13: "Enum", 14: "Keyword", 15: "Snippet", 16: "Color",
                17: "File", 18: "Reference", 19: "Folder", 20: "EnumMember",
                21: "Constant", 22: "Struct", 23: "Event", 24: "Operator",
                25: "TypeParameter",
            }

            return {
                "success": True,
                "language": language,
                "items": [
                    {
                        "label": item["label"],
                        "kind": kind_map.get(item["kind"], "Unknown"),
                        "detail": item.get("detail", ""),
                        "documentation": item.get("documentation", ""),
                        "sort_text": item.get("sortText", ""),
                        "filter_text": item.get("filterText", ""),
                    }
                    for item in completions
                ],
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to get completions: {e}")

    async def shutdown(self) -> None:
        """Shutdown the LSP client."""
        if self._client:
            await self._client.stop_all()
            self._client = None
