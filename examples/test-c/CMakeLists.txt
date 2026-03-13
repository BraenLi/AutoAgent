cmake_minimum_required(VERSION 3.14)
project(TestC VERSION 1.0.0 LANGUAGES C)

set(CMAKE_C_STANDARD 99)

# 主程序
add_executable(test_c main.c)

# 测试
enable_testing()
add_test(NAME test_c COMMAND test_c)
