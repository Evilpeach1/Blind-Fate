import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from unittest import TestCase
from unittest.mock import patch

from blind_fate import Decoded, Gap, InvalidError, Session
from blind_fate.runtime import Codec, DeadlineError, Limits, Plugin, Runtime, StorageError, WorkerLostError
from blind_fate.runtime.worker import _reply

from .support import CONFIG, Counter, read, sample
from .test_host import die_on_two, hang, plugin
from .test_sdk import SharedStore


def large_read(item):
    return Decoded(("x" * 1024,) * 256)


def slow_second_read(item):
    if item.sequence == 2:
        sleep(0.4)
    return read(item)


class SlowValidationRuntime(Runtime):
    def _decode_candidate(self, item, previous, data):
        if previous.offset == 0:
            sleep(0.8)
        return super()._decode_candidate(item, previous, data)


class ObservedValidationRuntime(Runtime):
    def _decode_candidate(self, item, previous, data):
        if not hasattr(self, "worker_alive_after_validation"):
            process = self._active_worker()._process
            # Keep validation unfinished until the independent monitor stops the
            # blocked worker. This is a safety bound, not a short timing claim.
            process.join(10)
            self.worker_alive_after_validation = process.is_alive()
        return super()._decode_candidate(item, previous, data)


class Batch(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "batch.db"

    def test_nonterminating_rule_is_killed_during_host_validation(self):
        with ObservedValidationRuntime(
            Plugin(CONFIG, hang, Counter()), self.path, limits=Limits(request_ms=250)
        ) as host:
            with self.assertRaises(DeadlineError):
                host.accept_many((sample(1), sample(2)))
            self.assertFalse(host.worker_alive_after_validation)
            self.assertEqual(host.snapshot().offset, 0)
            self.assertEqual(host.history(), ())
            self.assertEqual(host.accept(sample(1)).status, "accepted")

    def test_worker_deadline_cannot_hide_behind_host_validation(self):
        with SlowValidationRuntime(
            Plugin(CONFIG, slow_second_read, Counter()), self.path, limits=Limits(request_ms=250)
        ) as host:
            with self.assertRaises(DeadlineError):
                host.accept_many((sample(1), sample(2)))
            self.assertEqual(host.snapshot().offset, 0)
            self.assertEqual(host.history(), ())
            self.assertEqual(host.accept(sample(1)).status, "accepted")

    def test_worker_exit_mid_batch_restores_committed_tip(self):
        with Runtime(Plugin(CONFIG, die_on_two, Counter()), self.path) as host:
            before = host.snapshot()
            pid = host.stats().worker_pid
            with self.assertRaises(WorkerLostError):
                host.accept_many((sample(1), sample(2), sample(3)))
            self.assertEqual(host.snapshot(), before)
            self.assertEqual(host.history(), ())
            self.assertNotEqual(host.stats().worker_pid, pid)
            self.assertEqual(host.accept(sample(1)).entry.offset, 1)

    def test_large_replies_cross_pipe_capacity_without_deadlock(self):
        items = tuple(sample(i, b"x" * 262144) for i in range(1, 9))
        local = Session(CONFIG, large_read, Counter())
        expected = tuple(local.accept(item) for item in items)
        self.assertTrue(all(row.status == "accepted" for row in expected))
        with Runtime(Plugin(CONFIG, large_read, Counter()), self.path) as host:
            self.assertEqual(host.accept_many(items), expected)
            self.assertEqual(host.snapshot(), local.snapshot())

    def test_result_limit_stops_receiving_and_replaces_blocked_worker(self):
        items = tuple(sample(i) for i in range(1, 9))
        with Runtime(Plugin(CONFIG, large_read, Counter()), self.path) as host:
            before = host.snapshot()
            with (
                patch("blind_fate.runtime.engine.MAX_BATCH_BYTES", 1024),
                patch("blind_fate.runtime.worker._reply", wraps=_reply) as replies,
                self.assertRaisesRegex(InvalidError, "^batch_result_too_large$"),
            ):
                host.accept_many(items)
            # One result followed by the replacement worker's boot reply.
            self.assertEqual(replies.call_count, 2)
            self.assertEqual(host.snapshot(), before)
            self.assertEqual(host.history(), ())
            self.assertEqual(host.accept(sample(1)).status, "accepted")

    def test_mixed_batch_matches_original_sequential_rules(self):
        local = Session(CONFIG, read, Counter())
        items = (sample(1), sample(2), sample(2), sample(3, b"io"), Gap(), sample(4), sample(5))
        expected = tuple(local.accept(item) for item in items)
        with Runtime(plugin(), self.path) as host:
            self.assertEqual(host.accept_many(items), expected)
            self.assertEqual(host.snapshot(), local.snapshot())
            self.assertEqual(host.stats().committed, len(items))
        with Runtime(plugin(), self.path) as other:
            self.assertEqual(other.history(), expected)
            self.assertEqual(other.accept(sample(6)), local.accept(sample(6)))

    def test_batch_validation_precedes_work(self):
        with Runtime(plugin(), self.path) as host:
            for items in ((), (sample(2),) * 33, (sample(1), object()), [sample(2)]):
                with self.assertRaises(InvalidError):
                    host.accept_many(items)
            self.assertEqual(host.snapshot().offset, 0)
            self.assertEqual(len(host.accept_many(tuple(sample(i) for i in range(32)))), 32)
        store = SharedStore()
        with Runtime(plugin(), self.path, store_factory=store.open) as app, self.assertRaises(InvalidError):
            app.accept_many((sample(1), sample(2)))
        self.assertEqual(store.checkpoint(), (0, None))

    def test_oversized_results_replace_worker_without_committing_batch(self):
        local = Session(CONFIG, read, Counter())
        codec = Codec(())
        items = tuple(sample(i) for i in range(1, 5))
        expected = tuple(local.accept(item) for item in items)
        sizes = [len(codec.encode(row)) for row in expected]
        with Runtime(plugin(), self.path) as host:
            with patch("blind_fate.runtime.engine.MAX_BATCH_BYTES", sum(sizes[:2])):
                self.assertEqual(host.accept_many(items[:2]), expected[:2])
            with (
                patch("blind_fate.runtime.engine.MAX_BATCH_BYTES", sum(sizes[2:]) - 1),
                self.assertRaisesRegex(InvalidError, "^batch_result_too_large$"),
            ):
                host.accept_many(items[2:])
            self.assertFalse(host.stats().closed)
            self.assertEqual((host.stats().committed, host.snapshot().offset), (2, 2))
            self.assertEqual(host.accept(items[2]), expected[2])
        with Runtime(plugin(), self.path) as restart:
            self.assertEqual(restart.history(), expected[:3])

    def test_oversized_batch_input_keeps_worker_available(self):
        with Runtime(plugin(), self.path) as host:
            with (
                patch("blind_fate.runtime.engine.MAX_BATCH_BYTES", 1),
                self.assertRaisesRegex(InvalidError, "^batch_input_too_large$"),
            ):
                host.accept_many((sample(1), sample(2)))
            self.assertFalse(host.stats().closed)
            self.assertEqual(host.accept(sample(1)).entry.offset, 1)

    def test_timeout_after_first_item_leaves_no_commit(self):
        with Runtime(Plugin(CONFIG, hang, Counter()), self.path, limits=Limits(request_ms=250)) as host:
            with self.assertRaises(DeadlineError):
                host.accept_many((sample(1), sample(2)))
            self.assertEqual(host.stats().committed, 0)
            self.assertFalse(host.stats().closed)
            result = host.accept(sample(1))
            self.assertEqual(result.status, "accepted")
        with Runtime(plugin(), self.path) as restart:
            self.assertEqual(restart.history(), (result,))

    def test_transaction_rollback_after_middle_insert(self):
        with Runtime(plugin(), self.path) as host:
            host.accept(sample(1))
            with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
                db.execute(
                    "CREATE TRIGGER abort_batch BEFORE INSERT ON log WHEN new.n=3 BEGIN SELECT RAISE(ABORT,'interrupted'); END"
                )
            with self.assertRaises(StorageError):
                host.accept_many((sample(2), sample(3), sample(4)))
            self.assertEqual(host.stats().committed, 1)
        with Runtime(plugin(), self.path) as restart:
            self.assertEqual(len(restart.history()), 1)
            self.assertEqual(restart.snapshot().offset, 1)

    def test_sqlite_cannot_silently_skip_or_undo_an_insert(self):
        for action in (
            "BEFORE INSERT ON log WHEN new.n=3 BEGIN SELECT RAISE(IGNORE); END",
            "AFTER INSERT ON log WHEN new.n=3 BEGIN DELETE FROM log WHERE n=new.n; END",
        ):
            with self.subTest(action=action), TemporaryDirectory() as folder:
                path = Path(folder) / "batch.db"
                with Runtime(plugin(), path) as host:
                    first = host.accept(sample(1))
                    with closing(sqlite3.connect(path, isolation_level=None)) as db:
                        db.execute("CREATE TRIGGER skip_row " + action)
                    with self.assertRaises(StorageError):
                        host.accept_many((sample(2), sample(3), sample(4)))
                    self.assertTrue(host.stats().closed)
                    self.assertEqual(host.snapshot().offset, 1)
                with Runtime(plugin(), path) as reopened:
                    self.assertEqual(reopened.history(), (first,))
                    self.assertEqual(reopened.accept(sample(2)).entry.offset, 2)
