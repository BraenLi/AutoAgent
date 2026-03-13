# AutoAgent - 依赖安装指南

本文档说明如何安装和使用 AutoAgent 项目的依赖项。

## 目录结构

```
AutoAgent/
├── requirements.txt              # 完整依赖列表 (pip)
├── config/
│   └── pyproject.toml           # 项目配置和依赖 (uv/pip)
└── src/
    └── mcp_server/
        └── requirements.txt     # MCP Server 最小依赖
```

## 安装方式

### 方式 1: 使用 uv (推荐)

[uv](https://github.com/astral-sh/uv) 是一个快速的 Python 包管理器。

```bash
# 安装 uv (如果尚未安装)
curl -LsSf https://astral.sh/uv/install.sh | sh

# 进入项目目录
cd /Users/lgen/Users/lgen/AutoAgent

# 创建虚拟环境并安装依赖
uv venv
source .venv/bin/activate

# 安装所有依赖
uv pip install -r requirements.txt

# 或使用 pyproject.toml
uv pip install -e config/
```

### 方式 2: 使用 pip

```bash
# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # macOS/Linux
# 或 .venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 方式 3: 使用 pyproject.toml

```bash
# 基础安装
pip install ./config

# 开发模式安装
pip install -e ./config[dev]

# 完整安装 (包含所有可选依赖)
pip install -e ./config[all]
```

## 可选依赖

### LLM 提供商

安装所有支持的 LLM 提供商：

```bash
# uv
uv pip install 'anthropic>=0.80.0' 'openai>=2.0.0' 'mistralai>=2.0.0' \
    'google-genai>=1.0.0' 'groq>=1.0.0' 'cohere>=5.0.0' 'xai-sdk>=1.0.0'

# pip
pip install 'anthropic>=0.80.0' 'openai>=2.0.0' 'mistralai>=2.0.0' \
    'google-genai>=1.0.0' 'groq>=1.0.0' 'cohere>=5.0.0' 'xai-sdk>=1.0.0'
```

或使用 pyproject.toml：

```bash
pip install -e ./config[llm]
```

### Token 管理

```bash
pip install tiktoken tokenizers
# 或
pip install -e ./config[token]
```

### 观测性工具

```bash
pip install logfire opentelemetry-api opentelemetry-sdk \
    opentelemetry-instrumentation-httpx
# 或
pip install -e ./config[observability]
```

### MCP Server LSP 支持

MCP Server 需要外部语言服务器：

```bash
# Python 语言服务器
pip install pyright
# 或
pip install python-lsp-server

# C/C++ 语言服务器 (clangd)
# macOS: 自带 (Xcode Command Line Tools)
# Linux: sudo apt install clangd
# 详见：https://clangd.llvm.org/installation
```

## 验证安装

```bash
# 检查 Python 版本
python --version  # 应该 >= 3.11

# 检查主要包
python -c "import pydantic_ai; print(pydantic_ai.__version__)"
python -c "import mcp; print(mcp.__version__)"
python -c "import fastapi; print(fastapi.__version__)"

# 运行测试
pytest tests/ -v
```

## 快速开始

```bash
# 1. 克隆/进入项目
cd /Users/lgen/Users/lgen/AutoAgent

# 2. 创建虚拟环境
uv venv
source .venv/bin/activate

# 3. 安装依赖
uv pip install -r requirements.txt

# 4. 启动 MCP Server
python -m src.mcp_server.server stdio

# 5. 或使用 CLI
auto-agent
```

## 依赖说明

### 核心依赖

| 包 | 用途 |
|---|---|
| pydantic-ai | AI Agent 框架 |
| pydantic | 数据验证 |
| mcp | MCP 协议支持 |
| fastapi/uvicorn | Web API 服务 |
| typer/rich | CLI 界面 |
| aiohttp/httpx | HTTP 客户端 |
| structlog | 日志记录 |

### LLM 提供商

| 包 | 提供商 |
|---|---|
| anthropic | Claude (Anthropic) |
| openai | GPT (OpenAI) |
| mistralai | Mistral (Mistral AI) |
| google-genai | Gemini (Google) |
| groq | Llama (Groq) |
| cohere | Cohere |
| xai-sdk | Grok (xAI) |

### 观测工具

| 包 | 用途 |
|---|---|
| logfire | Logfire 观测平台 |
| opentelemetry-* | OpenTelemetry 标准追踪 |

## 故障排除

### 问题：安装失败

```bash
# 清除缓存重试
pip cache purge
pip install -r requirements.txt --no-cache-dir

# 或使用 uv
uv pip install -r requirements.txt --no-cache
```

### 问题：Python 版本不兼容

确保使用 Python 3.11 或更高版本：

```bash
python --version

# 使用 uv 管理 Python 版本
uv python install 3.12
uv venv --python 3.12
```

### 问题：依赖冲突

```bash
# 创建新的虚拟环境
rm -rf .venv
uv venv
uv pip install -r requirements.txt
```

## 更新依赖

```bash
# 更新所有包
uv pip install -r requirements.txt --upgrade

# 更新单个包
uv pip install --upgrade pydantic-ai

# 更新 pyproject.toml 定义的包
uv pip install -e ./config --upgrade
```

## 国内镜像

项目已配置清华镜像源（在 `config/pyproject.toml` 中）：

```toml
[[tool.uv.index]]
name = "tsinghua"
url = "https://pypi.tuna.tsinghua.edu.cn/simple"
default = true
```

使用 pip 时手动指定：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 相关文档

- [MCP Server 文档](src/mcp_server/README.md)
- [MCP Client 文档](src/mcp_client/README.md)
- [示例项目](examples/README.md)
