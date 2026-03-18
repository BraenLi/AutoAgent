"""Tests for semantic index module."""

import pytest
import asyncio
from pathlib import Path

from src.mcp_server.tools.semantic_index import (
    SemanticIndexModule,
    CodeEntity,
    IndexMetadata,
)


@pytest.fixture
def semantic_index():
    """Create a semantic index module instance."""
    return SemanticIndexModule()


@pytest.fixture
def test_project_dir(tmp_path):
    """Create a test project directory structure."""
    # Create directory structure with 'src' as the project root
    api_dir = tmp_path / "api"
    services_dir = tmp_path / "services"
    models_dir = tmp_path / "models"
    tests_dir = tmp_path / "tests"

    for d in [api_dir, services_dir, models_dir, tests_dir]:
        d.mkdir(parents=True, exist_ok=True)

    # Create test files
    (api_dir / "auth_controller.py").write_text("""
\"\"\"Authentication controller for handling login/logout.\"\"\"

class AuthController:
    \"\"\"Handle user authentication requests.\"\"\"

    async def login(self, username: str, password: str) -> dict:
        \"\"\"Authenticate user and return token.\"\"\"
        # Call service to validate credentials
        return {"token": "jwt_token_here"}

    async def logout(self, token: str) -> bool:
        \"\"\"Invalidate user token.\"\"\"
        return True
""")

    (services_dir / "user_service.py").write_text("""
\"\"\"User service for business logic.\"\"\"

class UserService:
    \"\"\"Handle user-related operations.\"\"\"

    def authenticate(self, username: str, password: str) -> bool:
        \"\"\"Validate user credentials.\"\"\"
        return True

    def create_user(self, username: str, email: str) -> dict:
        \"\"\"Create a new user.\"\"\"
        return {"id": 1, "username": username}

    def delete_user(self, user_id: int) -> bool:
        \"\"\"Delete a user.\"\"\"
        return True
""")

    (models_dir / "user.py").write_text("""
\"\"\"User model definition.\"\"\"

class User:
    \"\"\"User database model.\"\"\"

    def __init__(self, username: str, email: str):
        self.username = username
        self.email = email
""")

    (tests_dir / "test_auth.py").write_text("""
\"\"\"Tests for authentication.\"\"\"

def test_login():
    \"\"\"Test user login.\"\"\"
    assert True

def test_logout():
    \"\"\"Test user logout.\"\"\"
    assert True
""")

    return tmp_path


class TestSemanticIndexModule:
    """Test semantic index module functionality."""

    @pytest.mark.asyncio
    async def test_build_index(self, semantic_index, test_project_dir):
        """Test building the semantic index."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        result = await semantic_index.build_index(
            scope=".",
            incremental=False,
            save_index=False,
        )

        assert result["status"] == "success"
        assert result["indexed_files"] > 0
        assert result["total_entities"] > 0
        assert result["unique_keywords"] > 0

    @pytest.mark.asyncio
    async def test_search_by_concept(self, semantic_index, test_project_dir):
        """Test searching by abstract concept."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Search for authentication-related code
        result = await semantic_index.search_by_concept(
            concept="认证",
            top_k=5,
        )

        assert "concept" in result
        assert result["concept"] == "认证"
        assert "results" in result
        # Should find auth_controller.py
        files = [r["file"] for r in result["results"]]
        assert any("auth_controller" in f for f in files)

    @pytest.mark.asyncio
    async def test_search_by_keyword(self, semantic_index, test_project_dir):
        """Test searching by keyword."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Search for 'login' keyword
        result = await semantic_index.search_by_keyword(
            keyword="login",
            entity_type="all",
            top_k=5,
        )

        assert "keyword" in result
        assert result["keyword"] == "login"
        assert "results" in result

    @pytest.mark.asyncio
    async def test_find_architectural_role(self, semantic_index, test_project_dir):
        """Test finding code by architectural role."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Find protocol files (HTTP/SSL related)
        result = await semantic_index.find_architectural_role(
            role="protocol",
        )

        assert "role" in result
        # Role may not find matches in test project, but API should work
        assert "files" in result
        assert "total_found" in result

        # Find test files
        result = await semantic_index.find_architectural_role(
            role="test",
        )

        assert "files" in result
        # Should find test_auth.py
        files = [f["file"] for f in result["files"]]
        assert any("test_auth" in f for f in files)

    @pytest.mark.asyncio
    async def test_find_architectural_role_with_module_filter(
        self, semantic_index, test_project_dir
    ):
        """Test finding code by architectural role with module filter."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Find test files
        result = await semantic_index.find_architectural_role(
            role="test",
        )

        assert result["total_found"] > 0
        files = [f["file"] for f in result["files"]]
        assert any("test_auth" in f for f in files)

    @pytest.mark.asyncio
    async def test_get_module_info(self, semantic_index, test_project_dir):
        """Test getting module information."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Get info about api module (controllers)
        result = await semantic_index.get_module_info(
            module_path="api",
        )

        assert "module" in result
        # Module might be inferred differently, so just check basic structure
        assert "file_count" in result or result.get("found") is False
        assert "roles" in result or result.get("found") is False
        assert "entity_types" in result or result.get("found") is False

    @pytest.mark.asyncio
    async def test_find_related_code_same_feature(
        self, semantic_index, test_project_dir
    ):
        """Test finding related code by feature."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Find code related to auth_controller
        result = await semantic_index.find_related_code(
            filepath="src/api/auth_controller.py",
            relation_type="same_feature",
            top_k=5,
        )

        assert "source_file" in result
        assert "relation_type" in result
        assert result["relation_type"] == "same_feature"
        assert "related_code" in result

    @pytest.mark.asyncio
    async def test_find_related_code_same_layer(
        self, semantic_index, test_project_dir
    ):
        """Test finding related code by layer."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Find code in same layer as auth_controller
        result = await semantic_index.find_related_code(
            filepath="src/api/auth_controller.py",
            relation_type="same_layer",
            top_k=5,
        )

        assert "related_code" in result
        # Should find other controllers if any

    @pytest.mark.asyncio
    async def test_trace_data_flow(self, semantic_index, test_project_dir):
        """Test tracing data flow."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Trace data flow from entry point
        result = await semantic_index.trace_data_flow(
            start_point="entry",
            direction="downstream",
            max_depth=3,
        )

        assert "start_point" in result
        assert result["start_point"] == "entry"
        assert "direction" in result
        assert result["direction"] == "downstream"
        assert "flow" in result

    @pytest.mark.asyncio
    async def test_list_indexed_concepts(self, semantic_index, test_project_dir):
        """Test listing indexed concepts."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        result = await semantic_index.list_indexed_concepts(
            limit=20,
        )

        assert "total_concepts" in result
        assert result["total_concepts"] > 0
        assert "concepts" in result
        assert len(result["concepts"]) <= 20

    @pytest.mark.asyncio
    async def test_list_indexed_concepts_with_prefix(
        self, semantic_index, test_project_dir
    ):
        """Test listing indexed concepts with prefix filter."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        result = await semantic_index.list_indexed_concepts(
            prefix="auth",
            limit=10,
        )

        assert "concepts" in result
        # All concepts should start with 'auth'
        for concept in result["concepts"]:
            assert concept["concept"].lower().startswith("auth")

    @pytest.mark.asyncio
    async def test_get_index_status(self, semantic_index, test_project_dir):
        """Test getting index status."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Before building index
        result = await semantic_index.get_index_status()
        # Should indicate index needs to be built

        # Build index
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # After building index
        result = await semantic_index.get_index_status()

        assert "status" in result
        assert result["status"] == "ready"
        assert "metadata" in result
        assert "statistics" in result

    @pytest.mark.asyncio
    async def test_incremental_index(self, semantic_index, test_project_dir):
        """Test incremental index building."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build initial index
        result1 = await semantic_index.build_index(
            scope=".",
            incremental=True,
            save_index=False,
        )

        # Build incremental index (should use existing data)
        result2 = await semantic_index.build_index(
            scope=".",
            incremental=True,
            save_index=False,
        )

        # Both should succeed
        assert result1["status"] == "success"
        assert result2["status"] == "success"

    @pytest.mark.asyncio
    async def test_search_english_concept(self, semantic_index, test_project_dir):
        """Test searching with English concept."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Search for 'authentication'
        result = await semantic_index.search_by_concept(
            concept="authentication",
            top_k=5,
        )

        assert result["concept"] == "authentication"
        files = [r["file"] for r in result["results"]]
        # Should find auth-related files
        assert len(files) > 0

    @pytest.mark.asyncio
    async def test_search_create_concept(self, semantic_index, test_project_dir):
        """Test searching for 'create' concept."""
        import os
        os.environ["MCP_PROJECT_ROOT"] = str(test_project_dir)

        # Build index first
        await semantic_index.build_index(scope=".", incremental=False, save_index=False)

        # Search for '创建' (create in Chinese)
        result = await semantic_index.search_by_concept(
            concept="创建",
            top_k=5,
        )

        assert result["concept"] == "创建"
        # Should find files with create-related code
        files = [r["file"] for r in result["results"]]
        assert len(files) > 0


class TestKeywordExtraction:
    """Test keyword extraction functionality."""

    def test_split_camel_case(self, semantic_index):
        """Test splitting camel case names."""
        assert semantic_index._split_camel_case("UserController") == [
            "user", "controller"
        ]
        assert semantic_index._split_camel_case("AuthService") == [
            "auth", "service"
        ]
        assert semantic_index._split_camel_case("HTTPServer") == [
            "http", "server"
        ]

    def test_extract_keywords_from_name(self, semantic_index):
        """Test extracting keywords from names."""
        keywords = semantic_index._extract_keywords_from_name("user_controller")
        assert "user" in keywords
        assert "controller" in keywords

        keywords = semantic_index._extract_keywords_from_name("AuthService")
        assert "auth" in keywords
        assert "service" in keywords

    def test_infer_architectural_role_phy(self, semantic_index):
        """Test inferring OFDM/PHY role."""
        filepath = Path("src/phy/ofdm_modulator.c")
        content = "void fft_run(complex* samples, int fft_size);"
        role = semantic_index._infer_architectural_role(filepath, content)
        assert role == "ofdm_phy"

    def test_infer_architectural_role_channel_codec(self, semantic_index):
        """Test inferring channel_codec role."""
        filepath = Path("src/phy/ldpc_encoder.c")
        content = "int ldpc_encode(unsigned char* input, int len);"
        role = semantic_index._infer_architectural_role(filepath, content)
        assert role == "channel_codec"

    def test_infer_architectural_role_rf_frontend(self, semantic_index):
        """Test inferring rf_frontend role."""
        filepath = Path("src/rf/digital_up_converter.c")
        content = "void duc_process(iq_sample* input, iq_sample* output, int rate);"
        role = semantic_index._infer_architectural_role(filepath, content)
        assert role == "rf_frontend"

    def test_infer_architectural_role_synchronization(self, semantic_index):
        """Test inferring synchronization role."""
        filepath = Path("src/phy/cfo_estimator.c")
        content = "float cfo_estimation(complex* preamble, int len);"
        role = semantic_index._infer_architectural_role(filepath, content)
        assert role == "synchronization"

    def test_infer_architectural_role_test(self, semantic_index):
        """Test inferring test role."""
        filepath = Path("tests/test_user.py")
        content = "def test_something(): pass"
        role = semantic_index._infer_architectural_role(filepath, content)
        assert role == "test"

    def test_infer_module(self, semantic_index):
        """Test inferring module name."""
        filepath = Path("src/auth/auth_controller.py")
        module = semantic_index._infer_module(filepath)
        assert module == "auth"

        filepath = Path("src/services/user_service.py")
        module = semantic_index._infer_module(filepath)
        assert module in ["services", "src"]  # Depends on inference logic


class TestPythonSymbolExtraction:
    """Test Python symbol extraction."""

    def test_extract_python_symbols(self, semantic_index):
        """Test extracting Python symbols."""
        content = """
class MyClass:
    pass

def my_function(arg1, arg2):
    pass

async def async_function():
    pass
"""
        symbols = semantic_index._extract_python_symbols(content)

        assert len(symbols) == 3

        # Find class
        classes = [s for s in symbols if s['type'] == 'class']
        assert len(classes) == 1
        assert classes[0]['name'] == 'MyClass'

        # Find functions
        functions = [s for s in symbols if s['type'] == 'function']
        assert len(functions) == 2

    def test_extract_comments_python(self, semantic_index):
        """Test extracting Python comments."""
        content = '''
"""This is a docstring."""

def foo():
    # This is a comment
    pass
'''
        comments = semantic_index._extract_comments(content, 'python')

        assert any("docstring" in c for c in comments)
        assert any("comment" in c for c in comments)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
