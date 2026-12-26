"""在测试子进程内部终止宿主，使用同一个磁盘文件检查恢复。"""

import multiprocessing
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate.runtime import Runtime
from blind_fate.runtime.journal import Journal

from .support import sample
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


def interrupt(path, factory):
    with Runtime(plugin(), path, store_factory=factory) as host:
        host.accept(sample(2))
    os._exit(99)


class Durable(TestCase):
    def check_crash(self, factory, code):
        with TemporaryDirectory() as d:
            path = Path(d) / "recovery.db"
            with Runtime(plugin(), path) as original:
                original.accept(sample(1))
            child = multiprocessing.get_context("spawn").Process(target=interrupt, args=(path, factory))
            child.start()
            try:
                child.join(45)
                self.assertEqual(child.exitcode, code)
            finally:
                if child.is_alive():
                    child.terminate()
                    child.join()
                child.close()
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

    def test_mid_transaction(self):
        self.check_crash(ExitDuring, 81)

    def test_committed_before_reply(self):
        self.check_crash(ExitAfter, 82)
