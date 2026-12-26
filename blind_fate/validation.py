"""检查单条回执的结构和结果。跨记录的顺序和业务规则由恢复过程核对。"""

from collections.abc import Callable
from inspect import signature

from .admission import Cursor, admit
from .contracts import Decoded, E, Entry, Gap, Header, Result, S, SessionConfig, Source, Value
from .values import Invalid, check_notes, immutable, natural, record_fields

FAULTS = frozenset({"invalid_payload", "invalid_decoding", "decoder_failed", "decoder_rejected"})


def validate_record(cls: type[object]) -> tuple[str, ...]:
    """持久化的记录必须能用全部字段重建。"""
    names = record_fields(cls, init=True)
    try:
        signature(cls).bind(**dict.fromkeys(names))
    except (TypeError, ValueError) as exc:
        raise Invalid("invalid_constructor") from exc
    return names


def validate_decoded(decoded: Decoded[Value], *, project: Callable[[object], object] | None = None) -> None:
    if type(decoded) is not Decoded:
        raise Invalid("invalid_decoding")
    check_notes(decoded.notes)
    immutable(decoded.value, project=project)


def _header(config: SessionConfig, entry: Entry[Value], offset: int) -> None:
    if (
        type(entry) is not Entry
        or type(entry.config) is not SessionConfig
        or entry.config != config
        or not natural(entry.offset)
        or entry.offset != offset
    ):
        raise Invalid("unexpected_entry")
    row = entry.header
    if type(row) is Gap:
        return
    if (
        type(row) is not Header
        or type(row.source) is not Source
        or any(v is not None and not natural(v) for v in (row.sequence, row.sampled_ms))
    ):
        raise Invalid("invalid_header")


def fault_status(fault: str) -> str:
    return "failed" if fault == "decoder_failed" else "rejected"


def _outcome(entry: Entry[Value], status: str, notes: tuple[str, ...]) -> bool:
    gate = admit(entry.config, Cursor(), entry.header)
    if type(entry.header) is Gap:
        return (
            entry.decoded is None
            and entry.fault is None
            and status == "gap"
            and notes == (entry.header.reason,)
        )
    if entry.decoded is None and entry.fault is None:
        return status == "rejected" and _denied(entry, gate.denial, notes)
    if gate.denial:
        return False
    fault = entry.fault
    if fault is not None:
        return (
            type(fault) is str
            and fault in FAULTS
            and entry.decoded is None
            and status == fault_status(fault)
            and notes == (fault,)
        )
    if entry.decoded is None or entry.decoded.value is None:
        return status == "rejected" and notes == ("no_observation",)
    if gate.point is None:
        return status == "preview" and notes == ("preview_only",)
    if status == "failed":
        return notes in (("rule_failed",), ("invalid_transition",))
    return status == "accepted" or (status == "rejected" and notes == ("rule_rejected",))


def _denied(entry: Entry[Value], denial: str | None, notes: tuple[str, ...]) -> bool:
    if denial is not None and notes == (denial,):
        return True
    # A single row does not contain the preceding sequence or time.
    if entry.offset < 2 or entry.config.source.kind == "preview":
        return False
    if notes == ("old_sequence",):
        return denial in (None, "clock_required")
    return denial is None and notes == ("clock_reversed",)


def validate_result(
    result: Result[S, Value, E],
    config: SessionConfig,
    offset: int,
    *,
    project: Callable[[object], object] | None = None,
) -> None:
    entry = result.entry
    _header(config, entry, offset)
    if entry.decoded is not None:
        validate_decoded(entry.decoded, project=project)
    check_notes(result.notes)
    if type(result.status) is not str or not _outcome(entry, result.status, result.notes):
        raise Invalid("invalid_status")
    if type(result.events) is not tuple or (result.events and result.status != "accepted"):
        raise Invalid("invalid_events")
    immutable(result.state, project=project)
    immutable(result.events, project=project)
