"""Tool module registration and exports."""

from .base import ToolDefinition, ToolModule, ToolError, json_schema, create_tool
from .code_ops import CodeOpsModule
from .project_analysis import ProjectAnalysisModule
from .lsp_tools import LSPToolsModule
from .shell import ShellModule
from .debugger import DebuggerModule
from .lldb_debugger import LLDBDebuggerModule

# Registry of available tool modules
TOOL_MODULES: dict[str, type[ToolModule]] = {
    "code_ops": CodeOpsModule,
    "project_analysis": ProjectAnalysisModule,
    "lsp": LSPToolsModule,
    "shell": ShellModule,
    "debugger": DebuggerModule,  # GDB debugger (Linux/macOS with GDB)
    "lldb_debugger": LLDBDebuggerModule,  # LLDB debugger (macOS native)
}


def get_available_modules() -> list[str]:
    """Get list of available tool module names."""
    return list(TOOL_MODULES.keys())


def load_module(module_name: str) -> ToolModule:
    """Load a tool module by name.

    Args:
        module_name: Name of the module to load

    Returns:
        Instance of the tool module

    Raises:
        KeyError: If module not found
    """
    if module_name not in TOOL_MODULES:
        raise KeyError(f"Tool module '{module_name}' not found. Available: {list(TOOL_MODULES.keys())}")

    return TOOL_MODULES[module_name]()


def load_all_modules() -> dict[str, ToolModule]:
    """Load all available tool modules.

    Returns:
        Dictionary of module_name -> module instance
    """
    return {name: load_module(name) for name in TOOL_MODULES}


__all__ = [
    "ToolDefinition",
    "ToolModule",
    "ToolError",
    "json_schema",
    "create_tool",
    "CodeOpsModule",
    "ProjectAnalysisModule",
    "LSPToolsModule",
    "ShellModule",
    "DebuggerModule",
    "TOOL_MODULES",
    "get_available_modules",
    "load_module",
    "load_all_modules",
]
