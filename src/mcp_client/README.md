# MCP Client - MCP 客户端

MCP Client 用于连接到外部 MCP 服务器，支持 STDIO 传输协议和配置驱动的服务器管理。

## 快速开始

### 1. 基本使用

```python
from mcp_client.client import MCPClient

# 创建客户端
client = MCPClient()

# 添加服务器配置
client.add_server(
    name="local",
    command="python",
    args=["-m", "src.mcp_server.server", "stdio"],
)

# 连接并使用
async with client.connect("local") as session:
    # 列出工具
    tools = await client.list_tools("local")

    # 调用工具
    result = await client.call_tool(
        "local",
        "read_file",
        filepath="src/main.py",
    )
```

### 2. 使用配置文件

#### 创建配置

```python
from mcp_client.client import MCPClient

client = MCPClient()

# 创建默认配置（自动包含本地服务器）
config = client.create_default_config(include_local_server=True)
config.save("mcp_config.json")
```

#### 加载配置

```python
# 从文件加载
client = MCPClient.from_config("mcp_config.json")

# 或从字典加载
client = MCPClient.from_dict({
    "servers": {
        "local": {
            "command": "python",
            "args": ["-m", "src.mcp_server.server", "stdio"],
        }
    },
    "default_server": "local"
})
```

#### 配置文件格式

```json
{
  "servers": {
    "local": {
      "command": "/path/to/python",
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

也支持 YAML 格式：

```yaml
servers:
  local:
    command: python
    args:
      - -m
      - src.mcp_server.server
      - stdio
    description: Local AI Coding Toolkit MCP Server
    auto_start: true
    timeout: 30
default_server: local
project_root: /path/to/project
log_level: INFO
```

### 3. 使用工厂函数

```python
from mcp_client.client import create_client

# 从配置文件创建
client = create_client(config_file="mcp_config.json")

# 从配置字典创建
client = create_client(config_dict={
    "servers": {"local": {"command": "python", "args": [...]}}
})

# 创建默认客户端（自动包含本地服务器）
client = create_client()
```

## API 参考

### MCPClient 类

#### 初始化

```python
client = MCPClient(config=None)
```

- `config`: 可选的 `MCPClientConfig` 实例

#### 配置方法

```python
# 创建默认配置
config = client.create_default_config(include_local_server=True)

# 保存配置
client.save_config("mcp_config.json")

# 加载配置
client.load_config("mcp_config.json")
```

#### 服务器管理

```python
# 添加 Python 模块服务器
client.add_local_server(
    name="local",
    module="src.mcp_server.server",
    args=["--option", "value"],  # 可选
    env={"VAR": "value"},        # 可选
    cwd="/path/to/project",      # 可选
)

# 添加 NPX 服务器
client.add_npx_server(
    name="filesystem",
    package="@modelcontextprotocol/server-filesystem",
    args=["/path/to/allowed/dir"],
)

# 添加自定义服务器
client.add_server(
    name="custom",
    command="python",
    args=["-m", "module", "stdio"],
    env={},
    description="Custom server",
    cwd=None,
    auto_start=True,
    timeout=30,
)

# 获取服务器配置
config = client.get_server_config("local")

# 移除服务器
client.remove_server("local")

# 列出已注册的服务器
servers = client.get_registered_servers()
```

#### 连接管理

```python
# 连接到单个服务器
async with client.connect("local") as session:
    # 使用 session

# 同时连接到多个服务器
async with client.connect_multiple(["local", "filesystem"]) as sessions:
    # sessions 是 {name: session} 字典
    local_session = sessions["local"]
```

#### 工具调用

```python
# 调用工具（自动连接如果未连接）
result = await client.call_tool("local", "read_file", filepath="test.py")

# 列出工具
tools = await client.list_tools("local")  # 特定服务器
all_tools = await client.list_tools()     # 所有服务器

# 检查连接状态
is_connected = client.is_connected("local")
```

#### 资源访问

```python
# 列出资源
resources = await client.list_resources("local")

# 读取资源
content = await client.read_resource("local", "file:///path/to/file")
```

### MCPClientConfig 类

#### 属性

- `servers`: `dict[str, MCPServerConfig]` - 服务器配置字典
- `default_server`: `str | None` - 默认服务器名称
- `project_root`: `str | None` - 项目根目录
- `log_level`: `str` - 日志级别

#### 类方法

```python
# 从字典创建
config = MCPClientConfig.from_dict({...})

# 从文件创建
config = MCPClientConfig.from_file("config.json")
# 或 MCPClientConfig.from_file("config.yaml")

# 转换为字典
data = config.to_dict()

# 保存到文件
config.save("config.json")
```

### MCPServerConfig 类

#### 属性

- `name`: `str` - 服务器名称
- `command`: `str` - 启动命令
- `args`: `list[str]` - 命令行参数
- `env`: `dict[str, str]` - 环境变量
- `description`: `str` - 描述
- `cwd`: `str | None` - 工作目录
- `auto_start`: `bool` - 是否自动启动（默认：True）
- `timeout`: `int` - 连接超时（秒，默认：30）

## 高级用法

### 1. 多服务器连接

```python
async with client.connect_multiple(["local", "filesystem", "git"]) as sessions:
    # 并行使用多个服务器
    local_tools = await client.list_tools("local")
    fs_tools = await client.list_tools("filesystem")
```

### 2. 为 Agent 集成创建工具

```python
# 为 PydanticAI Agent 创建工具包装
tools = client.create_agent_tools()
# 返回：{"local_read_file": async fn, "local_write_file": async fn, ...}
```

### 3. 自动连接

`call_tool` 方法会在未连接时自动建立连接：

```python
# 无需显式连接
result = await client.call_tool("local", "read_file", filepath="test.py")
```

### 4. 默认服务器

```python
# 获取默认服务器
default = client.get_default_server()

# 使用默认服务器
async with client.connect(default) as session:
    ...
```

## 环境变量

- `MCP_PROJECT_ROOT`: 项目根目录（如果未在配置中指定）

## 全局客户端

```python
from mcp_client.client import get_mcp_client

# 获取或创建全局客户端实例
client = get_mcp_client()
```

## 错误处理

```python
from mcp_client.client import MCPClient

client = MCPClient()

try:
    async with client.connect("nonexistent") as session:
        ...
except ValueError as e:
    # 服务器未注册
    print(e)

try:
    result = await client.call_tool("local", "tool_name", ...)
except RuntimeError as e:
    # 连接丢失或工具错误
    print(e)
```

## 示例

### 完整示例

```python
import asyncio
from mcp_client.client import MCPClient

async def main():
    # 创建客户端并配置
    client = MCPClient()
    client.add_local_server("coding-toolkit", "src.mcp_server.server")

    # 连接并使用工具
    async with client.connect("coding-toolkit") as session:
        # 读取文件
        result = await client.call_tool(
            "coding-toolkit",
            "read_file",
            filepath="src/main.py",
        )
        print(f"文件内容：{result[0].text}")

        # 搜索代码
        result = await client.call_tool(
            "coding-toolkit",
            "search_code",
            pattern="def main",
            path="src",
        )
        print(f"搜索结果：{result[0].text}")

        # 分析项目
        result = await client.call_tool(
            "coding-toolkit",
            "analyze_dependencies",
            path=".",
        )
        print(f"依赖分析：{result[0].text}")

asyncio.run(main())
```

### 使用配置文件

```python
import asyncio
from mcp_client.client import MCPClient

async def main():
    # 首次运行：创建配置
    client = MCPClient()
    config = client.create_default_config()
    config.save("mcp_config.json")
    print("配置已保存到 mcp_config.json")

    # 后续运行：加载配置
    client = MCPClient.from_config("mcp_config.json")

    # 使用默认服务器
    default_server = client.get_default_server()
    print(f"默认服务器：{default_server}")

    async with client.connect(default_server) as session:
        tools = await client.list_tools(default_server)
        print(f"可用工具：{len(tools)}")

asyncio.run(main())
```

## 相关文档

- [MCP Server 文档](../mcp_server/README.md)
- [MCP Specification](https://modelcontextprotocol.io/)
- [示例项目](../../examples/README.md)
