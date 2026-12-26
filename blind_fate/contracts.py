"""只定义跨模块传输的值与接口。"""

from dataclasses import dataclass, field
from typing import Generic, Protocol, TypeVar

from .limits import MAX_SOURCE_LENGTH
from .values import InvalidError, code, natural, valid_text

Value = TypeVar("Value")
S = TypeVar("S")
E = TypeVar("E")


@dataclass(frozen=True, slots=True)
class Source:
    run: str
    scope: str
    generation: int
    name: str
    kind: str

    def __post_init__(self) -> None:
        if not natural(self.generation) or any(
            not valid_text(x, MAX_SOURCE_LENGTH) or not x.strip() for x in (self.run, self.scope, self.name)
        ):
            raise InvalidError("invalid_source")
        if type(self.kind) is not str or self.kind not in ("capture", "recording", "synthetic", "preview"):
            raise InvalidError("unknown_source_kind")


@dataclass(frozen=True, slots=True)
class SessionConfig:
    source: Source
    revision: str

    def __post_init__(self) -> None:
        if type(self.source) is not Source or not code(self.revision):
            raise InvalidError("invalid_configuration")


@dataclass(frozen=True, slots=True, weakref_slot=True)
class Sample:
    source: Source
    sequence: int | None
    sampled_ms: int | None
    content: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class Gap:
    reason: str = "gap"

    def __post_init__(self) -> None:
        if not code(self.reason):
            raise InvalidError("invalid_gap")


@dataclass(frozen=True, slots=True)
class Header:
    source: Source
    sequence: int | None
    sampled_ms: int | None


@dataclass(frozen=True, slots=True)
class Point:
    sequence: int
    sampled_ms: int


@dataclass(frozen=True, slots=True)
class Observation(Generic[Value]):
    config: SessionConfig
    point: Point
    value: Value


@dataclass(frozen=True, slots=True)
class Decoded(Generic[Value]):
    value: Value | None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Change(Generic[S, E]):
    state: S
    events: tuple[E, ...] = ()
    notes: tuple[str, ...] = ()


class UnavailableError(RuntimeError):
    """An isolated dependency was unavailable. Do not consume or commit this input."""


class FullReplay:
    """Rules with this marker require all historical observations to be re-evaluated."""

    __slots__ = ()


class Rules(Protocol[S, Value, E]):
    def initial(self) -> S: ...
    def advance(
        self, state: S, previous: Observation[Value] | None, current: Observation[Value]
    ) -> Change[S, E]: ...


@dataclass(frozen=True, slots=True)
class Entry(Generic[Value]):
    config: SessionConfig
    offset: int
    header: Header | Gap
    decoded: Decoded[Value] | None = None
    fault: str | None = None


@dataclass(frozen=True, slots=True)
class EventId:
    config: SessionConfig
    sequence: int
    index: int


@dataclass(frozen=True, slots=True)
class Result(Generic[S, Value, E]):
    entry: Entry[Value]
    status: str
    notes: tuple[str, ...]
    state: S
    events: tuple[E, ...] = ()

    def messages(self) -> tuple[tuple[EventId, E], ...]:
        if not self.events:
            return ()
        header = self.entry.header
        if self.status != "accepted" or type(header) is not Header or header.sequence is None:
            raise InvalidError("unscoped_event")
        sequence = header.sequence
        return tuple((EventId(self.entry.config, sequence, i), e) for i, e in enumerate(self.events))


@dataclass(frozen=True, slots=True)
class Snapshot(Generic[S, Value]):
    config: SessionConfig
    offset: int
    highest_sequence: int | None
    highest_ms: int | None
    state: S
    stopped: bool
    previous: Observation[Value] | None
