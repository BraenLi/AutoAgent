"""MCP Server implementation with STDIO and HTTP (SSE) support.

Run directly without importing src package:
    python -m src.mcp_server.server stdio
    python -m src.mcp_server.server http --port 8080
"""
import asyncio
import logging
import sys
import os
from pathlib import Path
from typing import Any
from contextlib import asynccontextmanager

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.server.sse import SseServerTransport

from .config import McpServerConfig
from .tools.base import ToolModule, ToolDefinition, ToolError, logger
from .handlers.tools_handler import ToolsHandler

# Configure logging - only if not already configured
if not logging.root.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        stream=sys.stderr,
    )


class McpServer:
    """MCP Server for AI Coding Toolkit.

    Provides:
    - STDIO and HTTP (SSE) transport support
    - Dynamic tool module loading
    - Tool discovery and invocation
    - Configuration-driven module enabling

    Usage:
        # STDIO mode
        server = McpServer()
        await server.run_stdio()

        # HTTP mode
        server = McpServer()
        await server.run_http(host="0.0.0.0", port=8080)
    """

    def __init__(self, config: McpServerConfig | None = None) -> None:
        """Initialize the MCP server.

        Args:
            config: Server configuration. Uses defaults if not provided.
        """
        self.config = config or McpServerConfig()
        self._server = Server(self.config.name)
        self._tool_modules: dict[str, ToolModule] = {}
        self._tools: dict[str, ToolDefinition] = {}
        self._tools_handler: ToolsHandler | None = None

        # Set project root in environment for tool validation
        os.environ["MCP_PROJECT_ROOT"] = self.config.get_project_root()
        os.environ["MCP_MAX_FILE_SIZE"] = str(self.config.max_file_size)

    def load_module(self, module: ToolModule) -> bool:
        """Load a tool module.

        Args:
            module: Tool module instance

        Returns:
            True if loaded successfully, False if disabled
        """
        # Set config reference on the module
        module.set_config(self.config)

        # Check if module is enabled
        if not module.is_enabled(self.config):
            logger.info(f"Module '{module.category}' is disabled")
            return False

        try:
            # Register tools from module
            tools = module.register_tools()
            for tool in tools:
                self._tools[tool.name] = tool

            self._tool_modules[module.category] = module
            logger.info(f"Loaded module '{module.category}' with {len(tools)} tools")
            return True

        except Exception as e:
            logger.error(f"Failed to load module '{module.category}': {e}")
            return False

    def load_modules_from_config(self) -> None:
        """Load modules based on configuration.

        Dynamically imports and loads modules listed in enabled_modules.
        """
        from .tools import load_module, get_available_modules

        available = get_available_modules()

        for module_name in self.config.enabled_modules:
            if module_name not in available:
                logger.warning(f"Unknown module '{module_name}'. Available: {available}")
                continue

            try:
                module = load_module(module_name)
                self.load_module(module)
            except Exception as e:
                logger.error(f"Failed to load module '{module_name}': {e}")

    def setup_handlers(self) -> None:
        """Set up MCP request handlers."""
        if not self._tools:
            logger.warning("No tools registered. Call load_modules first.")
            return

        self._tools_handler = ToolsHandler(
            config=self.config,
            tools=self._tools,
        )
        self._tools_handler.register_tools(self._server)

        # Set up resources endpoint (optional)
        @self._server.list_resources()
        async def list_resources():
            """Return list of available resources."""
            return []

        @self._server.read_resource()
        async def read_resource(uri):
            """Read a resource by URI."""
            raise ToolError(f"Resource not found: {uri}")

    async def run_stdio(self) -> None:
        """Run the server using STDIO transport.

        This is the default MCP transport mode where the server
        communicates via stdin/stdout using JSON-RPC messages.
        """
        self.load_modules_from_config()
        self.setup_handlers()

        logger.info(f"Starting MCP server '{self.config.name}' v{self.config.version} (STDIO mode)")
        logger.info(f"Loaded {len(self._tools)} tools from {len(self._tool_modules)} modules")

        async with stdio_server() as (read_stream, write_stream):
            await self._server.run(
                read_stream,
                write_stream,
                self._server.create_initialization_options(),
            )

    async def run_http(
        self,
        host: str | None = None,
        port: int | None = None,
    ) -> None:
        """Run the server using HTTP (SSE) transport.

        Args:
            host: Host to bind to (default: from config)
            port: Port to bind to (default: from config)
        """
        import uvicorn
        from fastapi import FastAPI, Request
        from fastapi.responses import PlainTextResponse

        self.load_modules_from_config()
        self.setup_handlers()

        host = host or self.config.host
        port = port or self.config.port

        logger.info(f"Starting MCP server '{self.config.name}' v{self.config.version} (HTTP mode)")
        logger.info(f"Listening on {host}:{port}")
        logger.info(f"Loaded {len(self._tools)} tools from {len(self._tool_modules)} modules")

        # Create FastAPI app
        app = FastAPI(title=self.config.name, version=self.config.version)

        # Create SSE transport
        sse_transport = SseServerTransport("/messages/")

        @app.get("/sse/")
        async def handle_sse(request: Request) -> Any:
            """Handle SSE connection for MCP messages."""
            async with sse_transport.connect_sse(
                request.scope,
                request.receive,
                request._send,
            ) as streams:
                await self._server.run(
                    streams[0],
                    streams[1],
                    self._server.create_initialization_options(),
                )
            return PlainTextResponse("MCP SSE connection closed")

        @app.post("/messages/")
        async def handle_messages(request: Request) -> Any:
            """Handle POSTed MCP messages."""
            return await sse_transport.handle_post_message(
                request.scope,
                request.receive,
                request._send,
            )

        # Run uvicorn
        config = uvicorn.Config(app, host=host, port=port, log_level="info")
        server = uvicorn.Server(config)
        await server.serve()

    def get_tools_info(self) -> list[dict[str, Any]]:
        """Get information about all registered tools.

        Returns:
            List of tool information dictionaries
        """
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_schema,
                "category": self._get_tool_category(tool.name),
            }
            for tool in self._tools.values()
        ]

    def _get_tool_category(self, tool_name: str) -> str:
        """Get the category of a tool by name."""
        for category, module in self._tool_modules.items():
            for tool in module.register_tools():
                if tool.name == tool_name:
                    return category
        return "unknown"


def create_server(config: McpServerConfig | None = None) -> McpServer:
    """Create an MCP server instance.

    Args:
        config: Server configuration

    Returns:
        McpServer instance
    """
    return McpServer(config)


async def main() -> None:
    """Main entry point for running the server."""
    import argparse

    parser = argparse.ArgumentParser(description="MCP Server - AI Coding Toolkit")
    parser.add_argument(
        "mode",
        choices=["stdio", "http"],
        nargs="?",
        default="stdio",
        help="Transport mode: stdio or http",
    )
    parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host for HTTP mode",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Port for HTTP mode",
    )
    parser.add_argument(
        "--project-root",
        type=str,
        default=None,
        help="Project root directory",
    )
    parser.add_argument(
        "--tool-option",
        action="append",
        dest="tool_options",
        metavar="MODULE.KEY=VALUE",
        help="Set tool module option (can be used multiple times)",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="List available tools and exit",
    )

    args = parser.parse_args()

    config = McpServerConfig()
    if args.project_root:
        config.project_root = args.project_root

    # Parse tool options
    if args.tool_options:
        for opt in args.tool_options:
            if "=" in opt:
                path, value = opt.split("=", 1)
                if "." in path:
                    module, key = path.split(".", 1)
                    config.tool_options.setdefault(module, {})[key] = value
                else:
                    logger.warning(f"Invalid tool option format: {opt}. Expected MODULE.KEY=VALUE")

    server = create_server(config)

    if args.list_tools:
        # Pre-load modules to list tools
        server.load_modules_from_config()
        tools_info = server.get_tools_info()

        print(f"\n{'='*60}")
        print(f"MCP Server - AI Coding Toolkit v{config.version}")
        print(f"{'='*60}\n")

        categories: dict[str, list] = {}
        for tool in tools_info:
            cat = tool["category"]
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(tool)

        for category, tools in categories.items():
            print(f"\n## {category.upper()}")
            print("-" * 40)
            for tool in tools:
                print(f"\n### {tool['name']}")
                print(f"  {tool['description']}")
                if tool['input_schema'].get('properties'):
                    print("  Parameters:")
                    for param, spec in tool['input_schema']['properties'].items():
                        required = " (required)" if param in tool['input_schema'].get('required', []) else ""
                        print(f"    - {param}: {spec.get('description', '')}{required}")

        print(f"\n{'='*60}\n")
        return

    if args.mode == "stdio":
        await server.run_stdio()
    else:
        await server.run_http(host=args.host, port=args.port)


if __name__ == "__main__":
    asyncio.run(main())
