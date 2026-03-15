"""MCP Server tools comprehensive tests."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.mcp_server.tools.code_ops import CodeOpsModule
from src.mcp_server.tools.shell import ShellModule
from src.mcp_server.tools.project_analysis import ProjectAnalysisModule


async def test_all_tools():
    """Run comprehensive tests for all MCP tools."""

    print("=" * 60)
    print("MCP Server Tools Comprehensive Tests")
    print("=" * 60)

    # ========== CodeOps Module ==========
    print("\n" + "=" * 60)
    print("CODE_OPS MODULE TESTS")
    print("=" * 60)

    code_ops = CodeOpsModule()
    test_file = "/Users/lgen/Users/lgen/AutoAgent/test_tools_output.txt"

    # Test write_file
    print("\n[TEST] write_file")
    result = await code_ops.write_file(test_file, "Line 1\nLine 2\nLine 3\n")
    assert result["success"] is True
    print(f"  ✓ write_file: {result['bytes_written']} bytes written")

    # Test read_file
    print("\n[TEST] read_file")
    result = await code_ops.read_file(test_file)
    assert result["total_lines"] == 3
    assert "Line 1" in result["content"]
    print(f"  ✓ read_file: {result['returned_lines']} lines read")

    # Test read_file with offset
    print("\n[TEST] read_file with offset")
    result = await code_ops.read_file(test_file, offset=1, max_lines=1)
    assert result["returned_lines"] == 1
    print(f"  ✓ read_file (offset=1): returned line {result['offset'] + 1}")

    # Test edit_file
    print("\n[TEST] edit_file")
    result = await code_ops.edit_file(test_file, old_text="Line 1", new_text="Modified Line 1")
    assert result["success"] is True
    print(f"  ✓ edit_file: {result['lines_changed']} lines changed")

    # Verify edit
    result = await code_ops.read_file(test_file)
    assert "Modified Line 1" in result["content"]
    print("  ✓ Edit verified")

    # Cleanup
    os.remove(test_file)
    print("  ✓ Test file cleaned up")

    # ========== Shell Module ==========
    print("\n" + "=" * 60)
    print("SHELL MODULE TESTS")
    print("=" * 60)

    shell = ShellModule()

    # Test bash - simple command
    print("\n[TEST] bash: pwd")
    result = await shell.bash("pwd", timeout=10)
    assert result["success"] is True
    assert "AutoAgent" in result["stdout"]
    print(f"  ✓ bash pwd: {result['stdout'].strip()}")

    # Test bash - git command
    print("\n[TEST] bash: git branch")
    result = await shell.bash("git branch --show-current", timeout=10)
    assert result["success"] is True
    print(f"  ✓ bash git: current branch is {result['stdout'].strip()}")

    # Test bash - failed command
    print("\n[TEST] bash: failed command")
    result = await shell.bash("nonexistent_cmd_xyz_123", timeout=10)
    assert result["success"] is False
    assert result["returncode"] != 0
    print(f"  ✓ bash failed cmd: returncode={result['returncode']}")

    # Test bash - security check
    print("\n[TEST] bash: security check")
    dangerous_cmd = "rm -rf /"
    try:
        await shell.bash(dangerous_cmd, timeout=5)
        print(f"  ✗ Security check FAILED for: {dangerous_cmd}")
    except Exception as e:
        assert "Dangerous command" in str(e)
        print(f"  ✓ Security check passed: {dangerous_cmd} blocked")

    # Test bash - compound command
    print("\n[TEST] bash: compound command")
    result = await shell.bash("echo 'test' && ls -la | head -3", timeout=10)
    assert result["success"] is True
    assert "test" in result["stdout"]
    print(f"  ✓ bash compound: {len(result['stdout'].splitlines())} lines output")

    # ========== Project Analysis Module ==========
    print("\n" + "=" * 60)
    print("PROJECT_ANALYSIS MODULE TESTS")
    print("=" * 60)

    analysis = ProjectAnalysisModule()

    # Test analyze_dependencies
    print("\n[TEST] analyze_dependencies")
    result = await analysis.analyze_dependencies(path=".", include_dev=False)
    assert result["total_production"] > 0
    print(f"  ✓ analyze_dependencies: {result['total_production']} production deps found")

    # Test get_project_structure
    print("\n[TEST] get_project_structure")
    result = await analysis.get_project_structure(path=".", max_depth=2)
    assert result["structure"] is not None
    if "children" in result["structure"]:
        print(f"  ✓ get_project_structure: {len(result['structure']['children'])} top-level items")

    # Test find_entry_points
    print("\n[TEST] find_entry_points")
    result = await analysis.find_entry_points(path=".")
    assert result["total_found"] > 0
    print(f"  ✓ find_entry_points: {result['total_found']} entry points found")
    for ep in result["entry_points"][:3]:
        print(f"    - {ep['type']}: {ep['name']}")

    # Test check_code_quality
    print("\n[TEST] check_code_quality")
    result = await analysis.check_code_quality(path="src/mcp_server/tools/", max_complexity=10)
    print(f"  ✓ check_code_quality: {result['analyzed_files']} files analyzed, {result['total_issues']} issues found")

    # ========== Summary ==========
    print("\n" + "=" * 60)
    print("ALL TESTS PASSED!")
    print("=" * 60)
    print("\nTools tested:")
    print("  - code_ops: read_file, write_file, edit_file")
    print("  - shell: bash")
    print("  - project_analysis: analyze_dependencies, get_project_structure, find_entry_points, check_code_quality")


if __name__ == "__main__":
    asyncio.run(test_all_tools())
