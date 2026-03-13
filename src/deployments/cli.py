"""CLI deployment for Auto Agent."""

import asyncio
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt

from agents.coder import CoderAgent
from agents.automation import AutomationAgent

app = typer.Typer(
    name="auto-agent",
    help="Auto Agent CLI - Interact with AI assistants",
    add_completion=False,
)
console = Console()


# Global agent instances
_agents: dict[str, object] = {}


def _get_agent(name: str):
    """Get or create an agent instance."""
    if name not in _agents:
        if name == "coder":
            _agents[name] = CoderAgent()
        elif name == "automation":
            _agents[name] = AutomationAgent()
        else:
            raise ValueError(f"Unknown agent: {name}")
    return _agents[name]


@app.command("list")
def list_agents():
    """List available agents."""
    available_agents = ["coder", "automation"]
    console.print("\n[bold]Available Agents:[/bold]\n")
    for agent_name in available_agents:
        console.print(f"  - {agent_name}")
    console.print()


@app.command("run")
def run_command(
    agent: str = typer.Option("coder", "--agent", "-a", help="Agent to use"),
    prompt: Optional[str] = typer.Option(None, "--prompt", "-p", help="Prompt to execute"),
    interactive: bool = typer.Option(False, "--interactive", "-i", help="Run in interactive mode"),
):
    """Run an agent with a prompt."""

    async def _run():
        agent_instance = _get_agent(agent)

        if interactive or not prompt:
            # Interactive mode
            console.print(Panel(f"[bold]Starting {agent} agent in interactive mode[/bold]"))
            console.print("Type 'quit' or 'exit' to stop\n")

            while True:
                user_input = Prompt.ask("[green]You[/green]")
                if user_input.lower() in ["quit", "exit", "q"]:
                    console.print("[yellow]Goodbye![/yellow]")
                    break

                with console.status("[bold blue]Thinking..."):
                    result = await agent_instance.run(user_input)

                console.print(Panel(str(result.data), title="[bold blue]Assistant[/bold]"))
        else:
            # Single prompt mode
            with console.status("[bold blue]Thinking..."):
                result = await agent_instance.run(prompt)
            console.print(result.data)

    asyncio.run(_run())


@app.command("coder")
def coder_mode(
    prompt: Optional[str] = typer.Option(None, "--prompt", "-p", help="Prompt to execute"),
):
    """Start the Coder agent."""
    run_command(agent="coder", prompt=prompt, interactive=not prompt)


@app.command("automation")
def automation_mode(
    prompt: Optional[str] = typer.Option(None, "--prompt", "-p", help="Prompt to execute"),
):
    """Start the Automation agent."""
    run_command(agent="automation", prompt=prompt, interactive=not prompt)


@app.command("skills")
def list_skills():
    """List available skills."""
    from core.skill import SkillManager

    skill_manager = SkillManager()
    skills = skill_manager.list_skills()

    if not skills:
        console.print("[yellow]No skills found.[/yellow]")
        console.print("\nCreate skill files in the [bold]skills/[/bold] directory.")
        return

    console.print("\n[bold]Available Skills:[/bold]\n")
    for skill in skills:
        console.print(f"  - [cyan]{skill.name}[/cyan]: {skill.description}")
    console.print()


@app.command("memory")
def show_memory(
    agent: str = typer.Option("coder", "--agent", "-a", help="Agent name"),
    key: Optional[str] = typer.Option(None, "--key", "-k", help="Memory key"),
):
    """Show agent memory."""
    from core.memory import MemoryManager

    memory = MemoryManager()

    if key:
        content = memory.get_knowledge(agent, key)
        if content:
            console.print(f"\n[bold]Memory: {agent}/{key}[/bold]\n")
            console.print(content)
        else:
            console.print(f"[yellow]No memory found for {agent}/{key}[/yellow]")
    else:
        entries = memory.list_knowledge(agent)
        if entries:
            console.print(f"\n[bold]Knowledge entries for {agent}:[/bold]\n")
            for entry in entries:
                console.print(f"  - {entry}")
        else:
            console.print(f"[yellow]No knowledge entries for {agent}[/yellow]")

        session = memory.get_session_memory(agent)
        if session:
            console.print(f"\n[bold]Session memory ({len(session)} chars)[/bold]")
        else:
            console.print("\n[yellow]No session memory[/yellow]")
        console.print()


@app.command("clear")
def clear_session(
    agent: str = typer.Option("coder", "--agent", "-a", help="Agent name"),
    confirm: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
):
    """Clear agent session memory."""
    from core.memory import MemoryManager

    if not confirm:
        if not typer.confirm(f"Clear session memory for {agent}?"):
            console.print("[yellow]Cancelled[/yellow]")
            return

    memory = MemoryManager()
    memory.clear_session(agent)
    console.print(f"[green]Session memory cleared for {agent}[/green]")


def main():
    """Entry point for CLI."""
    app()


if __name__ == "__main__":
    main()
