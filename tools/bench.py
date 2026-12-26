"""Measure a single writer. Run with -m tools.bench [--smoke]."""

import argparse
import platform
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from blind_fate import Change, Decoded, Sample, Session, SessionConfig, Source
from blind_fate.runtime import Plugin, Runtime


def decode(sample):
    return Decoded(int(sample.content))


class Total:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(state + current.value)


class Vector:
    def initial(self):
        return (0,) * 64

    def advance(self, state, previous, current):
        return Change((state[0] + current.value, *state[1:]))


def measure(label, host, source, calls, batch=1):
    elapsed = 0
    for start in range(0, calls * batch, batch):
        items = tuple(Sample(source, n, n, b"1") for n in range(start, start + batch))
        before = perf_counter_ns()
        if batch == 1:
            host.accept(items[0])
        else:
            host.accept_many(items)
        elapsed += perf_counter_ns() - before
    snap = host.snapshot()
    count = calls * batch
    if snap.offset != count or snap.state not in (count, (count,) + (0,) * 63):
        raise RuntimeError("incorrect_result")
    print(
        f"{label} n={count} batch={batch} rows/s={count * 1e9 / elapsed:.1f} "
        f"us/row={elapsed / count / 1000:.2f} ms/call={elapsed / calls / 1e6:.3f}"
    )
    return snap


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    smoke = parser.parse_args().smoke
    print(
        date.today(),
        platform.platform(),
        platform.python_version(),
        platform.processor(),
        "SQLite",
        sqlite3.sqlite_version,
        "delete/EXTRA",
    )
    source = Source("bench", "local", 0, "input", "synthetic")
    config = SessionConfig(source, "v1")
    for rules in (Total(), Vector()):
        with closing(Session(config, decode, rules)) as session:
            measure("Session." + type(rules).__name__, session, source, 32 if smoke else 50000)
    plugin = Plugin(config, decode, Total())
    with TemporaryDirectory() as folder:
        for batch, calls in ((1, 200), (32, 50)):
            path = Path(folder) / f"{batch}.db"
            with Runtime(plugin, path) as runtime:
                tip = measure("Runtime.Total", runtime, source, 2 if smoke else calls, batch)
            with Runtime(plugin, path) as restored:
                if restored.snapshot() != tip:
                    raise RuntimeError("replay_failed")


if __name__ == "__main__":
    main()
