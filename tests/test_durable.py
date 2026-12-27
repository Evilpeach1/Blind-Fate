"""在测试子进程内部终止宿主，使用同一个磁盘文件检查恢复。"""

import multiprocessing
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate.runtime import Codec, Runtime
from blind_fate.runtime.journal import Journal

from .support import new, sample
from .test_host import plugin


class ExitAfter(Journal):
    def commit(self, previous, result, checkpoint):
        super().commit(previous, result, checkpoint)
        os._exit(82)


class ExitDuring(Journal):
    def commit(self, previous, result, checkpoint):
        # 在 SQLite 已更新 tip 即将写 log 时强制中断，覆盖事务中止路径。
        self._db.create_function("interrupt_test", 0, lambda: os._exit(81))
        self._db.execute(
            "CREATE TEMP TRIGGER stop_test BEFORE INSERT ON log BEGIN SELECT interrupt_test(); END"
        )
        super().commit(previous, result, checkpoint)


class ExitBatchDuring(Journal):
    def commit_many(self, previous, results, checkpoint):
        def exit_with_partial_log():
            rows = self._db.execute("SELECT n FROM log ORDER BY n").fetchall()
            tip = self._db.execute("SELECT n,snap FROM tip WHERE id=1").fetchone()
            if (
                not self._db.in_transaction
                or rows != [(n,) for n in range(1, previous + 3)]
                or tip != (previous + len(results), checkpoint)
            ):
                os._exit(98)
            os._exit(83)

        # Stop inside the real executemany after two batch rows exist, with
        # both the remaining rows and COMMIT still pending.
        self._db.create_function("interrupt_batch_test", 0, exit_with_partial_log)
        self._db.execute(
            "CREATE TEMP TRIGGER stop_batch_test AFTER INSERT ON log "
            f"WHEN NEW.n={previous + 2} BEGIN SELECT interrupt_batch_test(); END"
        )
        super().commit_many(previous, results, checkpoint)


class ExitBatchAfter(Journal):
    def commit_many(self, previous, results, checkpoint):
        super().commit_many(previous, results, checkpoint)
        if self._db.in_transaction:
            os._exit(98)
        # The real COMMIT completed. Runtime.accept_many has not returned.
        os._exit(84)


def interrupt(path, factory):
    with Runtime(plugin(), path, store_factory=factory) as host:
        host.accept(sample(2))
    os._exit(99)


def interrupt_batch(path, factory, items):
    with Runtime(plugin(), path, store_factory=factory) as host:
        host.accept_many(items)
    os._exit(99)


class Durable(TestCase):
    def assert_crash(self, target, args, code):
        child = multiprocessing.get_context("spawn").Process(target=target, args=args)
        try:
            child.start()
            child.join(60)
            self.assertFalse(child.is_alive(), "crash writer did not exit")
            self.assertEqual(child.exitcode, code)
        finally:
            if child.is_alive():
                child.kill()
                child.join(10)
            self.assertFalse(child.is_alive(), "crash writer did not exit after kill")
            child.close()

    def check_crash(self, factory, code):
        with TemporaryDirectory() as d:
            path = Path(d) / "recovery.db"
            with Runtime(plugin(), path) as original:
                original.accept(sample(1))
            self.assert_crash(interrupt, (path, factory), code)
            with Runtime(plugin(), path) as app:
                self.assertEqual(app.snapshot().offset, 1 if code == 81 else 2)
                self.assertEqual(app.stats().committed, 0)
                res = app.accept(sample(2))
                self.assertEqual(res.status, "accepted" if code == 81 else "rejected")
                self.assertEqual(app.snapshot().state, 2)
                ids = [key for row in app.history() for key, _ in row.messages()]
                self.assertEqual(len(ids), 4)
                self.assertEqual(len(set(ids)), 4)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])

    def assert_disk_matches(self, path, history, snapshot):
        codec = Codec(())
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
            self.assertEqual(
                db.execute("SELECT n,snap FROM tip WHERE id=1").fetchone(),
                (snapshot.offset, codec.encode(snapshot)),
            )
            self.assertEqual(
                db.execute("SELECT n,body FROM log ORDER BY n").fetchall(),
                [(n, codec.encode(row)) for n, row in enumerate(history, 1)],
            )

    def check_batch_crash(self, factory, code, *, committed):
        with TemporaryDirectory() as folder, closing(new()) as model:
            path = Path(folder) / "batch-recovery.db"
            first = sample(1)
            items = tuple(sample(n, str(n * 3).encode("ascii")) for n in range(2, 6))
            history = (model.accept(first),)
            with Runtime(plugin(), path) as original:
                self.assertEqual(original.accept(first), history[0])
                self.assertEqual(original.snapshot(), model.snapshot())
            self.assert_crash(interrupt_batch, (path, factory, items), code)
            if committed:
                history += tuple(model.accept(item) for item in items)
            # Inspect the original file before Runtime can replay or append.
            self.assert_disk_matches(path, history, model.snapshot())
            with Runtime(plugin(), path) as restored:
                self.assertEqual(restored.history(), history)
                self.assertEqual(restored.snapshot(), model.snapshot())
                self.assertEqual(restored.stats().committed, 0)
                expected_retry = tuple(model.accept(item) for item in items)
                retried = restored.accept_many(items)
                self.assertEqual(retried, expected_retry)
                self.assertEqual(
                    tuple(row.status for row in retried),
                    ("rejected" if committed else "accepted",) * len(items),
                )
                history += expected_retry
                self.assertEqual(restored.history(), history)
                self.assertEqual(restored.snapshot(), model.snapshot())
                ids = [key for row in history for key, _ in row.messages()]
                self.assertEqual(len(ids), 10)
                self.assertEqual(len(set(ids)), len(ids))
            self.assert_disk_matches(path, history, model.snapshot())
            with Runtime(plugin(), path) as reopened:
                self.assertEqual(reopened.history(), history)
                self.assertEqual(reopened.snapshot(), model.snapshot())

    def test_mid_transaction(self):
        self.check_crash(ExitDuring, 81)

    def test_committed_before_reply(self):
        self.check_crash(ExitAfter, 82)

    def test_batch_mid_transaction_after_partial_log_insert(self):
        self.check_batch_crash(ExitBatchDuring, 83, committed=False)

    def test_batch_committed_before_reply(self):
        self.check_batch_crash(ExitBatchAfter, 84, committed=True)
