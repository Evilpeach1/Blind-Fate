"""检查单条回执的结构和结果。跨记录的顺序和业务规则由恢复过程核对。"""

from inspect import signature

from .admission import Cursor, admit, header
from .contracts import (
    Decoded,
    E,
    Entry,
    Gap,
    Header,
    Observation,
    Result,
    S,
    Sample,
    SessionConfig,
    Snapshot,
    Source,
    Value,
)
from .values import (
    DEFAULT_VALUES,
    InvalidError,
    Projection,
    ValueLimits,
    check_notes,
    identical,
    immutable,
    natural,
    record_fields,
    validate_change,
)

FAULTS = frozenset({"invalid_payload", "invalid_decoding", "decoder_failed", "decoder_rejected"})


def validate_record(cls: type[object]) -> tuple[str, ...]:
    """持久化的记录必须能用全部字段重建。"""
    names = record_fields(cls, init=True)
    try:
        signature(cls).bind(**dict.fromkeys(names))
    except (TypeError, ValueError) as exc:
        raise InvalidError("invalid_constructor") from exc
    return names


def validate_decoded(
    decoded: Decoded[Value],
    *,
    limits: ValueLimits = DEFAULT_VALUES,
    project: Projection = None,
    offset: int = 0,
) -> None:
    if type(decoded) is not Decoded:
        raise InvalidError("invalid_decoding")
    check_notes(decoded.notes)
    immutable(
        decoded.value,
        project=project,
        nodes=limits.decoded_nodes,
        depth=limits.max_depth,
        root="Decoded.value",
        name="decoded_nodes",
        offset=offset,
    )


def _header(config: SessionConfig, entry: Entry[Value], offset: int) -> None:
    if (
        type(entry) is not Entry
        or type(entry.config) is not SessionConfig
        or entry.config != config
        or not natural(entry.offset)
        or entry.offset != offset
    ):
        raise InvalidError("unexpected_entry")
    row = entry.header
    if type(row) is Gap:
        return
    if (
        type(row) is not Header
        or type(row.source) is not Source
        or any(v is not None and not natural(v) for v in (row.sequence, row.sampled_ms))
    ):
        raise InvalidError("invalid_header")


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
    limits: ValueLimits = DEFAULT_VALUES,
    project: Projection = None,
) -> None:
    entry = result.entry
    _header(config, entry, offset)
    if entry.decoded is not None:
        validate_decoded(entry.decoded, limits=limits, project=project, offset=offset)
    check_notes(result.notes)
    if type(result.status) is not str or not _outcome(entry, result.status, result.notes):
        raise InvalidError("invalid_status")
    if type(result.events) is not tuple or (result.events and result.status != "accepted"):
        raise InvalidError("invalid_events")
    if result.status == "accepted":
        validate_change(result.state, result.events, limits=limits, project=project, offset=offset)
    else:
        validate_retained(result.state, limits, offset, project=project)


def validate_retained(
    state: object,
    limits: ValueLimits,
    offset: int,
    *,
    project: Projection = None,
    root: str = "Result.state",
) -> None:
    # A standalone gap or rejection can retain either the initial or a previously accepted state.
    accepted = min(limits.state_nodes, limits.change_nodes - 1)
    initial = offset == 1 or limits.initial_nodes >= accepted
    nodes = limits.initial_nodes if initial else accepted
    immutable(
        state,
        nodes=nodes,
        depth=limits.max_depth,
        root=root,
        name="initial_nodes" if initial else "state_nodes",
        project=project,
        offset=offset,
    )


def matches_snapshot(
    old: Snapshot[S, Value], item: Sample | Gap, row: Result[S, Value, E], snap: Snapshot[S, Value]
) -> bool:
    """Check the worker's two outputs against the pending input without evaluating any rule."""
    expected = header(item)
    if not identical(row.entry.header, expected) or type(row.state) is not type(old.state):
        return False
    gate = admit(old.config, Cursor(old.offset, old.highest_sequence, old.highest_ms), expected)
    if bool(gate.denial) != (row.entry.decoded is None and row.entry.fault is None):
        return False
    if gate.denial and row.notes != (gate.denial,):
        return False
    previous = None
    if row.status == "accepted" and row.entry.decoded is not None and gate.point is not None:
        previous = Observation(old.config, gate.point, row.entry.decoded.value)
    elif row.status == "accepted" or not identical(old.state, row.state):
        return False
    cursor = gate.cursor
    return identical(
        snap, Snapshot(old.config, cursor.offset, cursor.sequence, cursor.ms, row.state, False, previous)
    )
