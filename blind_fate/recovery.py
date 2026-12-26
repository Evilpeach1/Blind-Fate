"""按历史记录重建会话。记录缺失或重放结果不一致时终止恢复。"""

from collections.abc import Iterable

from .admission import Cursor, admit
from .contracts import (
    E,
    Observation,
    Point,
    Result,
    Rules,
    S,
    SessionConfig,
    Snapshot,
    UnavailableError,
    Value,
)
from .transition import Position, apply
from .validation import validate_result
from .values import InvalidError, identical, immutable, natural


class DivergedError(InvalidError):
    """指定位置无法重建。"""


def restore_position(config: SessionConfig, old: S, base: Snapshot[S, Value]) -> Position[S, Value]:
    """仅接受存储层已核验的检查点。这里检查值类型和时序。"""
    if (
        type(base) is not Snapshot
        or base.stopped is not False
        or type(base.config) is not SessionConfig
        or base.config != config
        or not natural(base.offset)
        or base.offset == 0
        or type(base.state) is not type(old)
    ):
        raise DivergedError("invalid_base")
    seq, ms = base.highest_sequence, base.highest_ms
    if seq is not None and not natural(seq) or ms is not None and (seq is None or not natural(ms)):
        raise DivergedError("invalid_watermark")
    if config.source.kind == "preview" and seq is not None:
        raise DivergedError("preview_cannot_advance")
    immutable(base.state)
    previous = base.previous
    # Only an accepted input can change state. It records a time and becomes the previous observation.
    if (ms is None or (base.offset == 1 and previous is None)) and not identical(old, base.state):
        raise DivergedError("invalid_base")
    if previous is not None:
        _validate_previous(config, previous, seq, ms)
    return Position(base.state, Cursor(base.offset, seq, ms), previous)


def _validate_previous(
    config: SessionConfig, previous: Observation[Value], seq: int | None, ms: int | None
) -> None:
    if (
        type(previous) is not Observation
        or type(previous.config) is not SessionConfig
        or previous.config != config
        or previous.value is None
        or seq is None
        or ms is None
        or not identical(previous.point, Point(seq, ms))
    ):
        raise DivergedError("invalid_predecessor")
    immutable(previous.value)


def _replay(
    config: SessionConfig,
    rules: Rules[S, Value, E],
    position: Position[S, Value],
    result: Result[S, Value, E],
    index: int,
) -> Position[S, Value]:
    entry = result.entry
    validate_result(result, config, index)
    gate = admit(config, position.cursor, entry.header)
    if bool(gate.denial) != (entry.decoded is None and entry.fault is None):
        raise InvalidError("unexpected_read")
    position, actual = apply(rules, position, gate, entry)
    if not (
        identical(result.state, actual.state)
        and identical(result.events, actual.events)
        and identical(result.notes, actual.notes)
        and identical(result.status, actual.status)
    ):
        raise InvalidError("result_changed")
    return position


def rebuild(
    config: SessionConfig,
    rules: Rules[S, Value, E],
    position: Position[S, Value],
    history: Iterable[Result[S, Value, E]],
    expected: int,
) -> Position[S, Value]:
    if not natural(expected):
        raise DivergedError("invalid_length")
    for index, result in enumerate(history, position.cursor.offset + 1):
        if index > expected or type(result) is not Result:
            raise DivergedError(f"mismatch_at_{index}")
        try:
            position = _replay(config, rules, position, result, index)
        except UnavailableError:
            raise
        except Exception:
            raise DivergedError(f"mismatch_at_{index}") from None
    if position.cursor.offset != expected:
        raise DivergedError("incomplete_history")
    return position
