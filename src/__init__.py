"""Auto Agent - A flexible agent application framework."""

__version__ = "0.1.0"

from .core.agent import Agent
from .core.memory import MemoryManager
from .core.skill import SkillManager
from .core.registry import Registry

__all__ = [
    "Agent",
    "MemoryManager",
    "SkillManager",
    "Registry",
]
