# LSP 测试项目

用于测试 MCP Server LSP 工具集的示例项目集合。

## 目录结构

```
examples/
├── .clangd                     # clangd 配置
├── compile_commands.json       # C/C++ 编译数据库
├── test_lsp_tools.py           # LSP 工具测试脚本
├── test-cpp/                   # C++ 测试项目
│   ├── CMakeLists.txt
│   ├── README.md
│   ├── main.cpp               # 包含类、模板、继承等
│   ├── math_utils.h           # 头文件
│   └── math_utils.cpp         # 实现文件
├── test-c/                     # C 测试项目
│   ├── CMakeLists.txt
│   ├── README.md
│   └── main.c                 # 包含结构体、回调等
└── test-python/                # Python 测试项目
    ├── pyproject.toml
    ├── README.md
    ├── main.py                # 包含类、装饰器、泛型等
    └── utils.py               # 工具函数模块
```

## 测试的功能

### C++ 项目 (test-cpp)
- 类和继承 (`Shape`, `Rectangle`, `Circle`)
- 虚函数和多态
- 模板类 (`Container<T>`)
- 命名空间 (`utils`, `math`)
- 智能指针 (`std::unique_ptr`)
- 运算符重载 (`Point::operator+`)
- 结构体和枚举

### C 项目 (test-c)
- 结构体 (`Point`, `StringBuffer`)
- 函数指针和回调
- 枚举和联合体
- 递归函数
- 动态内存管理
- 排序算法

### Python 项目 (test-python)
- 数据类 (`@dataclass`)
- 抽象基类 (`ABC`)
- 泛型 (`Generic[T]`)
- 装饰器 (`@log_call`, `@retry`)
- 上下文管理器 (`Timer`)
- 类型注解
- 枚举 (`Enum`)

## 使用方法

### 1. 测试项目分析工具

```bash
# 测试依赖分析
.venv/bin/python -c "
from mcp_client.client import MCPClient
import asyncio
import sys

async def test():
    client = MCPClient()
    client.add_server('test', sys.executable, ['-m', 'src.mcp_server.server', 'stdio'])
    async with client.connect('test') as session:
        result = await client.call_tool('test', 'analyze_dependencies', path='examples/test-python')
        print(result[0].text)

asyncio.run(test())
"
```

### 2. 使用配置文件

```python
from mcp_client.client import MCPClient

# 创建默认配置（包含本地服务器）
client = MCPClient()
config = client.create_default_config(include_local_server=True)
config.save('mcp_config.json')

# 从配置文件加载
client = MCPClient.from_config('mcp_config.json')

# 使用工厂函数
from mcp_client.client import create_client
client = create_client(config_file='mcp_config.json')
```

### 3. 测试 LSP 工具

```bash
# 运行测试脚本
.venv/bin/python examples/test_lsp_tools.py
```

### 4. 手动测试 LSP 功能

```bash
# 启动 MCP Server
.venv/bin/python -m src.mcp_server.server stdio

# 然后在另一个终端使用 MCP 客户端连接
```

## 测试的工具

### 项目分析工具
| 工具 | 测试内容 |
|------|----------|
| `analyze_dependencies` | Python (pyproject.toml), C++ (CMakeLists.txt) |
| `find_entry_points` | Python (main.py), C++ (main(), CMake) |
| `check_code_quality` | Python AST 分析，C++ 静态分析 |

### LSP 工具 (需要安装对应的语言服务器)
| 工具 | C/C++ | Python |
|------|-------|--------|
| `go_to_definition` | clangd | pyright/pylsp |
| `find_references` | clangd | pyright/pylsp |
| `get_hover_info` | clangd | pyright/pylsp |
| `get_document_symbols` | clangd | pyright/pylsp |
| `get_diagnostics` | clangd | pyright/pylsp |
| `format_document` | clang-format | black/autopep8 |
| `rename_symbol` | clangd | pyright/pylsp |
| `get_completion` | clangd | pyright/pylsp |

## 语言服务器安装

### C/C++ (clangd)
macOS 自带，或从 https://clangd.llvm.org 安装

### Python (pyright)
```bash
pip install pyright
```

### Python (pylsp - 备选)
```bash
pip install python-lsp-server
```

## 测试结果示例

### analyze_dependencies (Python)
```json
{
  "project_root": "examples/test-python",
  "dependencies": {
    "production": [],
    "development": [],
    "build": []
  }
}
```

### find_entry_points (C++)
```json
{
  "entry_points": [
    {"type": "cmake_executable", "name": "test_cpp"},
    {"type": "cpp_file", "name": "main.cpp", "has_main_function": true}
  ]
}
```

### check_code_quality (Python)
```json
{
  "analyzed_files": 2,
  "python_files": 2,
  "total_issues": 1,
  "issues": [
    {"function": "main", "issue": "long_function", "value": 66}
  ]
}
```
