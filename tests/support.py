"""两个互不相关的虚构输入域。"""

from dataclasses import dataclass

from blind_fate import Change, Decoded, InvalidError, Sample, Session, SessionConfig, Source

SOURCE = Source("bench", "counter", 1, "local", "synthetic")
CONFIG = SessionConfig(SOURCE, "counter.v1")


def sample(n, content=b"7"):
    return Sample(SOURCE, n, n, content)


def read(item):
    if item.content == b"stop":
        raise InvalidError("SECRET_RAW_ERROR")
    if item.content == b"io":
        raise RuntimeError(item.content)
    if item.content == b"?":
        return Decoded(None, ("sensor.missing",))
    return Decoded(int(item.content))


class Counter:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        if current.value == 42:
            raise InvalidError("skip")
        if current.value == 43:
            raise RuntimeError("boom")
        return Change(state + 1, (current.value, previous is not None))


def new(reading=read, rules=None):
    return Session(CONFIG, reading, rules if rules is not None else Counter())


@dataclass(frozen=True, slots=True)
class Latch:
    active: bool
    total: int


class Edge:
    def initial(self):
        return Latch(False, 0)

    def advance(self, state, previous, current):
        if not previous or previous.value != current.value or state.active == current.value:
            return Change(state)
        return Change(Latch(current.value, state.total + 1), ("on" if current.value else "off",))
