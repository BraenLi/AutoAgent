"""Project analysis tools for understanding codebase structure and quality."""

import os
import ast
import json
from pathlib import Path
from typing import Any
from collections import defaultdict

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool


class ProjectAnalysisModule(ToolModule):
    """Project analysis module providing codebase understanding tools."""

    @property
    def category(self) -> str:
        return "project_analysis"

    def register_tools(self) -> list[ToolDefinition]:
        """Register all project analysis tools."""
        return [
            create_tool(
                name="analyze_dependencies",
                description="Analyze project dependencies. Supports Python (pyproject.toml, requirements.txt) and C/C++ (CMakeLists.txt, conanfile.txt, vcpkg.json).",
                input_schema=json_schema(
                    path={"type": "string", "description": "Project root path (default: current directory)"},
                    include_dev={"type": "boolean", "description": "Include dev dependencies (default: false)"},
                ),
                handler=self.analyze_dependencies,
            ),
            create_tool(
                name="get_project_structure",
                description="Get the project structure showing directories and key files.",
                input_schema=json_schema(
                    path={"type": "string", "description": "Project root path"},
                    max_depth={"type": "integer", "description": "Maximum depth to traverse (default: 3)"},
                    include_patterns={"type": "string", "description": "Comma-separated glob patterns to include"},
                ),
                handler=self.get_project_structure,
            ),
            create_tool(
                name="find_entry_points",
                description="Find entry points in the project (main files, CLI commands, etc.). Supports Python and C/C++.",
                input_schema=json_schema(
                    path={"type": "string", "description": "Project root path"},
                ),
                handler=self.find_entry_points,
            ),
            create_tool(
                name="check_code_quality",
                description="Check code quality metrics. Supports Python (AST analysis) and C/C++ (basic metrics).",
                input_schema=json_schema(
                    path={"type": "string", "description": "File or directory path to analyze"},
                    max_complexity={"type": "integer", "description": "Maximum acceptable complexity (default: 10)"},
                ),
                handler=self.check_code_quality,
            ),
        ]

    def _validate_path(self, filepath: str) -> Path:
        """Validate and resolve a file path."""
        project_root = os.environ.get("MCP_PROJECT_ROOT", os.getcwd())
        path = Path(filepath)
        if not path.is_absolute():
            path = Path(project_root) / path

        try:
            resolved = path.resolve()
            root_resolved = Path(project_root).resolve()
            if not str(resolved).startswith(str(root_resolved)):
                raise ToolError(f"Access denied: '{filepath}' is outside project root")
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        return path

    async def analyze_dependencies(
        self,
        path: str | None = None,
        include_dev: bool = False,
    ) -> dict[str, Any]:
        """Analyze project dependencies.

        Supports:
        - Python: pyproject.toml, requirements.txt, setup.py, setup.cfg
        - C/C++: CMakeLists.txt, conanfile.txt, conanfile.py, vcpkg.json

        Args:
            path: Project root path
            include_dev: Include dev dependencies

        Returns:
            Dictionary with dependency information
        """
        project_root = self._validate_path(path or ".")

        dependencies: dict[str, Any] = {
            "production": [],
            "development": [],
            "optional": {},
            "build": [],  # For C/C++ build dependencies
        }

        # === Python Dependencies ===

        # Check for pyproject.toml
        pyproject_path = project_root / "pyproject.toml"
        if pyproject_path.exists():
            try:
                import tomllib
            except ImportError:
                import tomli as tomllib

            content = tomllib.loads(pyproject_path.read_text())

            # PEP 621 dependencies
            if "project" in content:
                for dep in content["project"].get("dependencies", []):
                    dependencies["production"].append(self._parse_python_dependency(dep))

                if include_dev:
                    opt_deps = content["project"].get("optional-dependencies", {})
                    for group, deps in opt_deps.items():
                        if "dev" in group.lower() or "test" in group.lower():
                            for dep in deps:
                                dependencies["development"].append(self._parse_python_dependency(dep))

        # Check for requirements.txt
        req_txt = project_root / "requirements.txt"
        if req_txt.exists():
            for line in req_txt.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    dependencies["production"].append(self._parse_python_dependency(line))

        # Check for requirements-dev.txt
        if include_dev:
            req_dev = project_root / "requirements-dev.txt"
            if req_dev.exists():
                for line in req_dev.read_text().splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        dependencies["development"].append(self._parse_python_dependency(line))

        # Check for setup.cfg
        setup_cfg = project_root / "setup.cfg"
        if setup_cfg.exists():
            import configparser
            config = configparser.ConfigParser()
            config.read(setup_cfg)
            if "options" in config and "install_requires" in config["options"]:
                for dep in config["options"]["install_requires"].strip().split("\n"):
                    dep = dep.strip()
                    if dep:
                        dependencies["production"].append(self._parse_python_dependency(dep))

        # === C/C++ Dependencies ===

        # Check for CMakeLists.txt
        cmake_file = project_root / "CMakeLists.txt"
        if cmake_file.exists():
            cmake_deps = self._parse_cmake_lists(cmake_file)
            dependencies["build"].extend(cmake_deps)

        # Check for conanfile.txt
        conanfile_txt = project_root / "conanfile.txt"
        if conanfile_txt.exists():
            conan_deps = self._parse_conanfile_txt(conanfile_txt)
            dependencies["production"].extend(conan_deps)

        # Check for conanfile.py
        conanfile_py = project_root / "conanfile.py"
        if conanfile_py.exists():
            conan_deps = self._parse_conanfile_py(conanfile_py)
            dependencies["production"].extend(conan_deps)

        # Check for vcpkg.json
        vcpkg_json = project_root / "vcpkg.json"
        if vcpkg_json.exists():
            vcpkg_deps = self._parse_vcpkg_json(vcpkg_json)
            dependencies["production"].extend(vcpkg_deps)

        # Deduplicate
        for key in dependencies:
            if isinstance(dependencies[key], list):
                seen = set()
                unique = []
                for dep in dependencies[key]:
                    pkg_key = dep["name"].lower() if "name" in dep else str(dep)
                    if pkg_key not in seen:
                        seen.add(pkg_key)
                        unique.append(dep)
                dependencies[key] = unique

        return {
            "project_root": str(project_root),
            "dependencies": dependencies,
            "total_production": len(dependencies["production"]),
            "total_development": len(dependencies["development"]),
            "total_build": len(dependencies["build"]),
        }

    def _parse_python_dependency(self, dep_str: str) -> dict[str, str]:
        """Parse a Python dependency string into name and version specifier."""
        import re

        # Simple pattern: package_name[extras]>=version,<version
        match = re.match(r'^([a-zA-Z0-9_-]+)(?:\[([^\]]+)\])?(.*)$', dep_str.strip())
        if match:
            name = match.group(1)
            extras = match.group(2)
            version_spec = match.group(3) or ""
            return {
                "name": name,
                "ecosystem": "pypi",
                "extras": extras,
                "version": version_spec.strip() if version_spec else "*",
                "raw": dep_str.strip(),
            }
        return {"name": dep_str.strip(), "ecosystem": "pypi", "extras": None, "version": "*", "raw": dep_str.strip()}

    def _parse_cmake_lists(self, filepath: Path) -> list[dict[str, str]]:
        """Parse CMakeLists.txt for dependencies.

        Looks for:
        - find_package() calls
        - FetchContent declarations

        Args:
            filepath: Path to CMakeLists.txt

        Returns:
            List of dependency dictionaries
        """
        dependencies = []
        content = filepath.read_text()

        # Find find_package() calls
        import re
        find_pkg_pattern = r'find_package\s*\(\s*(\w+)'
        for match in re.finditer(find_pkg_pattern, content, re.IGNORECASE):
            pkg_name = match.group(1)
            # Skip common CMake built-in packages
            if pkg_name.lower() not in ['cmake', 'threads', 'pkgconfig']:
                dependencies.append({
                    "name": pkg_name,
                    "ecosystem": "cmake",
                    "version": "*",
                    "raw": f"find_package({pkg_name})",
                })

        # Find FetchContent declarations
        fetch_content_pattern = r'FetchContent_Declare\s*\(\s*(\w+)'
        for match in re.finditer(fetch_content_pattern, content, re.IGNORECASE):
            name = match.group(1)
            dependencies.append({
                "name": name,
                "ecosystem": "fetchcontent",
                "version": "*",
                "raw": f"FetchContent_Declare({name})",
            })

        return dependencies

    def _parse_conanfile_txt(self, filepath: Path) -> list[dict[str, str]]:
        """Parse conanfile.txt for dependencies.

        Args:
            filepath: Path to conanfile.txt

        Returns:
            List of dependency dictionaries
        """
        dependencies = []
        content = filepath.read_text()

        in_requires = False
        for line in content.splitlines():
            line = line.strip()
            if line.startswith("[requires]"):
                in_requires = True
                continue
            elif line.startswith("[") and line.endswith("]"):
                in_requires = False
                continue

            if in_requires and line and not line.startswith("#"):
                # Parse package/version format
                if "/" in line:
                    parts = line.split("/")
                    name = parts[0]
                    version = parts[1] if len(parts) > 1 else "*"
                else:
                    name = line
                    version = "*"

                dependencies.append({
                    "name": name,
                    "ecosystem": "conan",
                    "version": version,
                    "raw": line,
                })

        return dependencies

    def _parse_conanfile_py(self, filepath: Path) -> list[dict[str, str]]:
        """Parse conanfile.py for dependencies.

        Args:
            filepath: Path to conanfile.py

        Returns:
            List of dependency dictionaries
        """
        dependencies = []
        try:
            content = filepath.read_text()

            # Look for requires = [...] or self.requires(...)
            import re

            # Pattern for self.requires("pkg/version")
            requires_pattern = r'self\.requires\s*\(\s*["\']([^"\']+)["\']'
            for match in re.finditer(requires_pattern, content):
                dep_str = match.group(1)
                if "/" in dep_str:
                    parts = dep_str.split("/")
                    name = parts[0]
                    version = parts[1] if len(parts) > 1 else "*"
                else:
                    name = dep_str
                    version = "*"

                dependencies.append({
                    "name": name,
                    "ecosystem": "conan",
                    "version": version,
                    "raw": dep_str,
                })

        except Exception:
            pass

        return dependencies

    def _parse_vcpkg_json(self, filepath: Path) -> list[dict[str, str]]:
        """Parse vcpkg.json for dependencies.

        Args:
            filepath: Path to vcpkg.json

        Returns:
            List of dependency dictionaries
        """
        dependencies = []
        try:
            import json
            content = json.loads(filepath.read_text())

            deps = content.get("dependencies", [])
            for dep in deps:
                if isinstance(dep, str):
                    dependencies.append({
                        "name": dep,
                        "ecosystem": "vcpkg",
                        "version": "*",
                        "raw": dep,
                    })
                elif isinstance(dep, dict):
                    dependencies.append({
                        "name": dep.get("name", ""),
                        "ecosystem": "vcpkg",
                        "version": dep.get("version-string", dep.get("version>=", "*")),
                        "raw": str(dep),
                    })

        except Exception:
            pass

        return dependencies

    async def get_project_structure(
        self,
        path: str | None = None,
        max_depth: int = 3,
        include_patterns: str | None = None,
    ) -> dict[str, Any]:
        """Get project structure.

        Args:
            path: Project root path
            max_depth: Maximum depth to traverse
            include_patterns: Comma-separated glob patterns

        Returns:
            Dictionary with project structure
        """
        project_root = self._validate_path(path or ".")

        if not project_root.is_dir():
            raise ToolError(f"Not a directory: {path}")

        patterns = include_patterns.split(",") if include_patterns else None

        structure: list[dict[str, Any]] = []

        def should_include(name: str, is_dir: bool) -> bool:
            # Skip hidden files and common ignore patterns
            if name.startswith(".") and name not in [".github", ".vscode"]:
                return False
            if name in ["__pycache__", "node_modules", "venv", ".venv", "dist", "build"]:
                return False
            if name.endswith((".pyc", ".pyo", ".so", ".dll", ".dylib")):
                return False

            if patterns:
                import fnmatch
                return any(fnmatch.fnmatch(name, p.strip()) for p in patterns)

            return True

        def build_tree(current_path: Path, depth: int) -> dict[str, Any] | None:
            if depth > max_depth:
                return None

            rel_path = current_path.relative_to(project_root)

            # Handle files
            if current_path.is_file():
                return {
                    "name": current_path.name,
                    "type": "file",
                    "path": str(rel_path),
                }

            node: dict[str, Any] = {
                "name": current_path.name or str(project_root),
                "type": "directory",
                "path": str(rel_path),
            }

            try:
                children = []
                for item in sorted(current_path.iterdir(), key=lambda x: (not x.is_dir(), x.name)):
                    if should_include(item.name, item.is_dir()):
                        if item.is_file():
                            # Add file directly
                            child_rel = item.relative_to(project_root)
                            children.append({
                                "name": item.name,
                                "type": "file",
                                "path": str(child_rel),
                            })
                        elif item.is_dir():
                            # Recurse into directory
                            child = build_tree(item, depth + 1)
                            if child:
                                children.append(child)

                if not children and current_path != project_root:
                    # Leaf directory with no matching contents
                    return None

                node["children"] = children
                return node

            except PermissionError:
                return None

        tree = build_tree(project_root, 0)

        return {
            "project_root": str(project_root),
            "structure": tree,
        }

    async def find_entry_points(self, path: str | None = None) -> dict[str, Any]:
        """Find entry points in the project.

        Looks for:
        - Python: __main__.py, main.py, cli.py, app.py, if __name__ == "__main__"
        - Python: Scripts in pyproject.toml
        - C/C++: main.cpp, main.c, main() function
        - C/C++: CMakeLists.txt executables

        Args:
            path: Project root path

        Returns:
            Dictionary with entry points
        """
        project_root = self._validate_path(path or ".")

        entry_points: list[dict[str, Any]] = []

        # === Python Entry Points ===

        # Check pyproject.toml scripts
        pyproject = project_root / "pyproject.toml"
        if pyproject.exists():
            try:
                import tomllib
            except ImportError:
                import tomli as tomllib

            content = tomllib.loads(pyproject.read_text())

            # Project scripts
            if "project" in content and "scripts" in content["project"]:
                for name, target in content["project"]["scripts"].items():
                    entry_points.append({
                        "type": "python_script",
                        "name": name,
                        "target": target,
                        "location": "pyproject.toml",
                    })

            # Console scripts
            if "project" in content and "entry-points" in content["project"]:
                for group, scripts in content["project"]["entry-points"].items():
                    for name, target in scripts.items():
                        entry_points.append({
                            "type": "python_console_script",
                            "group": group,
                            "name": name,
                            "target": target,
                            "location": "pyproject.toml",
                        })

        # Find Python files with __main__ block
        main_patterns = ["__main__.py", "main.py", "cli.py", "app.py"]

        for root, dirs, files in os.walk(project_root):
            dirs[:] = [d for d in dirs if d not in ["__pycache__", "venv", ".venv", "node_modules"]]

            for filename in files:
                filepath = Path(root) / filename

                if filename.endswith(".py"):
                    try:
                        content = filepath.read_text(encoding="utf-8")
                        has_main_block = "__name__" in content and "__main__" in content

                        if filename in main_patterns or has_main_block:
                            rel_path = filepath.relative_to(project_root)
                            entry_points.append({
                                "type": "python_file",
                                "name": filename,
                                "path": str(rel_path),
                                "has_main_block": has_main_block,
                            })

                    except (UnicodeDecodeError, IOError):
                        continue

        # === C/C++ Entry Points ===

        # Check CMakeLists.txt for executables
        cmake_file = project_root / "CMakeLists.txt"
        if cmake_file.exists():
            cmake_content = cmake_file.read_text()
            import re

            # Find add_executable calls
            exe_pattern = r'add_executable\s*\(\s*(\w+)'
            for match in re.finditer(exe_pattern, cmake_content, re.IGNORECASE):
                exe_name = match.group(1)
                entry_points.append({
                    "type": "cmake_executable",
                    "name": exe_name,
                    "location": "CMakeLists.txt",
                })

        # Find C/C++ files with main() function
        cpp_main_patterns = ["main.cpp", "main.c", "main.cc", "main.cxx"]

        for root, dirs, files in os.walk(project_root):
            dirs[:] = [d for d in dirs if d not in ["__pycache__", "venv", ".venv", "node_modules", ".git"]]

            for filename in files:
                filepath = Path(root) / filename

                if filename.endswith((".cpp", ".c", ".cc", ".cxx")):
                    try:
                        content = filepath.read_text(encoding="utf-8")

                        # Check for main() function
                        has_main = bool(re.search(r'\bint\s+main\s*\(', content))

                        if filename in cpp_main_patterns or has_main:
                            rel_path = filepath.relative_to(project_root)
                            entry_points.append({
                                "type": "cpp_file",
                                "name": filename,
                                "path": str(rel_path),
                                "has_main_function": has_main,
                            })

                    except (UnicodeDecodeError, IOError):
                        continue

        return {
            "project_root": str(project_root),
            "entry_points": entry_points,
            "total_found": len(entry_points),
        }

    async def check_code_quality(
        self,
        path: str | None = None,
        max_complexity: int = 10,
    ) -> dict[str, Any]:
        """Check code quality metrics.

        Metrics:
        - Cyclomatic complexity (Python via AST, C++ basic estimation)
        - Function/method length
        - File length
        - Number of parameters

        Supports:
        - Python (.py) - full AST analysis
        - C/C++ (.cpp, .c, .h, .hpp) - basic metrics

        Args:
            path: File or directory path
            max_complexity: Maximum acceptable complexity

        Returns:
            Dictionary with quality metrics
        """
        target_path = self._validate_path(path or ".")

        python_files: list[Path] = []
        cpp_files: list[Path] = []

        if target_path.is_file():
            ext = target_path.suffix.lower()
            if ext == ".py":
                python_files = [target_path]
            elif ext in [".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".hxx"]:
                cpp_files = [target_path]
        elif target_path.is_dir():
            for root, dirs, files in os.walk(target_path):
                dirs[:] = [d for d in dirs if d not in ["__pycache__", "venv", ".venv", "node_modules", ".git"]]
                for f in files:
                    filepath = Path(root) / f
                    ext = f.lower()
                    if ext.endswith(".py"):
                        python_files.append(filepath)
                    elif ext.endswith((".cpp", ".cc", ".cxx", ".c", ".h", ".hpp", ".hxx")):
                        cpp_files.append(filepath)

        results: list[dict[str, Any]] = []
        issues: list[dict[str, Any]] = []

        # Analyze Python files
        python_results, python_issues = self._analyze_python_files(python_files, target_path, max_complexity)
        results.extend(python_results)
        issues.extend(python_issues)

        # Analyze C/C++ files
        cpp_results, cpp_issues = self._analyze_cpp_files(cpp_files, target_path, max_complexity)
        results.extend(cpp_results)
        issues.extend(cpp_issues)

        return {
            "analyzed_files": len(results),
            "python_files": len(python_results),
            "cpp_files": len(cpp_results),
            "total_issues": len(issues),
            "issues": issues,
            "files": results,
        }

    def _analyze_python_files(
        self,
        files: list[Path],
        base_path: Path,
        max_complexity: int,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Analyze Python files using AST."""
        results = []
        issues = []

        for filepath in files:
            try:
                content = filepath.read_text(encoding="utf-8")
                tree = ast.parse(content)

                file_metrics = {
                    "file": str(filepath.relative_to(base_path) if base_path.is_dir() else filepath.name),
                    "language": "python",
                    "lines": len(content.splitlines()),
                    "functions": [],
                    "classes": [],
                }

                # Analyze functions
                for node in ast.walk(tree):
                    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                        func_info = {
                            "name": node.name,
                            "lineno": node.lineno,
                            "lines": node.end_lineno - node.lineno + 1 if node.end_lineno else 0,
                            "args": len(node.args.args) + len(node.args.posonlyargs) + len(node.args.kwonlyargs),
                            "complexity": self._calculate_complexity(node),
                        }

                        if func_info["complexity"] > max_complexity:
                            issues.append({
                                "file": file_metrics["file"],
                                "function": node.name,
                                "issue": "high_complexity",
                                "value": func_info["complexity"],
                                "threshold": max_complexity,
                            })

                        if func_info["lines"] > 50:
                            issues.append({
                                "file": file_metrics["file"],
                                "function": node.name,
                                "issue": "long_function",
                                "value": func_info["lines"],
                                "threshold": 50,
                            })

                        if func_info["args"] > 5:
                            issues.append({
                                "file": file_metrics["file"],
                                "function": node.name,
                                "issue": "too_many_arguments",
                                "value": func_info["args"],
                                "threshold": 5,
                            })

                        file_metrics["functions"].append(func_info)

                    elif isinstance(node, ast.ClassDef):
                        methods = sum(
                            1 for item in node.body
                            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef)
                        )
                        file_metrics["classes"].append({
                            "name": node.name,
                            "lineno": node.lineno,
                            "methods": methods,
                        })

                results.append(file_metrics)

            except SyntaxError as e:
                issues.append({
                    "file": str(filepath),
                    "issue": "syntax_error",
                    "message": str(e),
                })
            except (IOError, UnicodeDecodeError):
                continue

        return results, issues

    def _analyze_cpp_files(
        self,
        files: list[Path],
        base_path: Path,
        max_complexity: int,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Analyze C/C++ files using basic pattern matching.

        Note: Full C++ parsing requires libclang. This uses regex-based analysis.
        """
        results = []
        issues = []

        for filepath in files:
            try:
                content = filepath.read_text(encoding="utf-8")
                lines = content.splitlines()

                file_metrics = {
                    "file": str(filepath.relative_to(base_path) if base_path.is_dir() else filepath.name),
                    "language": "C/C++",
                    "lines": len(lines),
                    "functions": [],
                    "classes": [],
                    "includes": [],
                }

                # Count includes
                import re
                includes = re.findall(r'^\s*#include\s*[<"]([^>"]+)[>"]', content, re.MULTILINE)
                file_metrics["includes"] = list(set(includes))

                # Find function definitions (simplified pattern)
                # Matches: return_type function_name(params) {
                func_pattern = r'^[\w\*&:]+\s+(\w+)\s*\(([^)]*)\)\s*(const)?\s*\{'
                brace_count = 0
                in_function = False
                func_start = 0
                func_name = ""
                func_lines = 0

                for i, line in enumerate(lines, 1):
                    # Check for function start
                    if not in_function:
                        match = re.search(func_pattern, line)
                        if match and not line.strip().startswith("//"):
                            in_function = True
                            func_start = i
                            func_name = match.group(1)
                            func_lines = 1
                            brace_count = line.count("{") - line.count("}")
                            params = match.group(2).strip()
                            arg_count = len([p for p in params.split(",") if p.strip() and p.strip() != "void"])
                    else:
                        func_lines += 1
                        brace_count += line.count("{") - line.count("}")

                        if brace_count <= 0:
                            # Function ended
                            complexity = self._estimate_cpp_complexity(lines[func_start-1:i])

                            func_info = {
                                "name": func_name,
                                "lineno": func_start,
                                "lines": func_lines,
                                "args": arg_count,
                                "complexity": complexity,
                            }

                            if complexity > max_complexity:
                                issues.append({
                                    "file": file_metrics["file"],
                                    "function": func_name,
                                    "issue": "high_complexity",
                                    "value": complexity,
                                    "threshold": max_complexity,
                                })

                            if func_lines > 50:
                                issues.append({
                                    "file": file_metrics["file"],
                                    "function": func_name,
                                    "issue": "long_function",
                                    "value": func_lines,
                                    "threshold": 50,
                                })

                            if arg_count > 5:
                                issues.append({
                                    "file": file_metrics["file"],
                                    "function": func_name,
                                    "issue": "too_many_arguments",
                                    "value": arg_count,
                                    "threshold": 5,
                                })

                            file_metrics["functions"].append(func_info)
                            in_function = False

                    # Check for class definition
                    if re.search(r'^\s*(class|struct)\s+\w+', line):
                        file_metrics["classes"].append({
                            "name": re.search(r'(class|struct)\s+(\w+)', line).group(2),
                            "lineno": i,
                        })

                results.append(file_metrics)

            except (IOError, UnicodeDecodeError):
                continue

        return results, issues

    def _estimate_cpp_complexity(self, lines: list[str]) -> int:
        """Estimate cyclomatic complexity for C++ code."""
        complexity = 1
        content = "\n".join(lines)

        import re
        # Decision points
        complexity += len(re.findall(r'\bif\s*\(', content))
        complexity += len(re.findall(r'\belse\s+if\s*\(', content))
        complexity += len(re.findall(r'\bfor\s*\(', content))
        complexity += len(re.findall(r'\bwhile\s*\(', content))
        complexity += len(re.findall(r'\bcase\s+[^:]+:', content))
        complexity += len(re.findall(r'\bcatch\s*\(', content))
        complexity += len(re.findall(r'\?\s*[^:]+\s*:', content))  # Ternary operator

        # Boolean operators
        complexity += len(re.findall(r'&&', content))
        complexity += len(re.findall(r'\|\|', content))

        return complexity

    def _calculate_complexity(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
        """Calculate cyclomatic complexity for a function."""
        complexity = 1

        for child in ast.walk(node):
            # Decision points
            if isinstance(child, (
                ast.If, ast.While, ast.For, ast.ExceptHandler,
                ast.With, ast.Assert, ast.comprehension,
            )):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += len(child.values) - 1

        return complexity
