"""同一时刻只处理一次调用。忙时立即返回错误，处理完成后更新会话状态。"""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from threading import Lock
from typing import Generic, Self

from .admission import Cursor, admit, header
from .contracts import (
    Decoded,
    E,
    Entry,
    FullReplay,
    Gap,
    Result,
    Rules,
    S,
    Sample,
    SessionConfig,
    Snapshot,
    Value,
)
from .recovery import DivergedError, rebuild, restore_position
from .transition import Position, apply, read
from .validation import bind_arguments, is_synchronous
from .values import DEFAULT_VALUES, InvalidError, LimitViolation, ValueLimits, identical, immutable


class BusyError(RuntimeError):
    """本次调用没有处理输入。调用者保留原输入。"""


class ClosedError(RuntimeError):
    """会话已停止。"""


def _accepts(function: object, n: int, owner: object = None, name: str = "") -> None:
    if not callable(function):
        raise InvalidError("not_callable")
    if not is_synchronous(function, owner, name):
        raise InvalidError("synchronous_value_required")
    try:
        bind_arguments(function, *([None] * n))
    except (TypeError, ValueError):
        raise InvalidError("plugin_signature") from None


class Session(Generic[S, Value, E]):
    @staticmethod
    def validate_plugins(decode: Callable[[Sample], Decoded[Value]], rules: Rules[S, Value, E]) -> None:
        """仅验证调用形式，不准备状态、不调用插件。"""
        _accepts(decode, 1)
        validate = getattr(rules, "validate_replay", None)
        if validate is not None:
            _accepts(validate, 1, rules, "validate_replay")
        for name, arity in (("initial", 0), ("advance", 3)):
            try:
                method = getattr(rules, name, None)
            except Exception as exc:
                raise InvalidError("plugin_signature") from exc
            _accepts(method, arity, rules, name)

    def __init__(
        self,
        config: SessionConfig,
        decode: Callable[[Sample], Decoded[Value]],
        rules: Rules[S, Value, E],
        *,
        limits: ValueLimits = DEFAULT_VALUES,
    ):
        if type(config) is not SessionConfig:
            raise InvalidError("invalid_configuration")
        if type(limits) is not ValueLimits:
            raise InvalidError("invalid_value_limits")
        self.validate_plugins(decode, rules)
        state = rules.initial()
        immutable(
            state, nodes=limits.initial_nodes, depth=limits.max_depth, root="initial", name="initial_nodes"
        )
        self._limits = limits
        self._violations: list[LimitViolation] = []
        self._config = config
        self._plugins: tuple[Callable[[Sample], Decoded[Value]], Rules[S, Value, E]] | None = (
            decode,
            rules,
        )
        self._position: Position[S, Value] = Position(state, Cursor())
        self._lock = Lock()

    @classmethod
    def recover(
        cls,
        config: SessionConfig,
        decode: Callable[[Sample], Decoded[Value]],
        rules: Rules[S, Value, E],
        history: Iterable[Result[S, Value, E]],
        *,
        expected: Snapshot[S, Value],
        limits: ValueLimits = DEFAULT_VALUES,
    ) -> Self:
        return cls.resume(config, decode, rules, history, base=None, expected=expected, limits=limits)

    @classmethod
    def resume(
        cls,
        config: SessionConfig,
        decode: Callable[[Sample], Decoded[Value]],
        rules: Rules[S, Value, E],
        history: Iterable[Result[S, Value, E]],
        *,
        base: Snapshot[S, Value] | None,
        expected: Snapshot[S, Value],
        limits: ValueLimits = DEFAULT_VALUES,
    ) -> Self:
        """存储方已核验检查点时，从下一条记录开始。普通调用仍用 recover。"""
        if type(expected) is not Snapshot or expected.config != config or expected.stopped:
            raise DivergedError("invalid_checkpoint")
        session = cls(config, decode, rules, limits=limits)
        if base is not None and isinstance(rules, FullReplay):
            raise DivergedError("full_replay_required")
        if base is not None:
            session._position = restore_position(config, session._position.state, base, limits)
        session._position = rebuild(config, rules, session._position, history, expected.offset, limits)
        if not identical(session._snapshot(), expected):
            raise DivergedError("checkpoint_mismatch")
        return session

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise BusyError("session_busy")
        try:
            yield
        finally:
            self._lock.release()

    def accept(self, item: Sample | Gap) -> Result[S, Value, E]:
        with self._exclusive():
            self._violations.clear()
            if self._plugins is None:
                raise ClosedError("session_closed")
            decode, rules = self._plugins
            row = header(item)
            old = self._position
            gate = admit(self._config, old.cursor, row)
            decoded, fault = (
                read(item, decode, self._limits, gate.cursor.offset, self._violations)
                if isinstance(item, Sample) and not gate.denial
                else (None, None)
            )
            entry = Entry(self._config, gate.cursor.offset, row, decoded, fault)
            self._position, result = apply(rules, old, gate, entry, self._limits, self._violations)
            return result

    def limit_violations(self) -> tuple[LimitViolation, ...]:
        """Only the most recent accept call. No input values are retained."""
        with self._exclusive():
            return tuple(self._violations)

    def _snapshot(self) -> Snapshot[S, Value]:
        pos = self._position
        return Snapshot(
            self._config,
            pos.cursor.offset,
            pos.cursor.sequence,
            pos.cursor.ms,
            pos.state,
            self._plugins is None,
            pos.previous,
        )

    def snapshot(self) -> Snapshot[S, Value]:
        with self._exclusive():
            return self._snapshot()

    def close(self) -> Snapshot[S, Value]:
        with self._exclusive():
            self._plugins = None
            self._position = Position(self._position.state, self._position.cursor)
            return self._snapshot()
