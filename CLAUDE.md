# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build and Development Commands

```bash
# Install dependencies (UV package manager)
uv install

# Development environment
uv install --with dev

# Run tests
pytest tests/ -v

# Run specific test file
pytest tests/test_mcp_tools.py -v

# Code linting
ruff check src/

# Type checking
mypy src/

# Start CLI (interactive mode)
auto-agent run --agent coder --interactive

# Start Web API
uvicorn deployments.web:app --reload

# MCP Server - List tools
.venv/bin/python -m src.mcp_server.server --list-tools

# MCP Server - STDIO mode
.venv/bin/python -m src.mcp_server.server stdio

# MCP Server with tool options
.venv/bin/python -m src.mcp_server.server stdio \
  --tool-option debugger.gdb_path=/opt/homebrew/bin/gdb-14 \
  --tool-option lsp.clangd_path=/usr/local/bin/clangd \
  --tool-option shell.default_timeout=120
```

## Project Structure

```
AutoAgent/
├── config/
│   └── pyproject.toml     # Project configuration (UV)
├── docs/                  # Documentation
├── src/
│   ├── core/              # Core abstractions
│   │   ├── agent.py       # Agent base class (PydanticAI integration)
│   │   ├── memory.py      # Markdown-based memory management
│   │   ├── skill.py       # Markdown-based skill system
│   │   └── registry.py    # Component registry
│   ├── mcp/               # MCP client (connects to external MCP servers)
│   ├── agents/            # Agent implementations
│   │   ├── coder.py       # Coding assistant
│   │   └── automation.py  # Automation assistant
│   ├── deployments/       # Deployment modes
│   │   ├── cli.py         # CLI (Typer)
│   │   ├── web.py         # REST API (FastAPI)
│   │   └── channel.py     # IM integrations
│   └── mcp_server/        # MCP Server implementation
│       ├── server.py      # Server main implementation
│       ├── config.py      # Server configuration
│       ├── handlers/      # Request handlers
│       └── tools/         # Tool modules
│           ├── base.py            # Tool definitions
│           ├── code_ops.py        # File operations (3 tools)
│           ├── shell.py           # Shell commands (1 tool)
│           ├── project_analysis.py# Project analysis (4 tools)
│           ├── debugger.py        # GDB debugging (21 tools, auto-installs GDB)
│           ├── lsp_client.py      # LSP client (clangd/pyright)
│           └── lsp_tools.py       # LSP tools (10 tools)
├── skills/                # Skill definitions (Markdown)
├── memory/                # Memory storage (Markdown)
├── examples/              # Usage examples
└── tests/                 # pytest tests
```

## Architecture Overview

### Core Components

1. **Agent Base Class** (`src/core/agent.py`): Abstract base class wrapping PydanticAI
2. **MemoryManager** (`src/core/memory.py`): Markdown-based memory storage
3. **SkillManager** (`src/core/skill.py`): Dynamic skill loading from Markdown
4. **Registry** (`src/core/registry.py`): Central component registry
5. **MCP Client** (`src/mcp/client.py`): External MCP server client

### MCP Server Architecture

The MCP Server (`src/mcp_server/`) provides AI coding tools via the Model Context Protocol:

```
┌─────────────────────────────────────┐
│         McpServer (server.py)       │
│  - Module loading / Tool registration
│  - STDIO/HTTP transport
└─────────────────────────────────────┘
                   │
┌──────────────────┼──────────────────┐
│                  │                  │
▼                  ▼                  ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│ToolsHandler │ │ Resources   │ │ Prompts     │
└─────────────┘ └─────────────┘ └─────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│          ToolModule Base            │
│  (tools/base.py)                    │
└─────────────────────────────────────┘
       │
       ├──────────┬──────────┬────────┬────────┐
       ▼          ▼          ▼        ▼        ▼
┌─────────┐ ┌──────────┐ ┌────────┐ ┌────────────┐ ┌───────────┐
│CodeOps  │ │ Shell    │ │Analysis│ │   LSP      │ │ Debugger  │
│(3 tools)│ │(1 tool)  │ │(4 tools│ │(10 tools)  │ │(21 tools) │
└─────────┘ └──────────┘ └────────┘ └────────────┘ └───────────┘
```

### Tool Module Design Principles

**Orthogonal Design**: Each module has a single responsibility:
- `code_ops`: Pure file operations (read/write/edit)
- `shell`: Command execution (bash)
- `project_analysis`: Project structure and dependency analysis
- `lsp`: Code intelligence via Language Server Protocol

**Composite Tools**: LSP module combines multiple LSP calls into high-level operations:
- `analyze_symbol`: definition + references + hover + diagnostics
- `analyze_file`: symbols + diagnostics + complexity + formatting
- `refactor_rename`: validation + conflict detection + preview
- `find_implementation`: definition + type_definition + implementation

## MCP Server Tools (59 tools total)

### Code Ops Module (3 tools)
- `read_file` - Read file content with line numbers
- `write_file` - Write file (auto-create directories)
- `edit_file` - Edit file (text replacement)

### Shell Module (1 tool)
- `bash` - Run shell commands with security checks

### Project Analysis Module (4 tools)
- `analyze_dependencies` - Analyze project dependencies
- `get_project_structure` - Get project directory structure
- `find_entry_points` - Find entry points (main.py, main(), etc.)
- `check_code_quality` - Code quality analysis with complexity metrics

### LSP Module (10 tools)
**Composite Tools (4):**
- `analyze_symbol` - Comprehensive symbol analysis
- `analyze_file` - Full file analysis
- `refactor_rename` - Rename with validation and preview
- `find_implementation` - Find definition and implementation

**Primitive Tools (6):**
- `go_to_definition` - Navigate to symbol definition
- `find_references` - Find all references
- `get_diagnostics` - Get compiler/linter diagnostics
- `get_document_symbols` - Get document symbol hierarchy
- `format_document` - Format document
- `get_completion` - Get code completions

### Debugger Module (21 tools)

**Session Management (3):**
- `start_debug_session` - Start GDB debug session
- `stop_debug_session` - Stop debug session
- `list_sessions` - List active sessions

**Breakpoint Management (3):**
- `set_breakpoint` - Set breakpoint (function/file:line/line number)
- `delete_breakpoint` - Delete breakpoint by number
- `list_breakpoints` - List all breakpoints

**Execution Control (5):**
- `run_program` - Run program with optional arguments
- `continue_execution` - Continue execution after stop
- `step_over` - Step over (next line, does not enter functions)
- `step_into` - Step into (enters function calls)
- `step_out` - Step out (finish current function)

**State Inspection (7):**
- `backtrace` - Get stack backtrace
- `get_frame` - Get current frame information
- `print_variable` - Print variable or expression value
- `info_locals` - Get local variables in current frame
- `info_args` - Get function arguments
- `examine_memory` - Examine memory at address (hex/decimal/instruction/char)
- `get_registers` - Get CPU register values

**Automated Debugging (2):**
- `analyze_crash` - Automated crash analysis (runs program, captures backtrace, registers, signal info)
- `debug_test` - Debug test case with automatic breakpoints at failure points

**GDB Status (1):**
- `gdb_status` - Check GDB availability and installation status

### LLDB Debugger Module (20 tools) - macOS Native

**Session Management (3):**
- `start_lldb_session` - Start LLDB debug session
- `stop_lldb_session` - Stop LLDB debug session
- `list_lldb_sessions` - List active LLDB sessions

**Breakpoint Management (3):**
- `lldb_set_breakpoint` - Set breakpoint at function/location
- `lldb_delete_breakpoint` - Delete breakpoint by number
- `lldb_list_breakpoints` - List all breakpoints

**Execution Control (5):**
- `lldb_run` - Run program with optional arguments
- `lldb_continue` - Continue execution after stop
- `lldb_step_over` - Step over (next line)
- `lldb_step_into` - Step into (enter functions)
- `lldb_step_out` - Step out (finish current function)

**State Inspection (7):**
- `lldb_backtrace` - Get stack backtrace
- `lldb_frame` - Get current stack frame info
- `lldb_print` - Print variable or expression
- `lldb_locals` - Get local variables in current frame
- `lldb_args` - Get function arguments
- `lldb_memory` - Examine memory at address
- `lldb_registers` - Get CPU register values

**Automated Debugging (1):**
- `lldb_analyze_crash` - Automated crash analysis

**LLDB Status (1):**
- `lldb_status` - Check LLDB availability and status

### Language Support

| Language | LSP Server | Supported Features |
|----------|------------|-------------------|
| C/C++/ObjC | clangd | All LSP tools |
| Python | pyright/pylsp | All LSP tools |

## Key Dependencies

- **PydanticAI**: Agent framework
- **MCP SDK**: Model Context Protocol
- **FastAPI**: Web deployment
- **Typer**: CLI deployment
- **pytest/pytest-asyncio**: Testing
- **clangd**: C/C++ LSP server (external)
- **pyright**: Python LSP server (external)

## Code Conventions

- Type hints required for all function parameters and return values
- Follow PEP 8 style
- Async functions use `pytest-asyncio` for testing
- Tools registered via `create_tool()` helper
- Use `asyncio.gather()` for parallel LSP requests

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run MCP tools tests
pytest tests/test_mcp_tools.py -v

# Test with coverage
pytest tests/ --cov=src -v
```

## External Tools Requirements

### Python LSP Support
```bash
pip install pyright  # or
pip install python-lsp-server
```

### C/C++ LSP Support
- **clangd**: Installed via Xcode Command Line Tools (macOS) or https://clangd.llvm.org
- **compile_commands.json**: Recommended for C/C++ projects
  ```bash
  cmake -DCMAKE_EXPORT_COMPILE_COMMANDS=ON ..
  ```

### GDB Debugging Support

**GNU Debugger** - Required for C/C++ debugging via the `debugger` module

**Installation Status:** GDB is now installed at `/opt/homebrew/bin/gdb` and codesigned for use on macOS.

**Automatic Installation:**
- The debugger module automatically checks for GDB on startup
- Checks PATH and common locations (`/opt/homebrew/bin/gdb`, `/usr/local/bin/gdb`)
- If not found, attempts to install via system package manager
- Installation methods: Homebrew (macOS), apt-get/dnf/yum/pacman (Linux)

**Manual Installation:**
```bash
# macOS (Homebrew)
brew install gdb
# IMPORTANT: Code signing required on macOS:
#   sudo codesign -s - /opt/homebrew/bin/gdb

# Linux (Ubuntu/Debian)
sudo apt-get install gdb

# Linux (Fedora/RHEL)
sudo dnf install gdb

# Linux (Arch)
sudo pacman -S gdb
```

**Check GDB Status:**
- Use the `gdb_status` tool to check if GDB is available
- Returns installation status, path, and instructions if not installed

**Alternative on macOS:**
- LLDB (`/usr/bin/lldb`) is pre-installed and can be used as an alternative

### LLDB Debugging Support (macOS Native)

**LLDB Debugger** - Native debugger for macOS, no installation required

**Availability:** LLDB is pre-installed on macOS at `/usr/bin/lldb`

**LLDB Debugger Module:**
- The `lldb_debugger` module provides full LLDB support
- 20 tools for debugging C/C++ programs on macOS
- No codesigning required (unlike GDB on macOS)
- Native support for ARM64 and x86_64 executables

**Check LLDB Status:**
- Use the `lldb_status` tool to check availability
- Returns LLDB path and version information

## MCP Server Tool Options Configuration

The MCP Server supports passing configuration options to tool modules at startup via `--tool-option` command line argument.

### Configuration Design

**Three-tier design:**
```
┌─────────────────────────────────────┐
│  Startup args (CLI / Config file)   │
│  --tool-option debugger.gdb_path=...│
│  --tool-option lsp.clangd_path=...  │
└─────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────┐
│  McpServerConfig.tool_options       │
│  {                                   │
│    "debugger": {"gdb_path": "..."}, │
│    "lsp": {"clangd_path": "..."}    │
│  }                                   │
└─────────────────────────────────────┘
                │
                ▼
┌─────────────────────────────────────┐
│  ToolModule.get_option(key, default)│
│  ToolModule.config attribute         │
└─────────────────────────────────────┘
```

### Supported Tool Options

| Module | Option Key | Description | Default |
|--------|------------|-------------|---------|
| `debugger` | `gdb_path` | Custom GDB executable path | `gdb` (from PATH) |
| `lldb_debugger` | `lldb_path` | Custom LLDB executable path | `lldb` (from PATH) |
| `lsp` | `clangd_path` | Custom clangd executable path | `clangd` (from PATH) |
| `lsp` | `pyright_path` | Custom pyright-langserver path | `pyright-langserver` (from PATH) |
| `shell` | `default_timeout` | Default timeout for bash commands | `60` (seconds) |

### Usage Examples

**Start with custom GDB path:**
```bash
.venv/bin/python -m src.mcp_server.server stdio \
  --tool-option debugger.gdb_path=/opt/homebrew/bin/gdb-14
```

**Start with custom LSP servers:**
```bash
.venv/bin/python -m src.mcp_server.server stdio \
  --tool-option lsp.clangd_path=/usr/local/bin/clangd \
  --tool-option lsp.pyright_path=/usr/bin/pyright
```

**Start with multiple options:**
```bash
.venv/bin/python -m src.mcp_server.server stdio \
  --tool-option debugger.gdb_path=/opt/homebrew/bin/gdb-14 \
  --tool-option lsp.clangd_path=/usr/local/bin/clangd \
  --tool-option shell.default_timeout=120
```

**Start HTTP mode with options:**
```bash
.venv/bin/python -m src.mcp_server.server http \
  --port 8080 \
  --tool-option debugger.gdb_path=/opt/homebrew/bin/gdb-14
```

### How Tool Modules Read Configuration

Tool modules inherit from `ToolModule` base class which provides:

- `set_config(config)`: Called automatically when module is loaded
- `get_option(key, default)`: Get configuration option for the module

Example (from `DebuggerModule`):
```python
class DebuggerModule(ToolModule):
    def _check_and_install_gdb(self) -> None:
        # Check if a custom GDB path is configured
        configured_gdb_path = self.get_option("gdb_path")
        if configured_gdb_path:
            if os.path.exists(configured_gdb_path):
                DebuggerModule._gdb_available = True
                DebuggerModule._gdb_path = configured_gdb_path
                logger.info(f"Using configured GDB path: {configured_gdb_path}")
                return
```

### Configuration Priority

1. **Command line `--tool-option`**: Highest priority
2. **Hard-coded defaults**: Lowest priority (used when no config provided)

### Testing Tool Options

```bash
# Run tool options tests
pytest tests/test_tool_options.py -v
```
