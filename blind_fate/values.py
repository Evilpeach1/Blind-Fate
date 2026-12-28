"""限量且不可变的进程内传输值。拒绝携带句柄或原始图像。"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, fields, is_dataclass
from decimal import Decimal
from re import fullmatch
from types import MemberDescriptorType
from typing import TypeAlias

from .limits import (
    CODE_PATTERN,
    MAX_BITS,
    MAX_CONFIGURED_DEPTH,
    MAX_DECODED_NODES,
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


@dataclass(frozen=True, slots=True)
class ValueUsage:
    """Full counts and paths, including when either limit is exceeded."""

    nodes: int
    limit: int
    depth: int
    max_depth: int
    deepest_path: str
    node_overflow_path: str | None
    depth_overflow_path: str | None

    @property
    def remaining_nodes(self) -> int:
        return max(0, self.limit - self.nodes)


@dataclass(frozen=True, slots=True)
class ChangeUsage:
    state: ValueUsage
    events: ValueUsage
    total: ValueUsage


@dataclass(frozen=True, slots=True, kw_only=True)
class ValueLimits:
    """Inclusive per-tree and per-change limits. The root counts once at depth zero."""

    decoded_nodes: int = MAX_DECODED_NODES
    initial_nodes: int = MAX_NODES
    state_nodes: int = MAX_NODES
    events_nodes: int = MAX_NODES
    change_nodes: int = MAX_NODES
    max_depth: int = MAX_DEPTH

    def __post_init__(self) -> None:
        nodes = (self.decoded_nodes, self.initial_nodes, self.state_nodes, self.events_nodes)
        if any(type(n) is not int or not 1 <= n <= MAX_STAMP for n in nodes):
            raise InvalidError("invalid_value_limits")
        if type(self.change_nodes) is not int or not 2 <= self.change_nodes <= MAX_STAMP:
            raise InvalidError("invalid_value_limits")
        if type(self.max_depth) is not int or not 0 <= self.max_depth <= MAX_CONFIGURED_DEPTH:
            raise InvalidError("invalid_value_limits")

    def measure_decoded(self, value: object) -> ValueUsage:
        """Measure the value inside Decoded, excluding its wrapper and notes."""
        return _Measurement(None).usage("Decoded.value", value, self.decoded_nodes, self.max_depth)

    def measure_initial(self, state: object) -> ValueUsage:
        return _Measurement(None).usage("initial", state, self.initial_nodes, self.max_depth)

    def measure_change(self, state: object, events: tuple[object, ...]) -> ChangeUsage:
        if type(events) is not tuple:
            raise InvalidError("invalid_events")
        return _Measurement(None).change(state, events, self)


DEFAULT_VALUES = ValueLimits()


@dataclass(frozen=True, slots=True)
class LimitViolation:
    offset: int
    name: str
    actual: int
    limit: int
    path: str
    deepest_path: str | None = None

    def __str__(self) -> str:
        text = f"value_limit offset={self.offset} {self.name} actual={self.actual} limit={self.limit} path={self.path}"
        if self.deepest_path is not None:
            return f"{text} deepest_path={self.deepest_path}"
        return text


class ValueLimitError(InvalidError):
    violation: LimitViolation

    def __init__(self, violation: LimitViolation):
        self.violation = violation
        super().__init__(str(violation))


Projection: TypeAlias = Callable[[object], tuple[tuple[str, object], ...] | None] | None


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


def _check_slots(cls: type[object], names: tuple[str, ...]) -> None:
    namespace = vars(cls)
    slots = namespace.get("__slots__")
    # CPython 3.14+ uses an ordered name-to-doc mapping for documented dataclass fields.
    if type(slots) is not tuple and type(slots) is not dict:
        raise InvalidError("hidden_storage")
    if tuple(slots) != names:
        raise InvalidError("hidden_storage")
    # Reassigning __slots__ cannot remove storage. Each CPython slot holds one object reference.
    size = object.__basicsize__ + len(names) * tuple.__itemsize__
    if cls.__dictoffset__ or cls.__weakrefoffset__ or cls.__basicsize__ != size:
        raise InvalidError("hidden_storage")
    for name in names:
        descriptor = namespace.get(name)
        if (
            type(descriptor) is not MemberDescriptorType
            or descriptor.__objclass__ is not cls
            or descriptor.__name__ != name
        ):
            raise InvalidError("hidden_storage")


def record_fields(cls: type[object], *, init: bool = False) -> tuple[str, ...]:
    if (
        not isinstance(cls, type)
        or not is_dataclass(cls)
        or cls.__bases__ != (object,)
        or not vars(cls)["__dataclass_params__"].frozen
    ):
        raise InvalidError("opaque_value")
    # A dynamic module and dataclasses can share the same synthetic filename.
    # Compare with the equality generator on the running interpreter.
    generated = vars(ValueUsage)["__eq__"]
    equality = vars(cls).get("__eq__", generated)
    if (
        type(equality) is not type(generated)
        or equality.__code__.co_filename != generated.__code__.co_filename
        or equality.__code__.co_qualname != generated.__code__.co_qualname
    ):
        raise InvalidError("custom_equality")
    attributes = fields(cls)
    if init and any(not field.init for field in attributes):
        raise InvalidError("non_init_fields")
    names = tuple(f.name for f in attributes)
    _check_slots(cls, names)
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


class _OverflowError(Exception):
    """Only failed checks need a second walk to measure the entire value."""


def _visit(
    item: object,
    budget: int,
    depth: int,
    shapes: dict[int, tuple[str, ...]],
    project: Projection,
) -> int:
    """Reserve children together. No paths or per-node objects on the success path."""
    parts: Iterable[object]
    if type(item) is tuple:
        count = len(item)
        parts = item
    elif project is not None and (projected := project(item)) is not None:
        count = len(projected)
        parts = (value for _, value in projected)
    else:
        names = _names(type(item), shapes)
        count = len(names)
        parts = (getattr(item, key) for key in names)
    if count > budget or count and not depth:
        raise _OverflowError
    budget -= count
    for part in parts:
        if not _scalar(part):
            budget = _visit(part, budget, depth - 1, shapes, project)
    return budget


@dataclass(slots=True)
class _Size:
    nodes: int = 1
    depth: int = 0
    complete: bool = False

    def include(self, child: "_Size") -> None:
        self.nodes += child.nodes
        if self.depth <= child.depth:
            self.depth = 1 + child.depth


def _children(item: object, project: Projection) -> Iterator[tuple[int | str, object]]:
    if project is not None and (projected := project(item)) is not None:
        return iter(projected)
    if type(item) is tuple:
        return enumerate(item)
    return ((name, getattr(item, name)) for name in record_fields(type(item)))


class _Measurement:
    """Iterative postorder. Count shared subtrees at every occurrence without expanding them."""

    def __init__(self, project: Projection):
        self.project = project
        self.sizes: dict[int, _Size] = {}
        self.scalar = _Size(complete=True)

    def measure(self, value: object) -> _Size:
        if _scalar(value):
            return self.scalar
        if id(value) in self.sizes:
            return self.sizes[id(value)]
        # A flat vector only needs a scalar scan. Avoid a stack step for every element.
        if type(value) is tuple and value and all(map(_scalar, value)):
            self.sizes[id(value)] = vector = _Size(len(value) + 1, 1, complete=True)
            return vector
        root = self.sizes[id(value)] = _Size()
        return self.traverse(root, value)

    def traverse(self, root: _Size, value: object) -> _Size:
        stack = [(root, _children(value, self.project))]
        while True:
            size, children = stack[-1]
            child = next(children, None)
            if child is None:
                size.complete = True
                stack.pop()
            if not stack:
                break
            if child is None:
                stack[-1][0].include(size)
                continue
            _, part = child
            known = self.scalar if _scalar(part) else self.sizes.get(id(part))
            if known is None:
                self.sizes[id(part)] = branch = _Size()
                stack.append((branch, _children(part, self.project)))
            elif known.complete:
                size.include(known)
            else:
                raise InvalidError("cyclic_value")
        return root

    def node_path(self, root: str, value: object, index: int) -> str:
        """Locate a zero-based preorder index, skipping complete subtrees."""
        parts = [root]
        while index:
            key, value, index = self.select(value, index)
            parts.append(f"[{key}]" if type(key) is int else f".{key}")
        return "".join(parts)

    def select(self, value: object, index: int) -> tuple[int | str, object, int]:
        if type(value) is tuple and self.sizes[id(value)].depth == 1:
            position = index - 1
            return position, value[position], 0
        for key, child in _children(value, self.project):
            nodes = self.sizes.get(id(child), self.scalar).nodes
            if index <= nodes:
                return key, child, index - 1
            index -= nodes
        raise InvalidError("invalid_value_path")

    def depth_path(self, root: str, value: object, depth: int) -> str:
        """Take the first branch that reaches the requested depth at each step."""
        parts = [root]
        for remaining in reversed(range(depth)):
            key, value = self.branch(value, remaining)
            parts.append(f"[{key}]" if type(key) is int else f".{key}")
        return "".join(parts)

    def branch(self, value: object, remaining: int) -> tuple[int | str, object]:
        for key, child in _children(value, self.project):
            if self.sizes.get(id(child), self.scalar).depth >= remaining:
                return key, child
        raise InvalidError("invalid_value_path")

    def usage(self, root: str, value: object, limit: int, max_depth: int) -> ValueUsage:
        size = self.measure(value)
        deepest = self.depth_path(root, value, size.depth)
        excess = self.node_path(root, value, limit) if size.nodes > limit else None
        first = self.depth_path(root, value, max_depth + 1) if size.depth > max_depth else None
        return ValueUsage(size.nodes, limit, size.depth, max_depth, deepest, excess, first)

    def change(self, state: object, events: tuple[object, ...], limits: ValueLimits) -> ChangeUsage:
        left = self.usage("Change.state", state, limits.state_nodes, limits.max_depth)
        right = self.usage("Change.events", events, limits.events_nodes, limits.max_depth)
        deepest = left if left.depth >= right.depth else right
        remaining = limits.change_nodes - left.nodes
        excess = None
        if remaining < 0:
            excess = self.node_path("Change.state", state, limits.change_nodes)
        elif remaining < right.nodes:
            excess = self.node_path("Change.events", events, remaining)
        total = ValueUsage(
            left.nodes + right.nodes,
            limits.change_nodes,
            deepest.depth,
            limits.max_depth,
            deepest.deepest_path,
            excess,
            left.depth_overflow_path or right.depth_overflow_path,
        )
        return ChangeUsage(left, right, total)


def _failure(usage: ValueUsage, name: str, offset: int) -> ValueLimitError:
    if usage.depth_overflow_path is not None:
        return ValueLimitError(
            LimitViolation(
                offset,
                "max_depth",
                usage.depth,
                usage.max_depth,
                usage.depth_overflow_path,
                usage.deepest_path,
            )
        )
    if usage.node_overflow_path is None:
        raise InvalidError("invalid_value_path")
    return ValueLimitError(LimitViolation(offset, name, usage.nodes, usage.limit, usage.node_overflow_path))


def _change_failure(usage: ChangeUsage, offset: int) -> ValueLimitError:
    # Prefer depth, then the first excess node. A per-tree limit wins ties with the total.
    state, events, total = usage.state, usage.events, usage.total
    if total.depth_overflow_path is not None:
        return _failure(total, "max_depth", offset)
    if state.nodes > state.limit and state.limit <= total.limit:
        return _failure(state, "state_nodes", offset)
    if events.nodes > events.limit and state.nodes + events.limit <= total.limit:
        return _failure(events, "events_nodes", offset)
    return _failure(total, "change_nodes", offset)


def immutable(
    value: object,
    *,
    project: Projection = None,
    nodes: int = MAX_NODES,
    depth: int = MAX_DEPTH,
    root: str = "value",
    name: str = "state_nodes",
    offset: int = 0,
) -> None:
    if _scalar(value):
        return
    try:
        _visit(value, nodes - 1, depth, {}, project)
    except _OverflowError:
        usage = _Measurement(project).usage(root, value, nodes, depth)
        raise _failure(usage, name, offset) from None


def validate_change(
    state: object,
    events: tuple[object, ...],
    *,
    limits: ValueLimits = DEFAULT_VALUES,
    project: Projection = None,
    offset: int = 0,
) -> None:
    """Both roots count. State and events have independent limits and a shared ceiling."""
    shapes: dict[int, tuple[str, ...]] = {}
    available = min(limits.state_nodes, limits.change_nodes - 1)
    used = 1
    try:
        if not _scalar(state):
            used = available - _visit(state, available - 1, limits.max_depth, shapes, project)
        remaining = min(limits.events_nodes, limits.change_nodes - used)
        _visit(events, remaining - 1, limits.max_depth, shapes, project)
    except _OverflowError:
        usage = _Measurement(project).change(state, events, limits)
        raise _change_failure(usage, offset) from None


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
