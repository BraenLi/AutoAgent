"""Tool module base classes and interfaces."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable
import logging

logger = logging.getLogger(__name__)


@dataclass
class ToolDefinition:
    """Definition of an MCP tool.

    Attributes:
        name: Tool name (unique identifier)
        description: Tool description
        input_schema: JSON Schema for tool input
        handler: Async function that implements the tool
    """

    name: str
    description: str
    input_schema: dict
    handler: Callable

    def to_dict(self) -> dict:
        """Convert to MCP tool format."""
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


class ToolError(Exception):
    """Error raised by tool handlers."""

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ToolModule(ABC):
    """Base class for tool modules.

    Each tool module provides a related set of tools.
    Modules are automatically discovered and loaded by the server.
    """

    _config: Any | None = None

    def set_config(self, config: Any) -> None:
        """Set the server configuration for this module.

        Args:
            config: McpServerConfig instance
        """
        self._config = config

    def get_option(self, key: str, default: Any = None) -> Any:
        """Get a configuration option for this module.

        Args:
            key: Option key within the module
            default: Default value if option not found

        Returns:
            The option value or default if not found
        """
        if self._config is None:
            return default
        if hasattr(self._config, 'get_tool_option'):
            return self._config.get_tool_option(self.category, key, default)
        return default

    @property
    @abstractmethod
    def category(self) -> str:
        """Category name for this tool module."""
        pass

    @abstractmethod
    def register_tools(self) -> list[ToolDefinition]:
        """Register all tools provided by this module.

        Returns:
            List of ToolDefinition objects
        """
        pass

    def is_enabled(self, config: Any) -> bool:
        """Check if this module is enabled in the given configuration.

        Args:
            config: Server configuration object

        Returns:
            True if enabled, False otherwise
        """
        # Store config reference for later use
        self._config = config

        if not hasattr(config, "enabled_modules"):
            return True
        return self.category in config.enabled_modules


def json_schema(**properties: dict) -> dict:
    """Create a JSON Schema object for tool input.

    Usage:
        schema = json_schema(
            filepath={"type": "string", "description": "Path to file"},
            content={"type": "string", "description": "File content"}
        )

    Args:
        **properties: Property definitions with type and description

    Returns:
        JSON Schema dict
    """
    required = []
    props = {}

    for name, spec in properties.items():
        if isinstance(spec, dict):
            props[name] = {
                "type": spec.get("type", "string"),
                "description": spec.get("description", ""),
            }
            if spec.get("required", False):
                required.append(name)
        else:
            props[name] = spec

    schema = {
        "type": "object",
        "properties": props,
    }

    if required:
        schema["required"] = required

    return schema


def create_tool(
    name: str,
    description: str,
    input_schema: dict,
    handler: Callable,
) -> ToolDefinition:
    """Helper to create a ToolDefinition.

    Args:
        name: Tool name
        description: Tool description
        input_schema: JSON Schema for input
        handler: Async handler function

    Returns:
        ToolDefinition instance
    """
    return ToolDefinition(
        name=name,
        description=description,
        input_schema=input_schema,
        handler=handler,
    )
