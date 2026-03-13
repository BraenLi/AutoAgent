# Auto Agent

一个灵活的 Agent 应用框架，用于构建各种 AI 助手。

## 📚 文档

所有文档已移至 `docs/` 目录：

- **[文档首页](docs/index.md)** - 文档导航
- **[项目介绍](docs/README.md)** - 项目说明和快速开始
- **[快速入门](docs/QUICKSTART.md)** - 详细使用指南
- **[架构设计](docs/ARCHITECTURE.md)** - 技术架构说明
- **[项目总结](docs/PROJECT_SUMMARY.md)** - 项目总结

## 🏗️ 项目结构

```
AutoAgent/
├── config/              # 配置文件
│   └── pyproject.toml   # 项目配置
├── docs/                # 文档目录
│   ├── index.md         # 文档首页
│   ├── README.md        # 项目介绍
│   ├── QUICKSTART.md    # 快速入门
│   ├── ARCHITECTURE.md  # 架构设计
│   └── PROJECT_SUMMARY.md # 项目总结
├── src/                 # 源代码
│   ├── core/            # 核心模块
│   ├── agents/          # Agent 实现
│   ├── mcp/             # MCP 客户端
│   └── deployments/     # 部署模块
├── tests/               # 测试
├── examples/            # 使用示例
├── skills/              # Skill 定义
└── memory/              # 记忆存储
```

## 🚀 快速开始

```bash
# 安装依赖
uv pip install -e ".[dev]" -i https://pypi.tuna.tsinghua.edu.cn/simple

# 设置 API Key
export ANTHROPIC_API_KEY=your-key

# 运行测试
.venv/bin/python -m pytest tests/ -v

# 使用 CLI
.venv/bin/python -m deployments.cli run --agent coder --interactive
```

详细使用说明请查看 [docs/QUICKSTART.md](docs/QUICKSTART.md)

## ✅ 测试状态

- 21 个测试全部通过
