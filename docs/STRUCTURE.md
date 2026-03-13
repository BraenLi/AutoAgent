# 项目结构整理说明

## 整理内容

本次整理将项目文件按功能分类到专门的目录中：

### 1. 文档目录 (`docs/`)

所有 Markdown 文档统一移动到 `docs/` 目录：

| 文件 | 说明 |
|------|------|
| `index.md` | 文档导航首页 |
| `README.md` | 项目介绍 |
| `QUICKSTART.md` | 快速入门指南 |
| `ARCHITECTURE.md` | 架构设计文档 |
| `PROJECT_SUMMARY.md` | 项目总结 |

### 2. 配置文件目录 (`config/`)

所有配置文件移动到 `config/` 目录：

| 文件 | 说明 |
|------|------|
| `pyproject.toml` | UV/Python 项目配置 |

**注意**: `pyproject.toml` 中的 `readme` 路径已更新为 `../docs/README.md`

### 3. 根目录

根目录保留简化的 `README.md`，指向完整文档：

```markdown
# Auto Agent
一个灵活的 Agent 应用框架...

## 📚 文档
所有文档已移至 `docs/` 目录
```

### 4. 符号链接

为保持兼容性，创建了符号链接：
- `pyproject.toml` -> `config/pyproject.toml`

## 最终结构

```
AutoAgent/
├── README.md            # 根目录 README（简化版）
├── config/              # 配置文件
│   └── pyproject.toml
├── docs/                # 文档
│   ├── index.md
│   ├── README.md
│   ├── QUICKSTART.md
│   ├── ARCHITECTURE.md
│   └── PROJECT_SUMMARY.md
├── src/                 # 源代码
│   ├── core/
│   ├── agents/
│   ├── mcp/
│   └── deployments/
├── tests/               # 测试
├── examples/            # 示例
├── skills/              # Skill 定义
└── memory/              # 记忆存储
```

## 验证

- ✅ 21 个测试全部通过
- ✅ CLI 命令正常工作
- ✅ 配置路径正确
