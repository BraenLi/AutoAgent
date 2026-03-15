"""Code operations tools for file manipulation."""

import os
from pathlib import Path
from typing import Any

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool


class CodeOpsModule(ToolModule):
    """Code operations module providing file manipulation tools.

    Core file operations:
    - read_file: Read file content with line numbers
    - write_file: Write content to file
    - edit_file: Edit file by text replacement or line modification
    """

    @property
    def category(self) -> str:
        return "code_ops"

    def register_tools(self) -> list[ToolDefinition]:
        """Register all code operation tools."""
        return [
            create_tool(
                name="read_file",
                description="Read the contents of a file. Returns file content with line numbers.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the file to read", "required": True},
                    max_lines={"type": "integer", "description": "Maximum lines to read (default: 1000)"},
                    offset={"type": "integer", "description": "Starting line offset (default: 0)"},
                ),
                handler=self.read_file,
            ),
            create_tool(
                name="write_file",
                description="Write content to a file. Creates parent directories if needed.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the file to write", "required": True},
                    content={"type": "string", "description": "Content to write to file", "required": True},
                ),
                handler=self.write_file,
            ),
            create_tool(
                name="edit_file",
                description="Edit a file by replacing specific text or modifying lines.",
                input_schema=json_schema(
                    filepath={"type": "string", "description": "Path to the file to edit", "required": True},
                    old_text={"type": "string", "description": "Text to replace", "required": False},
                    new_text={"type": "string", "description": "Replacement text", "required": False},
                    line_start={"type": "integer", "description": "Start line for line-based edit"},
                    line_end={"type": "integer", "description": "End line for line-based edit"},
                    content={"type": "string", "description": "New content for specified lines"},
                ),
                handler=self.edit_file,
            ),
        ]

    def _validate_path(self, filepath: str) -> Path:
        """Validate and resolve a file path."""
        from .base import logger

        # Get project root from environment or config
        project_root = os.environ.get("MCP_PROJECT_ROOT", os.getcwd())

        # Resolve to absolute path
        path = Path(filepath)
        if not path.is_absolute():
            path = Path(project_root) / path

        # Security check: ensure path is within project root
        try:
            resolved = path.resolve()
            root_resolved = Path(project_root).resolve()
            if not str(resolved).startswith(str(root_resolved)):
                raise ToolError(
                    f"Access denied: '{filepath}' is outside project root",
                    {"security_violation": True},
                )
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        return path

    async def read_file(self, filepath: str, max_lines: int = 1000, offset: int = 0) -> dict[str, Any]:
        """Read file contents with line numbers.

        Args:
            filepath: Path to file
            max_lines: Maximum lines to read
            offset: Starting line offset

        Returns:
            Dictionary with content and metadata
        """
        path = self._validate_path(filepath)

        if not path.exists():
            raise ToolError(f"File not found: {filepath}", {"filepath": filepath})

        if not path.is_file():
            raise ToolError(f"Not a file: {filepath}", {"filepath": filepath})

        try:
            # Check file size
            file_size = path.stat().st_size
            max_size = int(os.environ.get("MCP_MAX_FILE_SIZE", 10 * 1024 * 1024))
            if file_size > max_size:
                raise ToolError(
                    f"File too large: {file_size} bytes (max: {max_size})",
                    {"file_size": file_size, "max_size": max_size},
                )

            content = path.read_text(encoding="utf-8")
            lines = content.splitlines()

            # Apply offset and limit
            total_lines = len(lines)
            if offset > 0:
                lines = lines[offset:]
            if len(lines) > max_lines:
                lines = lines[:max_lines]
                truncated = True
            else:
                truncated = False

            # Add line numbers (accounting for offset)
            numbered_content = "\n".join(f"{i+offset+1:5d} | {line}" for i, line in enumerate(lines))

            return {
                "filepath": str(path),
                "content": numbered_content,
                "total_lines": total_lines,
                "offset": offset,
                "returned_lines": len(lines),
                "truncated": truncated,
                "file_size": file_size,
            }
        except UnicodeDecodeError as e:
            raise ToolError(f"Cannot read file (encoding error): {e}")

    async def write_file(self, filepath: str, content: str) -> dict[str, Any]:
        """Write content to a file.

        Args:
            filepath: Path to file
            content: Content to write

        Returns:
            Dictionary with operation result
        """
        path = self._validate_path(filepath)

        # Create parent directories if needed
        path.parent.mkdir(parents=True, exist_ok=True)

        try:
            path.write_text(content, encoding="utf-8")
            return {
                "success": True,
                "filepath": str(path),
                "bytes_written": len(content.encode("utf-8")),
                "message": f"Successfully wrote to {filepath}",
            }
        except (IOError, OSError) as e:
            raise ToolError(f"Failed to write file: {e}")

    async def edit_file(
        self,
        filepath: str,
        old_text: str | None = None,
        new_text: str | None = None,
        line_start: int | None = None,
        line_end: int | None = None,
        content: str | None = None,
    ) -> dict[str, Any]:
        """Edit a file.

        Args:
            filepath: Path to file
            old_text: Text to replace (for text-based edit)
            new_text: Replacement text (for text-based edit)
            line_start: Start line (for line-based edit, 1-indexed)
            line_end: End line (for line-based edit)
            content: New content for specified lines

        Returns:
            Dictionary with operation result
        """
        path = self._validate_path(filepath)

        if not path.exists():
            raise ToolError(f"File not found: {filepath}")

        try:
            original_content = path.read_text(encoding="utf-8")
            lines = original_content.splitlines(keepends=True)
        except (IOError, OSError) as e:
            raise ToolError(f"Failed to read file: {e}")

        new_lines: list[str]

        if old_text is not None and new_text is not None:
            # Text-based replacement
            if old_text not in original_content:
                raise ToolError(
                    "Text to replace not found in file",
                    {"searched_text": old_text[:100] + "..." if len(old_text) > 100 else old_text},
                )
            new_content = original_content.replace(old_text, new_text, 1)
            new_lines = new_content.splitlines(keepends=True)
        elif line_start is not None and content is not None:
            # Line-based edit
            start = max(0, (line_start or 1) - 1)
            end = line_end if line_end is not None else start + 1

            if start > len(lines) or end > len(lines):
                raise ToolError(f"Line range out of bounds: {start+1}-{end}, file has {len(lines)} lines")

            new_content_lines = content.splitlines(keepends=True)
            # Ensure lines end with newline
            new_content_lines = [l if l.endswith("\n") else l + "\n" for l in new_content_lines]
            new_lines = lines[:start] + new_content_lines + lines[end:]
        else:
            raise ToolError(
                "Invalid edit arguments. Use either (old_text, new_text) or (line_start, content)"
            )

        new_content = "".join(new_lines)

        try:
            path.write_text(new_content, encoding="utf-8")
            return {
                "success": True,
                "filepath": str(path),
                "lines_changed": len(new_lines) - len(lines),
                "message": "File edited successfully",
            }
        except (IOError, OSError) as e:
            raise ToolError(f"Failed to write edited file: {e}")
