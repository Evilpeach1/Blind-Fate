"""解释一次处理结果。在线和恢复共用同一条状态转换。"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic

from .admission import Admission, Cursor
from .contracts import (
    Change,
    Decoded,
    E,
    Entry,
    Gap,
    Observation,
    Result,
    Rules,
    S,
    Sample,
    UnavailableError,
    Value,
)
from .limits import MAX_BYTES
from .validation import fault_status, validate_decoded
from .values import InvalidError, LimitViolation, ValueLimitError, ValueLimits, check_notes, validate_change


@dataclass(frozen=True, slots=True)
class Position(Generic[S, Value]):
    state: S
    cursor: Cursor
    previous: Observation[Value] | None = None


def read(
    sample: Sample,
    decode: Callable[[Sample], Decoded[Value]],
    limits: ValueLimits,
    offset: int,
    violations: list[LimitViolation],
) -> tuple[Decoded[Value] | None, str | None]:
    if type(sample.content) is not bytes or not 0 < len(sample.content) <= MAX_BYTES:
        return None, "invalid_payload"
    try:
        decoded = decode(sample)
    except UnavailableError:
        raise
    except InvalidError:
        return None, "decoder_rejected"
    except Exception:
        return None, "decoder_failed"
    try:
        validate_decoded(decoded, limits=limits, offset=offset)
    except ValueLimitError as exc:
        violations.append(exc.violation)
        return None, "invalid_decoding"
    except Exception:
        return None, "invalid_decoding"
    return decoded, None


def _validate(change: Change[S, E], old: S, reserved_notes: int, limits: ValueLimits, offset: int) -> None:
    if (
        type(change) is not Change
        or type(change.state) is not type(old)
        or type(change.events) is not tuple
    ):
        raise InvalidError("invalid_transition")
    check_notes(change.notes, reserved=reserved_notes)
    validate_change(change.state, change.events, limits=limits, offset=offset)


def _rule_error(exc: Exception) -> str:
    if isinstance(exc, UnavailableError):
        raise exc
    return "rule_failed"


def _skip(
    old: Position[S, Value], gate: Admission, entry: Entry[Value], status: str, note: str
) -> tuple[Position[S, Value], Result[S, Value, E]]:
    return Position(old.state, gate.cursor), Result(entry, status, (note,), old.state)


def apply(
    rules: Rules[S, Value, E],
    old: Position[S, Value],
    gate: Admission,
    entry: Entry[Value],
    limits: ValueLimits,
    violations: list[LimitViolation],
) -> tuple[Position[S, Value], Result[S, Value, E]]:
    denied = "gap" if isinstance(entry.header, Gap) else "rejected"
    if gate.denial:
        return _skip(old, gate, entry, denied, gate.denial)
    if entry.fault:
        return _skip(old, gate, entry, fault_status(entry.fault), entry.fault)
    decoded = entry.decoded
    if decoded is None or decoded.value is None:
        return _skip(old, gate, entry, "rejected", "no_observation")
    if gate.point is None:
        return _skip(old, gate, entry, "preview", "preview_only")
    current = Observation(entry.config, gate.point, decoded.value)
    try:
        change = rules.advance(old.state, None if gate.jumped else old.previous, current)
    except InvalidError:
        return _skip(old, gate, entry, "rejected", "rule_rejected")
    except Exception as exc:
        return _skip(old, gate, entry, "failed", _rule_error(exc))
    prefix = ("sequence_gap",) if gate.jumped else ()
    try:
        _validate(change, old.state, len(prefix), limits, entry.offset)
    except ValueLimitError as exc:
        violations.append(exc.violation)
        return _skip(old, gate, entry, "failed", "invalid_transition")
    except Exception:
        return _skip(old, gate, entry, "failed", "invalid_transition")
    result = Result(entry, "accepted", prefix + change.notes, change.state, change.events)
    return Position(change.state, gate.cursor, current), result
