"""Coder Agent - Coding assistant with tool integration."""

from typing import Any

from core.agent import Agent, AgentConfig


class CoderAgent(Agent):
    """
    Coding assistant agent.

    Capabilities:
    - Code generation and completion
    - Code review and suggestions
    - Debugging assistance
    - Documentation generation
    - Tool integration via MCP
    """

    def __init__(
        self,
        config: AgentConfig | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Coder Agent.

        Args:
            config: Agent configuration
            **kwargs: Additional configuration options
        """
        if config is None:
            config = AgentConfig(
                name="coder",
                model="claude-sonnet-4-6-20251101",
                system_prompt="""You are an expert coding assistant.

Your capabilities include:
- Writing clean, efficient, and well-documented code
- Reviewing code for bugs, security issues, and best practices
- Explaining complex code concepts
- Refactoring and optimizing code
- Generating tests and documentation

Always follow these principles:
1. Write readable, maintainable code
2. Follow language-specific conventions and style guides
3. Include appropriate error handling
4. Add comments only when necessary to explain non-obvious logic
5. Prefer simple solutions over complex abstractions""",
            )

        super().__init__(config=config, **kwargs)

        # Register built-in tools
        self._register_builtin_tools()

    def _register_builtin_tools(self) -> None:
        """Register built-in coding tools."""

        @self.register_tool(description="Read a file and return its contents")
        async def read_file(path: str) -> str:
            """Read a file."""
            try:
                from pathlib import Path
                return Path(path).read_text()
            except Exception as e:
                return f"Error reading file: {e}"

        @self.register_tool(description="Write content to a file")
        async def write_file(path: str, content: str) -> str:
            """Write to a file."""
            try:
                from pathlib import Path
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text(content)
                return f"Successfully wrote to {path}"
            except Exception as e:
                return f"Error writing file: {e}"

        @self.register_tool(description="List files in a directory")
        async def list_files(path: str, pattern: str = "*") -> str:
            """List files."""
            try:
                from pathlib import Path
                files = [str(f) for f in Path(path).glob(pattern)]
                return "\n".join(files) if files else "No files found"
            except Exception as e:
                return f"Error listing files: {e}"

        @self.register_tool(description="Execute a shell command")
        async def run_command(command: str) -> str:
            """Run a shell command."""
            try:
                import subprocess
                result = subprocess.run(
                    command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                output = result.stdout
                if result.stderr:
                    output += "\n" + result.stderr
                return output
            except subprocess.TimeoutExpired:
                return "Command timed out after 60 seconds"
            except Exception as e:
                return f"Error running command: {e}"

    def get_capabilities(self) -> list[str]:
        """Return list of agent capabilities."""
        return [
            "code_generation",
            "code_review",
            "debugging",
            "refactoring",
            "documentation",
            "file_operations",
            "command_execution",
        ]

    async def generate_code(
        self,
        description: str,
        language: str = "python",
        context: str | None = None,
    ) -> str:
        """Generate code based on a description.

        Args:
            description: What the code should do
            language: Target programming language
            context: Optional context or existing code

        Returns:
            Generated code
        """
        prompt = f"Generate {language} code for: {description}"
        if context:
            prompt += f"\n\nContext:\n{context}"

        result = await self.run(prompt)
        return str(result.data)

    async def review_code(self, code: str, focus: str | None = None) -> str:
        """Review code and provide feedback.

        Args:
            code: Code to review
            focus: Optional focus area (e.g., "security", "performance")

        Returns:
            Review feedback
        """
        prompt = f"Review this code:\n\n```{code}```"
        if focus:
            prompt += f"\n\nFocus on: {focus}"

        result = await self.run(prompt)
        return str(result.data)
