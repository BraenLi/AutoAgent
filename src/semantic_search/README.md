# Semantic Search MCP Server

基于 LLM 的中文语义代码检索 MCP Server，支持使用自然语言（中文/英文）搜索代码。

## 功能特性

- 🔍 **中文语义检索** - 使用中文关键词搜索代码，如 "用户认证"、"数据库连接"
- 🤖 **LLM 增强** - 自动为代码生成中文摘要和关键词
- 📁 **多语言支持** - Python, JavaScript, TypeScript, C/C++, Java, Go, Rust 等
- 💾 **索引持久化** - 索引保存到本地，支持增量更新
- 🔌 **MCP 协议** - 兼容 Model Context Protocol，可接入 Claude Code

## 安装

```bash
# 使用 UV 安装
uv pip install -e src/semantic_search

# 或使用 pip
pip install -e src/semantic_search
```

## 快速开始

### 1. 设置环境变量

```bash
export ANTHROPIC_API_KEY="your-api-key"
export MCP_PROJECT_ROOT="/path/to/your/project"
```

### 2. 启动服务器

**STDIO 模式（推荐用于 Claude Code）：**

```bash
python -m src.semantic_search.server stdio
```

**HTTP 模式：**

```bash
python -m src.semantic_search.server http --port 8081
```

### 3. 构建索引

首次使用需要构建索引：

```python
# 基础索引
build_index()

# LLM 增强索引（推荐，支持中文检索）
build_index(llm_enhance=True)
```

## MCP 工具

| 工具 | 描述 |
|------|------|
| `search_by_concept` | 按概念搜索（支持中文） |
| `search_by_keyword` | 按关键词搜索 |
| `build_index` | 构建语义索引 |
| `get_index_status` | 获取索引状态 |
| `get_semantic_summary` | 获取文件的中文语义摘要 |
| `list_indexed_concepts` | 列出已索引的概念 |

## 使用示例

### search_by_concept

```python
# 中文搜索
search_by_concept("用户认证")
search_by_concept("数据库连接池")
search_by_concept("日志记录")

# 英文搜索
search_by_concept("authentication")
search_by_concept("database connection")
```

### search_by_keyword

```python
search_by_keyword("UserService")
search_by_keyword("login", entity_type="function")
```

### get_semantic_summary

```python
get_semantic_summary(filepath="src/auth/login.py")
```

返回：
```json
{
  "status": "success",
  "file": "src/auth/login.py",
  "zh_summary": "处理用户登录认证和 JWT Token 生成",
  "zh_keywords": ["用户认证", "Token 验证", "JWT 解析", "权限检查"],
  "zh_function": "验证用户凭据并生成认证 Token",
  "business_domain": "用户管理"
}
```

## 接入 Claude Code

### 方式 1：直接配置（推荐）

在 Claude Code 中运行：

```bash
/claude
```

然后输入：

```
连接到 semantic-search MCP server：
python -m src.semantic_search.server stdio
```

### 方式 2：MCP 配置文件

创建 `~/.claude/mcp.json`：

```json
{
  "mcpServers": {
    "semantic-search": {
      "command": "python",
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

### 方式 3：项目级配置

在项目根目录创建 `.claude/mcp.json`：

```json
{
  "mcpServers": {
    "semantic-search": {
      "command": "python",
      "args": ["-m", "src.semantic_search.server", "stdio"],
      "env": {
        "ANTHROPIC_API_KEY": "your-api-key"
      }
    }
  }
}
```

## 高级配置

### 索引范围

```python
# 索引特定目录
build_index(scope="src/auth")

# 索引特定文件
build_index(scope="src/auth/login.py")
```

### 增量更新

```python
# 只索引新增/修改的文件
build_index(incremental=True)
```

### 自定义 LLM 模型

```python
build_index(llm_enhance=True, llm_model="claude-opus-4-6")
```

## 索引存储

索引文件保存在：
- `.semantic_search/index.json`（项目根目录）

## 性能建议

| 场景 | 建议 |
|------|------|
| 首次索引 | 使用 `llm_enhance=True` 获得最佳中文支持 |
| 日常更新 | 使用 `incremental=True` 加快速度 |
| 大型项目 | 分目录构建索引，使用 `scope` 参数 |

## 注意事项

1. **API Key**: LLM 增强功能需要 `ANTHROPIC_API_KEY` 环境变量
2. **索引时间**: LLM 增强会增加索引构建时间
3. **中文质量**: 中文关键词质量取决于 LLM 模型

## 故障排除

### 索引未构建

```
Error: Index not built yet.
```

解决：先调用 `build_index()` 或 `build_index(llm_enhance=True)`

### LLM 不可用

```
LLM enhancement requested but not available
```

解决：设置 `ANTHROPIC_API_KEY` 环境变量

```bash
export ANTHROPIC_API_KEY="sk-..."
```

### 文件访问被拒绝

```
Access denied: '/path' is outside project root
```

解决：确保文件在项目根目录内，或设置正确的 `MCP_PROJECT_ROOT`

## License

MIT
