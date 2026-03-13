"""MCP Tools handler."""

import asyncio
from typing import Any
from dataclasses import dataclass

from mcp.server import Server
from mcp.types import Tool, TextContent

from ..tools.base import ToolDefinition, ToolError
from ..config import McpServerConfig


@dataclass
class ToolsHandler:
    """Handler for MCP tools requests.

    Manages tool registration, discovery, and invocation.
    """

    config: McpServerConfig
    tools: dict[str, ToolDefinition]

    def register_tools(self, server: Server) -> None:
        """Register tool handlers with the MCP server.

        Args:
            server: MCP server instance
        """
        @server.list_tools()
        async def list_tools() -> list[Tool]:
            """Return list of available tools."""
            return [
                Tool(
                    name=tool_def.name,
                    description=tool_def.description,
                    inputSchema=tool_def.input_schema,
                )
                for tool_def in self.tools.values()
            ]

        @server.call_tool()
        async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
            """Call a tool by name.

            Args:
                name: Tool name
                arguments: Tool arguments

            Returns:
                Tool result as text content
            """
            if name not in self.tools:
                raise ToolError(f"Unknown tool: {name}")

            tool_def = self.tools[name]

            try:
                # Call the tool handler
                result = await tool_def.handler(**arguments)

                # Convert result to text
                if isinstance(result, dict):
                    import json
                    text = json.dumps(result, indent=2, default=str)
                elif isinstance(result, (list, tuple)):
                    import json
                    text = json.dumps(result, indent=2, default=str)
                else:
                    text = str(result)

                return [TextContent(type="text", text=text)]

            except ToolError as e:
                # Format tool error for MCP
                error_text = f"Tool error: {e.message}"
                if e.details:
                    import json
                    error_text += f"\nDetails: {json.dumps(e.details, indent=2)}"
                return [TextContent(type="text", text=error_text)]

            except Exception as e:
                # Unexpected error
                return [TextContent(type="text", text=f"Error executing tool '{name}': {e}")]

    def get_tool_names(self) -> list[str]:
        """Get list of registered tool names."""
        return list(self.tools.keys())

    def get_tool_info(self, name: str) -> dict[str, Any] | None:
        """Get information about a tool.

        Args:
            name: Tool name

        Returns:
            Tool information dictionary or None
        """
        if name not in self.tools:
            return None

        tool_def = self.tools[name]
        return {
            "name": tool_def.name,
            "description": tool_def.description,
            "input_schema": tool_def.input_schema,
        }
