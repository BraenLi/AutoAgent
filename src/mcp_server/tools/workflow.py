"""Workflow automation tools for git, testing, building, and deployment."""

import os
import subprocess
import shutil
from pathlib import Path
from typing import Any

from .base import ToolModule, ToolDefinition, ToolError, json_schema, create_tool


class WorkflowModule(ToolModule):
    """Workflow automation module for development tasks."""

    @property
    def category(self) -> str:
        return "workflow"

    def register_tools(self) -> list[ToolDefinition]:
        """Register all workflow tools."""
        return [
            create_tool(
                name="run_tests",
                description="Run tests using pytest, unittest, or custom test commands.",
                input_schema=json_schema(
                    path={"type": "string", "description": "Directory or file to test"},
                    test_command={"type": "string", "description": "Test command (default: pytest)"},
                    verbose={"type": "boolean", "description": "Verbose output (default: false)"},
                ),
                handler=self.run_tests,
            ),
            create_tool(
                name="git_status",
                description="Get git repository status.",
                input_schema=json_schema(
                    path={"type": "string", "description": "Repository path (default: current directory)"},
                ),
                handler=self.git_status,
            ),
            create_tool(
                name="git_commit",
                description="Create a git commit with specified message.",
                input_schema=json_schema(
                    message={"type": "string", "description": "Commit message", "required": True},
                    files={"type": "array", "items": {"type": "string"}, "description": "Specific files to commit"},
                    all_files={"type": "boolean", "description": "Commit all changes (git commit -a)"},
                ),
                handler=self.git_commit,
            ),
            create_tool(
                name="build_project",
                description="Build the project using various build systems.",
                input_schema=json_schema(
                    build_type={"type": "string", "description": "Build system: python, npm, cargo, etc."},
                    path={"type": "string", "description": "Project path"},
                    output_dir={"type": "string", "description": "Output directory"},
                ),
                handler=self.build_project,
            ),
            create_tool(
                name="run_command",
                description="Run a shell command in the project directory.",
                input_schema=json_schema(
                    command={"type": "string", "description": "Command to execute", "required": True},
                    cwd={"type": "string", "description": "Working directory"},
                    timeout={"type": "integer", "description": "Timeout in seconds (default: 60)"},
                ),
                handler=self.run_command,
            ),
        ]

    def _validate_path(self, filepath: str) -> Path:
        """Validate and resolve a file path."""
        project_root = os.environ.get("MCP_PROJECT_ROOT", os.getcwd())
        path = Path(filepath)
        if not path.is_absolute():
            path = Path(project_root) / path

        try:
            resolved = path.resolve()
            root_resolved = Path(project_root).resolve()
            if not str(resolved).startswith(str(root_resolved)):
                raise ToolError(f"Access denied: '{filepath}' is outside project root")
        except (ValueError, OSError) as e:
            raise ToolError(f"Invalid path: {e}")

        return path

    def _run_shell_command(
        self,
        command: str | list[str],
        cwd: Path | None = None,
        timeout: int = 60,
        capture: bool = True,
    ) -> dict[str, Any]:
        """Run a shell command and return result.

        Args:
            command: Command to run
            cwd: Working directory
            timeout: Timeout in seconds
            capture: Capture output

        Returns:
            Dictionary with command result
        """
        try:
            if isinstance(command, str):
                # Use shell=True for string commands
                process = subprocess.run(
                    command,
                    shell=True,
                    cwd=cwd,
                    capture_output=capture,
                    text=True,
                    timeout=timeout,
                )
            else:
                process = subprocess.run(
                    command,
                    cwd=cwd,
                    capture_output=capture,
                    text=True,
                    timeout=timeout,
                )

            return {
                "success": process.returncode == 0,
                "returncode": process.returncode,
                "stdout": process.stdout,
                "stderr": process.stderr,
            }

        except subprocess.TimeoutExpired:
            raise ToolError(f"Command timed out after {timeout} seconds", {"timeout": timeout})
        except FileNotFoundError as e:
            raise ToolError(f"Command not found: {e}")

    async def run_tests(
        self,
        path: str | None = None,
        test_command: str | None = None,
        verbose: bool = False,
    ) -> dict[str, Any]:
        """Run tests.

        Args:
            path: Test path
            test_command: Test command (pytest, python -m unittest, etc.)
            verbose: Verbose output

        Returns:
            Dictionary with test results
        """
        cwd = self._validate_path(path or ".")

        # Auto-detect test framework
        if not test_command:
            tests_dir = cwd / "tests"
            if tests_dir.exists():
                test_command = "pytest"
            elif (cwd / "test").exists():
                test_command = "pytest"
            else:
                # Check for pytest.ini or setup.cfg
                if (cwd / "pytest.ini").exists() or (cwd / "setup.cfg").exists():
                    test_command = "pytest"
                else:
                    test_command = "python -m unittest discover"

        flags = " -v" if verbose else ""
        full_command = f"{test_command}{flags}"

        result = self._run_shell_command(full_command, cwd=cwd, timeout=300)

        # Parse test results
        output = result.get("stdout", "") + result.get("stderr", "")

        return {
            "success": result["success"],
            "command": full_command,
            "cwd": str(cwd),
            "output": output,
            "returncode": result["returncode"],
        }

    async def git_status(self, path: str | None = None) -> dict[str, Any]:
        """Get git status.

        Args:
            path: Repository path

        Returns:
            Dictionary with git status
        """
        repo_path = self._validate_path(path or ".")

        # Check if it's a git repo
        git_dir = repo_path / ".git"
        if not git_dir.exists():
            raise ToolError(f"Not a git repository: {repo_path}")

        # Get status
        status_result = self._run_shell_command("git status --porcelain", cwd=repo_path)
        branch_result = self._run_shell_command("git branch --show-current", cwd=repo_path)
        log_result = self._run_shell_command("git log --oneline -5", cwd=repo_path)

        if not status_result["success"]:
            raise ToolError(f"Git status failed: {status_result['stderr']}")

        # Parse changes
        changes = {
            "staged": [],
            "unstaged": [],
            "untracked": [],
        }

        for line in status_result["stdout"].splitlines():
            if len(line) >= 3:
                status = line[:2]
                file_path = line[3:]

                if status[0] != " " and status[0] != "?":
                    changes["staged"].append(file_path)
                if status[1] != " " and status[1] != "?":
                    changes["unstaged"].append(file_path)
                if status == "??":
                    changes["untracked"].append(file_path)

        return {
            "repository": str(repo_path),
            "branch": branch_result["stdout"].strip(),
            "recent_commits": log_result["stdout"].strip(),
            "changes": changes,
            "has_changes": bool(changes["staged"] or changes["unstaged"] or changes["untracked"]),
        }

    async def git_commit(
        self,
        message: str,
        files: list[str] | None = None,
        all_files: bool = False,
    ) -> dict[str, Any]:
        """Create a git commit.

        Args:
            message: Commit message
            files: Specific files to commit
            all_files: Commit all changes

        Returns:
            Dictionary with commit result
        """
        # Use cwd as repo path (or find it)
        repo_path = Path(os.environ.get("MCP_PROJECT_ROOT", os.getcwd()))

        # Check if it's a git repo
        if not (repo_path / ".git").exists():
            raise ToolError(f"Not a git repository: {repo_path}")

        # Stage files if specified
        if files:
            for f in files:
                add_result = self._run_shell_command(f"git add {f}", cwd=repo_path)
                if not add_result["success"]:
                    raise ToolError(f"Failed to stage {f}: {add_result['stderr']}")
        elif all_files:
            add_result = self._run_shell_command("git add -A", cwd=repo_path)
            if not add_result["success"]:
                raise ToolError(f"Failed to stage all files: {add_result['stderr']}")

        # Commit
        # Escape message for shell
        safe_message = message.replace("'", "'\"'\"'")
        commit_result = self._run_shell_command(f"git commit -m '{safe_message}'", cwd=repo_path)

        if not commit_result["success"]:
            raise ToolError(f"Commit failed: {commit_result['stderr']}")

        # Get commit hash
        hash_result = self._run_shell_command("git rev-parse HEAD", cwd=repo_path)

        return {
            "success": True,
            "message": message,
            "commit_hash": hash_result["stdout"].strip(),
            "repository": str(repo_path),
        }

    async def build_project(
        self,
        build_type: str | None = None,
        path: str | None = None,
        output_dir: str | None = None,
    ) -> dict[str, Any]:
        """Build the project.

        Args:
            build_type: Build system type (python, npm, cargo, etc.)
            path: Project path
            output_dir: Output directory

        Returns:
            Dictionary with build result
        """
        project_path = self._validate_path(path or ".")

        # Auto-detect build system
        if not build_type:
            if (project_path / "pyproject.toml").exists() or (project_path / "setup.py").exists():
                build_type = "python"
            elif (project_path / "package.json").exists():
                build_type = "npm"
            elif (project_path / "Cargo.toml").exists():
                build_type = "cargo"
            elif (project_path / "Makefile").exists():
                build_type = "make"
            else:
                raise ToolError("Could not detect build system. Specify build_type.")

        # Build commands by type
        build_commands = {
            "python": "python -m build",
            "npm": "npm run build",
            "cargo": "cargo build --release",
            "make": "make",
        }

        if build_type not in build_commands:
            raise ToolError(f"Unsupported build type: {build_type}")

        command = build_commands[build_type]

        # Add output dir if specified
        if output_dir and build_type == "python":
            command += f" --outdir {output_dir}"

        result = self._run_shell_command(command, cwd=project_path, timeout=300)

        return {
            "success": result["success"],
            "build_type": build_type,
            "command": command,
            "project_path": str(project_path),
            "output": result["stdout"] + result["stderr"],
        }

    async def run_command(
        self,
        command: str,
        cwd: str | None = None,
        timeout: int = 60,
    ) -> dict[str, Any]:
        """Run a shell command.

        Args:
            command: Command to execute
            cwd: Working directory
            timeout: Timeout in seconds

        Returns:
            Dictionary with command result
        """
        work_dir = self._validate_path(cwd or ".")

        result = self._run_shell_command(command, cwd=work_dir, timeout=timeout)

        return {
            "success": result["success"],
            "command": command,
            "cwd": str(work_dir),
            "stdout": result["stdout"],
            "stderr": result["stderr"],
            "returncode": result["returncode"],
        }
