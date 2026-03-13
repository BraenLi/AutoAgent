"""
Utility module for testing LSP
包含工具函数用于测试 LSP 的跨文件引用
"""

from typing import List, Dict, Any, Optional, Callable, TypeVar
from functools import wraps

T = TypeVar("T")


def log_execution(func: Callable) -> Callable:
    """记录函数执行的装饰器"""
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        print(f"Executing {func.__name__}")
        return func(*args, **kwargs)
    return wrapper


def validate_not_none(value: Any, name: str) -> None:
    """验证值不为 None"""
    if value is None:
        raise ValueError(f"{name} cannot be None")


def validate_positive(value: float, name: str) -> None:
    """验证值为正数"""
    if value <= 0:
        raise ValueError(f"{name} must be positive")


def flatten(nested: List[List[T]]) -> List[T]:
    """展平嵌套列表"""
    return [item for sublist in nested for item in sublist]


def merge_dicts(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """合并字典，override 优先"""
    result = base.copy()
    result.update(override)
    return result


def chunk_list(items: List[T], size: int) -> List[List[T]]:
    """将列表分块"""
    return [items[i:i + size] for i in range(0, len(items), size)]


def find_all(text: str, pattern: str) -> List[int]:
    """查找所有匹配位置"""
    positions = []
    start = 0
    while True:
        pos = text.find(pattern, start)
        if pos == -1:
            break
        positions.append(pos)
        start = pos + len(pattern)
    return positions


def count_words(text: str) -> Dict[str, int]:
    """统计单词频率"""
    words = text.lower().split()
    counts: Dict[str, int] = {}
    for word in words:
        # 移除标点
        word = ''.join(c for c in word if c.isalnum())
        if word:
            counts[word] = counts.get(word, 0) + 1
    return counts


def format_currency(amount: float, currency: str = "USD") -> str:
    """格式化货币"""
    symbols = {
        "USD": "$",
        "EUR": "€",
        "GBP": "£",
        "JPY": "¥",
        "CNY": "¥",
    }
    symbol = symbols.get(currency, currency)
    return f"{symbol}{amount:,.2f}"


def parse_bool(value: Any, default: bool = False) -> bool:
    """解析布尔值"""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ("true", "yes", "1", "on")
    return default


def safe_get(dictionary: Dict[str, Any], key: str, default: Any = None) -> Any:
    """安全获取字典值"""
    try:
        return dictionary.get(key, default)
    except (AttributeError, TypeError):
        return default


def compose(*functions: Callable) -> Callable:
    """组合多个函数"""
    def composed(x: Any) -> Any:
        for func in reversed(functions):
            x = func(x)
        return x
    return composed


def memoize(func: Callable) -> Callable:
    """记忆化装饰器"""
    cache: Dict[tuple, Any] = {}

    @wraps(func)
    def wrapper(*args: Any) -> Any:
        key = args
        if key not in cache:
            cache[key] = func(*args)
        return cache[key]

    return wrapper


def identity(x: T) -> T:
    """恒等函数"""
    return x


def constant(value: T) -> Callable[[], T]:
    """返回常量值的函数"""
    return lambda: value


def negate(predicate: Callable[[Any], bool]) -> Callable[[Any], bool]:
    """否定谓词函数"""
    return lambda x: not predicate(x)
