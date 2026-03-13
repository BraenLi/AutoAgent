"""Code operations tools for file manipulation and code search."""

import os
import re
import asyncio
from pathlib import Path
from typing import Any
import fnmatch

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool


class CodeOpsModule(ToolModule):
    """Code operations module providing file and code manipulation tools."""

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
            create_tool(
                name="search_code",
                description="Search for code patterns in the project using regex.",
                input_schema=json_schema(
                    pattern={"type": "string", "description": "Regex pattern to search for", "required": True},
                    path={"type": "string", "description": "Directory to search in (default: project root)"},
                    include={"type": "string", "description": "Glob pattern for files to include (e.g., '*.py')"},
                    exclude={"type": "string", "description": "Glob pattern for files to exclude"},
                ),
                handler=self.search_code,
            ),
            create_tool(
                name="list_files",
                description="List files and directories in a given path.",
                input_schema=json_schema(
                    path={"type": "string", "description": "Directory path to list", "required": True},
                    recursive={"type": "boolean", "description": "List recursively (default: false)"},
                    max_depth={"type": "integer", "description": "Maximum depth for recursive listing"},
                ),
                handler=self.list_files,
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

    async def read_file(self, filepath: str, max_lines: int = 1000) -> dict[str, Any]:
        """Read file contents with line numbers.

        Args:
            filepath: Path to file
            max_lines: Maximum lines to read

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

            if len(lines) > max_lines:
                lines = lines[:max_lines]
                truncated = True
            else:
                truncated = False

            # Add line numbers
            numbered_content = "\n".join(f"{i+1:5d} | {line}" for i, line in enumerate(lines))

            return {
                "filepath": str(path),
                "content": numbered_content,
                "total_lines": len(content.splitlines()),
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

    async def search_code(
        self,
        pattern: str,
        path: str | None = None,
        include: str | None = None,
        exclude: str | None = None,
    ) -> dict[str, Any]:
        """Search for code patterns.

        Args:
            pattern: Regex pattern
            path: Directory to search
            include: Glob pattern for files to include
            exclude: Glob pattern for files to exclude

        Returns:
            Dictionary with search results
        """
        search_path = Path(path) if path else Path.cwd()

        # Validate path
        try:
            search_path = search_path.resolve()
            project_root = Path(os.environ.get("MCP_PROJECT_ROOT", os.getcwd())).resolve()
            if not str(search_path).startswith(str(project_root)):
                raise ToolError(f"Search path outside project: {path}")
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid search path: {e}")

        try:
            regex = re.compile(pattern, re.MULTILINE)
        except re.error as e:
            raise ToolError(f"Invalid regex pattern: {e}")

        results: list[dict[str, Any]] = []

        for root, dirs, files in os.walk(search_path):
            # Filter directories
            if exclude:
                dirs[:] = [d for d in dirs if not fnmatch.fnmatch(d, exclude)]

            for filename in files:
                # Filter files
                if include and not fnmatch.fnmatch(filename, include):
                    continue
                if exclude and fnmatch.fnmatch(filename, exclude):
                    continue

                filepath = Path(root) / filename
                try:
                    content = filepath.read_text(encoding="utf-8")
                    matches = []

                    for i, line in enumerate(content.splitlines(), 1):
                        if regex.search(line):
                            matches.append({
                                "line": i,
                                "content": line.strip()[:200],  # Truncate long lines
                            })

                    if matches:
                        results.append({
                            "file": str(filepath.relative_to(search_path)),
                            "matches": matches,
                            "match_count": len(matches),
                        })

                except (UnicodeDecodeError, IOError):
                    # Skip binary or unreadable files
                    continue

        return {
            "pattern": pattern,
            "search_path": str(search_path),
            "total_matches": sum(r["match_count"] for r in results),
            "files_with_matches": len(results),
            "results": results,
        }

    async def list_files(
        self,
        path: str,
        recursive: bool = False,
        max_depth: int | None = None,
    ) -> dict[str, Any]:
        """List files and directories.

        Args:
            path: Directory path
            recursive: Whether to list recursively
            max_depth: Maximum depth for recursive listing

        Returns:
            Dictionary with directory listing
        """
        target_path = Path(path)

        # Validate path
        try:
            target_path = target_path.resolve()
            project_root = Path(os.environ.get("MCP_PROJECT_ROOT", os.getcwd())).resolve()
            if not str(target_path).startswith(str(project_root)):
                raise ToolError(f"Path outside project: {path}")
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        if not target_path.exists():
            raise ToolError(f"Path not found: {path}")

        if not target_path.is_dir():
            raise ToolError(f"Not a directory: {path}")

        items: list[dict[str, Any]] = []

        if recursive:
            current_depth = 0
            for root, dirs, files in os.walk(target_path):
                rel_root = Path(root).relative_to(target_path)
                current_depth = len(rel_root.parts)

                if max_depth is not None and current_depth >= max_depth:
                    dirs.clear()
                    continue

                for name in dirs:
                    full_path = Path(root) / name
                    items.append({
                        "name": name,
                        "type": "directory",
                        "path": str(full_path.relative_to(target_path)),
                    })

                for name in files:
                    full_path = Path(root) / name
                    items.append({
                        "name": name,
                        "type": "file",
                        "path": str(full_path.relative_to(target_path)),
                    })
        else:
            for item in target_path.iterdir():
                items.append({
                    "name": item.name,
                    "type": "directory" if item.is_dir() else "file",
                    "path": item.name,
                })

        # Sort: directories first, then files
        items.sort(key=lambda x: (x["type"] != "directory", x["name"]))

        return {
            "path": str(target_path),
            "total_items": len(items),
            "directories": sum(1 for i in items if i["type"] == "directory"),
            "files": sum(1 for i in items if i["type"] == "file"),
            "items": items,
        }
