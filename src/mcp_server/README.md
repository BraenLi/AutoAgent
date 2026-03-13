# MCP Server - AI Coding 工具包

## 概述

MCP Server 是一个基于 Model Context Protocol (MCP) 协议的服务端实现，提供 AI Coding 工具包功能。它支持 STDIO 和 HTTP (SSE) 两种传输模式，可为任何 MCP 客户端提供代码操作、项目分析、开发工作流自动化和 LSP 代码智能等功能。

**对 C/C++ 和 Python 的第一类支持** - 所有工具都对 C/C++ 和 Python 语言提供完整支持。

## 目录结构

```
src/mcp_server/
├── __init__.py           # 包入口，导出 McpServer, McpServerConfig
├── server.py             # MCP Server 主实现
├── config.py             # 服务配置类
├── README.md             # 本文件
├── handlers/
│   ├── __init__.py
│   └── tools_handler.py  # 工具请求处理器
└── tools/
    ├── __init__.py       # 工具模块注册
    ├── base.py           # 工具基类和接口
    ├── code_ops.py       # 代码操作工具 (5 个)
    ├── project_analysis.py # 项目分析工具 (4 个)
    ├── workflow.py       # 工作流工具 (5 个)
    ├── lsp_client.py     # LSP 客户端核心 (clangd + pyright/pylsp)
    └── lsp_tools.py      # LSP 工具封装 (8 个)
```

## 快速开始

### 启动服务器

```bash
# STDIO 模式（默认）
.venv/bin/python -m src.mcp_server.server stdio

# HTTP 模式
.venv/bin/python -m src.mcp_server.server http --port 8080

# 查看可用工具
.venv/bin/python -m src.mcp_server.server --list-tools
```

### 连接到服务器

```python
from mcp_client.client import MCPClient
import sys

# 方式 1: 手动添加服务器
client = MCPClient()
client.add_server(
    name="ai-coding-toolkit",
    command=sys.executable,
    args=["-m", "src.mcp_server.server", "stdio"],
)

async with client.connect("ai-coding-toolkit") as session:
    # 列出工具
    tools = await client.list_tools("ai-coding-toolkit")

    # 调用工具
    result = await client.call_tool(
        "ai-coding-toolkit",
        "read_file",
        filepath="src/main.py",
    )
```

### 使用配置文件

```python
from mcp_client.client import MCPClient

# 方式 2: 从配置文件加载
client = MCPClient.from_config("mcp_config.json")

# 方式 3: 从字典加载
client = MCPClient.from_dict({
    "servers": {
        "local": {
            "command": "python",
            "args": ["-m", "src.mcp_server.server", "stdio"],
        }
    },
    "default_server": "local"
})

# 方式 4: 自动创建默认配置
client = MCPClient()
config = client.create_default_config(include_local_server=True)
config.save("mcp_config.json")

# 使用工厂函数
from mcp_client.client import create_client
client = create_client(config_file="mcp_config.json")
```

### 配置文件示例

```json
{
  "servers": {
    "local": {
      "command": "python",
      "args": ["-m", "src.mcp_server.server", "stdio"],
      "description": "Local AI Coding Toolkit MCP Server",
      "auto_start": true,
      "timeout": 30
    }
  },
  "default_server": "local",
  "project_root": "/path/to/project",
  "log_level": "INFO"
}
```

## 工具列表 (22 个工具)

### Code Ops (代码操作) - 5 个工具

| 工具名 | 功能 | 语言支持 |
|--------|------|----------|
| `read_file` | 读取文件内容（带行号） | 全部 |
| `write_file` | 写入文件（自动创建目录） | 全部 |
| `edit_file` | 编辑文件（文本替换或行编辑） | 全部 |
| `search_code` | 正则表达式搜索代码 | 全部 |
| `list_files` | 列出目录内容 | 全部 |

### Project Analysis (项目分析) - 4 个工具

| 工具名 | 功能 | 语言支持 |
|--------|------|----------|
| `analyze_dependencies` | 分析项目依赖 | Python (pip/poetry), C/C++ (CMake/Conan/vcpkg) |
| `get_project_structure` | 获取项目结构 | 全部 |
| `find_entry_points` | 查找入口点 | Python (main.py, __main__), C/C++ (main()) |
| `check_code_quality` | 代码质量检查 | Python (AST), C/C++ (静态分析) |

### Workflow (工作流) - 5 个工具

| 工具名 | 功能 |
|--------|------|
| `run_tests` | 运行测试 (pytest, unittest, CTest) |
| `git_status` | Git 状态 |
| `git_commit` | Git 提交 |
| `build_project` | 构建项目 (Python/CMake/npm/Cargo) |
| `run_command` | 运行 Shell 命令 |

### LSP (代码智能) - 8 个工具

| 工具名 | 功能 | 语言支持 |
|--------|------|----------|
| `go_to_definition` | 跳转到定义 | C/C++ (clangd), Python (pyright/pylsp) |
| `find_references` | 查找引用 | C/C++, Python |
| `get_hover_info` | 悬停信息（类型/文档） | C/C++, Python |
| `get_document_symbols` | 文档符号列表 | C/C++, Python |
| `get_diagnostics` | 编译器诊断 | C/C++ (clangd), Python (pyright) |
| `format_document` | 格式化文档 | C/C++ (clang-format), Python (black/autopep8) |
| `rename_symbol` | 重命名符号 | C/C++, Python |
| `get_completion` | 代码补全 | C/C++, Python |

**总计：22 个工具**

## 语言支持矩阵

| 功能 | Python | C/C++ | Objective-C |
|------|--------|-------|-------------|
| 代码操作 | ✓ | ✓ | ✓ |
| 项目分析 | ✓ | ✓ | ✓ |
| 工作流 | ✓ | ✓ | ✓ |
| LSP 支持 | pyright/pylsp | clangd | clangd |
| 代码格式化 | black/autopep8 | clang-format | clang-format |
| 依赖分析 | pip/poetry | CMake/Conan/vcpkg | - |
| 代码质量 | AST 分析 | 静态分析 | - |

## 配置

### McpServerConfig

```python
from mcp_server import McpServerConfig

config = McpServerConfig(
    name="AI Coding Toolkit",
    version="0.1.0",
    transport="stdio",  # 或 "http"
    host="0.0.0.0",
    port=8080,
    project_root="/path/to/project",
    enabled_modules=["code_ops", "project_analysis", "workflow", "lsp"],
    max_file_size=10 * 1024 * 1024,  # 10MB
)
```

### 配置文件位置

- **服务端配置**: `src/mcp_server/config.py`
- **clangd 配置**: `.clangd` (项目根目录)
- **编译数据库**: `compile_commands.json` (C/C++ 项目)

## C/C++ 项目配置

### 1. 创建 .clangd 配置文件

```yaml
# .clangd
---
CompileFlags:
  Add: ["-std=c++17"]
Diagnostics:
  ClangTidy:
    Enable: true
```

### 2. 创建 compile_commands.json

```json
[
  {
    "directory": "/path/to/project",
    "command": "clang++ -std=c++17 -c main.cpp",
    "file": "main.cpp"
  }
]
```

或使用 CMake 生成：
```bash
cmake -DCMAKE_EXPORT_COMPILE_COMMANDS=ON ..
```

### 3. Conan 依赖

```txt
# conanfile.txt
[requires]
boost/1.81.0
fmt/9.1.0
```

## 架构设计

### 模块层次

```
┌─────────────────────────────────────┐
│         McpServer (server.py)       │
│  - 模块加载 / 工具注册               │
│  - STDIO/HTTP 传输处理               │
└─────────────────────────────────────┘
                   │
┌──────────────────┼──────────────────┐
│                  │                  │
▼                  ▼                  ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│ ToolsHandler│ │Resources... │ │Prompts...   │
└─────────────┘ └─────────────┘ └─────────────┘
       │
       ▼
┌─────────────────────────────────────┐
│          ToolModule 基类            │
│  (tools/base.py)                    │
└─────────────────────────────────────┘
       │
       ├──────────┬──────────┬────────┬────────┐
       ▼          ▼          ▼        ▼        ▼
┌─────────┐ ┌──────────┐ ┌────────┐ ┌────────────┐
│CodeOps  │ │Analysis  │ │Workflow│ │   LSP      │
│         │ │          │ │        │ │(clangd/    │
│         │ │          │ │        │ │ pyright)   │
└─────────┘ └──────────┘ └────────┘ └────────────┘
```

## 扩展开发

### 添加新工具模块

1. 在 `tools/` 目录下创建新模块文件：

```python
# tools/my_module.py
from .base import ToolModule, ToolDefinition, create_tool, json_schema

class MyModule(ToolModule):
    @property
    def category(self) -> str:
        return "my_module"

    def register_tools(self) -> list[ToolDefinition]:
        return [...]
```

2. 在 `tools/__init__.py` 中注册：

```python
from .my_module import MyModule

TOOL_MODULES["my_module"] = MyModule
```

3. 可选：更新 `config.py` 默认启用的模块列表

## API 参考

### 工具输入/输出格式

**输入** (JSON Schema)：
```json
{
  "type": "object",
  "properties": {
    "filepath": {"type": "string", "description": "文件路径"},
    "line": {"type": "integer", "description": "行号 (1-based)"},
    "column": {"type": "integer", "description": "列号 (1-based)"}
  },
  "required": ["filepath"]
}
```

**输出** (MCP 响应)：
```json
{
  "content": [
    {"type": "text", "text": "{\"success\": true, ...}"}
  ]
}
```

### 错误处理

工具错误通过 `ToolError` 抛出：

```python
raise ToolError("错误消息", {"details": "详细信息"})
```

## 安全性

- 文件操作限制在 `project_root` 内
- 文件大小限制 (`max_file_size`)
- 文件扩展名过滤 (`allowed_extensions`)
- 路径遍历防护

## 测试

```bash
# 测试服务器启动
.venv/bin/python -m src.mcp_server.server --list-tools

# 测试 STDIO 模式
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | \
  .venv/bin/python -m src.mcp_server.server stdio

# 测试 HTTP 模式
.venv/bin/python -m src.mcp_server.server http --port 8080
```

## 依赖

```toml
[dependencies]
mcp = ">=1.0.0"
fastapi = ">=0.115.0"
uvicorn = ">=0.32.0"
```

## 外部工具要求

### Python 支持
- **pyright** (推荐): `pip install pyright`
- **pylsp** (备选): `pip install python-lsp-server`

### C/C++ 支持
- **clangd**: macOS 自带 (Xcode CommandLineTools) 或从 https://clangd.llvm.org 安装
- **compile_commands.json**: C/C++ 项目编译数据库（可选但推荐）
- **conan**: C/C++ 包管理器（可选） https://conan.io

## 相关文档

- [MCP Specification](https://modelcontextprotocol.io/)
- [LSP Specification](https://microsoft.github.io/language-server-protocol/)
- [clangd Configuration](https://clangd.llvm.org/config)
- [Conan Documentation](https://docs.conan.io/)
- [Vcpkg Documentation](https://learn.microsoft.com/vcpkg/)

## 更新日志

### v0.2.0 (当前版本)
- 添加 Python LSP 支持 (pyright/pylsp)
- 添加 C/C++ 代码质量分析
- 添加 C/C++ 依赖分析 (CMake, Conan, vcpkg)
- 添加入口点检测 (Python 和 C/C++)
- 更新所有 LSP 工具支持多语言

### v0.1.0
- 初始版本
- 22 个工具：5 CodeOps + 4 Analysis + 5 Workflow + 8 LSP
- STDIO 和 HTTP 传输支持
- clangd 集成
