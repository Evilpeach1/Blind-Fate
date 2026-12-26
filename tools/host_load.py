"""对隔离运行层单独测端到端耗时、故障重启及长流恢复。"""

from collections import Counter
from contextlib import closing
from dataclasses import asdict
from json import dumps
from multiprocessing import active_children
from pathlib import Path
from sqlite3 import connect
from tempfile import TemporaryDirectory
from threading import enumerate as threads
from time import perf_counter_ns, sleep

from blind_fate import Sample, Session
from blind_fate.runtime import Deadline, Limits, Plugin, Runtime
from tests.sensor import build


def confirm_restart(plugin, path, control, n):
    t = perf_counter_ns()
    with Runtime(plugin, path) as restored:
        recovery = perf_counter_ns() - t
        if restored.snapshot() != control.snapshot() or restored.stats().committed:
            raise RuntimeError("recovery_mismatch")
        after = 0
        while after < n:
            page = restored.history(after, 37)
            if not page:
                raise RuntimeError("lost_page")
            after += len(page)
        if after != n:
            raise RuntimeError("wrong_page_count")
    with closing(connect(path)) as db:
        if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("db_corrupt")
    return recovery


def measured(path, n, batch=1):
    plugin = build()
    config = plugin.config
    control = Session(config, plugin.decode, plugin.rules)
    times = []
    goes = Counter()
    with Runtime(plugin, path) as host:
        for start in range(0, n, batch):
            items = tuple(
                Sample(config.source, i, i, b"110" if i % 4 < 2 else b"90")
                for i in range(start, min(start + batch, n))
            )
            t = perf_counter_ns()
            results = host.accept_many(items) if batch > 1 else (host.accept(items[0]),)
            times.append(perf_counter_ns() - t)
            for result, item in zip(results, items, strict=True):
                if result != control.accept(item):
                    raise RuntimeError("drift")
                goes.update(result.events)
        stats = host.stats()
        if stats.committed != n or stats.last_offset != n:
            raise RuntimeError("wrong_counts")
    times.sort()
    recovery = confirm_restart(plugin, path, control, n)
    print(
        dumps(
            dict(
                stats=asdict(stats),
                events=dict(goes),
                bytes=path.stat().st_size,
                n=n,
                batch=batch,
                p50_ms=times[len(times) // 2] / 1e6,
                p99_ms=times[99 * len(times) // 100] / 1e6,
                worst_ms=times[-1] / 1e6,
                rows_per_s=round(n * 1e9 / sum(times), 1),
                restart_ms=recovery / 1e6,
            )
        ),
        flush=True,
    )


def blocked(item):
    sleep(60)


def faults(path, count):
    p = build()
    plugin = Plugin(p.config, blocked, p.rules, p.records)
    late = 0
    for i in range(count):
        with Runtime(plugin, path, limits=Limits(request_ms=100)) as app:
            start = perf_counter_ns()
            try:
                app.accept(Sample(p.config.source, i, i, b"110"))
            except Deadline:
                late = max(late, perf_counter_ns() - start)
            else:
                raise RuntimeError("missing_timeout")
            if app.snapshot().offset or not app.stats().closed:
                raise RuntimeError("partial_commit")
        if active_children() or any(t.name == "blind-fate-deadline" for t in threads()):
            raise RuntimeError("orphan")
    print(
        dumps(dict(deadline_ms=100, timeouts=count, slowest_with_cleanup_ms=late / 1e6, orphans=0)),
        flush=True,
    )


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        measured(Path(folder) / "bench.db", 1000)
        measured(Path(folder) / "batch.db", 1000, 8)
        faults(Path(folder) / "timeout.db", 20)
