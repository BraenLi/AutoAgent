// C++ Test Project for LSP Testing
// 包含类、函数、模板等用于测试 LSP 功能

#include <iostream>
#include <vector>
#include <string>
#include <memory>

namespace utils {

// 字符串工具函数
std::string trim(const std::string& str) {
    size_t start = str.find_first_not_of(" \t\n\r");
    size_t end = str.find_last_not_of(" \t\n\r");
    if (start == std::string::npos) return "";
    return str.substr(start, end - start + 1);
}

std::vector<std::string> split(const std::string& str, char delimiter) {
    std::vector<std::string> tokens;
    size_t start = 0;
    size_t end = str.find(delimiter);
    while (end != std::string::npos) {
        tokens.push_back(str.substr(start, end - start));
        start = end + 1;
        end = str.find(delimiter, start);
    }
    tokens.push_back(str.substr(start));
    return tokens;
}

} // namespace utils

// 基类
class Shape {
public:
    virtual ~Shape() = default;
    virtual double area() const = 0;
    virtual double perimeter() const = 0;
    virtual std::string name() const { return "Shape"; }

protected:
    double x_ = 0.0;
    double y_ = 0.0;
};

// 派生类
class Rectangle : public Shape {
public:
    Rectangle(double width, double height)
        : width_(width), height_(height) {}

    double area() const override {
        return width_ * height_;
    }

    double perimeter() const override {
        return 2 * (width_ + height_);
    }

    std::string name() const override {
        return "Rectangle";
    }

    void set_width(double width) { width_ = width; }
    void set_height(double height) { height_ = height; }
    double get_width() const { return width_; }
    double get_height() const { return height_; }

private:
    double width_;
    double height_;
};

// 另一个派生类
class Circle : public Shape {
public:
    explicit Circle(double radius) : radius_(radius) {}

    double area() const override {
        return 3.14159265359 * radius_ * radius_;
    }

    double perimeter() const override {
        return 2 * 3.14159265359 * radius_;
    }

    std::string name() const override {
        return "Circle";
    }

private:
    double radius_;
};

// 模板类
template<typename T>
class Container {
public:
    void add(const T& item) {
        items_.push_back(item);
    }

    size_t count() const {
        return items_.size();
    }

    T get(size_t index) const {
        if (index < items_.size()) {
            return items_[index];
        }
        return T{};
    }

private:
    std::vector<T> items_;
};

// 结构体
struct Point {
    int x;
    int y;

    Point() : x(0), y(0) {}
    Point(int x, int y) : x(x), y(y) {}

    Point operator+(const Point& other) const {
        return Point(x + other.x, y + other.y);
    }
};

// 枚举
enum class Color {
    Red,
    Green,
    Blue
};

// 函数重载
void print_message(const std::string& msg) {
    std::cout << "[INFO] " << msg << std::endl;
}

void print_message(const std::string& msg, Color color) {
    const char* color_str = "";
    switch (color) {
        case Color::Red: color_str = "RED"; break;
        case Color::Green: color_str = "GREEN"; break;
        case Color::Blue: color_str = "BLUE"; break;
    }
    std::cout << "[" << color_str << "] " << msg << std::endl;
}

// 使用形状
void demonstrate_shapes() {
    Rectangle rect(10.0, 5.0);
    Circle circle(7.0);

    std::vector<std::unique_ptr<Shape>> shapes;
    shapes.push_back(std::make_unique<Rectangle>(rect));
    shapes.push_back(std::make_unique<Circle>(circle));

    for (const auto& shape : shapes) {
        std::cout << shape->name() << ": area=" << shape->area() << std::endl;
    }
}

int main() {
    print_message("Starting C++ LSP Test Program");
    print_message("Welcome!", Color::Blue);

    // 测试字符串工具
    std::string test = "  hello world  ";
    std::cout << "Trimmed: '" << utils::trim(test) << "'" << std::endl;

    // 测试形状
    demonstrate_shapes();

    // 测试模板
    Container<int> int_container;
    int_container.add(1);
    int_container.add(2);
    int_container.add(3);
    std::cout << "Container count: " << int_container.count() << std::endl;

    // 测试 Point
    Point p1(1, 2);
    Point p2(3, 4);
    Point p3 = p1 + p2;
    std::cout << "Point: (" << p3.x << ", " << p3.y << ")" << std::endl;

    return 0;
}
