# C++ LSP Test Project

用于测试 LSP 工具的 C++ 项目

## 功能

- 类和继承
- 虚函数和多态
- 模板类
- 命名空间
- 智能指针
- 运算符重载

## 构建

```bash
mkdir build && cd build
cmake ..
make
./test_cpp
```

## 测试 LSP 功能

- go_to_definition: 跳转到函数/类定义
- find_references: 查找引用
- get_hover_info: 查看类型信息
- get_document_symbols: 获取符号列表
- get_diagnostics: 获取编译错误
