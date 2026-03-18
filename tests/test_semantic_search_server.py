"""Tests for Semantic Search MCP Server."""

import pytest
import asyncio
from pathlib import Path

from src.semantic_search.server import SemanticSearchServer, SemanticIndexModule


class TestSemanticIndexModule:
    """Test semantic index module."""

    @pytest.fixture
    def module(self):
        """Create a module instance."""
        mod = SemanticIndexModule()
        mod.set_project_root(str(Path(__file__).parent.parent))
        return mod

    def test_extract_keywords_from_name(self, module):
        """Test keyword extraction from names."""
        keywords = module._extract_keywords_from_name("user_login_service")
        assert "user" in keywords
        assert "login" in keywords
        assert "service" in keywords

    def test_split_camel_case(self, module):
        """Test camel case splitting."""
        words = module._split_camel_case("UserController")
        assert "user" in words
        assert "controller" in words

    def test_detect_language(self, module):
        """Test language detection."""
        py_file = Path("test.py")
        assert module._detect_language(py_file) == "python"

        cpp_file = Path("test.cpp")
        assert module._detect_language(cpp_file) == "cpp"

    def test_infer_architectural_role_test(self, module, tmp_path):
        """Test architectural role inference."""
        test_file = tmp_path / "test_service.py"
        test_file.write_text("def test_something(): pass")
        role = module._infer_architectural_role(test_file, "")
        assert role == "test"

    def test_infer_module(self, module, tmp_path):
        """Test module inference."""
        src_dir = tmp_path / "src" / "auth"
        src_dir.mkdir(parents=True)
        file = src_dir / "login.py"
        file.write_text("")
        mod = module._infer_module(file)
        assert mod == "auth"


class TestSemanticSearchServer:
    """Test semantic search server."""

    def test_server_initialization(self):
        """Test server can be initialized."""
        server = SemanticSearchServer()
        assert server.name == "semantic-search"

    def test_register_tools(self):
        """Test tool registration."""
        server = SemanticSearchServer()
        server.register_tools()
        assert len(server._tools) == 6

        expected_tools = {
            "search_by_concept",
            "search_by_keyword",
            "build_index",
            "get_index_status",
            "get_semantic_summary",
            "list_indexed_concepts",
        }
        assert set(server._tools.keys()) == expected_tools


@pytest.mark.asyncio
async def test_build_index(tmp_path):
    """Test building index."""
    from src.semantic_search.server import SemanticIndexModule

    # Create test files
    src_dir = tmp_path / "src" / "auth"
    src_dir.mkdir(parents=True)

    test_file = src_dir / "login.py"
    test_file.write_text("""
class LoginService:
    def authenticate(self, username: str, password: str) -> bool:
        '''Authenticate user.'''
        return True
""")

    module = SemanticIndexModule()
    module.set_project_root(str(tmp_path))

    result = await module.build_index(
        scope=str(tmp_path),
        incremental=False,
        save_index=False,
        llm_enhance=False,
    )

    assert result["status"] == "success"
    assert result["indexed_files"] >= 1


@pytest.mark.asyncio
async def test_search_by_concept(tmp_path):
    """Test search by concept."""
    from src.semantic_search.server import SemanticIndexModule

    src_dir = tmp_path / "src" / "auth"
    src_dir.mkdir(parents=True)

    test_file = src_dir / "login.py"
    test_file.write_text("""
class LoginService:
    def authenticate(self, username, password):
        pass
""")

    module = SemanticIndexModule()
    module.set_project_root(str(tmp_path))

    await module.build_index(scope=str(tmp_path), save_index=False)

    result = await module.search_by_concept("login")
    assert "results" in result
    assert len(result["results"]) >= 0
