"""只检查输入头中的来源、时间和顺序，不调用插件。"""

from dataclasses import dataclass

from .contracts import Gap, Header, Point, Sample, SessionConfig, Source
from .values import InvalidError, natural


@dataclass(frozen=True, slots=True)
class Cursor:
    offset: int = 0
    sequence: int | None = None
    ms: int | None = None


@dataclass(frozen=True, slots=True)
class Admission:
    cursor: Cursor
    point: Point | None = None
    denial: str | None = None
    jumped: bool = False


def header(item: Sample | Gap) -> Header | Gap:
    if type(item) is Gap:
        return item
    if type(item) is not Sample or type(item.source) is not Source:
        raise InvalidError("invalid_input")
    seq = item.sequence if natural(item.sequence) else None
    ms = item.sampled_ms if natural(item.sampled_ms) else None
    return Header(item.source, seq, ms)


def admit(config: SessionConfig, last: Cursor, row: Header | Gap) -> Admission:
    next_offset = last.offset + 1
    if not natural(next_offset):
        raise InvalidError("offset_exhausted")
    unchanged = Cursor(next_offset, last.sequence, last.ms)
    if isinstance(row, Gap):
        return Admission(unchanged, denial=row.reason)
    if row.source != config.source:
        # This reason is persisted in results and compared during replay.
        return Admission(unchanged, denial="foreign_source")
    if config.source.kind == "preview":
        return Admission(unchanged)
    seq, ms = row.sequence, row.sampled_ms
    if seq is None or not natural(seq):
        return Admission(unchanged, denial="sequence_required")
    if last.sequence is not None and seq <= last.sequence:
        return Admission(unchanged, denial="old_sequence")
    consumed = Cursor(next_offset, seq, last.ms)
    if ms is None or not natural(ms):
        return Admission(consumed, denial="clock_required")
    if last.ms is not None and ms < last.ms:
        return Admission(consumed, denial="clock_reversed")
    jumped = last.sequence is not None and seq != last.sequence + 1
    return Admission(Cursor(next_offset, seq, ms), Point(seq, ms), jumped=jumped)
