"""MCP Client for connecting to external MCP servers.

Supports:
- STDIO transport via subprocess
- Configuration from file or dictionary
- Auto-start local MCP servers
- Multiple server connections
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Callable
from dataclasses import dataclass, field
from contextlib import asynccontextmanager
from typing import AsyncGenerator

# Import from external mcp package
import mcp
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl

logger = logging.getLogger(__name__)


@dataclass
class MCPServerConfig:
    """Configuration for an MCP server.

    Attributes:
        name: Unique identifier for this server
        command: Command to run the server (e.g., 'python', 'npx')
        args: Command line arguments (e.g., ['-m', 'mcp_server.server', 'stdio'])
        env: Environment variables
        description: Server description
        cwd: Working directory for the server process
        auto_start: Whether to auto-start when connecting (default: True)
        timeout: Connection timeout in seconds (default: 30)
    """

    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    description: str = ""
    cwd: str | None = None
    auto_start: bool = True
    timeout: int = 30


@dataclass
class MCPClientConfig:
    """Configuration for the MCP client.

    Attributes:
        servers: Dictionary of server configurations
        default_server: Name of the default server
        project_root: Project root directory
        log_level: Logging level
    """

    servers: dict[str, MCPServerConfig] = field(default_factory=dict)
    default_server: str | None = None
    project_root: str | None = None
    log_level: str = "INFO"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MCPClientConfig":
        """Create config from dictionary.

        Args:
            data: Configuration dictionary

        Returns:
            MCPClientConfig instance
        """
        servers = {}
        for name, server_data in data.get("servers", {}).items():
            servers[name] = MCPServerConfig(
                name=name,
                command=server_data.get("command", ""),
                args=server_data.get("args", []),
                env=server_data.get("env", {}),
                description=server_data.get("description", ""),
                cwd=server_data.get("cwd"),
                auto_start=server_data.get("auto_start", True),
                timeout=server_data.get("timeout", 30),
            )

        return cls(
            servers=servers,
            default_server=data.get("default_server"),
            project_root=data.get("project_root"),
            log_level=data.get("log_level", "INFO"),
        )

    @classmethod
    def from_file(cls, filepath: str | Path) -> "MCPClientConfig":
        """Load configuration from a JSON or YAML file.

        Args:
            filepath: Path to configuration file

        Returns:
            MCPClientConfig instance
        """
        filepath = Path(filepath)

        if not filepath.exists():
            raise FileNotFoundError(f"Config file not found: {filepath}")

        content = filepath.read_text(encoding="utf-8")

        if filepath.suffix in [".yaml", ".yml"]:
            import yaml
            data = yaml.safe_load(content)
        else:
            data = json.loads(content)

        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        """Convert config to dictionary.

        Returns:
            Configuration dictionary
        """
        return {
            "servers": {
                name: {
                    "command": config.command,
                    "args": config.args,
                    "env": config.env,
                    "description": config.description,
                    "cwd": config.cwd,
                    "auto_start": config.auto_start,
                    "timeout": config.timeout,
                }
                for name, config in self.servers.items()
            },
            "default_server": self.default_server,
            "project_root": self.project_root,
            "log_level": self.log_level,
        }

    def save(self, filepath: str | Path) -> None:
        """Save configuration to a file.

        Args:
            filepath: Path to save configuration
        """
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        data = self.to_dict()

        if filepath.suffix in [".yaml", ".yml"]:
            import yaml
            content = yaml.safe_dump(data, default_flow_style=False)
        else:
            content = json.dumps(data, indent=2)

        filepath.write_text(content, encoding="utf-8")


class MCPClient:
    """
    MCP Client for connecting to external MCP servers.

    Provides:
    - Connection management to MCP servers
    - Tool discovery and invocation
    - Resource access
    - Multiple server support
    - Configuration-driven server management
    - Auto-start for local servers

    Usage:
        # From configuration
        client = MCPClient.from_config("mcp_config.json")

        # Or programmatically
        client = MCPClient()
        client.add_server("my-server", "python", ["-m", "mcp_server.server", "stdio"])

        # Connect and use
        async with client.connect("my-server") as session:
            tools = await client.list_tools("my-server")
            result = await client.call_tool("my-server", "read_file", filepath="test.py")
    """

    _servers: dict[str, MCPServerConfig]
    _sessions: dict[str, ClientSession]
    _tools_cache: dict[str, dict[str, Any]]
    _contexts: dict[str, Any]
    _config: MCPClientConfig | None

    def __init__(self, config: MCPClientConfig | None = None) -> None:
        """Initialize the MCP client.

        Args:
            config: Optional client configuration
        """
        self._servers = {}
        self._sessions = {}
        self._tools_cache = {}
        self._contexts = {}
        self._config = config

        # Load servers from config if provided
        if config:
            for name, server_config in config.servers.items():
                self._servers[name] = server_config

            if config.project_root:
                import os
                os.environ["MCP_PROJECT_ROOT"] = config.project_root

    @classmethod
    def from_config(cls, filepath: str | Path) -> "MCPClient":
        """Create client from configuration file.

        Args:
            filepath: Path to configuration file

        Returns:
            MCPClient instance
        """
        config = MCPClientConfig.from_file(filepath)
        return cls(config)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "MCPClient":
        """Create client from configuration dictionary.

        Args:
            data: Configuration dictionary

        Returns:
            MCPClient instance

        Example:
            client = MCPClient.from_dict({
                "servers": {
                    "local": {
                        "command": "python",
                        "args": ["-m", "mcp_server.server", "stdio"],
                    }
                },
                "default_server": "local"
            })
        """
        config = MCPClientConfig.from_dict(data)
        return cls(config)

    def create_default_config(
        self,
        include_local_server: bool = True,
    ) -> MCPClientConfig:
        """Create a default configuration.

        Args:
            include_local_server: Include local MCP server config

        Returns:
            MCPClientConfig instance
        """
        import sys
        config = MCPClientConfig()

        if include_local_server:
            # Add local MCP server (our built-in server)
            config.servers["local"] = MCPServerConfig(
                name="local",
                command=sys.executable,
                args=["-m", "src.mcp_server.server", "stdio"],
                description="Local AI Coding Toolkit MCP Server",
                auto_start=True,
            )
            config.default_server = "local"

        self._config = config
        return config

    def save_config(self, filepath: str | Path) -> None:
        """Save current configuration to a file.

        Args:
            filepath: Path to save configuration
        """
        if not self._config:
            self._config = MCPClientConfig()

        for name, server in self._servers.items():
            self._config.servers[name] = server

        self._config.save(filepath)
        logger.info(f"Configuration saved to {filepath}")

    def load_config(self, filepath: str | Path) -> None:
        """Load configuration from a file.

        Args:
            filepath: Path to configuration file
        """
        config = MCPClientConfig.from_file(filepath)
        self._config = config

        for name, server_config in config.servers.items():
            self._servers[name] = server_config

        logger.info(f"Configuration loaded from {filepath}")

    def add_server(
        self,
        name: str,
        command: str,
        args: list[str] | None = None,
        env: dict[str, str] | None = None,
        description: str = "",
        cwd: str | None = None,
        auto_start: bool = True,
        timeout: int = 30,
    ) -> None:
        """Register an MCP server configuration.

        Args:
            name: Unique identifier for this server
            command: Command to run the server (e.g., 'python', 'npx')
            args: Command line arguments
            env: Environment variables
            description: Server description
            cwd: Working directory for the server
            auto_start: Whether to auto-start when connecting
            timeout: Connection timeout in seconds
        """
        self._servers[name] = MCPServerConfig(
            name=name,
            command=command,
            args=args or [],
            env=env or {},
            description=description,
            cwd=cwd,
            auto_start=auto_start,
            timeout=timeout,
        )
        logger.info(f"Registered server '{name}': {command} {' '.join(args or [])}")


    def add_local_server(
        self,
        name: str = "local",
        module: str = "src.mcp_server.server",
        args: list[str] | None = None,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
    ) -> None:
        """Add a local MCP server (Python module based).

        Args:
            name: Server name
            module: Python module to run (default: src.mcp_server.server)
            args: Additional arguments
            env: Environment variables
            cwd: Working directory
        """
        import sys
        server_args = ["-m", module, "stdio"]
        if args:
            server_args.extend(args)

        self.add_server(
            name=name,
            command=sys.executable,
            args=server_args,
            env=env,
            description=f"Local MCP Server ({module})",
            cwd=cwd,
            auto_start=True,
        )

    def add_npx_server(
        self,
        name: str,
        package: str,
        args: list[str] | None = None,
        env: dict[str, str] | None = None,
    ) -> None:
        """Add an NPX-based MCP server.

        Args:
            name: Server name
            package: NPM package name (e.g., '@modelcontextprotocol/server-filesystem')
            args: Additional arguments
            env: Environment variables
        """
        server_args = [package]
        if args:
            server_args.extend(args)

        self.add_server(
            name=name,
            command="npx",
            args=server_args,
            env=env,
            description=f"NPX MCP Server ({package})",
            auto_start=True,
        )

    def remove_server(self, name: str) -> None:
        """Remove a server configuration.

        Args:
            name: Server name to remove
        """
        if name in self._servers:
            del self._servers[name]
            logger.info(f"Removed server '{name}'")

    def get_server_config(self, name: str) -> MCPServerConfig | None:
        """Get server configuration by name.

        Args:
            name: Server name

        Returns:
            Server configuration or None
        """
        return self._servers.get(name)

    @asynccontextmanager
    async def connect(self, server_name: str) -> AsyncGenerator[ClientSession, None]:
        """Connect to an MCP server.

        Args:
            server_name: Name of the registered server to connect to

        Yields:
            ClientSession connected to the server
        """
        if server_name not in self._servers:
            raise ValueError(
                f"Server '{server_name}' not registered. "
                f"Available servers: {list(self._servers.keys())}"
            )

        config = self._servers[server_name]

        # Check if auto-start is enabled
        if not config.auto_start:
            raise RuntimeError(
                f"Server '{server_name}' has auto_start disabled. "
                "Please start the server externally."
            )

        server_params = StdioServerParameters(
            command=config.command,
            args=config.args,
            env=config.env,
            cwd=config.cwd,
        )

        logger.info(f"Connecting to server '{server_name}'...")

        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                self._sessions[server_name] = session

                # Cache available tools
                tools_response = await session.list_tools()
                self._tools_cache[server_name] = {
                    tool.name: {
                        "name": tool.name,
                        "description": tool.description,
                        "input_schema": tool.inputSchema,
                    }
                    for tool in tools_response.tools
                }

                logger.info(
                    f"Connected to server '{server_name}' with "
                    f"{len(self._tools_cache[server_name])} tools"
                )

                try:
                    yield session
                finally:
                    self._sessions.pop(server_name, None)
                    self._tools_cache.pop(server_name, None)

    @asynccontextmanager
    async def connect_multiple(
        self,
        server_names: list[str],
    ) -> AsyncGenerator[dict[str, ClientSession], None]:
        """Connect to multiple MCP servers simultaneously.

        Args:
            server_names: List of server names to connect to

        Yields:
            Dictionary of server_name -> ClientSession
        """
        sessions = {}

        try:
            # Connect to all servers
            for name in server_names:
                if name not in self._servers:
                    raise ValueError(f"Server '{name}' not registered")

                config = self._servers[name]
                server_params = StdioServerParameters(
                    command=config.command,
                    args=config.args,
                    env=config.env,
                    cwd=config.cwd,
                )

                read, write = await stdio_client(server_params).__aenter__()
                session = await ClientSession(read, write).__aenter__()
                await session.initialize()

                # Cache tools
                tools_response = await session.list_tools()
                self._tools_cache[name] = {
                    tool.name: {
                        "name": tool.name,
                        "description": tool.description,
                        "input_schema": tool.inputSchema,
                    }
                    for tool in tools_response.tools
                }

                self._sessions[name] = session
                sessions[name] = session

                logger.info(f"Connected to server '{name}'")

            yield sessions

        finally:
            # Close all sessions
            for name in server_names:
                self._sessions.pop(name, None)
                self._tools_cache.pop(name, None)

    async def call_tool(
        self,
        server_name: str,
        tool_name: str,
        **arguments: Any,
    ) -> Any:
        """Call a tool on an MCP server.

        Args:
            server_name: Name of the server
            tool_name: Name of the tool
            **arguments: Tool arguments

        Returns:
            Tool result
        """
        if server_name not in self._sessions:
            # Auto-connect if not already connected
            async with self.connect(server_name):
                result = await self._sessions[server_name].call_tool(
                    tool_name,
                    arguments,
                )
                return result.content

        result = await self._sessions[server_name].call_tool(
            tool_name,
            arguments,
        )
        return result.content

    async def list_tools(self, server_name: str | None = None) -> dict[str, dict[str, Any]]:
        """List available tools from MCP servers.

        Args:
            server_name: Optional specific server to query.
                        If None, returns tools from all connected servers.

        Returns:
            Dictionary of tool_name -> tool_info
        """
        if server_name:
            return self._tools_cache.get(server_name, {})

        # Return all tools
        all_tools = {}
        for name, tools in self._tools_cache.items():
            all_tools.update(tools)
        return all_tools

    async def list_resources(self, server_name: str) -> list[dict[str, Any]]:
        """List available resources from an MCP server.

        Args:
            server_name: Name of the server

        Returns:
            List of resource info dictionaries
        """
        if server_name not in self._sessions:
            raise RuntimeError(f"Not connected to server '{server_name}'")

        response = await self._sessions[server_name].list_resources()
        return [
            {
                "uri": resource.uri,
                "name": resource.name,
                "description": resource.description,
                "mimeType": resource.mimeType,
            }
            for resource in response.resources
        ]

    async def read_resource(
        self,
        server_name: str,
        uri: str | AnyUrl,
    ) -> Any:
        """Read a resource from an MCP server.

        Args:
            server_name: Name of the server
            uri: Resource URI

        Returns:
            Resource content
        """
        if server_name not in self._sessions:
            raise RuntimeError(f"Not connected to server '{server_name}'")

        # Convert string to AnyUrl if needed
        uri_obj = uri if isinstance(uri, AnyUrl) else AnyUrl(uri)
        response = await self._sessions[server_name].read_resource(uri_obj)
        return response.contents

    def get_registered_servers(self) -> list[str]:
        """Get list of registered server names."""
        return list(self._servers.keys())

    def is_connected(self, server_name: str) -> bool:
        """Check if connected to a server."""
        return server_name in self._sessions

    def get_default_server(self) -> str | None:
        """Get the default server name."""
        if self._config and self._config.default_server:
            return self._config.default_server

        # Return first available server
        servers = list(self._servers.keys())
        return servers[0] if servers else None

    # Integration with Agent
    def create_agent_tools(self) -> dict[str, Callable[..., Any]]:
        """Create tool wrappers for use with PydanticAI agents.

        Returns:
            Dictionary of tool functions
        """
        tools = {}

        for server_name, tools_info in self._tools_cache.items():
            for tool_name, tool_info in tools_info.items():
                # Create a wrapper function for each tool
                async def tool_wrapper(
                    srv: str = server_name,
                    tool: str = tool_name,
                    **kwargs: Any,
                ) -> Any:
                    return await self.call_tool(srv, tool, **kwargs)

                tools[f"{server_name}_{tool_name}"] = tool_wrapper

        return tools


# Global MCP client instance
global_mcp_client: MCPClient | None = None


def get_mcp_client() -> MCPClient:
    """Get the global MCP client."""
    global global_mcp_client
    if global_mcp_client is None:
        global_mcp_client = MCPClient()
    return global_mcp_client


def create_client(
    config_file: str | Path | None = None,
    config_dict: dict[str, Any] | None = None,
    include_local: bool = True,
) -> MCPClient:
    """Create an MCP client with configuration.

    Args:
        config_file: Path to configuration file
        config_dict: Configuration dictionary
        include_local: Include local server if no config provided

    Returns:
        MCPClient instance
    """
    if config_file:
        return MCPClient.from_config(config_file)
    elif config_dict:
        return MCPClient.from_dict(config_dict)
    else:
        client = MCPClient()
        if include_local:
            client.create_default_config()
        return client
