// C++ Header file for testing LSP
#ifndef MATH_UTILS_H
#define MATH_UTILS_H

namespace math {

// 计算阶乘
int factorial(int n);

// 计算斐波那契数
int fibonacci(int n);

// 判断素数
bool is_prime(int n);

// 计算最大公约数
int gcd(int a, int b);

// 计算最小公倍数
int lcm(int a, int b);

// 模板函数
template<typename T>
T max(T a, T b) {
    return (a > b) ? a : b;
}

template<typename T>
T min(T a, T b) {
    return (a < b) ? a : b;
}

} // namespace math

#endif // MATH_UTILS_H
