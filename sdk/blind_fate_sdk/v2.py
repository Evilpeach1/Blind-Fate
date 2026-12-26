"""Stable contracts for independent synchronous decoder and rule distributions."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Generic, Protocol, TypeVar

__all__ = (
    "Decoder",
    "Frame",
    "Observation",
    "Reading",
    "RejectError",
    "Rules",
    "Ruleset",
    "Source",
    "Update",
)

S = TypeVar("S")
V = TypeVar("V")
E = TypeVar("E")


class RejectError(ValueError):
    """A known invalid input. Runtime faults must not be translated to RejectError."""


@dataclass(frozen=True, slots=True)
class Source:
    run: str
    scope: str
    generation: int
    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class Frame:
    source: Source
    sequence: int | None
    sampled_ms: int | None
    content: bytes = field(repr=False)


@dataclass(frozen=True, slots=True)
class Reading(Generic[V]):
    value: V | None
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Observation(Generic[V]):
    source: Source
    sequence: int
    sampled_ms: int
    value: V


@dataclass(frozen=True, slots=True)
class Update(Generic[S, E]):
    state: S
    events: tuple[E, ...] = ()
    notes: tuple[str, ...] = ()


class Rules(Protocol[S, V, E]):
    def initial(self) -> S: ...
    def advance(
        self, state: S, previous: Observation[V] | None, current: Observation[V]
    ) -> Update[S, E]: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Decoder(Generic[V]):
    schema: str
    revision: str
    decode: Callable[[Frame], Reading[V]]
    records: tuple[type[object], ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class Ruleset(Generic[S, V, E]):
    schema: str
    revision: str
    rules: Rules[S, V, E]
    records: tuple[type[object], ...] = ()
