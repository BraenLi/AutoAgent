"""Shell command execution tools."""

import os
import asyncio
from pathlib import Path
from typing import Any

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool


class ShellModule(ToolModule):
    """Shell command execution module.

    Provides:
    - bash: Run shell commands with safety checks
    """

    @property
    def category(self) -> str:
        return "shell"

    def register_tools(self) -> list[ToolDefinition]:
        """Register all shell tools."""
        return [
            create_tool(
                name="bash",
                description="Run a shell command with safety checks. Use for git, testing, building, and other CLI operations.",
                input_schema=json_schema(
                    command={"type": "string", "description": "Shell command to execute", "required": True},
                    cwd={"type": "string", "description": "Working directory (default: project root)"},
                    timeout={"type": "integer", "description": "Timeout in seconds (default: 60)"},
                ),
                handler=self.bash,
            ),
        ]

    async def bash(
        self,
        command: str,
        cwd: str | None = None,
        timeout: int | None = None,
    ) -> dict[str, Any]:
        """Run a shell command.

        Args:
            command: Shell command to execute
            cwd: Working directory (default: project root)
            timeout: Timeout in seconds (default: 60, or from config)

        Returns:
            Dictionary with command result including stdout, stderr, and return code

        Examples:
            # Git operations
            bash("git status")
            bash("git add .")
            bash("git commit -m 'fix: bug'")
            bash("git diff HEAD~1")
            bash("git log --oneline -5")

            # Testing
            bash("pytest tests/ -v")
            bash("npm test")
            bash("cargo test")

            # Building
            bash("npm run build")
            bash("cargo build --release")
            bash("python -m build")
            bash("make")

            # File operations
            bash("ls -la")
            bash("find . -name '*.py'")
            bash("grep -rn 'pattern' src/")
            bash("cat file.txt")
            bash("head -20 file.txt")

            # Process management
            bash("ps aux | grep python")
            bash("kill <pid>")
        """
        # Get default timeout from configuration
        if timeout is None:
            timeout = int(self.get_option("default_timeout", "60"))

        # Determine working directory
        project_root = os.environ.get("MCP_PROJECT_ROOT", os.getcwd())
        if cwd:
            work_dir = Path(cwd)
            if not work_dir.is_absolute():
                work_dir = Path(project_root) / cwd
        else:
            work_dir = Path(project_root)

        # Validate path is within project root
        try:
            resolved = work_dir.resolve()
            root_resolved = Path(project_root).resolve()
            if not str(resolved).startswith(str(root_resolved)):
                raise ToolError(
                    f"Access denied: '{cwd}' is outside project root",
                    {"security_violation": True}
                )
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        # Safety checks for dangerous commands
        dangerous_patterns = [
            "rm -rf /",
            "rm -rf /*",
            "mkfs",
            "dd if=",
            ":(){:|:&};:",
            "> /dev/sda",
            "chmod -R 777 /",
            "chown -R",
        ]
        for pattern in dangerous_patterns:
            if pattern in command:
                raise ToolError(
                    f"Dangerous command pattern detected: {pattern}",
                    {"security_violation": True}
                )

        try:
            process = await asyncio.create_subprocess_shell(
                command,
                cwd=work_dir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                process.kill()
                raise ToolError(f"Command timed out after {timeout} seconds", {"timeout": timeout})

            return {
                "success": process.returncode == 0,
                "command": command,
                "cwd": str(work_dir),
                "stdout": stdout.decode("utf-8", errors="replace"),
                "stderr": stderr.decode("utf-8", errors="replace"),
                "returncode": process.returncode,
            }

        except FileNotFoundError as e:
            raise ToolError(f"Command not found: {e}")
        except Exception as e:
            raise ToolError(f"Command execution failed: {e}")
