"""
Python Test Project for LSP Testing

包含类、函数、装饰器、类型注解等用于测试 LSP 功能
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Generic, List, Optional, TypeVar, Callable
from enum import Enum, auto


# 枚举
class Priority(Enum):
    LOW = auto()
    MEDIUM = auto()
    HIGH = auto()
    CRITICAL = auto()


class Status(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# 数据类
@dataclass
class Point:
    """2D 点类"""
    x: float = 0.0
    y: float = 0.0

    def distance_from_origin(self) -> float:
        """计算到原点的距离"""
        return (self.x ** 2 + self.y ** 2) ** 0.5

    def translate(self, dx: float, dy: float) -> "Point":
        """平移点"""
        return Point(self.x + dx, self.y + dy)

    def __add__(self, other: "Point") -> "Point":
        return Point(self.x + other.x, self.y + other.y)

    def __str__(self) -> str:
        return f"Point({self.x}, {self.y})"


@dataclass
class Task:
    """任务类"""
    title: str
    description: str = ""
    priority: Priority = Priority.MEDIUM
    status: Status = Status.PENDING
    tags: List[str] = field(default_factory=list)

    def start(self) -> bool:
        """开始任务"""
        if self.status == Status.PENDING:
            self.status = Status.RUNNING
            return True
        return False

    def complete(self) -> bool:
        """完成任务"""
        if self.status == Status.RUNNING:
            self.status = Status.COMPLETED
            return True
        return False

    def add_tag(self, tag: str) -> None:
        """添加标签"""
        if tag not in self.tags:
            self.tags.append(tag)


# 抽象基类
class Shape(ABC):
    """形状抽象基类"""

    @abstractmethod
    def area(self) -> float:
        """计算面积"""
        pass

    @abstractmethod
    def perimeter(self) -> float:
        """计算周长"""
        pass

    def name(self) -> str:
        """返回形状名称"""
        return self.__class__.__name__


# 具体形状类
class Rectangle(Shape):
    """矩形类"""

    def __init__(self, width: float, height: float):
        self.width = width
        self.height = height

    def area(self) -> float:
        return self.width * self.height

    def perimeter(self) -> float:
        return 2 * (self.width + self.height)

    def __str__(self) -> str:
        return f"Rectangle({self.width}x{self.height})"


class Circle(Shape):
    """圆形类"""

    def __init__(self, radius: float):
        self.radius = radius

    def area(self) -> float:
        return 3.14159 * self.radius ** 2

    def perimeter(self) -> float:
        return 2 * 3.14159 * self.radius

    def __str__(self) -> str:
        return f"Circle(r={self.radius})"


# 泛型类
T = TypeVar("T")


class Container(Generic[T]):
    """通用容器类"""

    def __init__(self) -> None:
        self._items: List[T] = []

    def add(self, item: T) -> None:
        self._items.append(item)

    def get(self, index: int) -> Optional[T]:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def remove(self, item: T) -> bool:
        if item in self._items:
            self._items.remove(item)
            return True
        return False

    @property
    def count(self) -> int:
        return len(self._items)

    def __len__(self) -> int:
        return self.count


# 装饰器
def log_call(func: Callable) -> Callable:
    """记录函数调用的装饰器"""
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        print(f"Calling {func.__name__} with args={args}, kwargs={kwargs}")
        result = func(*args, **kwargs)
        print(f"{func.__name__} returned {result}")
        return result
    return wrapper


def retry(max_attempts: int = 3):
    """重试装饰器"""
    def decorator(func: Callable) -> Callable:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            attempts = 0
            while attempts < max_attempts:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    attempts += 1
                    print(f"Attempt {attempts} failed: {e}")
                    if attempts >= max_attempts:
                        raise
            return None
        return wrapper
    return decorator


# 使用装饰器的函数
@log_call
def greet(name: str, greeting: str = "Hello") -> str:
    """打招呼"""
    return f"{greeting}, {name}!"


@retry(max_attempts=3)
def risky_operation() -> str:
    """可能有风险的操作"""
    import random
    if random.random() < 0.5:
        raise ValueError("Random failure!")
    return "Success!"


# 工具函数
def fibonacci(n: int) -> int:
    """计算斐波那契数"""
    if n <= 0:
        return 0
    elif n == 1:
        return 1
    else:
        return fibonacci(n - 1) + fibonacci(n - 2)


def factorial(n: int) -> int:
    """计算阶乘"""
    if n <= 1:
        return 1
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result


def is_prime(n: int) -> bool:
    """判断素数"""
    if n < 2:
        return False
    if n == 2:
        return True
    if n % 2 == 0:
        return False
    for i in range(3, int(n ** 0.5) + 1, 2):
        if n % i == 0:
            return False
    return True


# 上下文管理器
class Timer:
    """计时器上下文管理器"""

    def __init__(self, name: str = "Timer"):
        self.name = name
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None

    def __enter__(self) -> "Timer":
        import time
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        import time
        self.end_time = time.time()

    @property
    def elapsed(self) -> float:
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0.0


# 主函数
def main() -> None:
    """主函数"""
    print("=== Python LSP Test Program ===\n")

    # 测试 Point
    p1 = Point(3.0, 4.0)
    p2 = Point(1.0, 2.0)
    p3 = p1 + p2
    print(f"P1: {p1}")
    print(f"P2: {p2}")
    print(f"P1 + P2: {p3}")
    print(f"P1 distance from origin: {p1.distance_from_origin()}")

    print("\n--- Tasks ---")

    # 测试 Task
    task = Task(
        title="Write tests",
        description="Write unit tests for the module",
        priority=Priority.HIGH,
        tags=["testing", "python"]
    )
    print(f"Task: {task.title}")
    print(f"Priority: {task.priority.name}")
    task.start()
    print(f"Status: {task.status.value}")

    print("\n--- Shapes ---")

    # 测试形状
    shapes: List[Shape] = [
        Rectangle(10, 5),
        Circle(7),
    ]
    for shape in shapes:
        print(f"{shape.name()}: area={shape.area():.2f}, perimeter={shape.perimeter():.2f}")

    print("\n--- Container ---")

    # 测试容器
    container = Container[int]()
    container.add(1)
    container.add(2)
    container.add(3)
    print(f"Container count: {container.count}")
    print(f"Item at index 1: {container.get(1)}")

    print("\n--- Decorators ---")

    # 测试装饰器
    print(greet("Alice"))
    print(greet("Bob", greeting="Hi"))

    print("\n--- Math Functions ---")

    # 测试数学函数
    print(f"fibonacci(10) = {fibonacci(10)}")
    print(f"factorial(5) = {factorial(5)}")
    print(f"is_prime(17) = {is_prime(17)}")

    print("\n--- Context Manager ---")

    # 测试上下文管理器
    with Timer("test") as timer:
        total = sum(range(1000000))
    print(f"Elapsed time: {timer.elapsed:.4f}s")


if __name__ == "__main__":
    main()
