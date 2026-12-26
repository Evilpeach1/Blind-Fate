import gc
import multiprocessing
import os
import sqlite3
import weakref
from contextlib import closing
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from threading import enumerate as threads
from time import perf_counter, sleep
from unittest import TestCase

from blind_fate import Busy, Closed, Decoded, Gap, Invalid, Sample, Session
from blind_fate.runtime import (
    Codec,
    Deadline,
    FormatError,
    Limits,
    Plugin,
    Runtime,
    StaleWriter,
    StorageError,
    WorkerLost,
)
from tests.sensor import Reading, build

from .support import CONFIG, Counter, read, sample


def hang(item):
    if item.sequence == 2:
        sleep(45)
    return read(item)


def die(item):
    os._exit(77)


class Frozen(Counter):
    def advance(self, state, previous, current):
        sleep(45)


class FrozenInit(Counter):
    def initial(self):
        sleep(45)


def early_timeout(path):
    try:
        with Runtime(Plugin(CONFIG, read, FrozenInit()), path, limits=Limits(startup_ms=1)):
            raise AssertionError("unexpected successful startup")
    except Deadline:
        return


def check_startup_cleanup(path):
    early_timeout(path)
    if os.name != "nt":
        return
    import ctypes

    def handles():
        gc.collect()
        count = ctypes.c_ulong()
        if not ctypes.windll.kernel32.GetProcessHandleCount(ctypes.c_void_p(-1), ctypes.byref(count)):
            raise ctypes.WinError()
        return count.value

    # Run inside a separate process so other tests cannot affect the count.
    early_timeout(path)
    before = handles()
    for _ in range(12):
        early_timeout(path)
    after = handles()
    if after > before + 3:
        raise AssertionError(f"handles after repeated startup failures: {before} -> {after}")


class ReleaseReader:
    def __init__(self):
        self.previous = None

    def __call__(self, item):
        if self.previous and self.previous() is not None:
            raise Invalid("raw_not_released")
        self.previous = weakref.ref(item)
        return Decoded(len(item.content))


def plugin():
    return Plugin(CONFIG, read, Counter())


class Host(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "config.db"

    def sql(self, stmt):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            return db.execute(stmt).fetchall()

    def test_public_extension_register_resume_and_pages(self):
        config = build()
        rows = []
        with Runtime(config, self.path) as host:
            for seq in (1, 2, 2, 3):
                rows.append(host.accept(Sample(config.config.source, seq, seq, b"110")))
            self.assertEqual(rows[1].events, ("raised",))
            self.assertEqual(host.history(1, 2), tuple(rows[1:3]))
            self.assertEqual(host.history(4), ())
            for args in ((-1, 1), (2, 0), (0, 1001), (5, 1), (True, 1)):
                with self.assertRaises(Invalid):
                    host.history(*args)
            end = host.snapshot()
            self.assertEqual(host.stats().committed, 4)
            self.assertGreater(host.stats().worker_total_ns, 0)
            self.assertGreater(host.stats().storage_total_ns, 0)
        self.assertTrue(host.stats().closed)
        with self.assertRaises(Closed):
            host.history()
        with Runtime(config, self.path) as restarted:
            self.assertEqual(restarted.snapshot(), end)
            self.assertEqual(restarted.stats().committed, 0)
            self.assertEqual(restarted.history(), tuple(rows))

    def test_differential_and_decode_error_replay(self):
        local = Session(CONFIG, read, Counter())
        with Runtime(plugin(), self.path) as host:
            for item in (
                sample(1),
                sample(2, b"io"),
                sample(3),
                sample(4, b"stop"),
                Gap(),
                sample(7),
                sample(9, b"?"),
            ):
                self.assertEqual(local.accept(item), host.accept(item))
        with Runtime(plugin(), self.path) as restored:
            self.assertEqual(restored.snapshot(), local.snapshot())

    def test_raw_buffers_not_logged(self):
        p = Plugin(CONFIG, ReleaseReader(), Counter())
        payload = b"do_not_log_raw_287" * 10000
        with Runtime(p, self.path) as host:
            self.assertEqual(host.accept(sample(1, payload)).status, "accepted")
            self.assertEqual(host.accept(sample(2, payload)).status, "accepted")
        self.assertNotIn(b"do_not_log_raw_287", self.path.read_bytes())

    def test_two_writers_only_one_can_commit(self):
        with Runtime(plugin(), self.path) as one, Runtime(plugin(), self.path) as two:
            first = one.accept(sample(1))
            with self.assertRaises(StaleWriter):
                two.accept(sample(9))
            self.assertEqual(two.snapshot().offset, 0)
            self.assertTrue(two.stats().closed)
        with Runtime(plugin(), self.path) as winner:
            self.assertEqual(winner.history(), (first,))

    def test_deadline_aborts_only_unconfirmed_item(self):
        p = Plugin(CONFIG, hang, Counter())
        with Runtime(p, self.path, limits=Limits(request_ms=300)) as host:
            row = host.accept(sample(1))
            start = perf_counter()
            with self.assertRaises(Deadline):
                host.accept(sample(2))
            self.assertLess(perf_counter() - start, 5)
            self.assertEqual(host.stats().last_error, "Deadline")
            self.assertEqual(host.snapshot().offset, 1)
            with self.assertRaises(Closed):
                host.accept(sample(3))
        self.assertNotIn(host.stats().worker_pid, [c.pid for c in multiprocessing.active_children()])
        with Runtime(p, self.path) as restarted:
            self.assertEqual(restarted.history(), (row,))
            restarted.accept(Gap("discarded"))
            self.assertEqual(restarted.accept(sample(3)).events, (7, False))

    def test_early_startup_timeout_cannot_block_or_leak_handles(self):
        child = multiprocessing.get_context("spawn").Process(
            target=check_startup_cleanup, args=(self.path,)
        )
        child.start()
        try:
            child.join(15)
            self.assertEqual(child.exitcode, 0)
        finally:
            if child.is_alive():
                child.kill()
                child.join()
            child.close()

    def test_rule_and_startup_timeout(self):
        with self.assertRaises(Deadline):
            Runtime(Plugin(CONFIG, read, FrozenInit()), self.path, limits=Limits(startup_ms=400))
        with (
            Runtime(Plugin(CONFIG, read, Frozen()), self.path, limits=Limits(request_ms=200)) as host,
            self.assertRaises(Deadline),
        ):
            host.accept(sample(1))
        self.assertEqual(self.sql("SELECT n FROM tip"), [(0,)])

    def test_crash_and_rule_failure_have_no_commit(self):
        for p, item in ((Plugin(CONFIG, die, Counter()), sample(1)), (plugin(), sample(1, b"43"))):
            with Runtime(p, self.path) as host, self.assertRaises(WorkerLost):
                host.accept(item)
            self.assertEqual(self.sql("SELECT n FROM tip"), [(0,)])
            self.assertEqual(self.sql("SELECT count(*) FROM log"), [(0,)])

    def test_busy_snapshot_and_shutdown(self):
        notes = []

        def call():
            try:
                host.accept(sample(2))
            except Deadline:
                notes.append("deadline")

        with Runtime(Plugin(CONFIG, hang, Counter()), self.path, limits=Limits(request_ms=600)) as host:
            worker = Thread(target=call)
            worker.start()
            sleep(0.1)
            for action in (host.snapshot, host.stats, host.close, lambda: host.accept(sample(10))):
                with self.assertRaises(Busy):
                    action()
            worker.join(6)
            self.assertEqual(notes, ["deadline"])
        self.assertFalse(any(t.name == "blind-fate-deadline" for t in threads()))

    def test_write_error_rolls_back_both_tables(self):
        with Runtime(plugin(), self.path) as host:
            original = host.accept(sample(1))
            self.sql(
                "CREATE TRIGGER fail BEFORE INSERT ON log BEGIN SELECT RAISE(ABORT,'write fault'); END"
            )
            with self.assertRaises(StorageError):
                host.accept(sample(2))
            self.assertEqual(host.stats().committed, 1)
            self.assertEqual(self.sql("SELECT n FROM tip"), [(1,)])
        self.sql("DROP TRIGGER fail")
        with Runtime(plugin(), self.path) as restarted:
            self.assertEqual(restarted.history(), (original,))
            self.assertEqual(restarted.accept(sample(2)).state, 2)

    def test_read_rejects_old_schema_wrong_revision_and_corruption(self):
        with Runtime(plugin(), self.path) as host:
            host.accept(sample(1))
        with self.assertRaises(FormatError):
            Runtime(replace(plugin(), config=replace(CONFIG, revision="v2")), self.path)
        self.sql("UPDATE log SET body=x'6666'")
        with self.assertRaises(FormatError):
            Runtime(plugin(), self.path)
        self.sql("DELETE FROM log")
        with self.assertRaises(FormatError):
            Runtime(plugin(), self.path)
        self.sql("PRAGMA user_version=3")
        with self.assertRaises(FormatError):
            Runtime(plugin(), self.path)

    def test_foreign_database_not_modified(self):
        self.sql("CREATE TABLE existing(value TEXT)")
        before = self.path.read_bytes()
        with self.assertRaises(FormatError):
            Runtime(plugin(), self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_bad_transport_and_limits(self):
        with self.assertRaises(Invalid):
            Limits(request_ms=True)
        with Runtime(plugin(), self.path) as host:
            for bad in (object(), sample(1, bytearray(1)), sample(True)):
                with self.assertRaises(Invalid):
                    host.accept(bad)
            self.assertEqual(host.snapshot().offset, 0)


class Data(TestCase):
    def test_known_types_and_shape(self):
        codec = Codec((Reading,))
        x = Reading(Decimal("1.00"))
        exact = codec.encode(x)
        self.assertEqual(codec.decode(exact, Reading).number.as_tuple(), x.number.as_tuple())
        for payload in (b"1.0", b'["record.Invalid",{}]', b"{}", b" ", b'["decimal","NaN"]', exact + b" "):
            with self.assertRaises(FormatError):
                codec.decode(payload, Reading)
        with self.assertRaises(FormatError):
            Codec((Reading, Reading))
        with self.assertRaises(FormatError):
            codec.encode(sample(1))
        with self.assertRaises(FormatError):
            Codec((dict,))

    def test_unsupported_registered_values(self):
        @dataclass(frozen=True)
        class Unsupported:
            x: int

        with self.assertRaises(FormatError):
            Codec((Unsupported,))
