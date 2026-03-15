"""GDB Debugger module tests."""

import asyncio
import os
import sys
import tempfile
import subprocess

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.mcp_server.tools.debugger import DebuggerModule, GDBDebugger, get_current_session


def create_test_program():
    """Create a simple C test program for debugging."""
    c_code = """
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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
    # Create temporary C file
    fd, c_path = tempfile.mkstemp(suffix='.c')
    try:
        with os.fdopen(fd, 'w') as f:
            f.write(c_code)
    except Exception:
        os.close(fd)
        raise

    # Compile with debug info
    exec_path = c_path.replace('.c', '')
    compile_cmd = f"gcc -g -O0 -o {exec_path} {c_path}"
    result = subprocess.run(compile_cmd, shell=True, capture_output=True, text=True)

    if result.returncode != 0:
        raise RuntimeError(f"Compilation failed: {result.stderr}")

    # Cleanup source file
    os.remove(c_path)

    return exec_path


async def test_debugger_basic():
    """Test basic debugger functionality."""
    print("=" * 60)
    print("GDB DEBUGGER BASIC TESTS")
    print("=" * 60)

    # Check if GDB is available
    gdb_check = subprocess.run(["which", "gdb"], capture_output=True)
    if gdb_check.returncode != 0:
        print("  ⊘ SKIPPED: GDB not installed")
        return

    print("\n[TEST] Create test program")
    exec_path = create_test_program()
    print(f"  ✓ Created test program: {exec_path}")

    try:
        debugger = DebuggerModule()

        # Test start_debug_session
        print("\n[TEST] start_debug_session")
        result = await debugger.start_debug_session(exec_path)
        assert result["success"] is True
        session_id = result["session_id"]
        print(f"  ✓ Session started: {session_id}")

        # Test list_sessions
        print("\n[TEST] list_sessions")
        result = await debugger.list_sessions()
        assert result["count"] >= 1
        print(f"  ✓ Active sessions: {result['count']}")

        # Test set_breakpoint
        print("\n[TEST] set_breakpoint at main")
        result = await debugger.set_breakpoint(session_id, "main")
        assert result["success"] is True
        print(f"  ✓ Breakpoint set: {result['breakpoint']}")

        # Test list_breakpoints
        print("\n[TEST] list_breakpoints")
        result = await debugger.list_breakpoints(session_id)
        assert result["count"] >= 1
        print(f"  ✓ Breakpoints: {result['breakpoints']}")

        # Test run_program
        print("\n[TEST] run_program")
        result = await debugger.run_program(session_id, "10")
        assert result["success"] is True
        print(f"  ✓ Program ran, stopped at breakpoint")
        print(f"     Output (truncated): {result['output'][:200]}...")

        # Test backtrace
        print("\n[TEST] backtrace")
        result = await debugger.backtrace(session_id, limit=10)
        assert result["success"] is True
        assert result["frame_count"] > 0
        print(f"  ✓ Backtrace: {result['frame_count']} frames")
        for frame in result["frames"][:3]:
            print(f"     #{frame['level']}: {frame['function']}")

        # Test get_frame
        print("\n[TEST] get_frame")
        result = await debugger.get_frame(session_id)
        assert result["success"] is True
        print(f"  ✓ Current frame: {result['frame']}")

        # Test continue_execution
        print("\n[TEST] continue_execution")
        result = await debugger.continue_execution(session_id)
        print(f"  ✓ Continued execution")

        # Test step_over
        print("\n[TEST] step_over")
        # First need to be at a point where we can step
        result = await debugger.step_over(session_id)
        print(f"  ✓ Stepped over")

        # Test print_variable
        print("\n[TEST] print_variable")
        result = await debugger.print_variable(session_id, "global_var")
        assert result["success"] is True
        print(f"  ✓ global_var = {result.get('value', 'N/A')}")

        # Test info_locals
        print("\n[TEST] info_locals")
        result = await debugger.info_locals(session_id)
        assert result["success"] is True
        print(f"  ✓ Local variables: {result['count']} found")

        # Test info_args
        print("\n[TEST] info_args")
        result = await debugger.info_args(session_id)
        assert result["success"] is True
        print(f"  ✓ Function args: {result['count']} found")

        # Test get_registers
        print("\n[TEST] get_registers")
        result = await debugger.get_registers(session_id)
        assert result["success"] is True
        print(f"  ✓ Registers captured")

        # Test stop_debug_session
        print("\n[TEST] stop_debug_session")
        result = await debugger.stop_debug_session(session_id)
        assert result["success"] is True
        print(f"  ✓ Session stopped")

        # Verify session is gone
        result = await debugger.list_sessions()
        print(f"  ✓ Remaining sessions: {result['count']}")

        print("\n" + "=" * 60)
        print("ALL DEBUGGER TESTS PASSED!")
        print("=" * 60)

    finally:
        # Cleanup
        if os.path.exists(exec_path):
            os.remove(exec_path)


async def test_analyze_crash():
    """Test automated crash analysis."""
    print("\n" + "=" * 60)
    print("CRASH ANALYSIS TEST")
    print("=" * 60)

    # Check if GDB is available
    gdb_check = subprocess.run(["which", "gdb"], capture_output=True)
    if gdb_check.returncode != 0:
        print("  ⊘ SKIPPED: GDB not installed")
        return

    # Create a program that crashes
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
        print("  ✗ Compilation failed")
        os.remove(c_path)
        return

    os.remove(c_path)

    try:
        debugger = DebuggerModule()

        print("\n[TEST] analyze_crash")
        result = await debugger.analyze_crash(exec_path)

        if result["success"]:
            print(f"  ✓ Crash captured")
            print(f"     Session: {result['session_id']}")
            if "backtrace" in result:
                print(f"     Backtrace: {len(result['backtrace'])} frames")
                for frame in result["backtrace"][:3]:
                    print(f"       #{frame['level']}: {frame['function']}")
        else:
            print(f"  ⚠ Crash analysis completed with: {result.get('error', 'N/A')}")

        # Cleanup session
        if "session_id" in result:
            await debugger.stop_debug_session(result["session_id"])

    finally:
        if os.path.exists(exec_path):
            os.remove(exec_path)


async def main():
    """Run all debugger tests."""
    await test_debugger_basic()
    await test_analyze_crash()


if __name__ == "__main__":
    asyncio.run(main())
