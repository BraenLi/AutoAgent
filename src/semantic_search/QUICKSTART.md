# Semantic Search MCP - 快速开始

## 30 秒快速上手

### 1. 配置 MCP

编辑 `~/.claude/mcp.json`：

```json
{
  "mcpServers": {
    "semantic-search": {
      "command": ".venv/bin/python",
      "args": ["-m", "src.semantic_search.server", "stdio"],
      "cwd": "/Users/lgen/Users/lgen/AutoAgent",
      "env": {
        "ANTHROPIC_API_KEY": "sk-ant-..."
      }
    }
  }
}
```

### 2. 构建索引

在 Claude Code 中：

```
build_index(llm_enhance=True)
```

### 3. 开始搜索

```
# 中文搜索
search_by_concept(concept="用户认证")

# 或让 Claude 帮你搜
"帮我找一下处理用户登录的代码"
```

## 文件位置

```
src/semantic_search/
├── server.py              # 服务器主程序
├── README.md              # 完整文档
├── USAGE.md               # 使用指南
└── claude_mcp_example.json # 配置示例
```

## 常用命令

| 命令 | 说明 |
|------|------|
| `build_index()` | 构建索引 |
| `build_index(llm_enhance=True)` | LLM 增强索引 |
| `search_by_concept("用户认证")` | 中文搜索 |
| `search_by_keyword("UserService")` | 关键词搜索 |
| `get_index_status()` | 查看索引状态 |

## 注意事项

1. 需要设置 `ANTHROPIC_API_KEY` 环境变量
2. 首次使用必须先构建索引
3. LLM 增强索引需要调用 API，会产生费用
