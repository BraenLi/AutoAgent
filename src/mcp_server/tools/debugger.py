"""GDB debugger module for C/C++ test case debugging and problem diagnosis.

This module provides a high-level interface for debugging C/C++ programs using GDB.
It supports both batch mode debugging and interactive session-based debugging.

Features:
- Debug session management (start, stop, resume)
- Breakpoint management (set, delete, list)
- Execution control (run, continue, step, next, finish)
- Stack inspection (backtrace, frame selection)
- Variable inspection (print, display, info locals/args)
- Memory examination (x command wrapper)
- Test case debugging helpers (auto-capture crash info)
"""

import asyncio
import os
import re
import shutil
import signal
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from enum import Enum

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool, logger


class DebuggerState(Enum):
    """GDB debugger state."""
    IDLE = "idle"
    RUNNING = "running"
    STOPPED = "stopped"
    TERMINATED = "terminated"


@dataclass
class Breakpoint:
    """Breakpoint information."""
    number: int
    location: str
    enabled: bool = True
    hit_count: int = 0
    condition: str | None = None

    def to_dict(self) -> dict:
        return {
            "number": self.number,
            "location": self.location,
            "enabled": self.enabled,
            "hit_count": self.hit_count,
            "condition": self.condition,
        }


@dataclass
class StackFrame:
    """Stack frame information."""
    level: int
    address: str
    function: str
    file: str | None = None
    line: int | None = None
    args: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "level": self.level,
            "address": self.address,
            "function": self.function,
            "file": self.file,
            "line": self.line,
            "args": self.args,
        }


@dataclass
class DebugSession:
    """GDB debug session state."""
    session_id: str
    executable: str
    state: DebuggerState = DebuggerState.IDLE
    process_id: int | None = None
    breakpoints: dict[int, Breakpoint] = field(default_factory=dict)
    current_frame: int = 0
    last_output: str = ""
    crash_info: dict | None = None

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "executable": self.executable,
            "state": self.state.value,
            "process_id": self.process_id,
            "breakpoint_count": len(self.breakpoints),
            "current_frame": self.current_frame,
        }


class GDBDebugger:
    """GDB debugger wrapper for programmatic control.

    This class manages GDB subprocesses and provides methods for:
    - Starting and stopping debug sessions
    - Setting and managing breakpoints
    - Controlling program execution
    - Inspecting state (stack, variables, memory)
    """

    _sessions: dict[str, DebugSession] = {}

    def __init__(self, gdb_path: str = "gdb"):
        self.gdb_path = gdb_path
        self._process: asyncio.subprocess.Process | None = None
        self._output_buffer = ""
        self._prompt_pattern = re.compile(r"\(gdb\) $")

    async def start_session(self, executable: str, session_id: str) -> DebugSession:
        """Start a new GDB debug session.

        Args:
            executable: Path to the executable to debug
            session_id: Unique session identifier

        Returns:
            DebugSession object

        Raises:
            ToolError: If GDB fails to start or executable not found
        """
        # Validate executable
        exec_path = Path(executable)
        if not exec_path.exists():
            raise ToolError(f"Executable not found: {executable}")
        if not exec_path.is_file():
            raise ToolError(f"Not a file: {executable}")

        # Check if it's an ELF binary (basic check)
        try:
            with open(exec_path, "rb") as f:
                magic = f.read(4)
                if magic != b"\x7fELF":
                    # Could be a script or other format, allow it
                    pass
        except Exception:
            pass

        # Start GDB in MI mode for better parsing
        self._process = await asyncio.create_subprocess_exec(
            self.gdb_path,
            "--interpreter=mi2",
            executable,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Wait for GDB to initialize and read the initial output
        await asyncio.sleep(0.5)

        # Read any initial output to clear the buffer
        try:
            await asyncio.wait_for(self._process.stdout.readline(), timeout=2.0)
        except asyncio.TimeoutError:
            pass

        # Create session
        session = DebugSession(
            session_id=session_id,
            executable=str(exec_path.absolute()),
        )
        self._sessions[session_id] = session

        return session

    async def stop_session(self, session_id: str) -> bool:
        """Stop a debug session.

        Args:
            session_id: Session identifier

        Returns:
            True if session was stopped
        """
        if session_id not in self._sessions:
            return False

        session = self._sessions[session_id]

        if self._process:
            try:
                self._process.stdin.write(b"-gdb-exit\n")
                await self._process.stdin.drain()
                await asyncio.wait_for(self._process.wait(), timeout=5.0)
            except Exception:
                self._process.kill()
                await self._process.wait()
            finally:
                self._process = None

        del self._sessions[session_id]
        return True

    async def send_command(self, command: str, timeout: float = 10.0) -> str:
        """Send a GDB command and get response.

        Args:
            command: GDB command to execute
            timeout: Command timeout in seconds

        Returns:
            GDB response output
        """
        if not self._process:
            raise ToolError("No active GDB session")

        # Ensure process is running
        if self._process.returncode is not None:
            raise ToolError(f"GDB process terminated unexpectedly with code: {self._process.returncode}")

        # Send command in MI format
        mi_command = f"-{command}\n"
        self._process.stdin.write(mi_command.encode())
        try:
            await self._process.stdin.drain()
        except BrokenPipeError:
            raise ToolError("Failed to send command to GDB - pipe broken")

        # Read response
        self._output_buffer = ""
        try:
            while True:
                line = await asyncio.wait_for(
                    self._process.stdout.readline(),
                    timeout=timeout
                )
                if not line:
                    break
                self._output_buffer += line.decode("utf-8", errors="replace")
                # Check for GDB prompt or MI result
                if b"(gdb)" in line or b"^done" in line or b"^error" in line or b"^running" in line:
                    break
        except asyncio.TimeoutError:
            pass

        return self._output_buffer

    async def set_breakpoint(self, location: str, condition: str | None = None) -> Breakpoint:
        """Set a breakpoint.

        Args:
            location: Breakpoint location (function, file:line, line, etc.)
            condition: Optional condition for conditional breakpoint

        Returns:
            Breakpoint object
        """
        if condition:
            cmd = f"break {location} if {condition}"
        else:
            cmd = f"break {location}"

        response = await self.send_command(cmd)

        # Parse breakpoint number from response
        bp_match = re.search(r"Breakpoint (\d+)", response)
        if bp_match:
            bp_num = int(bp_match.group(1))
        else:
            # Try MI format
            bp_match = re.search(r'bkptno="(\d+)"', response)
            if bp_match:
                bp_num = int(bp_match.group(1))
            else:
                bp_num = len(self._sessions.get("current", DebugSession("", ""))).breakpoints + 1

        bp = Breakpoint(
            number=bp_num,
            location=location,
            condition=condition,
        )

        # Store in current session
        for session in self._sessions.values():
            session.breakpoints[bp_num] = bp
            break

        return bp

    async def run(self, args: list[str] | None = None) -> str:
        """Run the program.

        Args:
            args: Optional program arguments

        Returns:
            GDB output
        """
        if args:
            cmd = "run " + " ".join(args)
        else:
            cmd = "run"
        return await self.send_command(cmd)

    async def continue_execution(self) -> str:
        """Continue program execution after stop.

        Returns:
            GDB output
        """
        return await self.send_command("continue")

    async def step_over(self, count: int = 1) -> str:
        """Step over (next) function calls.

        Args:
            count: Number of lines to step

        Returns:
            GDB output
        """
        return await self.send_command(f"next {count}")

    async def step_into(self, count: int = 1) -> str:
        """Step into (step) function calls.

        Args:
            count: Number of steps

        Returns:
            GDB output
        """
        return await self.send_command(f"step {count}")

    async def step_out(self) -> str:
        """Step out of current function (finish).

        Returns:
            GDB output
        """
        return await self.send_command("finish")

    async def backtrace(self, limit: int = 20) -> list[StackFrame]:
        """Get stack backtrace.

        Args:
            limit: Maximum frames to return

        Returns:
            List of StackFrame objects
        """
        response = await self.send_command(f"backtrace {limit}")
        frames = []

        # Parse backtrace output
        for line in response.split("\n"):
            # Format: #0  0x0000... in function () at file.c:line
            match = re.match(
                r"#(\d+)\s+(0x[0-9a-fA-F]+)\s+in\s+(\w+)\s*(?:\([^)]*\))?\s+at\s+([^:]+):(\d+)",
                line
            )
            if match:
                frames.append(StackFrame(
                    level=int(match.group(1)),
                    address=match.group(2),
                    function=match.group(3),
                    file=match.group(4),
                    line=int(match.group(5)),
                ))
            # Alternative format without location
            elif re.match(r"#(\d+)\s+(0x[0-9a-fA-F]+)\s+in\s+(\w+)", line):
                match = re.match(r"#(\d+)\s+(0x[0-9a-fA-F]+)\s+in\s+(\w+)", line)
                if match:
                    frames.append(StackFrame(
                        level=int(match.group(1)),
                        address=match.group(2),
                        function=match.group(3),
                    ))

        return frames

    async def get_current_frame(self) -> dict:
        """Get current frame info.

        Returns:
            Current frame information
        """
        response = await self.send_command("frame")
        info = {"raw": response}

        # Parse frame info
        match = re.search(r"in\s+(\w+)\s*\([^)]*\)\s+at\s+([^:]+):(\d+)", response)
        if match:
            info["function"] = match.group(1)
            info["file"] = match.group(2)
            info["line"] = int(match.group(3))

        return info

    async def print_variable(self, expression: str) -> dict:
        """Print a variable or expression.

        Args:
            expression: Variable or expression to print

        Returns:
            Variable value and type info
        """
        response = await self.send_command(f"print {expression}")

        result = {"expression": expression, "raw": response}

        # Parse print output: $1 = value
        match = re.search(r"\$(\d+)\s*=\s*(.+)", response)
        if match:
            result["value"] = match.group(2).strip()
            result["history_num"] = int(match.group(1))

        return result

    async def info_locals(self) -> dict:
        """Get local variables.

        Returns:
            Dictionary of local variables
        """
        response = await self.send_command("info locals")
        variables = {}

        for line in response.split("\n"):
            if "=" in line and not line.strip().startswith("="):
                parts = line.split("=", 1)
                if len(parts) == 2:
                    name = parts[0].strip()
                    value = parts[1].strip()
                    if name and name not in ("", " "):
                        variables[name] = value

        return variables

    async def info_args(self) -> dict:
        """Get function arguments.

        Returns:
            Dictionary of function arguments
        """
        response = await self.send_command("info args")
        args = {}

        for line in response.split("\n"):
            if "=" in line:
                parts = line.split("=", 1)
                if len(parts) == 2:
                    name = parts[0].strip()
                    value = parts[1].strip()
                    if name:
                        args[name] = value

        return args

    async def examine_memory(self, address: str, format: str = "x", count: int = 16) -> str:
        """Examine memory at address.

        Args:
            address: Memory address or expression
            format: Display format (x=hex, d=decimal, i=instruction, c=char, etc.)
            count: Number of units to display

        Returns:
            Memory dump
        """
        return await self.send_command(f"x/{count}{format} {address}")

    async def get_signal_info(self) -> dict:
        """Get information about signal that caused stop.

        Returns:
            Signal information
        """
        response = await self.send_command("info signals")
        return {"raw": response}

    async def get_registers(self) -> dict:
        """Get register values.

        Returns:
            Dictionary of register values
        """
        response = await self.send_command("info registers")
        registers = {}

        for line in response.split("\n"):
            parts = line.split()
            if len(parts) >= 2:
                reg_name = parts[0]
                if reg_name and not reg_name.startswith("="):
                    # Value might be in hex
                    value = " ".join(parts[1:])
                    registers[reg_name] = value

        return registers


# Module-level session management
_debugger = GDBDebugger()


def get_current_session(session_id: str) -> DebugSession | None:
    """Get a debug session by ID."""
    return GDBDebugger._sessions.get(session_id)


class DebuggerModule(ToolModule):
    """GDB debugger module for C/C++ test debugging.

    Provides tools for:
    - Starting/stopping debug sessions
    - Setting breakpoints
    - Controlling execution
    - Inspecting program state
    - Automated crash analysis

    GDB Check on Initialization:
    - Checks if GDB is installed during __init__
    - If not found, attempts to install it automatically
    - Tools will only be fully functional if GDB is available
    """

    _gdb_available: bool = False
    _gdb_path: str | None = None
    _gdb_install_message: str | None = None

    def __init__(self):
        """Initialize debugger module and check/install GDB."""
        # Only check/install GDB once for the class
        if DebuggerModule._gdb_path is None:  # Not yet checked
            self._check_and_install_gdb()
            # Log GDB status after checking/installing
            if DebuggerModule._gdb_available:
                logger.info(f"Debugger module: GDB available at {DebuggerModule._gdb_path}")
            else:
                logger.warning(f"Debugger module: GDB not available - {DebuggerModule._gdb_install_message}")

    def _check_and_install_gdb(self) -> None:
        """Check if GDB is installed, attempt to install if not."""
        import platform

        # First check if a custom GDB path is configured
        configured_gdb_path = self.get_option("gdb_path")
        if configured_gdb_path:
            if os.path.exists(configured_gdb_path):
                DebuggerModule._gdb_available = True
                DebuggerModule._gdb_path = configured_gdb_path
                logger.info(f"Using configured GDB path: {configured_gdb_path}")
                return
            else:
                logger.warning(f"Configured GDB path does not exist: {configured_gdb_path}")

        # Check if GDB is available in PATH
        gdb_path = shutil.which("gdb")
        if gdb_path:
            DebuggerModule._gdb_available = True
            DebuggerModule._gdb_path = gdb_path
            logger.info(f"GDB found at: {gdb_path}")
            return

        # Check common installation locations
        common_paths = [
            "/opt/homebrew/bin/gdb",  # Homebrew on macOS ARM
            "/usr/local/bin/gdb",     # Homebrew on macOS Intel
            "/usr/bin/gdb",           # System location
        ]
        for path in common_paths:
            if os.path.exists(path):
                DebuggerModule._gdb_available = True
                DebuggerModule._gdb_path = path
                logger.info(f"GDB found at: {path}")
                return

        # GDB not found - try to install
        logger.warning("GDB not found. Debugger module requires GDB.")
        logger.info("Attempting to install GDB...")

        os_name = platform.system()
        install_result = self._install_gdb(os_name)

        if install_result["success"]:
            # Verify installation
            new_gdb_path = shutil.which("gdb")
            if new_gdb_path:
                DebuggerModule._gdb_available = True
                DebuggerModule._gdb_path = new_gdb_path
                DebuggerModule._gdb_install_message = install_result["message"]
                logger.info(f"GDB installed successfully at: {new_gdb_path}")
            else:
                DebuggerModule._gdb_available = False
                DebuggerModule._gdb_install_message = (
                    f"{install_result['message']} "
                    "GDB may not be in PATH. Please restart terminal or add to PATH."
                )
                logger.warning(f"GDB installation completed but not found in PATH: {install_result['message']}")
        else:
            DebuggerModule._gdb_available = False
            DebuggerModule._gdb_install_message = install_result["message"]
            logger.error(f"GDB installation failed: {install_result['message']}")

    def _install_gdb(self, os_name: str) -> dict[str, Any]:
        """Install GDB using the system package manager.

        Args:
            os_name: Operating system name (Darwin, Linux, etc.)

        Returns:
            Dictionary with success status and message
        """
        # Detect package manager
        if os_name == "Darwin":
            # macOS
            if shutil.which("brew"):
                cmd = ["brew", "install", "gdb"]
                note = (
                    "GDB installed via Homebrew. "
                    "IMPORTANT: On macOS, GDB requires code signing to debug processes. "
                    "Follow instructions at: https://sourceware.org/gdb/wiki/PermissionsDarwin\n"
                    "Alternatively, use lldb (pre-installed on macOS)."
                )
            else:
                return {
                    "success": False,
                    "message": (
                        "No Homebrew found. On macOS, install Homebrew first:\n"
                        "  /bin/bash -c \"$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)\"\n"
                        "Then run: brew install gdb"
                    ),
                }
        elif shutil.which("apt-get"):
            cmd = ["sudo", "apt-get", "install", "-y", "gdb"]
            note = "GDB installed successfully"
        elif shutil.which("dnf"):
            cmd = ["sudo", "dnf", "install", "-y", "gdb"]
            note = "GDB installed successfully"
        elif shutil.which("yum"):
            cmd = ["sudo", "yum", "install", "-y", "gdb"]
            note = "GDB installed successfully"
        elif shutil.which("pacman"):
            cmd = ["sudo", "pacman", "-S", "--noconfirm", "gdb"]
            note = "GDB installed successfully"
        else:
            return {
                "success": False,
                "message": "No supported package manager found. Please install GDB manually.",
            }

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if result.returncode != 0:
                return {"success": False, "message": f"GDB installation failed: {result.stderr}"}
            return {"success": True, "message": note}
        except subprocess.TimeoutExpired:
            return {"success": False, "message": "GDB installation timed out after 5 minutes"}
        except Exception as e:
            return {"success": False, "message": f"GDB installation failed: {e}"}

    @property
    def category(self) -> str:
        return "debugger"

    def is_gdb_available(self) -> bool:
        """Check if GDB is available."""
        return DebuggerModule._gdb_available

    def get_gdb_info(self) -> dict[str, Any]:
        """Get GDB information."""
        return {
            "available": DebuggerModule._gdb_available,
            "path": DebuggerModule._gdb_path,
            "message": DebuggerModule._gdb_install_message,
        }

    def register_tools(self) -> list[ToolDefinition]:
        """Register all debugger tools."""
        tools = [
            # Session Management
            create_tool(
                name="start_debug_session",
                description="Start a new GDB debug session for an executable. Initializes GDB and loads the program for debugging.",
                input_schema=json_schema(
                    executable={"type": "string", "description": "Path to the executable to debug", "required": True},
                    session_id={"type": "string", "description": "Unique session ID (auto-generated if not provided)"},
                ),
                handler=self.start_debug_session,
            ),
            create_tool(
                name="stop_debug_session",
                description="Stop and cleanup a GDB debug session. Terminates GDB and releases resources.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID to stop", "required": True},
                ),
                handler=self.stop_debug_session,
            ),
            create_tool(
                name="list_sessions",
                description="List all active debug sessions.",
                input_schema=json_schema(),
                handler=self.list_sessions,
            ),

            # Breakpoint Management
            create_tool(
                name="set_breakpoint",
                description="Set a breakpoint at a function, line, or file:line location. Supports conditional breakpoints.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    location={"type": "string", "description": "Breakpoint location (function, file:line, line number)", "required": True},
                    condition={"type": "string", "description": "Optional condition for conditional breakpoint"},
                ),
                handler=self.set_breakpoint,
            ),
            create_tool(
                name="delete_breakpoint",
                description="Delete a breakpoint by number.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    breakpoint_number={"type": "integer", "description": "Breakpoint number to delete", "required": True},
                ),
                handler=self.delete_breakpoint,
            ),
            create_tool(
                name="list_breakpoints",
                description="List all breakpoints in the session.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.list_breakpoints,
            ),

            # Execution Control
            create_tool(
                name="run_program",
                description="Run the program from the beginning. Clears previous execution state.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    args={"type": "string", "description": "Optional program arguments"},
                ),
                handler=self.run_program,
            ),
            create_tool(
                name="continue_execution",
                description="Continue program execution after a stop (breakpoint, signal, etc.).",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.continue_execution,
            ),
            create_tool(
                name="step_over",
                description="Step over to the next source line (does not enter functions).",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    count={"type": "integer", "description": "Number of lines to step (default: 1)"},
                ),
                handler=self.step_over,
            ),
            create_tool(
                name="step_into",
                description="Step into the next source line (enters functions).",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    count={"type": "integer", "description": "Number of steps (default: 1)"},
                ),
                handler=self.step_into,
            ),
            create_tool(
                name="step_out",
                description="Step out of the current function (runs until return).",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.step_out,
            ),

            # State Inspection
            create_tool(
                name="backtrace",
                description="Get the stack backtrace showing all active stack frames.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    limit={"type": "integer", "description": "Maximum frames to return (default: 20)"},
                ),
                handler=self.backtrace,
            ),
            create_tool(
                name="get_frame",
                description="Get detailed information about the current stack frame.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.get_frame,
            ),
            create_tool(
                name="print_variable",
                description="Print the value of a variable or expression.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    expression={"type": "string", "description": "Variable or expression to evaluate"},
                ),
                handler=self.print_variable,
            ),
            create_tool(
                name="info_locals",
                description="Get all local variables in the current frame.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.info_locals,
            ),
            create_tool(
                name="info_args",
                description="Get function arguments in the current frame.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.info_args,
            ),
            create_tool(
                name="examine_memory",
                description="Examine memory at a given address. Supports hex, decimal, instruction, and char formats.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                    address={"type": "string", "description": "Memory address or expression (e.g., '0x7fff5fbff8c0', '&var')"},
                    format={"type": "string", "description": "Display format: x=hex, d=decimal, i=instruction, c=char (default: x)"},
                    count={"type": "integer", "description": "Number of units to display (default: 16)"},
                ),
                handler=self.examine_memory,
            ),
            create_tool(
                name="get_registers",
                description="Get CPU register values.",
                input_schema=json_schema(
                    session_id={"type": "string", "description": "Session ID", "required": True},
                ),
                handler=self.get_registers,
            ),

            # Automated Debugging
            create_tool(
                name="analyze_crash",
                description="Automated crash analysis. Runs the program and captures crash information including backtrace, registers, and signal info when it crashes.",
                input_schema=json_schema(
                    executable={"type": "string", "description": "Path to the executable", "required": True},
                    args={"type": "string", "description": "Optional program arguments"},
                ),
                handler=self.analyze_crash,
            ),
            create_tool(
                name="debug_test",
                description="Debug a test case with automatic breakpoint at failure. Runs the test and stops at the point of failure for inspection.",
                input_schema=json_schema(
                    executable={"type": "string", "description": "Path to the test executable", "required": True},
                    test_name={"type": "string", "description": "Optional test name filter"},
                    args={"type": "string", "description": "Optional test arguments"},
                ),
                handler=self.debug_test,
            ),
            # GDB Status Tool
            create_tool(
                name="gdb_status",
                description="Check GDB availability and installation status. Returns whether GDB is installed, its path, and installation instructions if needed.",
                input_schema=json_schema(),
                handler=self.gdb_status,
            ),
        ]

        return tools

    async def start_debug_session(self, executable: str, session_id: str | None = None) -> dict[str, Any]:
        """Start a new GDB debug session.

        Args:
            executable: Path to executable
            session_id: Optional session ID

        Returns:
            Session information
        """
        import uuid

        if not session_id:
            session_id = str(uuid.uuid4())[:8]

        debugger = GDBDebugger()
        session = await debugger.start_session(executable, session_id)

        return {
            "success": True,
            "session_id": session.session_id,
            "executable": session.executable,
            "state": session.state.value,
        }

    async def stop_debug_session(self, session_id: str) -> dict[str, Any]:
        """Stop a debug session."""
        debugger = GDBDebugger()
        result = await debugger.stop_session(session_id)

        return {
            "success": result,
            "session_id": session_id,
        }

    async def list_sessions(self) -> dict[str, Any]:
        """List all active debug sessions."""
        sessions = []
        for session in GDBDebugger._sessions.values():
            sessions.append(session.to_dict())

        return {
            "success": True,
            "sessions": sessions,
            "count": len(sessions),
        }

    async def set_breakpoint(
        self,
        session_id: str,
        location: str,
        condition: str | None = None,
    ) -> dict[str, Any]:
        """Set a breakpoint."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        bp = await debugger.set_breakpoint(location, condition)

        return {
            "success": True,
            "breakpoint": bp.to_dict(),
        }

    async def delete_breakpoint(self, session_id: str, breakpoint_number: int) -> dict[str, Any]:
        """Delete a breakpoint."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        if breakpoint_number not in session.breakpoints:
            raise ToolError(f"Breakpoint {breakpoint_number} not found")

        del session.breakpoints[breakpoint_number]

        return {
            "success": True,
            "deleted": breakpoint_number,
        }

    async def list_breakpoints(self, session_id: str) -> dict[str, Any]:
        """List all breakpoints."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        breakpoints = [bp.to_dict() for bp in session.breakpoints.values()]

        return {
            "success": True,
            "breakpoints": breakpoints,
            "count": len(breakpoints),
        }

    async def run_program(self, session_id: str, args: str | None = None) -> dict[str, Any]:
        """Run the program."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        args_list = args.split() if args else None
        output = await debugger.run(args_list)
        session.last_output = output

        return {
            "success": True,
            "output": output,
            "state": session.state.value,
        }

    async def continue_execution(self, session_id: str) -> dict[str, Any]:
        """Continue program execution."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        output = await debugger.continue_execution()
        session.last_output = output

        return {
            "success": True,
            "output": output,
            "state": session.state.value,
        }

    async def step_over(self, session_id: str, count: int = 1) -> dict[str, Any]:
        """Step over."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        output = await debugger.step_over(count)
        session.last_output = output

        return {
            "success": True,
            "output": output,
        }

    async def step_into(self, session_id: str, count: int = 1) -> dict[str, Any]:
        """Step into."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        output = await debugger.step_into(count)
        session.last_output = output

        return {
            "success": True,
            "output": output,
        }

    async def step_out(self, session_id: str) -> dict[str, Any]:
        """Step out."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        output = await debugger.step_out()
        session.last_output = output

        return {
            "success": True,
            "output": output,
        }

    async def backtrace(self, session_id: str, limit: int = 20) -> dict[str, Any]:
        """Get stack backtrace."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        frames = await debugger.backtrace(limit)

        return {
            "success": True,
            "frames": [f.to_dict() for f in frames],
            "frame_count": len(frames),
        }

    async def get_frame(self, session_id: str) -> dict[str, Any]:
        """Get current frame info."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        frame_info = await debugger.get_current_frame()

        return {
            "success": True,
            "frame": frame_info,
        }

    async def print_variable(self, session_id: str, expression: str) -> dict[str, Any]:
        """Print a variable."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        result = await debugger.print_variable(expression)

        return {
            "success": True,
            "expression": expression,
            "value": result.get("value", ""),
            "raw": result.get("raw", ""),
        }

    async def info_locals(self, session_id: str) -> dict[str, Any]:
        """Get local variables."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        variables = await debugger.info_locals()

        return {
            "success": True,
            "variables": variables,
            "count": len(variables),
        }

    async def info_args(self, session_id: str) -> dict[str, Any]:
        """Get function arguments."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        args = await debugger.info_args()

        return {
            "success": True,
            "args": args,
            "count": len(args),
        }

    async def examine_memory(
        self,
        session_id: str,
        address: str,
        format: str = "x",
        count: int = 16,
    ) -> dict[str, Any]:
        """Examine memory."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        memory = await debugger.examine_memory(address, format, count)

        return {
            "success": True,
            "address": address,
            "memory": memory,
        }

    async def get_registers(self, session_id: str) -> dict[str, Any]:
        """Get registers."""
        session = get_current_session(session_id)
        if not session:
            raise ToolError(f"Session not found: {session_id}")

        debugger = GDBDebugger()
        registers = await debugger.get_registers()

        return {
            "success": True,
            "registers": registers,
        }

    async def analyze_crash(self, executable: str, args: str | None = None) -> dict[str, Any]:
        """Automated crash analysis.

        This tool runs the program under GDB and automatically captures
        crash information including backtrace, registers, and signal info.
        """
        import uuid

        session_id = str(uuid.uuid4())[:8]
        debugger = GDBDebugger()

        try:
            # Start session
            session = await debugger.start_session(executable, session_id)

            # Set catch for signals
            await debugger.send_command("catch signal")

            # Run program
            args_list = args.split() if args else None
            run_output = await debugger.run(args_list)

            # Get crash info
            backtrace = await debugger.backtrace(20)
            registers = await debugger.get_registers()
            frame_info = await debugger.get_current_frame()
            args_info = await debugger.info_args()
            locals_info = await debugger.info_locals()

            return {
                "success": True,
                "session_id": session_id,
                "executable": executable,
                "run_output": run_output,
                "backtrace": [f.to_dict() for f in backtrace],
                "registers": registers,
                "current_frame": frame_info,
                "function_args": args_info,
                "local_variables": locals_info,
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
            }

    async def debug_test(
        self,
        executable: str,
        test_name: str | None = None,
        args: str | None = None,
    ) -> dict[str, Any]:
        """Debug a test case.

        Runs the test under GDB with automatic breakpoints at common failure points.
        """
        import uuid

        session_id = str(uuid.uuid4())[:8]
        debugger = GDBDebugger()

        try:
            # Start session
            session = await debugger.start_session(executable, session_id)

            # Set common breakpoints
            await debugger.set_breakpoint("main")
            await debugger.set_breakpoint("__cxa_throw")  # C++ exceptions
            await debugger.set_breakpoint("abort")
            await debugger.set_breakpoint("assert_fail")

            # Build test args
            test_args = []
            if test_name:
                test_args.append(f"--gtest_filter={test_name}")
            if args:
                test_args.extend(args.split())

            # Run test
            run_output = await debugger.run(test_args if test_args else None)

            # Get state
            backtrace = await debugger.backtrace(20)
            frame_info = await debugger.get_current_frame()

            return {
                "success": True,
                "session_id": session_id,
                "executable": executable,
                "test_name": test_name,
                "run_output": run_output,
                "backtrace": [f.to_dict() for f in backtrace],
                "current_frame": frame_info,
                "stopped": len(backtrace) > 0,
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
            }

    async def gdb_status(self) -> dict[str, Any]:
        """Check GDB availability and installation status.

        Returns:
            Dictionary with GDB status information
        """
        return {
            "success": True,
            "gdb_available": DebuggerModule._gdb_available,
            "gdb_path": DebuggerModule._gdb_path,
            "message": DebuggerModule._gdb_install_message,
            "tools_note": (
                "All debugger tools are functional." if DebuggerModule._gdb_available
                else "Debugger tools will fail without GDB. Install GDB first."
            ),
        }

    async def shutdown(self) -> None:
        """Shutdown all debug sessions."""
        debugger = GDBDebugger()
        for session_id in list(GDBDebugger._sessions.keys()):
            await debugger.stop_session(session_id)
