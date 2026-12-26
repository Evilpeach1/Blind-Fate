"""同一时刻只处理一次调用。忙时立即返回错误，处理完成后更新会话状态。"""

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from inspect import isasyncgenfunction, iscoroutinefunction, isgeneratorfunction, signature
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
from .recovery import Diverged, rebuild, restore_position
from .transition import Position, apply, read
from .values import Invalid, identical, immutable


class Busy(RuntimeError):
    """本次调用没有处理输入。调用者保留原输入。"""


class Closed(RuntimeError):
    """会话已停止。"""


def _accepts(function: object, n: int) -> None:
    if not callable(function):
        raise Invalid("not_callable")
    if any(
        iscoroutinefunction(method) or isgeneratorfunction(method) or isasyncgenfunction(method)
        for method in (function, type(function).__call__)
    ):
        raise Invalid("synchronous_value_required")
    try:
        signature(function).bind(*([None] * n))
    except (TypeError, ValueError):
        raise Invalid("plugin_signature") from None


class Session(Generic[S, Value, E]):
    @staticmethod
    def validate_plugins(decode: Callable[[Sample], Decoded[Value]], rules: Rules[S, Value, E]) -> None:
        """仅验证调用形式，不准备状态、不调用插件。"""
        _accepts(decode, 1)
        _accepts(getattr(rules, "initial", None), 0)
        _accepts(getattr(rules, "advance", None), 3)

    def __init__(
        self, config: SessionConfig, decode: Callable[[Sample], Decoded[Value]], rules: Rules[S, Value, E]
    ):
        if type(config) is not SessionConfig:
            raise Invalid("invalid_configuration")
        self.validate_plugins(decode, rules)
        state = rules.initial()
        immutable(state)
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
    ) -> Self:
        return cls.resume(config, decode, rules, history, base=None, expected=expected)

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
    ) -> Self:
        """存储方已核验检查点时，从下一条记录开始。普通调用仍用 recover。"""
        if type(expected) is not Snapshot or expected.config != config or expected.stopped:
            raise Diverged("invalid_checkpoint")
        session = cls(config, decode, rules)
        if base is not None and isinstance(rules, FullReplay):
            raise Diverged("full_replay_required")
        if base is not None:
            session._position = restore_position(config, session._position.state, base)
        session._position = rebuild(config, rules, session._position, history, expected.offset)
        if not identical(session._snapshot(), expected):
            raise Diverged("checkpoint_mismatch")
        return session

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise Busy("session_busy")
        try:
            yield
        finally:
            self._lock.release()

    def accept(self, item: Sample | Gap) -> Result[S, Value, E]:
        with self._exclusive():
            if self._plugins is None:
                raise Closed("session_closed")
            decode, rules = self._plugins
            row = header(item)
            old = self._position
            gate = admit(self._config, old.cursor, row)
            decoded, fault = (
                read(item, decode) if isinstance(item, Sample) and not gate.denial else (None, None)
            )
            entry = Entry(self._config, gate.cursor.offset, row, decoded, fault)
            self._position, result = apply(rules, old, gate, entry)
            return result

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
