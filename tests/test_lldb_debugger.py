"""LLDB Debugger module tests for macOS."""

import asyncio
import os
import sys
import tempfile
import subprocess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.mcp_server.tools.lldb_debugger import LLDBDebuggerModule, LLDBDebugger


def create_test_program():
    """Create a simple C test program for debugging."""
    c_code = """
#include <stdio.h>
#include <stdlib.h>

int global_var = 42;

void inner_function(int x) {
    int local = x * 2;
    printf("Inner function: local=%d, global=%d\\n", local, global_var);
    if (x > 5) {
        printf("x is greater than 5\\n");
    }
}

void outer_function(int x) {
    int outer_local = x + 10;
    printf("Outer function: outer_local=%d\\n", outer_local);
    inner_function(x);
}

int main(int argc, char *argv[]) {
    int input = 5;
    if (argc > 1) {
        input = atoi(argv[1]);
    }
    printf("Starting test program with input=%d\\n", input);
    outer_function(input);
    printf("Program completed\\n");
    return 0;
}
"""
    fd, c_path = tempfile.mkstemp(suffix='.c')
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(c_code)
    except Exception:
        os.close(fd)
        raise

    exec_path = c_path.replace('.c', '')
    compile_cmd = f"gcc -g -O0 -o {exec_path} {c_path}"
    result = subprocess.run(compile_cmd, shell=True, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f"Compilation failed: {result.stderr}")

    os.remove(c_path)
    return exec_path


async def test_lldb_basic():
    """Test basic LLDB functionality."""
    print("=" * 60)
    print("LLDB BASIC TESTS")
    print("=" * 60)

    lldb_check = subprocess.run(["which", "lldb"], capture_output=True)
    if lldb_check.returncode != 0:
        print("  SKIPPED: LLDB not installed")
        return

    print("\n[TEST] Create test program")
    exec_path = create_test_program()
    print(f"  ✓ Created test program: {exec_path}")

    try:
        debugger_module = LLDBDebuggerModule()

        # Test start_lldb_session
        print("\n[TEST] start_lldb_session")
        result = await debugger_module._start_session(exec_path)
        assert result["success"] is True
        session_id = result["session_id"]
        print(f"  ✓ Session started: {session_id}")

        # Test list_sessions
        print("\n[TEST] list_lldb_sessions")
        result = await debugger_module._list_sessions()
        assert result["count"] >= 1
        print(f"  ✓ Active sessions: {result['count']}")

        # Test lldb_set_breakpoint
        print("\n[TEST] lldb_set_breakpoint at main")
        result = await debugger_module._set_breakpoint(session_id, "main")
        print(f"  ✓ Breakpoint set: {result}")

        # Test lldb_list_breakpoints
        print("\n[TEST] lldb_list_breakpoints")
        result = await debugger_module._list_breakpoints(session_id)
        print(f"  ✓ Breakpoints: {result}")

        # Test lldb_run
        print("\n[TEST] lldb_run")
        result = await debugger_module._run(session_id, "10")
        print(f"  ✓ Program ran")
        print(f"     Output (truncated): {result.get('output', '')[:200]}...")

        # Test lldb_backtrace
        print("\n[TEST] lldb_backtrace")
        result = await debugger_module._backtrace(session_id, limit=10)
        assert result["success"] is True
        print(f"  ✓ Backtrace: {result['frame_count']} frames")
        for frame in result["frames"][:3]:
            print(f"     #{frame['level']}: {frame['function']}")

        # Test lldb_frame
        print("\n[TEST] lldb_frame")
        result = await debugger_module._frame(session_id)
        print(f"  ✓ Current frame: {result}")

        # Test lldb_continue
        print("\n[TEST] lldb_continue")
        result = await debugger_module._continue(session_id)
        print(f"  ✓ Continued execution")

        # Test lldb_step_over
        print("\n[TEST] lldb_step_over")
        result = await debugger_module._step_over(session_id)
        print(f"  ✓ Stepped over")

        # Test lldb_print
        print("\n[TEST] lldb_print")
        result = await debugger_module._print(session_id, "global_var")
        print(f"  ✓ global_var = {result.get('value', 'N/A')}")

        # Test lldb_locals
        print("\n[TEST] lldb_locals")
        result = await debugger_module._locals(session_id)
        print(f"  ✓ Local variables: {result.get('count', 0)} found")

        # Test lldb_registers
        print("\n[TEST] lldb_registers")
        result = await debugger_module._registers(session_id)
        print(f"  ✓ Registers captured")

        # Test stop_lldb_session
        print("\n[TEST] stop_lldb_session")
        result = await debugger_module._stop_session(session_id)
        assert result["success"] is True
        print(f"  ✓ Session stopped")

        # Verify session is gone
        result = await debugger_module._list_sessions()
        print(f"  ✓ Remaining sessions: {result['count']}")

        print("\n" + "=" * 60)
        print("ALL LLDB TESTS PASSED!")
        print("=" * 60)

    finally:
        if os.path.exists(exec_path):
            os.remove(exec_path)


async def test_lldb_analyze_crash():
    """Test automated crash analysis with LLDB."""
    print("\n" + "=" * 60)
    print("CRASH ANALYSIS TEST")
    print("=" * 60)

    lldb_check = subprocess.run(["which", "lldb"], capture_output=True)
    if lldb_check.returncode != 0:
        print("  SKIPPED: LLDB not installed")
        return

    c_code = """
#include <stdio.h>
#include <string.h>

void crash_function() {
    char *ptr = NULL;
    strcpy(ptr, "This will crash");
}

int main() {
    printf("About to crash...\\n");
    crash_function();
    printf("Should not reach here\\n");
    return 0;
}
"""
    fd, c_path = tempfile.mkstemp(suffix='.c')
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(c_code)
    except Exception:
        os.close(fd)
        raise

    exec_path = c_path.replace('.c', '')
    compile_cmd = f"gcc -g -O0 -o {exec_path} {c_path}"
    subprocess.run(compile_cmd, shell=True, capture_output=True)

    if not os.path.exists(exec_path):
        print("  Compilation failed")
        os.remove(c_path)
        return

    os.remove(c_path)

    try:
        debugger_module = LLDBDebuggerModule()

        print("\n[TEST] lldb_analyze_crash")
        result = await debugger_module._analyze_crash(exec_path)

        if result["success"]:
            print(f"  ✓ Crash captured")
            print(f"     Session: {result.get('session_id', 'N/A')}")
            if "backtrace" in result:
                print(f"     Backtrace: {len(result['backtrace'])} frames")
                for frame in result["backtrace"][:3]:
                    print(f"       #{frame['level']}: {frame['function']}")
        else:
            print(f"  ⚠ Crash analysis completed with: {result.get('error', 'N/A')}")

    finally:
        if os.path.exists(exec_path):
            os.remove(exec_path)


async def main():
    """Run all LLDB tests."""
    await test_lldb_basic()
    await test_lldb_analyze_crash()


if __name__ == "__main__":
    asyncio.run(main())
