"""附加压力。只读合成字节。不会启动任何外部业务或操作设备。"""

import gc
import json
import sys
import tracemalloc
import weakref
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from time import perf_counter

from blind_fate import Busy, Change, Closed, Decoded, Gap, Sample, Session, SessionConfig, Source

SOURCE = Source("resilience", "unit", 1, "fake", "synthetic")
PLAN = SessionConfig(SOURCE, "core.v1")


class Sum:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(state + 1, (current.point.sequence, previous is not None))


def read(sample):
    return Decoded(sample.content[0])


def sample(i):
    return Sample(SOURCE, i, i, b"test")


def ensure(ok):
    if not ok:
        raise AssertionError("pressure_invariant")


def contention(threads=128, repeat=2000):
    release = Event()
    entered = Event()
    together = Barrier(threads, timeout=90)

    def stop_here(item):
        entered.set()
        if not release.wait(120):
            raise RuntimeError("timeout")
        return read(item)

    writer = Session(PLAN, stop_here, Sum())

    def competitor(_):
        together.wait()
        counts = Counter()
        operations = (lambda: writer.accept(sample(1)), writer.snapshot, writer.close)
        for n in range(repeat):
            try:
                operations[n % 3]()
                counts["leaked"] += 1
            except Busy:
                counts["busy"] += 1
        return counts

    total = Counter()
    with ThreadPoolExecutor(max_workers=threads + 1) as pool:
        primary = pool.submit(writer.accept, sample(1))
        ensure(entered.wait(5))
        try:
            for row in pool.map(competitor, range(threads)):
                total.update(row)
        finally:
            release.set()
        ensure(primary.result().status == "accepted")
        ensure(total == {"busy": threads * repeat})
        ensure(writer.accept(sample(2)).events == (2, True))
        ensure(writer.close().offset == 2)
        try:
            writer.accept(sample(3))
        except Closed:
            total["closed"] += 1
        ensure(total["closed"] == 1)
    return dict(competitors=threads, total=threads * repeat, counts=dict(total), retried_sequence=2)


def duplicates(workers=32, repeat=2000):
    writer = Session(PLAN, read, Sum())
    together = Barrier(workers, timeout=60)

    def go(_):
        together.wait()
        counts = Counter()
        item = sample(1)
        for _i in range(repeat):
            try:
                result = writer.accept(item)
                counts[result.status] += 1
                counts["events"] += bool(result.events)
            except Busy:
                counts["busy"] += 1
        return counts

    total = Counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for row in pool.map(go, range(workers)):
            total.update(row)
    snap = writer.close()
    ensure(snap.state == total["accepted"] == total["events"] == 1)
    ensure(total["rejected"] + 1 == snap.offset == workers * repeat - total["busy"])
    return dict(attempts=workers * repeat, counts=dict(total))


def frames(n=1024, size=1920 * 1080 * 3):
    session = Session(PLAN, read, Sum())
    tracemalloc.start()
    gc.collect()
    before = tracemalloc.get_traced_memory()[0]
    for i in range(n):
        raw = bytes([i % 251]) * size
        refs = sys.getrefcount(raw)
        packet = Sample(SOURCE, i, i, raw)
        ref = weakref.ref(packet)
        result = session.accept(packet)
        del packet
        ensure(result.state == i + 1 and ref() is None and sys.getrefcount(raw) == refs)
        del raw
    gc.collect()
    after, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    ensure(peak < 2 * size and after - before < 128 * 1024)
    return dict(n=n, size=size, processed_bytes=n * size, peak_traced=peak, retained_traced=after - before)


def memory(n=150000):
    session = Session(PLAN, read, Sum())
    tracemalloc.start()
    for i in range(5000):
        session.accept(sample(i))
    gc.collect()
    before = tracemalloc.get_traced_memory()[0]
    for i in range(5000, n + 5000):
        session.accept(sample(i))
    gc.collect()
    after, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    ensure(session.close().state == n + 5000 and after - before < 128 * 1024)
    return dict(after_warmup=n, peak_traced=peak, growth=after - before)


def history(n=200000):
    live = Session(PLAN, read, Sum())
    original = Session(PLAN, read, Sum())
    for i in range(n):
        original.accept(Gap() if i % 57 == 0 else sample(i))
    rows = (live.accept(Gap() if i % 57 == 0 else sample(i)) for i in range(n))
    calls = Counter()

    def next_read(item):
        calls["decoded"] += 1
        return read(item)

    recovered = Session.recover(PLAN, next_read, Sum(), rows, expected=original.snapshot())
    ensure(not calls and live.snapshot() == recovered.snapshot())
    ensure(live.accept(sample(n)) == recovered.accept(sample(n)) and calls["decoded"] == 1)
    return dict(replayed=n, decoded_during_recovery=0, first_new_match=True)


if __name__ == "__main__":
    for run in (contention, duplicates, frames, memory, history):
        started = perf_counter()
        result = run()
        print(
            json.dumps(dict(test=run.__name__, result=result, seconds=round(perf_counter() - started, 3))),
            flush=True,
        )
