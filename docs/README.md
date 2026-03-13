# Auto Agent

一个灵活的 Agent 应用框架，用于构建各种 AI 助手。

## 功能特性

- **基于 PydanticAI**: 使用强大的 PydanticAI 框架作为 Agent 核心
- **MCP 客户端**: 支持连接外部 MCP 服务获取工具和能力
- **Markdown 记忆管理**: 短期记忆和长期记忆都通过 Markdown 文件维护
- **Skill 系统**: 支持通过 Markdown 文件动态扩展技能
- **多种部署方式**:
  - CLI: 命令行交互
  - Web: FastAPI REST API
  - Channel: Slack/Discord 等 IM 平台集成

## 技术栈

- Python 3.11+
- UV (包管理)
- PydanticAI (Agent 框架)
- FastAPI (Web 服务)
- MCP (Model Context Protocol)

## 快速开始

### 安装依赖

```bash
# 使用 UV 安装依赖
uv install

# 开发环境
uv install --with dev

# 包含 Channel 支持
uv install --with channel
```

### 配置环境变量

```bash
# 如果使用 Claude API
export ANTHROPIC_API_KEY=your-api-key
```

### CLI 使用

```bash
# 交互式模式
auto-agent run --agent coder --interactive

# 单次查询
auto-agent run --agent coder --prompt "帮我写一个 Python 函数"

# 列出可用 Agent
auto-agent list

# 查看 Skills
auto-agent skills

# 查看记忆
auto-agent memory --agent coder
```

### Web API 使用

```bash
# 启动 Web 服务
uvicorn deployments.web:app --reload

# 访问 API 文档
# http://localhost:8000/docs
```

### 使用示例

#### 创建自定义 Agent

```python
from agents import Agent, AgentConfig

class MyCustomAgent(Agent):
    def __init__(self):
        config = AgentConfig(
            name="my_agent",
            model="claude-sonnet-4-6-20251101",
            system_prompt="You are a helpful assistant.",
        )
        super().__init__(config=config)

    def get_capabilities(self) -> list[str]:
        return ["custom_capability"]

    @self.register_tool(description="My custom tool")
    async def my_tool(self, param: str) -> str:
        return f"Result: {param}"

# 使用
agent = MyCustomAgent()
result = await agent.run("Help me with something")
```

#### 创建 Skill

在 `skills/` 目录创建 Markdown 文件：

```markdown
# My Skill

<!-- description: Description of what this skill does -->
<!-- triggers: keyword1, keyword2 -->

## Content

The actual skill content and instructions.

## Examples

- Example usage 1
- Example usage 2
```

#### 连接 MCP 服务

```python
from mcp import MCPClient

client = MCPClient()

# 注册 MCP 服务器
client.register_server(
    name="filesystem",
    command="npx",
    args=["-y", "@modelcontextprotocol/server-filesystem", "."],
)

# 连接并使用
async with client.connect("filesystem"):
    tools = await client.list_tools("filesystem")
    result = await client.call_tool("filesystem", "read_file", path="example.txt")
```

## 项目结构

```
auto-agent/
├── config/
│   └── pyproject.toml     # 项目配置
├── docs/
│   ├── README.md          # 项目说明
│   ├── ARCHITECTURE.md    # 架构设计文档
│   ├── QUICKSTART.md      # 快速入门指南
│   └── PROJECT_SUMMARY.md # 项目总结
├── src/
│   ├── __init__.py
│   ├── core/               # 核心模块
│   │   ├── agent.py        # Agent 基类
│   │   ├── memory.py       # Markdown 记忆管理
│   │   ├── skill.py        # Skill 系统
│   │   └── registry.py     # 注册中心
│   ├── mcp/
│   │   └── client.py       # MCP 客户端
│   ├── agents/             # Agent 实现
│   │   ├── coder.py        # 编码助手
│   │   └── automation.py   # 自动化助手
│   ├── deployments/        # 部署方式
│   │   ├── cli.py          # CLI
│   │   ├── web.py          # Web API
│   │   └── channel.py      # IM 渠道
│   └── skills/             # Skill 定义
├── memory/                 # 记忆存储
├── examples/               # 使用示例
└── tests/                  # 测试
```

## 开发

```bash
# 运行测试
pytest

# 代码检查
ruff check src/

# 类型检查
mypy src/
```

## 许可证

MIT
