"""MCP Server configuration."""

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class McpServerConfig:
    """Configuration for the MCP Server.

    Attributes:
        name: Server name displayed to clients
        version: Server version
        transport: Transport protocol ('stdio' or 'http')
        host: Host for HTTP transport
        port: Port for HTTP transport
        project_root: Root directory for file operations
        enabled_modules: List of enabled tool modules
        max_file_size: Maximum file size in bytes for read operations
        allowed_extensions: Allowed file extensions for operations
        tool_options: Per-module tool configuration options
    """

    name: str = "AI Coding Toolkit"
    version: str = "0.1.0"
    transport: Literal["stdio", "http"] = "stdio"
    host: str = "0.0.0.0"
    port: int = 8080
    project_root: str | None = None
    enabled_modules: list[str] = field(default_factory=lambda: ["code_ops", "project_analysis", "lsp", "shell", "debugger", "lldb_debugger"])
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    allowed_extensions: list[str] = field(default_factory=lambda: [
        ".py", ".js", ".ts", ".jsx", ".tsx",
        ".json", ".yaml", ".yml", ".toml",
        ".md", ".txt", ".rst",
        ".html", ".css", ".scss",
        ".sh", ".bash", ".zsh",
        ".rs", ".go", ".java", ".cpp", ".c", ".h",
        ".rb", ".php", ".sql",
    ])
    tool_options: dict[str, dict[str, Any]] = field(default_factory=dict)

    def get_tool_option(self, module: str, key: str, default: Any = None) -> Any:
        """Get a configuration option for a specific tool module.

        Args:
            module: Module category name (e.g., 'debugger', 'lsp', 'shell')
            key: Option key within the module
            default: Default value if option not found

        Returns:
            The option value or default if not found
        """
        return self.tool_options.get(module, {}).get(key, default)

    def get_project_root(self) -> str:
        """Get the project root directory."""
        import os
        if self.project_root:
            return self.project_root
        # Default to current working directory
        return os.getcwd()

    def is_file_allowed(self, filepath: str) -> bool:
        """Check if a file path is allowed based on configuration.

        Args:
            filepath: Path to check

        Returns:
            True if the file is allowed, False otherwise
        """
        import os

        # Check if file is within project root
        project_root = self.get_project_root()
        try:
            abs_path = os.path.abspath(filepath)
            if not abs_path.startswith(project_root):
                return False
        except (ValueError, OSError):
            return False

        # Check file extension
        _, ext = os.path.splitext(filepath)
        if ext and self.allowed_extensions:
            if ext.lower() not in [e.lower() for e in self.allowed_extensions]:
                return False

        return True

    def is_within_project(self, filepath: str) -> bool:
        """Check if a path is within the project directory.

        Args:
            filepath: Path to check

        Returns:
            True if within project, False otherwise
        """
        import os

        project_root = self.get_project_root()
        try:
            abs_path = os.path.abspath(filepath)
            return abs_path.startswith(project_root)
        except (ValueError, OSError):
            return False
