"""LLDB Debugger module for C/C++ test case debugging on macOS.

This module provides a high-level interface for debugging C/C++ programs using LLDB.
LLDB is the native debugger on macOS and doesn't require special codesigning.

Features:
- Debug session management (start, stop, resume)
- Breakpoint management (set, delete, list)
- Execution control (run, continue, step, next, finish)
- Stack inspection (backtrace, frame selection)
- Variable inspection (print, frame variable)
- Test case debugging helpers (auto-capture crash info)
"""

import asyncio
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from enum import Enum

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool, logger


class DebuggerState(Enum):
    """LLDB debugger state."""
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
    """LLDB debug session state."""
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


class LLDBDebugger:
    """LLDB debugger wrapper for programmatic control.

    This class manages LLDB subprocesses and provides methods for:
    - Starting and stopping debug sessions
    - Setting and managing breakpoints
    - Controlling program execution
    - Inspecting state (stack, variables, memory)
    """

    _sessions: dict[str, DebugSession] = {}

    def __init__(self, lldb_path: str = "lldb"):
        self.lldb_path = lldb_path
        self._process: asyncio.subprocess.Process | None = None
        self._output_buffer = ""
        self._prompt_pattern = re.compile(r"\(lldb\) ")

    async def start_session(self, executable: str, session_id: str) -> DebugSession:
        """Start a new LLDB debug session.

        Args:
            executable: Path to the executable to debug
            session_id: Unique session identifier

        Returns:
            DebugSession object

        Raises:
            ToolError: If LLDB fails to start or executable not found
        """
        exec_path = Path(executable)
        if not exec_path.exists():
            raise ToolError(f"Executable not found: {executable}")
        if not exec_path.is_file():
            raise ToolError(f"Not a file: {executable}")

        # Start LLDB
        self._process = await asyncio.create_subprocess_exec(
            self.lldb_path,
            executable,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

        # Wait for LLDB to initialize
        await asyncio.sleep(0.5)

        # Read initial output
        try:
            await asyncio.wait_for(self._process.stdout.readline(), timeout=2.0)
        except asyncio.TimeoutError:
            pass

        # Create session
        session = DebugSession(
            session_id=session_id,
            executable=str(exec_path.absolute()),
            state=DebuggerState.IDLE,
        )
        self._sessions[session_id] = session

        return session

    async def stop_session(self, session_id: str) -> bool:
        """Stop a debug session."""
        if session_id not in self._sessions:
            return False

        session = self._sessions[session_id]

        if self._process:
            try:
                self._process.stdin.write(b"quit\n")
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
        """Send an LLDB command and get response."""
        if not self._process:
            raise ToolError("No active LLDB session")

        if self._process.returncode is not None:
            raise ToolError(f"LLDB process terminated with code: {self._process.returncode}")

        self._process.stdin.write(f"{command}\n".encode())
        try:
            await self._process.stdin.drain()
        except BrokenPipeError:
            raise ToolError("Failed to send command - pipe broken")

        # Read response until prompt
        self._output_buffer = ""
        try:
            while True:
                line = await asyncio.wait_for(
                    self._process.stdout.readline(),
                    timeout=timeout
                )
                if not line:
                    break
                decoded = line.decode("utf-8", errors="replace")
                self._output_buffer += decoded
                if "(lldb)" in decoded:
                    break
        except asyncio.TimeoutError:
            pass

        return self._output_buffer

    async def set_breakpoint(self, location: str, condition: str | None = None) -> Breakpoint:
        """Set a breakpoint."""
        if condition:
            cmd = f"breakpoint set -n {location} -c '{condition}'"
        else:
            cmd = f"breakpoint set -n {location}"

        response = await self.send_command(cmd)

        # Parse response for breakpoint number
        match = re.search(r"breakpoint set at: (0x[0-9a-fA-F]+)", response)
        bp_match = re.search(r"Breakpoint \d+:", response)

        bp_num = len([bp for bp in self._output_buffer.split("\n") if "Breakpoint " in bp and ":" in bp])
        if bp_num == 0:
            bp_num = 1

        bp = Breakpoint(number=bp_num, location=location)
        return bp

    async def delete_breakpoint(self, bp_number: int) -> bool:
        """Delete a breakpoint."""
        cmd = f"breakpoint delete {bp_number}"
        await self.send_command(cmd)
        return True

    async def list_breakpoints(self) -> list[Breakpoint]:
        """List all breakpoints."""
        cmd = "breakpoint list"
        response = await self.send_command(cmd)

        breakpoints = []
        for line in response.split("\n"):
            if "Breakpoint " in line and ":" in line:
                match = re.search(r"Breakpoint (\d+):", line)
                if match:
                    bp_num = int(match.group(1))
                    enabled = "enabled" in line.lower()
                    breakpoints.append(Breakpoint(number=bp_num, location="", enabled=enabled))

        return breakpoints

    async def run_program(self, args: str = "") -> dict:
        """Run the program."""
        cmd = f"process launch -- {args}" if args else "process launch"
        response = await self.send_command(cmd, timeout=30.0)

        # Check if stopped at breakpoint
        stopped = "stopped" in response.lower() or "breakpoint" in response.lower()

        return {
            "success": True,
            "output": response,
            "stopped_at_breakpoint": stopped,
        }

    async def continue_execution(self) -> dict:
        """Continue execution."""
        cmd = "process continue"
        response = await self.send_command(cmd, timeout=30.0)
        return {"success": True, "output": response}

    async def step_over(self) -> dict:
        """Step over (next line)."""
        cmd = "thread step-over"
        response = await self.send_command(cmd)
        return {"success": True, "output": response}

    async def step_into(self) -> dict:
        """Step into."""
        cmd = "thread step-in"
        response = await self.send_command(cmd)
        return {"success": True, "output": response}

    async def step_out(self) -> dict:
        """Step out."""
        cmd = "thread step-out"
        response = await self.send_command(cmd)
        return {"success": True, "output": response}

    async def backtrace(self, limit: int = 20) -> list[StackFrame]:
        """Get stack backtrace."""
        cmd = f"thread backtrace {limit}"
        response = await self.send_command(cmd)

        frames = []
        # Parse LLDB backtrace format
        for line in response.split("\n"):
            # Format: * thread #1: frame #0: 0x0000000100000f4c test`main + 4 at test.c:5:5
            match = re.search(r"frame #(\d+): (0x[0-9a-fA-F]+) (?:`(\w+))?.*(?:at ([^:]+):(\d+))?", line)
            if match:
                frames.append(StackFrame(
                    level=int(match.group(1)),
                    address=match.group(2),
                    function=match.group(3) or "<unknown>",
                    file=match.group(4) if match.group(4) else None,
                    line=int(match.group(5)) if match.group(5) else None,
                ))

        return frames

    async def get_frame(self) -> dict:
        """Get current frame info."""
        frames = await self.backtrace(1)
        if frames:
            return {"success": True, "frame": frames[0].to_dict()}
        return {"success": False, "error": "No frames available"}

    async def print_variable(self, expr: str) -> dict:
        """Print variable or expression."""
        cmd = f"print {expr}"
        response = await self.send_command(cmd)
        # Parse: $0 = 42
        match = re.search(r"\$\d+ = (.+)", response)
        value = match.group(1) if match else response
        return {"success": True, "value": value.strip()}

    async def info_locals(self) -> dict:
        """Get local variables."""
        cmd = "frame variable"
        response = await self.send_command(cmd)

        variables = []
        for line in response.split("\n"):
            if "=" in line and "(lldb)" not in line:
                parts = line.split("=", 1)
                if len(parts) == 2:
                    variables.append({"name": parts[0].strip(), "value": parts[1].strip()})

        return {"success": True, "variables": variables, "count": len(variables)}

    async def info_args(self) -> dict:
        """Get function arguments."""
        cmd = "frame info --args"
        response = await self.send_command(cmd)
        return {"success": True, "output": response}

    async def examine_memory(self, address: str, format: str = "x", count: int = 16) -> dict:
        """Examine memory."""
        # LLDB: memory read
        cmd = f"memory read -s 1 -f {format} -c {count} {address}"
        response = await self.send_command(cmd)
        return {"success": True, "output": response}

    async def get_registers(self) -> dict:
        """Get CPU registers."""
        cmd = "register read"
        response = await self.send_command(cmd)

        registers = {}
        for line in response.split("\n"):
            if "=" in line:
                parts = line.split("=", 1)
                if len(parts) == 2:
                    name = parts[0].strip()
                    value = parts[1].strip()
                    registers[name] = value

        return {"success": True, "registers": registers}


class LLDBDebuggerModule(ToolModule):
    """LLDB debugger module for macOS C/C++ debugging.

    Provides tools for:
    - Starting/stopping debug sessions
    - Setting breakpoints
    - Controlling execution
    - Inspecting program state
    - Automated crash analysis
    """

    _lldb_available: bool = False
    _lldb_path: str | None = None
    _debuggers: dict[str, LLDBDebugger] = {}  # Store debugger instances per session

    @property
    def category(self) -> str:
        """Return the category name for this tool module."""
        return "lldb_debugger"

    def __init__(self):
        """Initialize debugger module and check for LLDB."""
        if LLDBDebuggerModule._lldb_path is None:
            self._check_lldb()

    def _check_lldb(self) -> None:
        """Check if LLDB is available."""
        # First check if a custom LLDB path is configured
        configured_lldb_path = self.get_option("lldb_path")
        if configured_lldb_path:
            if os.path.exists(configured_lldb_path):
                LLDBDebuggerModule._lldb_available = True
                LLDBDebuggerModule._lldb_path = configured_lldb_path
                logger.info(f"Using configured LLDB path: {configured_lldb_path}")
                return
            else:
                logger.warning(f"Configured LLDB path does not exist: {configured_lldb_path}")

        lldb_path = shutil.which("lldb")
        if lldb_path:
            LLDBDebuggerModule._lldb_available = True
            LLDBDebuggerModule._lldb_path = lldb_path
            logger.info(f"LLDB found at: {lldb_path}")
        else:
            LLDBDebuggerModule._lldb_available = False
            logger.warning("LLDB not found")

    def is_enabled(self, config) -> bool:
        """Check if module is enabled."""
        return "debugger" in config.enabled_modules or "lldb_debugger" in config.enabled_modules

    def register_tools(self) -> list[ToolDefinition]:
        """Register LLDB debugging tools."""
        tools = [
            create_tool(
                name="start_lldb_session",
                description="Start a new LLDB debug session for an executable",
                input_schema={
                    "type": "object",
                    "properties": {
                        "executable": {
                            "type": "string",
                            "description": "Path to the executable to debug (must be compiled with -g)"
                        },
                        "session_id": {
                            "type": "string",
                            "description": "Unique session identifier (auto-generated if not provided)"
                        }
                    },
                    "required": ["executable"]
                },
                handler=lambda executable, session_id=None: self._start_session(executable, session_id)
            ),
            create_tool(
                name="stop_lldb_session",
                description="Stop an LLDB debug session",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._stop_session(session_id)
            ),
            create_tool(
                name="list_lldb_sessions",
                description="List active LLDB debug sessions",
                input_schema={"type": "object", "properties": {}},
                handler=lambda: self._list_sessions()
            ),
            create_tool(
                name="lldb_set_breakpoint",
                description="Set a breakpoint at a function or location",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"},
                        "location": {"type": "string", "description": "Function name, file:line, or address"},
                        "condition": {"type": "string", "description": "Optional condition"}
                    },
                    "required": ["session_id", "location"]
                },
                handler=lambda session_id, location, condition=None: self._set_breakpoint(session_id, location, condition)
            ),
            create_tool(
                name="lldb_delete_breakpoint",
                description="Delete a breakpoint by number",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"},
                        "breakpoint_number": {"type": "integer", "description": "Breakpoint number"}
                    },
                    "required": ["session_id", "breakpoint_number"]
                },
                handler=lambda session_id, breakpoint_number: self._delete_breakpoint(session_id, breakpoint_number)
            ),
            create_tool(
                name="lldb_list_breakpoints",
                description="List all breakpoints in a session",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._list_breakpoints(session_id)
            ),
            create_tool(
                name="lldb_run",
                description="Run the debugged program",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"},
                        "arguments": {"type": "string", "description": "Command line arguments"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id, arguments="": self._run(session_id, arguments)
            ),
            create_tool(
                name="lldb_continue",
                description="Continue execution after a stop",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._continue(session_id)
            ),
            create_tool(
                name="lldb_step_over",
                description="Step over (execute next line without entering functions)",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._step_over(session_id)
            ),
            create_tool(
                name="lldb_step_into",
                description="Step into (enter function calls)",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._step_into(session_id)
            ),
            create_tool(
                name="lldb_step_out",
                description="Step out (finish current function)",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._step_out(session_id)
            ),
            create_tool(
                name="lldb_backtrace",
                description="Get stack backtrace",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"},
                        "limit": {"type": "integer", "description": "Maximum frames to return", "default": 20}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id, limit=20: self._backtrace(session_id, limit)
            ),
            create_tool(
                name="lldb_frame",
                description="Get current stack frame info",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._frame(session_id)
            ),
            create_tool(
                name="lldb_print",
                description="Print a variable or expression",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"},
                        "expression": {"type": "string", "description": "Variable or expression to print"}
                    },
                    "required": ["session_id", "expression"]
                },
                handler=lambda session_id, expression: self._print(session_id, expression)
            ),
            create_tool(
                name="lldb_locals",
                description="Get local variables in current frame",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._locals(session_id)
            ),
            create_tool(
                name="lldb_args",
                description="Get function arguments in current frame",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._args(session_id)
            ),
            create_tool(
                name="lldb_memory",
                description="Examine memory at an address",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"},
                        "address": {"type": "string", "description": "Memory address (hex)"},
                        "format": {"type": "string", "description": "Format: x(hex), d(decimal), c(char), i(instruction)", "default": "x"},
                        "count": {"type": "integer", "description": "Number of units", "default": 16}
                    },
                    "required": ["session_id", "address"]
                },
                handler=lambda session_id, address, format="x", count=16: self._memory(session_id, address, format, count)
            ),
            create_tool(
                name="lldb_registers",
                description="Get CPU register values",
                input_schema={
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string", "description": "Session identifier"}
                    },
                    "required": ["session_id"]
                },
                handler=lambda session_id: self._registers(session_id)
            ),
            create_tool(
                name="lldb_analyze_crash",
                description="Analyze a crash by running the program and capturing backtrace",
                input_schema={
                    "type": "object",
                    "properties": {
                        "executable": {"type": "string", "description": "Path to the executable"},
                        "arguments": {"type": "string", "description": "Command line arguments"}
                    },
                    "required": ["executable"]
                },
                handler=lambda executable, arguments="": self._analyze_crash(executable, arguments)
            ),
            create_tool(
                name="lldb_status",
                description="Check LLDB availability and status",
                input_schema={"type": "object", "properties": {}},
                handler=lambda: self._status()
            ),
        ]
        return tools

    # Handler methods
    async def _start_session(self, executable: str, session_id: str = None) -> dict:
        import uuid
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        session_id = session_id or str(uuid.uuid4())[:8]
        debugger = LLDBDebugger(LLDBDebuggerModule._lldb_path)
        try:
            session = await debugger.start_session(executable, session_id)
            # Store debugger instance for this session
            LLDBDebuggerModule._debuggers[session_id] = debugger
            LLDBDebugger._sessions[session_id] = session
            return {"success": True, "session_id": session_id, "executable": executable}
        except ToolError as e:
            return {"success": False, "error": str(e)}

    async def _stop_session(self, session_id: str) -> dict:
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        if session_id in LLDBDebuggerModule._debuggers:
            debugger = LLDBDebuggerModule._debuggers[session_id]
            result = await debugger.stop_session(session_id)
            del LLDBDebuggerModule._debuggers[session_id]
        else:
            result = False
        return {"success": result}

    async def _list_sessions(self) -> dict:
        sessions = list(LLDBDebugger._sessions.keys())
        return {"count": len(sessions), "sessions": sessions}

    async def _get_debugger(self, session_id: str):
        """Get debugger instance for a session."""
        if session_id not in LLDBDebuggerModule._debuggers:
            return None
        return LLDBDebuggerModule._debuggers[session_id]

    async def _set_breakpoint(self, session_id: str, location: str, condition: str = None) -> dict:
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        try:
            bp = await debugger.set_breakpoint(location, condition)
            return {"success": True, "breakpoint": bp.to_dict()}
        except ToolError as e:
            return {"success": False, "error": str(e)}

    async def _delete_breakpoint(self, session_id: str, breakpoint_number: int) -> dict:
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        result = await debugger.delete_breakpoint(breakpoint_number)
        return {"success": result}

    async def _list_breakpoints(self, session_id: str) -> dict:
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        bps = await debugger.list_breakpoints()
        return {"count": len(bps), "breakpoints": [bp.to_dict() for bp in bps]}

    async def _run(self, session_id: str, arguments: str = "") -> dict:
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        result = await debugger.run_program(arguments)
        return result

    async def _continue(self, session_id: str) -> dict:
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        result = await debugger.continue_execution()
        return result

    async def _step_over(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        result = await debugger.step_over()
        return result

    async def _step_into(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        result = await debugger.step_into()
        return result

    async def _step_out(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        result = await debugger.step_out()
        return result

    async def _backtrace(self, session_id: str, limit: int = 20) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        frames = await debugger.backtrace(limit)
        return {"success": True, "frame_count": len(frames), "frames": [f.to_dict() for f in frames]}

    async def _frame(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        return await debugger.get_frame()

    async def _print(self, session_id: str, expression: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        return await debugger.print_variable(expression)

    async def _locals(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        return await debugger.info_locals()

    async def _args(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        return await debugger.info_args()

    async def _memory(self, session_id: str, address: str, format: str, count: int) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        return await debugger.examine_memory(address, format, count)

    async def _registers(self, session_id: str) -> dict:
        debugger = await self._get_debugger(session_id)
        if not debugger:
            return {"success": False, "error": "Session not found"}
        return await debugger.get_registers()

    async def _analyze_crash(self, executable: str, arguments: str = "") -> dict:
        """Analyze a crash by running the program."""
        import uuid
        if not LLDBDebuggerModule._lldb_available:
            return {"success": False, "error": "LLDB not available"}

        session_id = str(uuid.uuid4())[:8]
        debugger = LLDBDebugger(LLDBDebuggerModule._lldb_path)

        try:
            await debugger.start_session(executable, session_id)

            # Run the program
            run_result = await debugger.run_program(arguments)

            # Get backtrace
            bt_result = await debugger.backtrace(20)

            # Get registers
            reg_result = await debugger.get_registers()

            return {
                "success": True,
                "session_id": session_id,
                "backtrace": [f.to_dict() for f in bt_result],
                "registers": reg_result.get("registers", {}),
                "output": run_result.get("output", ""),
            }
        except ToolError as e:
            return {"success": False, "error": str(e)}
        finally:
            await debugger.stop_session(session_id)

    async def _status(self) -> dict:
        """Return LLDB status."""
        return {
            "available": LLDBDebuggerModule._lldb_available,
            "path": LLDBDebuggerModule._lldb_path,
            "message": "LLDB is the native debugger for macOS. No installation required." if LLDBDebuggerModule._lldb_available else "LLDB not found"
        }


# Export for compatibility
DebuggerModule = LLDBDebuggerModule
