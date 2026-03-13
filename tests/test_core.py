"""Tests for core modules."""

import pytest
from pathlib import Path

from core.registry import Registry, get_registry
from core.memory import MemoryManager
from core.skill import SkillManager


class TestRegistry:
    """Tests for Registry."""

    def test_register_agent(self):
        """Test agent registration."""
        registry = Registry()
        mock_agent = object()
        registry.register_agent("test_agent", mock_agent, "Test agent")

        assert registry.get_agent("test_agent") is mock_agent
        assert len(registry.list_agents()) == 1

    def test_register_tool(self):
        """Test tool registration."""
        registry = Registry()

        def test_tool():
            pass

        registry.register_tool("test_tool", test_tool, "Test tool")

        assert registry.get_tool("test_tool") is test_tool
        assert len(registry.list_tools()) == 1

    def test_register_skill(self):
        """Test skill registration."""
        registry = Registry()
        registry.register_skill("test_skill", "/path/to/skill.md", "Test skill")

        assert registry.get_skill("test_skill") == "/path/to/skill.md"
        assert len(registry.list_skills()) == 1

    def test_decorator_registration(self):
        """Test decorator-based registration."""
        registry = Registry()

        @registry.tool(name="decorated_tool", description="A decorated tool")
        def my_tool():
            return "result"

        assert registry.get_tool("decorated_tool") is my_tool

    def test_global_registry(self):
        """Test global registry instance."""
        registry1 = get_registry()
        registry2 = get_registry()
        assert registry1 is registry2


class TestMemoryManager:
    """Tests for MemoryManager."""

    @pytest.fixture
    def memory_manager(self, tmp_path: Path):
        """Create a MemoryManager with temp directory."""
        return MemoryManager(tmp_path)

    def test_session_memory(self, memory_manager: MemoryManager):
        """Test session memory operations."""
        agent = "test_agent"

        # Test empty session
        assert memory_manager.get_session_memory(agent) == ""

        # Test save and get
        memory_manager.save_session_memory(agent, "Test content")
        assert memory_manager.get_session_memory(agent) == "Test content"

        # Test append
        memory_manager.append_to_session(agent, "Additional content")
        content = memory_manager.get_session_memory(agent)
        assert "Test content" in content
        assert "Additional content" in content

        # Test clear
        memory_manager.clear_session(agent)
        assert memory_manager.get_session_memory(agent) == ""

    def test_knowledge_memory(self, memory_manager: MemoryManager):
        """Test knowledge memory operations."""
        agent = "test_agent"

        # Test save and get
        memory_manager.save_knowledge(agent, "test_key", "Knowledge content")
        assert memory_manager.get_knowledge(agent, "test_key") == "Knowledge content"

        # Test list
        assert memory_manager.list_knowledge(agent) == ["test_key"]

        # Test search
        results = memory_manager.search_knowledge(agent, "Knowledge")
        assert len(results) == 1
        assert results[0][0] == "test_key"

        # Test delete
        assert memory_manager.delete_knowledge(agent, "test_key") is True
        assert memory_manager.get_knowledge(agent, "test_key") is None

    def test_build_context(self, memory_manager: MemoryManager):
        """Test context building."""
        agent = "test_agent"

        memory_manager.save_session_memory(agent, "Session content")
        memory_manager.save_knowledge(agent, "key1", "Knowledge 1")
        memory_manager.save_knowledge(agent, "key2", "Knowledge 2")

        context = memory_manager.build_context(agent)
        assert "Session content" in context
        assert "Knowledge 1" in context
        assert "Knowledge 2" in context


class TestSkillManager:
    """Tests for SkillManager."""

    @pytest.fixture
    def skill_manager(self, tmp_path: Path):
        """Create a SkillManager with temp directory."""
        # Create a test skill file
        skill_file = tmp_path / "test_skill.md"
        skill_file.write_text("""# Test Skill

<!-- description: A test skill -->
<!-- triggers: test, example -->

## Content

This is the test skill content.

## Examples

- Example 1
- Example 2
""")
        return SkillManager(tmp_path)

    def test_load_skill(self, skill_manager: SkillManager):
        """Test loading a skill."""
        skill = skill_manager.get_skill("test_skill")
        assert skill is not None
        assert skill.name == "test_skill"
        assert skill.description == "A test skill"
        assert "test" in skill.triggers
        assert "example" in skill.triggers

    def test_get_skill_by_trigger(self, skill_manager: SkillManager):
        """Test getting skill by trigger."""
        skill = skill_manager.get_skill_by_trigger("test")
        assert skill is not None
        assert skill.name == "test_skill"

    def test_list_skills(self, skill_manager: SkillManager):
        """Test listing skills."""
        skills = skill_manager.list_skills()
        assert len(skills) == 1
        assert skills[0].name == "test_skill"

    def test_build_skills_context(self, skill_manager: SkillManager):
        """Test building skills context."""
        context = skill_manager.build_skills_context(include_all=False)
        assert "test_skill" in context
        assert "A test skill" in context

    def test_register_skill(self, skill_manager: SkillManager):
        """Test programmatic skill registration."""
        skill = skill_manager.register_skill(
            name="dynamic_skill",
            content="Dynamic content",
            description="Dynamically registered",
            triggers=["dynamic"],
        )
        assert skill.name == "dynamic_skill"
        assert skill_manager.get_skill("dynamic_skill") is not None
