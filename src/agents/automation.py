"""Automation Agent - Task automation with workflow support."""

from typing import Any

from core.agent import Agent, AgentConfig


class AutomationAgent(Agent):
    """
    Automation task agent.

    Capabilities:
    - Workflow automation
    - Data processing
    - API integration
    - Scheduled tasks
    - Multi-step task orchestration
    """

    def __init__(
        self,
        config: AgentConfig | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize the Automation Agent.

        Args:
            config: Agent configuration
            **kwargs: Additional configuration options
        """
        if config is None:
            config = AgentConfig(
                name="automation",
                model="claude-sonnet-4-6-20251101",
                system_prompt="""You are an automation assistant.

Your capabilities include:
- Designing and executing automated workflows
- Integrating with APIs and external services
- Processing and transforming data
- Scheduling and monitoring tasks
- Error handling and recovery

Always follow these principles:
1. Design robust workflows with proper error handling
2. Log all significant actions for debugging
3. Validate inputs before processing
4. Provide clear status updates
5. Support rollback and recovery when possible""",
            )

        super().__init__(config=config, **kwargs)

        # Register built-in tools
        self._register_builtin_tools()

        # Workflow state
        self._workflows: dict[str, dict[str, Any]] = {}

    def _register_builtin_tools(self) -> None:
        """Register built-in automation tools."""

        @self.register_tool(description="Make an HTTP GET request")
        async def http_get(url: str, headers: dict[str, str] | None = None) -> str:
            """Make HTTP GET request."""
            try:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.get(url, headers=headers) as response:
                        return await response.text()
            except Exception as e:
                return f"Error: {e}"

        @self.register_tool(description="Make an HTTP POST request")
        async def http_post(
            url: str,
            data: dict[str, Any] | None = None,
            headers: dict[str, str] | None = None,
        ) -> str:
            """Make HTTP POST request."""
            try:
                import aiohttp
                async with aiohttp.ClientSession() as session:
                    async with session.post(url, json=data, headers=headers) as response:
                        return await response.text()
            except Exception as e:
                return f"Error: {e}"

        @self.register_tool(description="Parse JSON content")
        def parse_json(content: str) -> dict[str, Any] | list[Any]:
            """Parse JSON."""
            import json
            return json.loads(content)

        @self.register_tool(description="Save data to a file")
        async def save_data(path: str, data: str, format: str = "text") -> str:
            """Save data to file."""
            try:
                from pathlib import Path
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text(data)
                return f"Data saved to {path}"
            except Exception as e:
                return f"Error saving data: {e}"

        @self.register_tool(description="Read data from a file")
        async def load_data(path: str) -> str:
            """Read data from file."""
            try:
                from pathlib import Path
                return Path(path).read_text()
            except Exception as e:
                return f"Error reading data: {e}"

        @self.register_tool(description="Execute a Python expression safely")
        def eval_expression(expression: str, context: dict[str, Any] | None = None) -> str:
            """Evaluate a Python expression."""
            try:
                # Safe evaluation with limited builtins
                safe_globals = {"__builtins__": {}}
                if context:
                    safe_globals.update(context)
                result = eval(expression, safe_globals, {})
                return str(result)
            except Exception as e:
                return f"Error evaluating expression: {e}"

    def get_capabilities(self) -> list[str]:
        """Return list of agent capabilities."""
        return [
            "workflow_automation",
            "data_processing",
            "api_integration",
            "task_scheduling",
            "orchestration",
            "http_requests",
            "file_operations",
            "data_transformation",
        ]

    def create_workflow(
        self,
        name: str,
        steps: list[dict[str, Any]],
    ) -> None:
        """Create a new workflow.

        Args:
            name: Workflow name
            steps: List of step definitions with:
                   - action: Action to perform
                   - params: Action parameters
                   - condition: Optional condition to check
        """
        self._workflows[name] = {
            "name": name,
            "steps": steps,
            "status": "created",
        }

    async def execute_workflow(
        self,
        name: str,
        initial_context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a workflow.

        Args:
            name: Workflow name
            initial_context: Initial context variables

        Returns:
            Execution results and final context
        """
        if name not in self._workflows:
            raise ValueError(f"Workflow '{name}' not found")

        workflow = self._workflows[name]
        workflow["status"] = "running"
        context = initial_context or {}
        results = []

        for step in workflow["steps"]:
            action = step.get("action")
            params = step.get("params", {})

            # Check condition if specified
            condition = step.get("condition")
            if condition:
                # Evaluate condition in context
                try:
                    if not eval(condition, {}, context):
                        results.append({"step": action, "status": "skipped"})
                        continue
                except Exception as e:
                    results.append({"step": action, "status": "condition_error", "error": str(e)})
                    continue

            # Execute action
            try:
                tool = self._tools.get(action)
                if tool:
                    result = await tool(**params)
                    context[f"last_result"] = result
                    results.append({"step": action, "status": "success", "result": result})
                else:
                    results.append({"step": action, "status": "tool_not_found"})
            except Exception as e:
                results.append({"step": action, "status": "error", "error": str(e)})
                # Check if workflow should continue on error
                if not step.get("continue_on_error", False):
                    workflow["status"] = "failed"
                    return {"results": results, "context": context}

        workflow["status"] = "completed"
        return {"results": results, "context": context}

    async def process_data(
        self,
        data: str | dict | list,
        transformation: str,
    ) -> Any:
        """Process data with a transformation.

        Args:
            data: Input data
            transformation: Transformation description or code

        Returns:
            Transformed data
        """
        prompt = f"Transform this data:\n\n{data}\n\nTransformation: {transformation}"
        result = await self.run(prompt)
        return result.data
