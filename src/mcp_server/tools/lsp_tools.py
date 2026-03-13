"""LSP-based tools for code intelligence using language servers.

Supports:
- clangd for C/C++/Objective-C
- pyright/pylsp for Python
"""

import asyncio
from pathlib import Path
from typing import Any

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool
from .lsp_client import get_lsp_client, LSPClient, LSPError


class LSPToolsModule(ToolModule):
    """LSP tools module providing code intelligence via language servers.

    Supports:
    - clangd for C/C++/Objective-C
    - pyright/pylsp for Python
    - Go to definition
    - Find references
    - Hover information
    - Code completion
    - Document symbols
    - Diagnostics
    - Code formatting
    - Rename symbol
    """

    _client: LSPClient | None = None

    @property
    def category(self) -> str:
        return "lsp"

    def _get_client(self) -> LSPClient:
        """Get or create the LSP client."""
        if self._client is None:
            self._client = get_lsp_client()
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

    def register_tools(self) -> list[ToolDefinition]:
        """Register all LSP tools."""
        return [
            create_tool(
                name="go_to_definition",
                description="Find the definition of a symbol at the given position. Supports C/C++/Objective-C (clangd) and Python (pyright/pylsp).",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                ),
                handler=self.go_to_definition,
            ),
            create_tool(
                name="find_references",
                description="Find all references to the symbol at the given position. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                    include_declaration={"type": "boolean", "description": "Include declaration in results (default: true)"},
                ),
                handler=self.find_references,
            ),
            create_tool(
                name="get_hover_info",
                description="Get type information and documentation for the symbol at the given position. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                ),
                handler=self.get_hover_info,
            ),
            create_tool(
                name="get_document_symbols",
                description="Get all symbols (functions, classes, variables, etc.) defined in a document. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                ),
                handler=self.get_document_symbols,
            ),
            create_tool(
                name="get_diagnostics",
                description="Get compiler/linter diagnostics (errors, warnings) for a file. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                ),
                handler=self.get_diagnostics,
            ),
            create_tool(
                name="format_document",
                description="Format a source file. Uses clang-format for C/C++ and black/autopep8 for Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                ),
                handler=self.format_document,
            ),
            create_tool(
                name="rename_symbol",
                description="Rename a symbol at the given position across all references. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                    new_name={"type": "string", "description": "New name for the symbol", "required": True},
                ),
                handler=self.rename_symbol,
            ),
            create_tool(
                name="get_completion",
                description="Get code completion suggestions at the given position. Supports C/C++/Objective-C and Python.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the source file", "required": True},
                    line={"type": "integer", "description": "Line number (1-based)", "required": True},
                    column={"type": "integer", "description": "Column number (1-based)", "required": True},
                ),
                handler=self.get_completion,
            ),
        ]

    def _validate_source_file(self, filepath: str) -> tuple[Path, str]:
        """Validate that a source file exists and is supported.

        Args:
            filepath: Path to the file

        Returns:
            Tuple of (resolved path, language name)

        Raises:
            ToolError: If file doesn't exist or isn't supported
        """
        path = Path(filepath)

        if not path.exists():
            raise ToolError(f"File not found: {filepath}")

        if not path.is_file():
            raise ToolError(f"Not a file: {filepath}")

        # Check for supported extensions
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

    async def go_to_definition(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> dict[str, Any]:
        """Find the definition of a symbol.

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)

        Returns:
            Definition location(s)
        """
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
        """Find all references to a symbol.

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)
            include_declaration: Include declaration in results

        Returns:
            List of reference locations
        """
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

    def _uri_to_path(self, uri: str) -> str:
        """Convert URI to file path."""
        if uri.startswith("file://"):
            return uri[7:]
        return uri

    async def get_hover_info(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> dict[str, Any]:
        """Get hover information (type, documentation).

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)

        Returns:
            Hover information
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            zero_line, zero_col = self._convert_position(line, column)
            hover = await client.get_hover(str(path), zero_line, zero_col)

            if not hover:
                return {
                    "success": True,
                    "message": f"No hover information available for {language} symbol",
                    "content": "",
                }

            return {
                "success": True,
                "language": language,
                "content": hover,
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to get hover info: {e}")

    async def get_document_symbols(self, filepath: str) -> dict[str, Any]:
        """Get all symbols in a document.

        Args:
            filepath: Path to source file

        Returns:
            List of symbols with their locations
        """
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

            return {
                "success": True,
                "language": language,
                "symbols": [
                    {
                        "name": sym.name,
                        "kind": symbol_kinds.get(sym.kind, "Unknown"),
                        "kind_id": sym.kind,
                        "line": sym.location.range.start.line + 1,
                        "end_line": sym.location.range.end.line + 1,
                        "container": sym.container_name,
                    }
                    for sym in symbols
                ],
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to get symbols: {e}")

    async def get_diagnostics(self, filepath: str) -> dict[str, Any]:
        """Get compiler diagnostics.

        Args:
            filepath: Path to source file

        Returns:
            List of diagnostics (errors, warnings)
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            # Ensure file is open in the language server
            await client.open_document(str(path))

            # Give language server a moment to analyze
            await asyncio.sleep(0.5)

            diagnostics = await client.get_diagnostics(str(path))

            severity_map = {1: "Error", 2: "Warning", 3: "Info", 4: "Hint"}

            return {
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

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to get diagnostics: {e}")

    async def format_document(self, filepath: str) -> dict[str, Any]:
        """Format a document.

        Args:
            filepath: Path to source file

        Returns:
            Formatted content
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            # Ensure file is open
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

    async def rename_symbol(
        self,
        filepath: str,
        line: int,
        column: int,
        new_name: str,
    ) -> dict[str, Any]:
        """Rename a symbol.

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)
            new_name: New name for the symbol

        Returns:
            Workspace edit with changes
        """
        path, language = self._validate_source_file(filepath)
        client = self._get_client()

        try:
            zero_line, zero_col = self._convert_position(line, column)
            edit = await client.rename_symbol(str(path), zero_line, zero_col, new_name)

            if not edit:
                return {
                    "success": True,
                    "message": f"No rename operation performed for {language} symbol",
                    "changes": [],
                }

            changes = edit.get("changes", {})
            change_list = []

            for uri, edits in changes.items():
                for edit_item in edits:
                    change_list.append({
                        "file": self._uri_to_path(uri),
                        "start_line": edit_item["range"]["start"]["line"] + 1,
                        "start_column": edit_item["range"]["start"]["character"] + 1,
                        "end_line": edit_item["range"]["end"]["line"] + 1,
                        "end_column": edit_item["range"]["end"]["character"] + 1,
                        "new_text": edit_item["newText"],
                    })

            return {
                "success": True,
                "language": language,
                "new_name": new_name,
                "changes": change_list,
                "files_changed": len(changes),
            }

        except LSPError as e:
            raise ToolError(f"LSP error: {e.message}")
        except Exception as e:
            raise ToolError(f"Failed to rename symbol: {e}")

    async def get_completion(
        self,
        filepath: str,
        line: int,
        column: int,
    ) -> dict[str, Any]:
        """Get code completions.

        Args:
            filepath: Path to source file
            line: Line number (1-based)
            column: Column number (1-based)

        Returns:
            List of completion suggestions
        """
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
