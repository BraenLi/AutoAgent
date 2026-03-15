"""Test tool options configuration functionality."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.mcp_server.config import McpServerConfig
from src.mcp_server.tools.debugger import DebuggerModule
from src.mcp_server.tools.lldb_debugger import LLDBDebuggerModule
from src.mcp_server.tools.lsp_tools import LSPToolsModule
from src.mcp_server.tools.shell import ShellModule


def test_mcp_server_config_tool_options():
    """Test McpServerConfig tool_options functionality."""
    print("=" * 60)
    print("MCP Server Config Tool Options Tests")
    print("=" * 60)

    # Test 1: Empty config
    print("\n[TEST] Empty config")
    config = McpServerConfig()
    assert config.tool_options == {}
    assert config.get_tool_option("debugger", "gdb_path") is None
    assert config.get_tool_option("debugger", "gdb_path", "default") == "default"
    print("  Empty config: PASSED")

    # Test 2: Set tool options
    print("\n[TEST] Set tool options")
    config.tool_options["debugger"] = {"gdb_path": "/opt/homebrew/bin/gdb-14"}
    config.tool_options["lsp"] = {"clangd_path": "/usr/local/bin/clangd", "pyright_path": "/usr/bin/pyright"}
    config.tool_options["shell"] = {"default_timeout": "120"}

    assert config.get_tool_option("debugger", "gdb_path") == "/opt/homebrew/bin/gdb-14"
    assert config.get_tool_option("lsp", "clangd_path") == "/usr/local/bin/clangd"
    assert config.get_tool_option("lsp", "pyright_path") == "/usr/bin/pyright"
    assert config.get_tool_option("shell", "default_timeout") == "120"
    print("  Set tool options: PASSED")

    # Test 3: Get non-existent module
    print("\n[TEST] Non-existent module")
    assert config.get_tool_option("nonexistent", "key") is None
    assert config.get_tool_option("nonexistent", "key", "fallback") == "fallback"
    print("  Non-existent module: PASSED")

    # Test 4: Get non-existent key
    print("\n[TEST] Non-existent key")
    assert config.get_tool_option("debugger", "nonexistent_key") is None
    assert config.get_tool_option("debugger", "nonexistent_key", "default_value") == "default_value"
    print("  Non-existent key: PASSED")

    print("\n" + "=" * 60)
    print("All McpServerConfig tool_options tests PASSED")
    print("=" * 60)


def test_tool_module_get_option():
    """Test ToolModule.get_option functionality."""
    print("\n" + "=" * 60)
    print("ToolModule get_option Tests")
    print("=" * 60)

    # Create config with tool options
    config = McpServerConfig()
    config.tool_options["debugger"] = {"gdb_path": "/custom/gdb"}
    config.tool_options["lsp"] = {"clangd_path": "/custom/clangd"}
    config.tool_options["shell"] = {"default_timeout": "180"}

    # Test DebuggerModule
    print("\n[TEST] DebuggerModule.get_option")
    debugger = DebuggerModule()
    debugger.set_config(config)
    assert debugger.get_option("gdb_path") == "/custom/gdb"
    assert debugger.get_option("missing_key") is None
    assert debugger.get_option("missing_key", "default") == "default"
    print("  DebuggerModule.get_option: PASSED")

    # Test LSPToolsModule
    print("\n[TEST] LSPToolsModule.get_option")
    lsp = LSPToolsModule()
    lsp.set_config(config)
    assert lsp.get_option("clangd_path") == "/custom/clangd"
    assert lsp.get_option("missing_key") is None
    print("  LSPToolsModule.get_option: PASSED")

    # Test ShellModule
    print("\n[TEST] ShellModule.get_option")
    shell = ShellModule()
    shell.set_config(config)
    assert shell.get_option("default_timeout") == "180"
    assert shell.get_option("missing_key", "60") == "60"
    print("  ShellModule.get_option: PASSED")

    # Test LLDBDebuggerModule
    print("\n[TEST] LLDBDebuggerModule.get_option")
    lldb = LLDBDebuggerModule()
    lldb.set_config(config)
    assert lldb.get_option("lldb_path") is None  # Not set in config
    assert lldb.get_option("lldb_path", "/usr/bin/lldb") == "/usr/bin/lldb"
    print("  LLDBDebuggerModule.get_option: PASSED")

    print("\n" + "=" * 60)
    print("All ToolModule get_option tests PASSED")
    print("=" * 60)


async def test_shell_module_timeout_config():
    """Test ShellModule uses timeout from config."""
    print("\n" + "=" * 60)
    print("ShellModule Timeout Config Test")
    print("=" * 60)

    # Create config with custom timeout
    config = McpServerConfig()
    config.tool_options["shell"] = {"default_timeout": "5"}  # 5 seconds

    shell = ShellModule()
    shell.set_config(config)

    # Run a command that should complete within timeout
    print("\n[TEST] Command within timeout")
    result = await shell.bash("echo 'hello'")
    assert result["success"] is True
    assert "hello" in result["stdout"]
    print(f"  Command completed: {result['stdout'].strip()}")

    # Run a command that should timeout
    print("\n[TEST] Command exceeds timeout")
    try:
        result = await shell.bash("sleep 10")
        # If no exception, check result
        assert result["success"] is False
        print("  Timeout test: PASSED (returned failure result)")
    except Exception as e:
        # Exception is also acceptable for timeout
        assert "timed out" in str(e).lower() or "timeout" in str(e).lower()
        print("  Timeout test: PASSED (raised exception)")

    print("\n" + "=" * 60)
    print("ShellModule timeout config test PASSED")
    print("=" * 60)


def main():
    """Run all tests."""
    test_mcp_server_config_tool_options()
    test_tool_module_get_option()
    asyncio.run(test_shell_module_timeout_config())

    print("\n" + "=" * 60)
    print("ALL TOOL OPTIONS TESTS COMPLETED SUCCESSFULLY")
    print("=" * 60)


if __name__ == "__main__":
    main()
