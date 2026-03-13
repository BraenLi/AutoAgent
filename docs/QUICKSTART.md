# Auto Agent 快速入门指南

## 1. 环境准备

### 安装 Python
需要 Python 3.11 或更高版本。

### 安装 UV (如果未安装)
```bash
pip install uv -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 2. 安装依赖

```bash
# 进入项目目录
cd AutoAgent

# 安装项目依赖（使用清华大学镜像源）
uv pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 3. 配置 API Key

设置 Anthropic API Key：
```bash
export ANTHROPIC_API_KEY=your-api-key-here
```

或者创建 `.env` 文件：
```bash
echo "ANTHROPIC_API_KEY=your-api-key-here" > .env
```

## 4. 快速测试

### 运行测试套件
```bash
.venv/bin/python -m pytest tests/ -v
```

预期输出：21 个测试全部通过

### 运行示例代码
```bash
.venv/bin/python examples/usage_examples.py
```

## 5. 使用 CLI

### 交互式模式
```bash
.venv/bin/python -m deployments.cli run --agent coder --interactive
```

### 单次查询
```bash
.venv/bin/python -m deployments.cli run \
  --agent coder \
  --prompt "帮我写一个计算斐波那契数列的 Python 函数"
```

### 查看可用命令
```bash
.venv/bin/python -m deployments.cli --help
```

## 6. 启动 Web 服务

```bash
.venv/bin/python -m uvicorn deployments.web:app --reload --host 0.0.0.0 --port 8000
```

访问 API 文档：http://localhost:8000/docs

### 测试 Web API
```bash
# 列出 Agent
curl http://localhost:8000/agents

# 发送消息
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello", "agent": "coder"}'
```

## 7. 创建自定义 Agent

创建文件 `my_agent.py`：

```python
import asyncio
from core import Agent, AgentConfig

class MyAssistant(Agent):
    """我的个性化助手。"""

    def __init__(self):
        config = AgentConfig(
            name="my_assistant",
            model="claude-sonnet-4-6-20251101",
            system_prompt="你是一个有帮助的 AI 助手。",
        )
        super().__init__(config=config)

    def get_capabilities(self) -> list[str]:
        return ["general_assistant", "question_answering"]

    @self.register_tool(description="获取当前时间")
    async def get_current_time(self) -> str:
        """获取当前时间。"""
        from datetime import datetime
        return datetime.now().isoformat()

async def main():
    agent = MyAssistant()
    result = await agent.run("现在是什么时间？")
    print(result.data)

if __name__ == "__main__":
    asyncio.run(main())
```

运行：
```bash
.venv/bin/python my_agent.py
```

## 8. 创建自定义 Skill

在 `skills/` 目录下创建 Markdown 文件，例如 `skills/code_review.md`：

```markdown
# Code Review

<!-- description: 代码审查最佳实践 -->
<!-- triggers: code review, 代码审查，review -->

## Content

### 代码审查清单

1. **功能正确性**
   - 代码是否实现了预期功能？
   - 是否有边界情况未处理？

2. **代码质量**
   - 代码是否简洁清晰？
   - 是否有重复代码？

3. **安全性**
   - 是否有安全漏洞？
   - 输入是否经过验证？

4. **性能**
   - 是否有性能问题？
   - 是否有更高效实现方式？

## Examples

- 请审查这段代码
- 这个函数有什么潜在问题？
```

## 9. 管理记忆

### 查看记忆
```bash
.venv/bin/python -m deployments.cli memory --agent coder
```

### 查看特定记忆
```bash
.venv/bin/python -m deployments.cli memory \
  --agent coder \
  --key project_conventions
```

### 清除会话记忆
```bash
.venv/bin/python -m deployments.cli clear --agent coder -y
```

## 10. 连接 MCP 服务

创建文件 `mcp_example.py`：

```python
import asyncio
from mcp import MCPClient

async def main():
    client = MCPClient()

    # 注册文件系统 MCP 服务
    client.register_server(
        name="filesystem",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-filesystem", "."],
    )

    # 连接并使用
    async with client.connect("filesystem"):
        # 列出可用工具
        tools = await client.list_tools("filesystem")
        print("Available tools:", tools)

        # 读取文件
        result = await client.call_tool(
            "filesystem",
            "read_file",
            path="README.md"
        )
        print("File content:", result)

if __name__ == "__main__":
    asyncio.run(main())
```

## 常见问题

### 1. 找不到模块错误
确保使用 `.venv/bin/python` 运行 Python 脚本。

### 2. API Key 错误
检查 `ANTHROPIC_API_KEY` 环境变量是否正确设置。

### 3. 端口已被占用
如果 8000 端口被占用，使用其他端口：
```bash
uvicorn auto_agent.deployments.web:app --port 8001
```

## 下一步

- 阅读 [ARCHITECTURE.md](ARCHITECTURE.md) 了解详细架构
- 查看 [examples/usage_examples.py](examples/usage_examples.py) 获取更多示例
- 运行测试了解各模块功能

## 获取帮助

```bash
# CLI 帮助
.venv/bin/python -m auto_agent.deployments.cli --help

# 特定命令帮助
.venv/bin/python -m auto_agent.deployments.cli run --help
```
