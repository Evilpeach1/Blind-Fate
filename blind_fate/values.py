"""限量且不可变的进程内传输值。拒绝携带句柄或原始图像。"""

from collections.abc import Callable, Iterable
from dataclasses import fields, is_dataclass
from decimal import Decimal
from re import fullmatch

from .limits import (
    CODE_PATTERN,
    MAX_BITS,
    MAX_DEPTH,
    MAX_DIGITS,
    MAX_EXPONENT,
    MAX_NODES,
    MAX_NOTES,
    MAX_STAMP,
    MAX_TEXT,
)


class InvalidError(ValueError):
    """调用方可修正的无效输入。"""


def natural(value: object) -> bool:
    return type(value) is int and 0 <= value <= MAX_STAMP


def code(value: object) -> bool:
    return type(value) is str and fullmatch(CODE_PATTERN, value) is not None


def valid_text(value: str, limit: int) -> bool:
    """只允许 Unicode 标量值，避免 JSON 将两个代理码位合并成一个字符。"""
    return (
        type(value) is str
        and len(value) <= limit
        and (value.isascii() or fullmatch(r"[^\ud800-\udfff]*", value) is not None)
    )


def check_notes(notes: tuple[str, ...], *, reserved: int = 0) -> None:
    if type(notes) is not tuple or len(notes) + reserved > MAX_NOTES or not all(map(code, notes)):
        raise InvalidError("invalid_notes")


def record_fields(cls: type[object], *, init: bool = False) -> tuple[str, ...]:
    if (
        not isinstance(cls, type)
        or not is_dataclass(cls)
        or cls.__bases__ != (object,)
        or not vars(cls)["__dataclass_params__"].frozen
    ):
        raise InvalidError("opaque_value")
    # CPython 3.12/3.13 generate dataclass equality in a synthetic code object.
    equality = vars(cls).get("__eq__")
    if (
        equality is not None
        and getattr(getattr(equality, "__code__", None), "co_filename", None) != "<string>"
    ):
        raise InvalidError("custom_equality")
    attributes = fields(cls)
    if init and any(not field.init for field in attributes):
        raise InvalidError("non_init_fields")
    names = tuple(f.name for f in attributes)
    if vars(cls).get("__slots__") != names or cls.__dictoffset__:
        raise InvalidError("hidden_storage")
    return names


def _names(cls: type[object], shapes: dict[int, tuple[str, ...]]) -> tuple[str, ...]:
    names = shapes.get(id(cls))
    if names is None:
        names = shapes[id(cls)] = record_fields(cls)
    return names


def _scalar(value: object) -> bool:
    if type(value) is int:
        return value.bit_length() <= MAX_BITS
    if type(value) is bool or value is None:
        return True
    if type(value) is str:
        return valid_text(value, MAX_TEXT)
    if type(value) is Decimal:
        return (
            value.is_finite()
            and abs(value.adjusted()) <= MAX_EXPONENT
            and len(value.as_tuple().digits) <= MAX_DIGITS
        )
    return False


def _reserve(budget: int, depth: int, count: int) -> int:
    if count > budget or count and depth >= MAX_DEPTH:
        raise InvalidError("value_limit")
    return budget - count


def _visit(
    item: object,
    budget: int,
    depth: int,
    shapes: dict[int, tuple[str, ...]],
    project: Callable[[object], object] | None,
) -> int:
    """容器一次预留直接子节点。只对嵌套容器递归，标量依然逐项验证。"""
    parts: Iterable[object]
    if project is not None:
        item = project(item)
    if type(item) is tuple:
        budget = _reserve(budget, depth, len(item))
        parts = item
    else:
        names = _names(type(item), shapes)
        budget = _reserve(budget, depth, len(names))
        parts = (getattr(item, key) for key in names)
    for part in parts:
        if not _scalar(part):
            budget = _visit(part, budget, depth + 1, shapes, project)
    return budget


def immutable(value: object, *, project: Callable[[object], object] | None = None) -> None:
    """仅在单次遍历内复用类型信息。逐一检查实际值，结束时释放元数据。"""
    if not _scalar(value):
        _visit(value, MAX_NODES - 1, 0, {}, project)


def validate_change(
    state: object, events: tuple[object, ...], *, project: Callable[[object], object] | None = None
) -> None:
    """Two roots, one budget. Each root starts at depth zero."""
    shapes: dict[int, tuple[str, ...]] = {}
    remaining = MAX_NODES - 2
    if not _scalar(state):
        remaining = _visit(state, remaining, 0, shapes, project)
    _visit(events, remaining, 0, shapes, project)


def identical(left: object, right: object) -> bool:
    """仅用于已验证的值。不能让 True、1、Decimal('1.0') 互相代替。"""
    if type(left) is not type(right):
        return False
    if left is right:
        return True
    if isinstance(left, Decimal) and isinstance(right, Decimal):
        return left.as_tuple() == right.as_tuple()
    if isinstance(left, tuple) and isinstance(right, tuple):
        return len(left) == len(right) and all(identical(x, y) for x, y in zip(left, right, strict=True))
    if is_dataclass(left):
        return all(identical(getattr(left, f.name), getattr(right, f.name)) for f in fields(left))
    return left == right
