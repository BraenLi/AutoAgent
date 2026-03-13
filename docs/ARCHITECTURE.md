# Auto Agent 架构设计文档

## 项目概述

Auto Agent 是一个灵活的 Agent 应用框架，用于构建各种 AI 助手。该框架基于 PydanticAI 和 MCP 协议，支持 CLI、Web 和 IM 渠道等多种部署方式。

## 架构设计

### 核心模块

```
src/
├── core/              # 核心抽象层
│   ├── agent.py       # Agent 基类
│   ├── memory.py      # Markdown 记忆管理
│   ├── skill.py       # Skill 系统
│   └── registry.py    # 组件注册中心
├── mcp/               # MCP 客户端层
│   └── client.py      # MCP Client 实现
├── agents/            # Agent 实现层
│   ├── coder.py       # 编码助手
│   └── automation.py  # 自动化助手
├── deployments/       # 部署层
│   ├── cli.py         # CLI 部署
│   ├── web.py         # Web API (FastAPI)
│   └── channel.py     # IM 渠道 (Slack/Discord)
├── skills/            # Skill 定义 (Markdown)
└── memory/            # 记忆存储 (Markdown)
```

### 模块关系

```
┌─────────────────────────────────────────────────────────┐
│                    Deployments                          │
│         CLI  │  Web (FastAPI)  │  Channel (IM)         │
└─────────────────────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────┐
│                     Agents                              │
│    CoderAgent  │  AutomationAgent  │  CustomAgent      │
└─────────────────────────────────────────────────────────┘
                            │
        ┌───────────────────┼───────────────────┐
        ▼                   ▼                   ▼
┌───────────────┐  ┌───────────────┐  ┌───────────────┐
│    Memory     │  │     Skill     │  │     MCP       │
│   Manager     │  │   Manager     │  │    Client     │
└───────────────┘  └───────────────┘  └───────────────┘
        │                   │                   │
        ▼                   ▼                   ▼
  Markdown Files     Markdown Files      External MCP
  (会话/知识)         (技能定义)          Servers
```

## 核心设计

### 1. Agent 基类设计

**职责**:
- 封装 PydanticAI Agent
- 集成 Memory 和 Skill 系统
- 提供工具注册机制
- 支持 MCP 客户端集成

**关键方法**:
- `run()`: 执行 Agent 查询
- `register_tool()`: 注册工具
- `save_memory()`: 保存长期记忆
- `get_memory()`: 获取长期记忆

### 2. MemoryManager (记忆管理)

**设计原则**:
- 使用 Markdown 文件存储，便于阅读和维护
- 分离短期记忆（会话）和长期记忆（知识）
- 支持搜索和上下文构建

**存储结构**:
```
memory/
└── agents/
    └── {agent_name}/
        ├── session.md           # 短期会话记忆
        └── knowledge/           # 长期知识记忆
            ├── topic1.md
            └── topic2.md
```

### 3. SkillManager (技能系统)

**设计原则**:
- 技能通过 Markdown 文件定义
- 支持元数据标注（描述、触发词、参数）
- 支持动态加载和热更新

**技能文件格式**:
```markdown
# Skill Name

<!-- description: 技能描述 -->
<!-- triggers: 触发词 1, 触发词 2 -->
<!-- parameters: [{"name": "param", "type": "str"}] -->

## Content

技能的具体内容和指令

## Examples

- 使用示例 1
- 使用示例 2
```

### 4. MCP Client

**功能**:
- 连接外部 MCP 服务器
- 发现和调用 MCP 工具
- 访问 MCP 资源

**使用方式**:
```python
client = MCPClient()
client.register_server("filesystem", "npx", ["-y", "@mcp/server-filesystem"])
async with client.connect("filesystem"):
    result = await client.call_tool("filesystem", "read_file", path="test.txt")
```

### 5. Registry (注册中心)

**职责**:
- 集中管理 Agent、Tool、Skill
- 支持装饰器注册
- 提供全局访问点

## 部署方式

### CLI 部署
- 使用 Typer 框架
- 支持交互式和单次查询模式
- 提供内存和技能管理命令

### Web 部署
- 使用 FastAPI 框架
- RESTful API 设计
- 支持流式响应
- 会话管理

### Channel 部署
- 支持 Slack (Socket Mode)
- 支持 Discord
- 统一的事件处理接口

## 扩展机制

### 1. 自定义 Agent
继承 `Agent` 基类，添加特定能力：
```python
class MyAgent(Agent):
    def get_capabilities(self) -> list[str]:
        return ["custom_capability"]

    @self.register_tool(description="My tool")
    async def my_tool(self, param: str) -> str:
        return result
```

### 2. 动态 Skill
在 `skills/` 目录添加 Markdown 文件即可自动加载

### 3. MCP 工具集成
通过 MCP Client 连接外部 MCP 服务获取工具

### 4. Agent 即 Tool
Agent 可以作为其他 Agent 的工具使用，实现协作

## 技术栈

| 组件 | 技术 | 说明 |
|------|------|------|
| 包管理 | UV | 快速依赖管理 |
| Agent 框架 | PydanticAI | 基于 Pydantic 的 AI 框架 |
| MCP | MCP SDK | Model Context Protocol |
| CLI | Typer | Python CLI 框架 |
| Web | FastAPI | 高性能 Web 框架 |
| 测试 | pytest | Python 测试框架 |

## 使用示例

### 快速开始
```bash
# 安装依赖
uv pip install -e ".[dev]"

# 设置 API Key
export ANTHROPIC_API_KEY=your-key

# CLI 使用
auto-agent run --agent coder --interactive

# Web 服务
uvicorn deployments.web:app --reload
```

### 编码助手
```python
from agents.coder import CoderAgent

agent = CoderAgent()
result = await agent.run("帮我写一个 Python 函数")
print(result.data)
```

### 自动化任务
```python
from agents.automation import AutomationAgent

agent = AutomationAgent()
agent.create_workflow("my_workflow", steps=[...])
result = await agent.execute_workflow("my_workflow")
```

## 测试

运行测试：
```bash
.venv/bin/python -m pytest tests/ -v
```

测试结果：
- 21 个测试全部通过
- 覆盖核心模块和 Agent 模块

## 下一步建议

1. **增强功能**:
   - 添加更多预定义 Agent（数据分析、文档处理等）
   - 实现 Agent 间的协作机制
   - 添加工作流可视化界面

2. **优化改进**:
   - 实现记忆压缩和摘要
   - 添加技能版本控制
   - 优化 MCP 连接池管理

3. **部署增强**:
   - Docker 容器化支持
   - Kubernetes 部署配置
   - 更多 IM 平台支持（微信、钉钉等）

4. **监控和日志**:
   - 集成 Structlog 日志
   - 添加性能监控
   - 实现分布式追踪
