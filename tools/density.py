"""单通道负载分层。测结构化数据的构建和校验成本，无图像算法。"""

from dataclasses import dataclass
from json import dumps
from time import perf_counter_ns

from blind_fate import Change, Decoded, Sample, Session, SessionConfig, Source


@dataclass(frozen=True, slots=True)
class Reading:
    channel: int
    measured: int
    confirmed: bool
    unit: str


@dataclass(frozen=True, slots=True)
class State:
    count: int
    latest: tuple[Reading, ...]


class Collector:
    def initial(self):
        return State(0, ())

    def advance(self, state, previous, current):
        return Change(State(state.count + 1, current.value), (current.value[0], current.value[-1]))


def measure(width, count):
    source = Source("density", "line", 1, "virtual", "synthetic")

    def read(sample):
        return Decoded(tuple(Reading(i, sample.sequence + i, True, "tick") for i in range(width)))

    s = Session(SessionConfig(source, "sensor.v1"), read, Collector())
    times = []
    start = perf_counter_ns()
    for i in range(count):
        item = Sample(source, i, i, b"x")
        t = perf_counter_ns()
        row = s.accept(item)
        times.append(perf_counter_ns() - t)
        if (
            row.state.count != i + 1
            or len(row.state.latest) != width
            or row.events[0].measured != i
            or row.events[1].measured != i + width - 1
        ):
            raise RuntimeError("data_loss")
    elapsed = perf_counter_ns() - start
    times.sort()
    print(
        dumps(
            dict(
                width=width,
                n=count,
                events=count * 2,
                rate=round(count * 1e9 / elapsed),
                p50_ms=round(times[count // 2] / 1e6, 4),
                p99_ms=round(times[count * 99 // 100] / 1e6, 4),
                max_ms=round(max(times) / 1e6, 4),
                over_16_67_ms=sum(t > 16_666_666 for t in times),
            )
        ),
        flush=True,
    )


if __name__ == "__main__":
    for size, n in ((32, 10000), (128, 3000), (800, 600)):
        measure(size, n)
