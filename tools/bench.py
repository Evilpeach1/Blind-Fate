"""Measure a single writer. Run with -m tools.bench [--smoke]."""

import argparse
import platform
import sqlite3
from contextlib import closing, redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest.mock import patch

from blind_fate import Change, Decoded, Sample, Session, SessionConfig, Source
from blind_fate.runtime import Plugin, Runtime
from blind_fate.runtime.worker import Worker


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
    before = host.stats() if isinstance(host, Runtime) else None
    for start in range(0, calls * batch, batch):
        items = tuple(Sample(source, n, n, b"1") for n in range(start, start + batch))
        started = perf_counter_ns()
        if batch == 1:
            host.accept(items[0])
        else:
            host.accept_many(items)
        elapsed += perf_counter_ns() - started
    snap = host.snapshot()
    count = calls * batch
    if snap.offset != count or snap.state not in (count, (count,) + (0,) * 63):
        raise RuntimeError("incorrect_result")
    output = (
        f"{label} n={count} batch={batch} rows/s={count * 1e9 / elapsed:.1f} "
        f"us/row={elapsed / count / 1000:.2f} ms/call={elapsed / calls / 1e6:.3f}"
    )
    if before is not None:
        after = host.stats()
        worker_ns = after.worker_total_ns - before.worker_total_ns
        storage_ns = after.storage_total_ns - before.storage_total_ns
        output += (
            f" worker_us/row={worker_ns / count / 1000:.2f} storage_us/row={storage_ns / count / 1000:.2f}"
        )
    print(output)
    return snap


def sequential_ipc(worker, items, ms):
    for item in items:
        yield worker.evaluate(item, ms)


def committed_records(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return (
            tuple(db.execute("SELECT n,body FROM log ORDER BY n")),
            db.execute("SELECT n,snap FROM tip WHERE id=1").fetchone(),
        )


def compare_ipc(plugin, source, calls):
    batched = Worker.evaluate_many
    methods = (("sequential", sequential_ipc), ("batched", batched))
    with StringIO() as output, TemporaryDirectory() as folder:
        for repeat in range(4):
            expected = None
            for label, method in methods if repeat % 2 == 0 else methods[::-1]:
                path = Path(folder) / f"{repeat}-{label}.db"
                with patch.object(Worker, "evaluate_many", method), Runtime(plugin, path) as runtime:
                    with redirect_stdout(output):
                        tip = measure(f"IPC.{repeat}.{label}", runtime, source, calls, 32)
                    stats = runtime.stats()
                    count = calls * 32
                    if (
                        stats.committed != count
                        or stats.last_offset != count
                        or stats.counts != (("accepted", count),)
                        or stats.worker_replacements != 0
                        or stats.last_error is not None
                        or stats.last_replacement_error is not None
                    ):
                        raise RuntimeError(f"incorrect_runtime_stats {repeat} {label} {stats}")
                with Runtime(plugin, path) as restored:
                    if restored.snapshot() != tip:
                        raise RuntimeError("replay_failed")
                records = committed_records(path)
                if expected is not None and records != expected:
                    raise RuntimeError(f"ipc_records_differ {repeat} {label}")
                expected = records
        print(output.getvalue(), end="")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--compare-ipc", action="store_true")
    args = parser.parse_args()
    smoke = args.smoke
    print(
        date.today(),
        platform.platform(),
        platform.python_version(),
        platform.processor(),
        "SQLite",
        sqlite3.sqlite_version,
        "delete/EXTRA",
    )
    print("worker_us/row includes IPC, completion confirmation and host decoding/validation.")
    source = Source("bench", "local", 0, "input", "synthetic")
    config = SessionConfig(source, "v1")
    for rules in (Total(), Vector()):
        with closing(Session(config, decode, rules)) as session:
            measure("Session." + type(rules).__name__, session, source, 32 if smoke else 50000)
    plugin = Plugin(config, decode, Total())
    if args.compare_ipc:
        compare_ipc(plugin, source, 2 if smoke else 50)
        return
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
