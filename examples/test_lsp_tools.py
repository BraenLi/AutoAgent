#!/usr/bin/env python3
"""
Test script for LSP tools

This script demonstrates how to test the LSP tools with the example projects.
"""

import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from mcp_client.client import MCPClient


EXAMPLES_DIR = Path(__file__).parent  # This file is already in examples/


async def test_cpp_lsp():
    """Test LSP tools with C++ file."""
    print("\n" + "=" * 60)
    print("Testing C++ LSP Tools")
    print("=" * 60)

    client = MCPClient()
    client.register_server(
        name="cpp-lsp-test",
        command=sys.executable,
        args=["-m", "src.mcp_server.server", "stdio"],
    )

    cpp_file = EXAMPLES_DIR / "test-cpp" / "main.cpp"

    async with client.connect("cpp-lsp-test") as session:
        print(f"\nTest file: {cpp_file}")

        # Test get_document_symbols
        print("\n--- get_document_symbols ---")
        result = await client.call_tool(
            "cpp-lsp-test",
            "get_document_symbols",
            filepath=str(cpp_file),
        )
        print_result(result)

        # Test get_diagnostics
        print("\n--- get_diagnostics ---")
        result = await client.call_tool(
            "cpp-lsp-test",
            "get_diagnostics",
            filepath=str(cpp_file),
        )
        print_result(result)

        # Test get_hover_info (line 52, column 10 - on Rectangle class)
        print("\n--- get_hover_info (Rectangle class) ---")
        result = await client.call_tool(
            "cpp-lsp-test",
            "get_hover_info",
            filepath=str(cpp_file),
            line=45,
            column=1,
        )
        print_result(result)

        # Test get_completion
        print("\n--- get_completion ---")
        result = await client.call_tool(
            "cpp-lsp-test",
            "get_completion",
            filepath=str(cpp_file),
            line=100,
            column=1,
        )
        print_result(result)


async def test_python_lsp():
    """Test LSP tools with Python file."""
    print("\n" + "=" * 60)
    print("Testing Python LSP Tools")
    print("=" * 60)

    client = MCPClient()
    client.register_server(
        name="python-lsp-test",
        command=sys.executable,
        args=["-m", "src.mcp_server.server", "stdio"],
    )

    python_file = EXAMPLES_DIR / "test-python" / "main.py"

    async with client.connect("python-lsp-test") as session:
        print(f"\nTest file: {python_file}")

        # Test get_document_symbols
        print("\n--- get_document_symbols ---")
        result = await client.call_tool(
            "python-lsp-test",
            "get_document_symbols",
            filepath=str(python_file),
        )
        print_result(result)

        # Test get_diagnostics
        print("\n--- get_diagnostics ---")
        result = await client.call_tool(
            "python-lsp-test",
            "get_diagnostics",
            filepath=str(python_file),
        )
        print_result(result)

        # Test get_hover_info (on Point class)
        print("\n--- get_hover_info (Point class) ---")
        result = await client.call_tool(
            "python-lsp-test",
            "get_hover_info",
            filepath=str(python_file),
            line=24,
            column=7,
        )
        print_result(result)

        # Test go_to_definition
        print("\n--- go_to_definition ---")
        result = await client.call_tool(
            "python-lsp-test",
            "go_to_definition",
            filepath=str(python_file),
            line=100,
            column=10,
        )
        print_result(result)


async def test_project_analysis():
    """Test project analysis tools."""
    print("\n" + "=" * 60)
    print("Testing Project Analysis Tools")
    print("=" * 60)

    client = MCPClient()
    client.register_server(
        name="analysis-test",
        command=sys.executable,
        args=["-m", "src.mcp_server.server", "stdio"],
    )

    async with client.connect("analysis-test") as session:
        # Test analyze_dependencies (Python)
        print("\n--- analyze_dependencies (Python project) ---")
        result = await client.call_tool(
            "analysis-test",
            "analyze_dependencies",
            path=str(EXAMPLES_DIR / "test-python"),
        )
        print_result(result)

        # Test find_entry_points (C++)
        print("\n--- find_entry_points (C++ project) ---")
        result = await client.call_tool(
            "analysis-test",
            "find_entry_points",
            path=str(EXAMPLES_DIR / "test-cpp"),
        )
        print_result(result)

        # Test check_code_quality (Python)
        print("\n--- check_code_quality (Python project) ---")
        result = await client.call_tool(
            "analysis-test",
            "check_code_quality",
            path=str(EXAMPLES_DIR / "test-python"),
        )
        print_result(result)


def print_result(result):
    """Print result in a readable format."""
    if isinstance(result, list):
        for item in result:
            if hasattr(item, 'text'):
                import json
                try:
                    data = json.loads(item.text)
                    print(json.dumps(data, indent=2)[:2000])
                except:
                    print(item.text[:2000])
            else:
                print(str(item)[:2000])
    else:
        print(str(result)[:2000])


async def main():
    """Run all tests."""
    print("LSP Tools Test Suite")
    print("=" * 60)

    # Run tests
    try:
        await test_cpp_lsp()
    except Exception as e:
        print(f"C++ LSP test error: {e}")

    try:
        await test_python_lsp()
    except Exception as e:
        print(f"Python LSP test error: {e}")

    try:
        await test_project_analysis()
    except Exception as e:
        print(f"Project analysis test error: {e}")

    print("\n" + "=" * 60)
    print("All tests completed!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
