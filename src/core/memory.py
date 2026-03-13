"""Memory management using Markdown files."""

import os
import re
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Any


@dataclass
class MemoryEntry:
    """A memory entry."""

    key: str
    content: str
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)


class MemoryManager:
    """
    Manages agent memory using Markdown files.

    Memory is organized as:
    - Each agent has its own memory directory
    - Short-term memory: session-based, stored in memory/agents/{name}/session.md
    - Long-term memory: persistent knowledge in memory/agents/{name}/knowledge/*.md
    - Skills: reusable capabilities in skills/*.md
    """

    def __init__(self, base_dir: str | Path | None = None) -> None:
        """Initialize the memory manager.

        Args:
            base_dir: Base directory for memory storage. Defaults to ./memory
        """
        self.base_dir = Path(base_dir) if base_dir else Path.cwd() / "memory"
        self._session_cache: dict[str, MemoryEntry] = {}

    def _ensure_agent_dir(self, agent_name: str) -> Path:
        """Ensure the agent's memory directory exists."""
        agent_dir = self.base_dir / "agents" / agent_name
        agent_dir.mkdir(parents=True, exist_ok=True)
        (agent_dir / "knowledge").mkdir(exist_ok=True)
        return agent_dir

    # Session Memory (Short-term)
    def get_session_memory(self, agent_name: str) -> str:
        """Get the session memory for an agent."""
        if agent_name in self._session_cache:
            return self._session_cache[agent_name].content

        session_file = self._ensure_agent_dir(agent_name) / "session.md"
        if session_file.exists():
            content = session_file.read_text()
            self._session_cache[agent_name] = MemoryEntry(
                key=f"{agent_name}/session",
                content=content,
            )
            return content
        return ""

    def save_session_memory(self, agent_name: str, content: str) -> None:
        """Save session memory for an agent."""
        session_file = self._ensure_agent_dir(agent_name) / "session.md"
        session_file.write_text(content)
        self._session_cache[agent_name] = MemoryEntry(
            key=f"{agent_name}/session",
            content=content,
            updated_at=datetime.now(),
        )

    def append_to_session(self, agent_name: str, entry: str) -> None:
        """Append an entry to session memory."""
        current = self.get_session_memory(agent_name)
        timestamp = datetime.now().isoformat()
        new_content = f"{current}\n\n---\n\n## [{timestamp}]\n\n{entry}"
        self.save_session_memory(agent_name, new_content)

    def clear_session(self, agent_name: str) -> None:
        """Clear session memory for an agent."""
        self._session_cache.pop(agent_name, None)
        session_file = self._ensure_agent_dir(agent_name) / "session.md"
        if session_file.exists():
            session_file.unlink()

    # Knowledge Memory (Long-term)
    def get_knowledge(self, agent_name: str, key: str) -> str | None:
        """Get a knowledge entry."""
        knowledge_file = self._ensure_agent_dir(agent_name) / "knowledge" / f"{key}.md"
        if knowledge_file.exists():
            return knowledge_file.read_text()
        return None

    def save_knowledge(self, agent_name: str, key: str, content: str) -> None:
        """Save a knowledge entry."""
        knowledge_file = self._ensure_agent_dir(agent_name) / "knowledge" / f"{key}.md"
        knowledge_file.write_text(content)

    def list_knowledge(self, agent_name: str) -> list[str]:
        """List all knowledge entries for an agent."""
        knowledge_dir = self._ensure_agent_dir(agent_name) / "knowledge"
        return [f.stem for f in knowledge_dir.glob("*.md")]

    def search_knowledge(
        self,
        agent_name: str,
        query: str,
    ) -> list[tuple[str, str]]:
        """Search knowledge entries for a query.

        Returns:
            List of (key, content) tuples for matching entries.
        """
        results = []
        for key in self.list_knowledge(agent_name):
            content = self.get_knowledge(agent_name, key)
            if content and re.search(query, content, re.IGNORECASE):
                results.append((key, content))
        return results

    def delete_knowledge(self, agent_name: str, key: str) -> bool:
        """Delete a knowledge entry."""
        knowledge_file = self._ensure_agent_dir(agent_name) / "knowledge" / f"{key}.md"
        if knowledge_file.exists():
            knowledge_file.unlink()
            return True
        return False

    # Context building
    def build_context(
        self,
        agent_name: str,
        include_session: bool = True,
        include_knowledge: list[str] | None = None,
    ) -> str:
        """Build context for the agent.

        Args:
            agent_name: Name of the agent
            include_session: Whether to include session memory
            include_knowledge: List of specific knowledge keys to include,
                               or None for all

        Returns:
            Formatted context string
        """
        parts = []

        if include_session:
            session = self.get_session_memory(agent_name)
            if session:
                parts.append("# Session Memory\n\n" + session)

        if include_knowledge is None:
            include_knowledge = self.list_knowledge(agent_name)

        for key in include_knowledge:
            content = self.get_knowledge(agent_name, key)
            if content:
                parts.append(f"# Knowledge: {key}\n\n" + content)

        return "\n\n---\n\n".join(parts)
