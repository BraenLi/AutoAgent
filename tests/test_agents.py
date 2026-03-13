"""Tests for agent modules."""

import os
import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from agents.coder import CoderAgent
from agents.automation import AutomationAgent
from core.agent import AgentConfig


@pytest.fixture(autouse=True)
def mock_anthropic_key():
    """Mock Anthropic API key for tests."""
    os.environ['ANTHROPIC_API_KEY'] = 'sk-test-key-for-testing'
    yield
    os.environ.pop('ANTHROPIC_API_KEY', None)


@pytest.fixture
def mock_pydantic_agent():
    """Mock PydanticAI Agent initialization."""
    with patch('core.agent.PydanticAgent') as mock_agent:
        mock_agent_instance = MagicMock()
        mock_agent.return_value = mock_agent_instance
        yield mock_agent_instance


class TestCoderAgent:
    """Tests for CoderAgent."""

    @pytest.fixture
    def coder_agent(self, tmp_path: Path, mock_pydantic_agent):
        """Create a CoderAgent with temp directories."""
        config = AgentConfig(
            name="test_coder",
            memory_dir=str(tmp_path / "memory"),
            skills_dir=str(tmp_path / "skills"),
        )
        return CoderAgent(config=config)

    def test_initialization(self, coder_agent: CoderAgent):
        """Test CoderAgent initialization."""
        assert coder_agent.config.name == "test_coder"
        assert coder_agent.memory is not None
        assert coder_agent.skills is not None

    def test_capabilities(self, coder_agent: CoderAgent):
        """Test CoderAgent capabilities."""
        capabilities = coder_agent.get_capabilities()
        assert "code_generation" in capabilities
        assert "code_review" in capabilities
        assert "debugging" in capabilities

    def test_register_tool(self, coder_agent: CoderAgent):
        """Test tool registration."""
        initial_tools = len(coder_agent.get_tools())

        @coder_agent.register_tool(description="Test tool")
        async def test_tool():
            return "test"

        assert len(coder_agent.get_tools()) == initial_tools + 1
        assert "test_tool" in coder_agent.get_tools()

    def test_builtin_tools(self, coder_agent: CoderAgent):
        """Test built-in tools are registered."""
        tools = coder_agent.get_tools()
        assert "read_file" in tools
        assert "write_file" in tools
        assert "list_files" in tools
        assert "run_command" in tools


class TestAutomationAgent:
    """Tests for AutomationAgent."""

    @pytest.fixture
    def automation_agent(self, tmp_path: Path, mock_pydantic_agent):
        """Create an AutomationAgent with temp directories."""
        config = AgentConfig(
            name="test_automation",
            memory_dir=str(tmp_path / "memory"),
            skills_dir=str(tmp_path / "skills"),
        )
        return AutomationAgent(config=config)

    def test_initialization(self, automation_agent: AutomationAgent):
        """Test AutomationAgent initialization."""
        assert automation_agent.config.name == "test_automation"
        assert automation_agent.memory is not None
        assert automation_agent.skills is not None

    def test_capabilities(self, automation_agent: AutomationAgent):
        """Test AutomationAgent capabilities."""
        capabilities = automation_agent.get_capabilities()
        assert "workflow_automation" in capabilities
        assert "data_processing" in capabilities
        assert "api_integration" in capabilities

    def test_create_workflow(self, automation_agent: AutomationAgent):
        """Test workflow creation."""
        steps = [
            {"action": "http_get", "params": {"url": "https://example.com"}},
            {"action": "parse_json", "params": {}},
        ]
        automation_agent.create_workflow("test_workflow", steps)

        assert "test_workflow" in automation_agent._workflows
        assert automation_agent._workflows["test_workflow"]["status"] == "created"

    def test_builtin_tools(self, automation_agent: AutomationAgent):
        """Test built-in tools are registered."""
        tools = automation_agent.get_tools()
        assert "http_get" in tools
        assert "http_post" in tools
        assert "parse_json" in tools
        assert "save_data" in tools
        assert "load_data" in tools
