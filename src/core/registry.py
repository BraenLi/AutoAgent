"""Registry for agents, tools, and skills."""

from typing import Any, Callable, TypeVar
from dataclasses import dataclass, field

T = TypeVar("T")


@dataclass
class RegistryEntry:
    """A registry entry."""

    name: str
    obj: Any
    description: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class Registry:
    """
    Central registry for agents, tools, and skills.

    Supports dynamic registration and discovery of components.
    """

    _agents: dict[str, RegistryEntry]
    _tools: dict[str, RegistryEntry]
    _skills: dict[str, RegistryEntry]

    def __init__(self) -> None:
        self._agents = {}
        self._tools = {}
        self._skills = {}

    # Agent registration
    def register_agent(
        self,
        name: str,
        agent: Any,
        description: str = "",
        **metadata: Any,
    ) -> None:
        """Register an agent."""
        self._agents[name] = RegistryEntry(
            name=name,
            obj=agent,
            description=description,
            metadata=metadata,
        )

    def get_agent(self, name: str) -> Any | None:
        """Get an agent by name."""
        entry = self._agents.get(name)
        return entry.obj if entry else None

    def list_agents(self) -> list[RegistryEntry]:
        """List all registered agents."""
        return list(self._agents.values())

    # Tool registration
    def register_tool(
        self,
        name: str,
        tool: Callable[..., Any],
        description: str = "",
        **metadata: Any,
    ) -> None:
        """Register a tool."""
        self._tools[name] = RegistryEntry(
            name=name,
            obj=tool,
            description=description,
            metadata=metadata,
        )

    def get_tool(self, name: str) -> Callable[..., Any] | None:
        """Get a tool by name."""
        entry = self._tools.get(name)
        return entry.obj if entry else None

    def list_tools(self) -> list[RegistryEntry]:
        """List all registered tools."""
        return list(self._tools.values())

    # Skill registration
    def register_skill(
        self,
        name: str,
        skill_path: str,
        description: str = "",
        **metadata: Any,
    ) -> None:
        """Register a skill (Markdown file)."""
        self._skills[name] = RegistryEntry(
            name=name,
            obj=skill_path,
            description=description,
            metadata=metadata,
        )

    def get_skill(self, name: str) -> str | None:
        """Get a skill file path by name."""
        entry = self._skills.get(name)
        return entry.obj if entry else None

    def list_skills(self) -> list[RegistryEntry]:
        """List all registered skills."""
        return list(self._skills.values())

    # Convenience methods
    def tool(self, name: str | None = None, description: str = "") -> Callable:
        """Decorator to register a tool."""
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__
            self.register_tool(tool_name, func, description)
            return func
        return decorator

    def agent(self, name: str | None = None, description: str = "") -> Callable:
        """Decorator to register an agent."""
        def decorator(cls: type) -> type:
            agent_name = name or cls.__name__
            self.register_agent(agent_name, cls, description)
            return cls
        return decorator


# Global registry instance
global_registry = Registry()


def get_registry() -> Registry:
    """Get the global registry."""
    return global_registry
