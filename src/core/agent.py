"""Agent base class and implementations."""

from abc import ABC, abstractmethod
from typing import Any, Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic_ai import Agent as PydanticAgent
from pydantic_ai.messages import ModelMessage

from core.memory import MemoryManager
from core.skill import SkillManager
from core.registry import Registry, get_registry


@dataclass
class AgentConfig:
    """Configuration for an agent."""

    name: str
    model: str = "claude-sonnet-4-6-20251101"
    system_prompt: str = ""
    memory_dir: str | None = None
    skills_dir: str | None = None
    enable_memory: bool = True
    enable_skills: bool = True
    enable_mcp: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


class Agent(ABC):
    """
    Base class for all agents.

    Provides:
    - Memory management (short-term and long-term via Markdown)
    - Skill system (Markdown-based capabilities)
    - Tool registration and execution
    - MCP client integration
    """

    config: AgentConfig
    memory: MemoryManager | None
    skills: SkillManager | None
    registry: Registry
    _agent: PydanticAgent
    _tools: dict[str, Callable[..., Any]]

    def __init__(
        self,
        config: AgentConfig | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the agent.

        Args:
            config: Agent configuration
            **kwargs: Additional configuration options
        """
        if config is None:
            config = AgentConfig(name=self.__class__.__name__, **kwargs)
        else:
            # Merge kwargs into config
            for key, value in kwargs.items():
                if hasattr(config, key):
                    setattr(config, key, value)

        self.config = config
        self.registry = get_registry()
        self._tools = {}

        # Initialize memory manager
        if config.enable_memory:
            memory_dir = config.memory_dir or str(Path.cwd() / "memory")
            self.memory = MemoryManager(memory_dir)
        else:
            self.memory = None

        # Initialize skill manager
        if config.enable_skills:
            skills_dir = config.skills_dir or str(Path.cwd() / "skills")
            self.skills = SkillManager(skills_dir)
        else:
            self.skills = None

        # Initialize the PydanticAI agent
        self._agent = PydanticAgent(
            model=config.model,
            system_prompt=self._build_system_prompt(),
        )

        # Register this agent
        self.registry.register_agent(
            config.name,
            self,
            description=self.__class__.__doc__ or "",
        )

    def _build_system_prompt(self) -> str:
        """Build the system prompt including memory and skills."""
        parts = []

        # Base system prompt
        if self.config.system_prompt:
            parts.append(self.config.system_prompt)

        # Add skills context
        if self.skills:
            parts.append(self.skills.build_skills_context(include_all=True))

        # Add memory context
        if self.memory:
            memory_context = self.memory.build_context(
                self.config.name,
                include_session=True,
            )
            if memory_context:
                parts.append("\n# Current Context\n\n" + memory_context)

        return "\n\n".join(parts)

    def register_tool(
        self,
        name: str | None = None,
        description: str = "",
    ) -> Callable:
        """Decorator to register a tool."""
        def decorator(func: Callable) -> Callable:
            tool_name = name or func.__name__
            self._tools[tool_name] = func
            self.registry.register_tool(tool_name, func, description)
            return func
        return decorator

    def get_tools(self) -> dict[str, Callable[..., Any]]:
        """Get all registered tools."""
        return {**self._tools}

    async def run(
        self,
        prompt: str,
        message_history: list[ModelMessage] | None = None,
        **kwargs: Any,
    ) -> Any:
        """Run the agent with a prompt.

        Args:
            prompt: User input
            message_history: Optional conversation history
            **kwargs: Additional arguments for the agent

        Returns:
            Agent response
        """
        # Update system prompt with latest memory
        self._agent.system_prompt = self._build_system_prompt()

        result = await self._agent.run(
            prompt,
            message_history=message_history,
            **kwargs,
        )

        # Save to session memory
        if self.memory:
            self.memory.append_to_session(
                self.config.name,
                f"User: {prompt}\n\nAssistant: {result.data}",
            )

        return result

    def save_memory(self, key: str, content: str) -> None:
        """Save content to long-term memory."""
        if self.memory:
            self.memory.save_knowledge(self.config.name, key, content)

    def get_memory(self, key: str) -> str | None:
        """Get content from long-term memory."""
        if self.memory:
            return self.memory.get_knowledge(self.config.name, key)
        return None

    def clear_session(self) -> None:
        """Clear session memory."""
        if self.memory:
            self.memory.clear_session(self.config.name)

    @abstractmethod
    def get_capabilities(self) -> list[str]:
        """Return list of agent capabilities."""
        pass
