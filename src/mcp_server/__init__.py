"""MCP Server - AI Coding Toolkit.

A Model Context Protocol (MCP) server that provides AI coding tools
for code operations, project analysis, and development workflow automation.

Usage:
    As STDIO service:
        python -m mcp_server.server stdio

    As HTTP service:
        python -m mcp_server.server http --port 8080
"""

from .server import McpServer
from .config import McpServerConfig

__all__ = ["McpServer", "McpServerConfig"]
__version__ = "0.1.0"
