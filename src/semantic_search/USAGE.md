# Semantic Search MCP Server - 使用指南

## 目录结构

```
src/semantic_search/
├── server.py              # 主服务器实现
├── __init__.py            # 包初始化
├── pyproject.toml         # 项目配置
├── README.md              # 文档
└── claude_mcp_example.json # Claude 配置示例
```

## 快速启动

### 1. 启动服务器

```bash
# STDIO 模式（用于 Claude Code）
.venv/bin/python -m src.semantic_search.server stdio

# HTTP 模式
.venv/bin/python -m src.semantic_search.server http --port 8081
```

### 2. 设置环境变量

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export MCP_PROJECT_ROOT="/path/to/your/codebase"
```

## 接入 Claude Code

### 方法 1：使用 MCP 配置文件

编辑 `~/.claude/mcp.json`（全局）或项目根目录的 `.claude/mcp.json`：

```json
{
  "mcpServers": {
    "semantic-search": {
      "command": ".venv/bin/python",
      "args": ["-m", "src.semantic_search.server", "stdio"],
      "cwd": "/Users/lgen/Users/lgen/AutoAgent",
      "env": {
        "ANTHROPIC_API_KEY": "your-api-key",
        "MCP_PROJECT_ROOT": "/path/to/your/project"
      }
    }
  }
}
```

### 方法 2：在对话中启动

在 Claude Code 中输入：

```
我要使用 semantic search MCP server 搜索代码
```

Claude Code 会自动检测到可用的 MCP 配置。

## 工具使用示例

### 1. 构建索引

首次使用或代码变更时需要构建索引：

```
# 基础索引（快速）
build_index()

# LLM 增强索引（推荐，支持中文搜索）
build_index(llm_enhance=True, llm_model="claude-sonnet-4-6")

# 索引特定目录
build_index(scope="src/auth")
```

### 2. 中文语义搜索

```
# 搜索用户认证相关代码
search_by_concept(concept="用户认证")

# 搜索数据库连接
search_by_concept(concept="数据库连接池")

# 搜索日志功能
search_by_concept(concept="日志记录")
```

### 3. 关键词搜索

```
# 搜索特定类或函数
search_by_keyword(keyword="UserService")

# 只搜索函数
search_by_keyword(keyword="login", entity_type="function")
```

### 4. 查看语义摘要

```
# 获取文件的 LLM 语义分析
get_semantic_summary(filepath="src/auth/login.py")
```

### 5. 查看索引状态

```
get_index_status()
```

## 典型使用场景

### 场景 1：理解新功能代码

```
用户：我想找一下项目中处理用户登录的代码在哪里

Assistant: 让我搜索一下用户认证相关的代码
-> search_by_concept(concept="用户登录")

找到以下相关文件：
1. src/auth/login.py - LoginService 类
2. src/auth/auth_service.py - authenticate_user 函数
...
```

### 场景 2：查找特定实现

```
用户：项目中哪里实现了数据库连接池？

Assistant:
-> search_by_concept(concept="数据库连接池")

找到：
- src/database/pool.py (LLM 摘要：数据库连接池管理，支持连接复用和超时控制)
- src/database/connection.py
```

### 场景 3：代码探索

```
用户：帮我看看这个项目的认证模块结构

Assistant:
-> get_semantic_summary(filepath="src/auth/__init__.py")
-> search_by_concept(concept="认证")

认证模块包含：
- login.py: 用户登录
- token.py: Token 管理
- middleware.py: 认证中间件
```

## LLM 增强索引

### 为什么要使用 LLM 增强？

| 特性 | 基础索引 | LLM 增强索引 |
|------|----------|--------------|
| 中文搜索 | 有限 | 完全支持 |
| 语义理解 | 关键词匹配 | 深度语义分析 |
| 摘要生成 | 无 | 自动生成中文摘要 |
| 索引时间 | 快 | 较慢（需调用 API） |
| API 成本 | 无 | 有 |

### LLM 增强索引示例输出

```json
{
  "file": "src/auth/login.py",
  "zh_summary": "处理用户登录认证和 JWT Token 生成验证",
  "zh_keywords": [
    "用户认证",
    "Token 验证",
    "JWT 解析",
    "密码加密",
    "会话管理"
  ],
  "business_domain": "用户管理"
}
```

## 故障排除

### 问题：找不到索引

```
Error: Index not built yet.
```

**解决**：先运行 `build_index()` 或 `build_index(llm_enhance=True)`

### 问题：中文搜索无效

**解决**：使用 LLM 增强重新构建索引
```
build_index(llm_enhance=True)
```

### 问题：索引太大

**解决**：使用增量更新或缩小范围
```
# 增量更新（只扫描新/修改的文件）
build_index(incremental=True)

# 只索引特定目录
build_index(scope="src")
```

## 性能优化建议

1. **首次构建**：使用 `llm_enhance=True` 获得完整中文支持
2. **日常更新**：使用 `incremental=True` 加快速度
3. **大项目**：分模块构建索引
4. **保存索引**：设置 `save_index=True`（默认）避免重复构建

## 环境变量

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `ANTHROPIC_API_KEY` | Anthropic API 密钥 | 必需（LLM 增强） |
| `MCP_PROJECT_ROOT` | 项目根目录 | 当前目录 |

## 支持的编程语言

- Python (.py)
- JavaScript (.js, .jsx)
- TypeScript (.ts, .tsx)
- C/C++ (.c, .cpp, .h, .hpp)
- Java (.java)
- Go (.go)
- Rust (.rs)
- Ruby (.rb)
- PHP (.php)
