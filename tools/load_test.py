"""进程独立压测。每个输入按独立公式核对输出。只在命令行显式启动。"""

from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from json import dumps
from os import getpid
from statistics import median
from sys import argv
from time import perf_counter_ns

from blind_fate import Change, Decoded, Gap, Invalid, Sample, Session, SessionConfig, Source


class Meter:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        if current.value == 98:
            raise RuntimeError("injected")
        if current.value == 99:
            raise Invalid("injected")
        return Change(state + 1, (current.point.sequence, previous is not None))


def reading(s):
    if s.content == b"!":
        raise RuntimeError("injected")
    return Decoded(s.content[0])


def verify_output(out, number, i, status, expected, old):
    if out.entry.offset != i + 1 or out.state != expected or status != out.status:
        raise RuntimeError((number, i, status, out))
    events = (i, old) if status == "accepted" else ()
    if out.events != events:
        raise RuntimeError(("adjacency", i, out.events, events))
    for j, (key, payload) in enumerate(out.messages()):
        if key.sequence != i or key.index != j or key.config != out.entry.config or payload != events[j]:
            raise RuntimeError("message_id")


def job(args):
    number, count = args
    source = Source("soak", f"unit-{number}", 1, "sensor", "synthetic")
    foreign = Source("soak", "wrong", 1, "sensor", "synthetic")
    session = Session(SessionConfig(source, "load.v1"), reading, Meter())
    counts = Counter()
    latencies = []
    expected = 0
    old = False
    highest = -1
    started = perf_counter_ns()
    for i in range(count):
        # 正常、稀疏故障、密集异常、突发乱序四种分布
        k = (i % (1000, 100, 12, 21)[number % 4]) if number % 4 else 99
        item = Sample(source, i, i // 3, b"x")
        status = "accepted"
        if k < 4 and i > 0:
            item, status = bad_header(source, foreign, i, k)
        elif 4 <= k <= 8:
            data, status = (
                (b"!", "failed"),
                (b"b", "failed"),
                (b"c", "rejected"),
                (b"", "rejected"),
                (b"x", "accepted"),
            )[k - 4]
            item = Sample(source, i, i // 3, data)
        start = perf_counter_ns()
        out = session.accept(item)
        elapsed = perf_counter_ns() - start
        if i % 131 == 0:
            latencies.append(elapsed)
        expected += int(status == "accepted")
        verify_output(out, number, i, status, expected, old)
        counts[status] += 1
        old = status == "accepted"
        if not (k < 3 and i > 0):
            highest = i
    final = session.close()
    if (
        final.offset != count
        or final.highest_sequence != highest
        or final.state != expected
        or not final.stopped
    ):
        raise RuntimeError(asdict(final))
    elapsed = (perf_counter_ns() - started) / 1e9
    latencies.sort()
    return dict(
        pid=getpid(),
        lane=number,
        total=count,
        counts=dict(counts),
        seconds=round(elapsed, 4),
        rate=round(count / elapsed),
        sample_n=len(latencies),
        p50_us=round(median(latencies) / 1000, 2),
        p99_us=round(latencies[int(len(latencies) * 0.99)] / 1000, 2),
        max_sample_us=round(latencies[-1] / 1000, 2),
    )


def bad_header(source, foreign, i, k):
    if k == 0:
        return Gap("offline"), "gap"
    if k == 1:
        return Sample(foreign, i, i, b"x"), "rejected"
    if k == 2:
        return Sample(source, 0, 0, b"x"), "rejected"
    return Sample(source, i, None, b"x"), "rejected"


def main(lanes, count):
    started = perf_counter_ns()
    with ProcessPoolExecutor(max_workers=lanes) as pool:
        results = list(pool.map(job, enumerate([count] * lanes)))
    seconds = (perf_counter_ns() - started) / 1e9
    counts = Counter()
    for row in results:
        counts.update(row["counts"])
    if sum(counts.values()) != lanes * count:
        raise RuntimeError("lost_input")
    print(
        dumps(
            dict(
                lanes=results,
                counts=dict(counts),
                total=lanes * count,
                wall_s=round(seconds, 3),
                throughput=round(lanes * count / seconds),
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main(int(argv[1]), int(argv[2]))
