cmake_minimum_required(VERSION 3.14)
project(TestCpp VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# 主程序
add_executable(test_cpp
    main.cpp
    math_utils.cpp
)

# 测试程序
enable_testing()
add_test(NAME test_cpp COMMAND test_cpp)
