# 语义索引工具使用指南

## 概述

语义索引（Semantic Index）工具解决了 AI Coding 中的一个核心挑战：**如何将抽象的需求描述映射到具体的代码实体**。

传统 LSP 工具需要精确的文件路径和行号才能工作，而语义索引允许你使用自然语言概念进行搜索，例如：
- "用户认证相关的代码在哪里？"
- "找所有 Controller 层的代码"
- "显示数据从 API 到数据库的流动路径"

## 工具列表

### 1. search_by_concept - 按概念搜索

**用途**：使用抽象概念（中文或英文）搜索相关代码。

**参数**：
- `concept` (required): 抽象概念，如 "用户认证"、"authentication"、"数据库访问"
- `top_k` (optional): 返回结果数量（默认 10）

**示例**：
```json
{
  "concept": "用户认证",
  "top_k": 5
}
```

**返回**：
```json
{
  "concept": "用户认证",
  "total_matches": 15,
  "results": [
    {
      "file": "src/api/auth_controller.py",
      "role": "controller",
      "module": "api",
      "entities": [
        {"type": "class", "name": "AuthController"},
        {"type": "function", "name": "login"}
      ],
      "matched_keywords": ["认证", "auth", "login"]
    }
  ]
}
```

**支持的概念**：
- 认证/authentication: login, authenticate, auth, token, password
- 授权/authorization: permission, role, access, grant
- 创建/create: create, add, insert, new, build
- 查询/query: find, get, fetch, query, search
- 更新/update: update, modify, change, edit
- 删除/delete: delete, remove, drop, destroy
- 数据库/database: db, sql, mysql, postgres, mongo
- 缓存/cache: redis, memcache, lru
- 通知/notification: notify, send, email, push, sms
- 验证/validation: validate, verify, check, test
- 用户/user: account, profile, member
- 测试/test: spec, mock, fixture, assert

### 2. search_by_keyword - 按关键词搜索

**用途**：搜索包含特定关键词的代码实体（函数、类、文件）。

**参数**：
- `keyword` (required): 搜索关键词
- `entity_type` (optional): 过滤类型（function/class/file/all）
- `top_k` (optional): 返回结果数量

**示例**：
```json
{
  "keyword": "login",
  "entity_type": "function",
  "top_k": 10
}
```

### 3. find_architectural_role - 查找架构角色

**用途**：根据架构角色查找代码文件。

**参数**：
- `role` (required): 架构角色
  - `controller`: 控制器层（API 入口）
  - `service`: 服务层（业务逻辑）
  - `repository`: 数据访问层
  - `model`: 数据模型
  - `middleware`: 中间件
  - `test`: 测试代码
  - `utils`: 工具函数
  - `config`: 配置文件
- `module` (optional): 按模块过滤

**示例**：
```json
{
  "role": "controller"
}
```

**返回**：
```json
{
  "role": "controller",
  "total_found": 5,
  "files": [
    {"file": "src/api/auth_controller.py", "module": "api"},
    {"file": "src/api/user_controller.py", "module": "api"}
  ]
}
```

### 4. get_module_info - 获取模块信息

**用途**：获取模块/目录的语义信息。

**参数**：
- `module_path` (required): 模块路径

**示例**：
```json
{
  "module_path": "src/api"
}
```

**返回**：
```json
{
  "module": "api",
  "found": true,
  "file_count": 5,
  "roles": {"controller": 5},
  "entity_types": {"class": 5, "function": 20},
  "top_keywords": ["api", "controller", "http", "request"],
  "files": ["src/api/auth_controller.py", ...]
}
```

### 5. find_related_code - 查找相关代码

**用途**：查找与给定文件语义相关的其他代码。

**参数**：
- `filepath` (required): 源文件路径
- `relation_type` (required): 关系类型
  - `same_feature`: 同一功能模块
  - `same_layer`: 同一架构层
  - `data_flow`: 数据流相关
  - `similar_pattern`: 相似模式
- `top_k` (optional): 返回结果数量

**示例**：
```json
{
  "filepath": "src/api/auth_controller.py",
  "relation_type": "same_feature"
}
```

### 6. trace_data_flow - 追踪数据流

**用途**：追踪数据在系统中的流动路径。

**参数**：
- `start_point` (required): 起始点（文件：函数名 或 "entry"）
- `direction` (required): 方向
  - `downstream`: 从入口到存储
  - `upstream`: 从存储到输出
  - `both`: 双向
- `max_depth` (optional): 最大深度

**示例**：
```json
{
  "start_point": "entry",
  "direction": "downstream",
  "max_depth": 5
}
```

**返回**：
```json
{
  "start_point": "entry",
  "direction": "downstream",
  "flow": [
    {"step": 1, "file": "src/api/auth_controller.py", "function": "login", "role": "controller"},
    {"step": 2, "file": "src/services/user_service.py", "function": "authenticate", "role": "service"},
    {"step": 3, "file": "src/repositories/user_repository.py", "function": "find_by_username", "role": "repository"}
  ],
  "total_steps": 3
}
```

### 7. build_index - 构建索引

**用途**：构建或重建语义索引。

**参数**：
- `scope` (optional): 索引范围（默认整个项目）
- `incremental` (optional): 增量更新
- `save_index` (optional): 保存到磁盘

**示例**：
```json
{
  "scope": ".",
  "incremental": false,
  "save_index": true
}
```

### 8. list_indexed_concepts - 列出概念

**用途**：列出已索引的概念和关键词。

**参数**：
- `prefix` (optional): 前缀过滤
- `limit` (optional): 最大结果数

**示例**：
```json
{
  "prefix": "auth",
  "limit": 20
}
```

### 9. get_index_status - 索引状态

**用途**：获取索引状态和统计信息。

**示例**：
```json
{}
```

**返回**：
```json
{
  "status": "ready",
  "metadata": {
    "version": "1.0",
    "created_at": "2026-03-18T10:30:00",
    "updated_at": "2026-03-18T10:30:00",
    "indexed_files": 50,
    "total_entities": 200,
    "total_keywords": 500
  },
  "statistics": {
    "keywords": 500,
    "concepts": 50,
    "architecture_roles": 8,
    "modules": 10
  }
}
```

## 使用场景

### 场景 1：理解新代码库

```
1. 构建索引：build_index(scope=".")
2. 查看模块结构：get_module_info(module_path="src")
3. 查找所有控制器：find_architectural_role(role="controller")
4. 追踪数据流：trace_data_flow(start_point="entry", direction="downstream")
```

### 场景 2：实现新功能

假设要实现"添加用户注销时的审计日志"：

```
1. 搜索相关概念：search_by_concept(concept="用户认证")
   → 找到 auth_controller.py, user_service.py

2. 查找相关代码：find_related_code(
     filepath="src/api/auth_controller.py",
     relation_type="same_feature"
   )
   → 找到同一功能模块的相关代码

3. 追踪数据流：trace_data_flow(
     start_point="auth_controller.py:logout",
     direction="downstream"
   )
   → 了解注销时的数据流动
```

### 场景 3：代码重构

```
1. 找到所有服务层代码：find_architectural_role(role="service")
2. 查找相关测试：find_architectural_role(role="test")
3. 分析依赖关系：find_related_code(role="same_layer")
```

## 架构角色推断规则

语义索引根据以下规则推断代码的架构角色：

### 基于目录名
- `controller/`, `controllers/`, `api/`, `handlers/` → controller
- `service/`, `services/` → service
- `repository/`, `repositories/`, `dao/`, `data/` → repository
- `model/`, `models/`, `entity/`, `schema/` → model
- `middleware/`, `interceptor/`, `filter/` → middleware
- `test/`, `tests/`, `__tests__/`, `spec/` → test
- `utils/`, `helpers/`, `common/` → utils
- `config/`, `settings/` → config

### 基于文件名
- `*_controller.py`, `controller_*.py` → controller
- `*_service.py`, `service_*.py` → service
- `*_repository.py`, `*_repo.py` → repository
- `*_model.py`, `model_*.py` → model
- `test_*.py`, `*_test.py` → test
- `*_utils.py`, `*_helper.py` → utils

## 索引持久化

索引默认保存在 `.auto_agent/semantic_index.json`，支持：
- 自动保存：build_index 时 save_index=true
- 自动加载：工具调用时自动加载已保存的索引
- 增量更新：incremental=true 时只处理新/修改的文件

## 性能建议

1. **首次使用**：运行 `build_index(scope=".", incremental=False)` 构建完整索引
2. **日常使用**：运行 `build_index(incremental=True)` 增量更新
3. **大项目**：使用 `scope` 参数限制索引范围，如 `scope="src/api"`
4. **禁用自动保存**：设置 `save_index=False` 避免写入磁盘

## 限制

1. **语言支持**：目前主要支持 Python，对其他语言（C/C++、Java 等）支持有限
2. **架构推断**：基于命名模式，可能不适用于所有项目结构
3. **数据流追踪**：简化版本，基于角色和模块匹配，非精确调用图分析
4. **跨文件分析**：对跨文件的符号引用分析依赖 LSP 工具

## 与 LSP 工具配合使用

语义索引与 LSP 工具互补：

```
1. 用语义索引找到相关文件：search_by_concept("authentication")
   → 得到文件列表

2. 用 LSP 工具进行精确分析：analyze_symbol(filepath, line, column)
   → 得到详细的符号信息、引用、定义等
```

这样可以结合语义理解的广度和 LSP 分析的深度。
