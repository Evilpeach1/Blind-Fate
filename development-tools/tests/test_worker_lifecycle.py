"""Bounded real-process stress for batch rollback and monitor resource ownership."""

import ctypes
import gc
import multiprocessing
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from threading import enumerate as threads
from time import sleep
from unittest import TestCase

from blind_fate import Change, Decoded, Sample, Session, SessionConfig, Source
from blind_fate.runtime import DeadlineError, Limits, Plugin, Runtime, WorkerLostError

ROUNDS = 10
# Includes ten rounds of worker startup, replacement, replay and durable I/O.
SCENARIO_SECONDS = 600
MONITOR_NAMES = ("blind-fate-deadline", "blind-fate-execution")
SOURCE = Source("lifecycle", "stress", 1, "synthetic", "synthetic")
CONFIG = SessionConfig(SOURCE, "lifecycle.v1")
LIMITS = Limits(startup_ms=10_000, request_ms=5_000)
TIMEOUT_LIMITS = Limits(startup_ms=10_000, request_ms=1_000)


def lifecycle_decode(item):
    """Fault injection is confined to synthetic inputs in disposable workers."""
    if item.content == b"decode_timeout":
        sleep(30)
    if item.content == b"decode_crash":
        os._exit(78)
    return Decoded(int(item.content))


class LifecycleRules:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        if current.value == -1:
            sleep(30)
        if current.value == -2:
            os._exit(79)
        return Change(state + current.value, (current.value, previous is not None))


def monitor_threads():
    return tuple(thread for thread in threads() if thread.name in MONITOR_NAMES)


def handle_count():
    """Count only the isolated driver's handles, after collecting Python cycles."""
    gc.collect()
    if os.name != "nt":
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_count = kernel32.GetProcessHandleCount
    get_count.argtypes = (ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong))
    get_count.restype = ctypes.c_int
    count = ctypes.c_ulong()
    if not get_count(ctypes.c_void_p(-1), ctypes.byref(count)):
        raise ctypes.WinError(ctypes.get_last_error())
    return count.value


def persisted(path):
    """Read committed bytes through a separate, strictly read-only connection."""
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        return (
            db.execute("SELECT n,snap FROM tip WHERE id=1").fetchone(),
            tuple(db.execute("SELECT n,body FROM log ORDER BY n")),
        )


class LifecycleChecks(TestCase):
    """Assertions shared by the isolated scenarios, without private Runtime access."""

    def assert_running(self, host):
        current = monitor_threads()
        self.assertCountEqual([thread.name for thread in current], MONITOR_NAMES)
        children = multiprocessing.active_children()
        self.assertEqual([child.pid for child in children], [host.stats().worker_pid])
        self.assertFalse(host.stats().closed)
        return current

    def assert_closed(self, host):
        self.assertTrue(host.stats().closed)
        self.assertEqual(monitor_threads(), ())
        self.assertEqual(multiprocessing.active_children(), [])

    def assert_stable_handles(self, samples):
        if os.name != "nt":
            return
        # Discard two warmup rounds. This is a generous growth detector, not
        # an exact handle budget or a wall-clock performance assertion.
        stable = samples[2:]
        self.assertLessEqual(max(stable) - min(stable), 16, f"handle counts {samples}")
        self.assertLessEqual(median(stable[-3:]), median(stable[:3]) + 8, f"handle counts {samples}")


def failure_scenario(check, path, mode):
    plugin = Plugin(CONFIG, lifecycle_decode, LifecycleRules())
    limits = TIMEOUT_LIMITS if mode == "timeout" else LIMITS
    reference = Session(CONFIG, lifecycle_decode, LifecycleRules())
    samples = []
    expected = ()
    with closing(reference), Runtime(plugin, path, limits=limits) as host:
        for index in range(ROUNDS):
            with check.subTest(mode=mode, round=index):
                old_threads = check.assert_running(host)
                before = host.snapshot()
                durable_before = persisted(path)
                first = before.offset + 1
                normal = tuple(Sample(SOURCE, n, n, b"1") for n in range(first, first + 3))
                # Exercise failure before, between and after successful replies.
                failing = list(normal)
                position = index % len(normal)
                fault = (
                    f"decode_{mode}".encode() if index % 2 == 0 else b"-1" if mode == "timeout" else b"-2"
                )
                failing[position] = Sample(SOURCE, first + position, first + position, fault)
                error = DeadlineError if mode == "timeout" else WorkerLostError
                with check.assertRaises(error):
                    host.accept_many(tuple(failing))
                check.assertEqual(host.snapshot(), before)
                check.assertEqual(host.history(), expected)
                check.assertEqual(persisted(path), durable_before)
                check.assertEqual(host.stats().committed, before.offset)
                check.assertEqual(host.stats().worker_replacements, index + 1)
                check.assert_running(host)
                check.assertTrue(all(not thread.is_alive() for thread in old_threads))
                # Retry the exact sequence range with normal input. Prefix work
                # from the failed batch must not survive in the replacement.
                actual = host.accept_many(normal)
                wanted = tuple(reference.accept(item) for item in normal)
                check.assertEqual(actual, wanted)
                expected += wanted
                check.assertEqual(host.history(), expected)
                check.assertEqual(host.snapshot(), reference.snapshot())
                samples.append(handle_count())
    check.assert_closed(host)
    # Full replay must see only the successful retries, never failed prefixes.
    with Runtime(plugin, path, limits=limits) as restored:
        check.assertEqual(restored.history(), expected)
        check.assertEqual(restored.snapshot(), host.snapshot())
        check.assert_running(restored)
    check.assert_closed(restored)
    check.assert_stable_handles(samples)
    return samples


def normal_scenario(check, folder):
    samples = []
    for index in range(ROUNDS):
        with check.subTest(round=index):
            path = folder / f"normal-{index}.db"
            plugin = Plugin(CONFIG, lifecycle_decode, LifecycleRules())
            items = tuple(Sample(SOURCE, n, n, b"1") for n in range(1, 4))
            with Runtime(plugin, path, limits=LIMITS) as host:
                check.assert_running(host)
                rows = host.accept_many(items)
                check.assertEqual(tuple(row.status for row in rows), ("accepted",) * 3)
                check.assertEqual(host.snapshot().state, 3)
                check.assertEqual(host.stats().worker_replacements, 0)
            check.assert_closed(host)
            host.close()
            check.assert_closed(host)
            with Runtime(plugin, path, limits=LIMITS) as restored:
                check.assert_running(restored)
                check.assertEqual(restored.history(), rows)
                check.assertEqual(restored.snapshot(), host.snapshot())
            check.assert_closed(restored)
            samples.append(handle_count())
    check.assert_stable_handles(samples)
    return samples


def run_scenario(mode, folder, sender):
    """Spawn isolation also makes Windows handle samples independent of pytest."""
    with closing(sender):
        check = LifecycleChecks()
        check.assertEqual(monitor_threads(), ())
        if mode == "normal":
            samples = normal_scenario(check, Path(folder))
        else:
            samples = failure_scenario(check, Path(folder) / f"{mode}.db", mode)
        check.assertEqual(monitor_threads(), ())
        check.assertEqual(multiprocessing.active_children(), [])
        sender.send(samples)


class WorkerLifecycleTests(TestCase):
    def run_isolated(self, mode):
        context = multiprocessing.get_context("spawn")
        with TemporaryDirectory(prefix="blind-fate-lifecycle-") as folder:
            receiver, sender = context.Pipe(duplex=False)
            child = context.Process(target=run_scenario, args=(mode, folder, sender))
            try:
                child.start()
                sender.close()
                # Whole-scenario safety bound only. Individual operations have
                # no short elapsed-time assertions and use real Runtime limits.
                child.join(SCENARIO_SECONDS)
                self.assertFalse(child.is_alive(), f"{mode} scenario did not finish")
                self.assertEqual(child.exitcode, 0, f"{mode} scenario failed, see child traceback")
                self.assertTrue(receiver.poll(5), f"{mode} scenario did not report completion")
                samples = receiver.recv()
                self.assertEqual(len(samples), ROUNDS)
                print(f"\n{mode} lifecycle handle samples {samples}", flush=True)
            finally:
                sender.close()
                receiver.close()
                if child.pid is not None:
                    if child.is_alive():
                        child.kill()
                        child.join(10)
                    self.assertFalse(child.is_alive(), "stress driver did not exit after kill")
                    child.close()

    def test_repeated_batch_timeouts_replace_workers_without_leaks(self):
        self.run_isolated("timeout")

    def test_repeated_batch_crashes_replace_workers_without_leaks(self):
        self.run_isolated("crash")

    def test_repeated_normal_close_and_reopen_release_monitors(self):
        self.run_isolated("normal")
