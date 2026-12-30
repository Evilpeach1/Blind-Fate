"""Normal commits use the bytes already in hand. Recovery still verifies the database."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate.limits import CHECKPOINT_INTERVAL
from blind_fate.runtime import CheckpointJournal, FastVerifiedJournal, FormatError, VerifiedJournal
from blind_fate.runtime.journal import Journal

from .test_store_contract import IDENTITY


def open_progress(store_type, path):
    store = store_type(path, IDENTITY)
    if isinstance(store, VerifiedJournal):
        store.bind("rules.v1")
    return store


def resume(store):
    count, tip = store.checkpoint()
    offset, _ = store.load_checkpoint(count)
    rows = tuple(store.rows(offset, count))
    if isinstance(store, VerifiedJournal):
        store.confirm(count, tip)
    return offset, rows


class Progress(TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.rows = tuple(str(i).encode() for i in range(CHECKPOINT_INTERVAL))

    def assert_no_log_reads(self, statements):
        reads = [sql for sql in statements if "from log" in sql.lower()]
        self.assertEqual(reads, [])
        self.assertIn("COMMIT", statements)

    def test_appends_do_not_query_the_log_even_when_updating_indexes(self):
        for cls in (Journal, CheckpointJournal, VerifiedJournal, FastVerifiedJournal):
            with self.subTest(cls=cls), closing(open_progress(cls, self.root / cls.__name__)) as store:
                if isinstance(store, VerifiedJournal):
                    store.confirm(0, None)
                sql = []
                store._db.set_trace_callback(sql.append)
                store.commit(0, self.rows[0], b"first")
                store.commit_many(1, self.rows[1:], b"last")
                self.assert_no_log_reads(sql)
                self.assertEqual(tuple(store.rows(0, len(self.rows))), self.rows)

    def test_reopened_index_covers_the_replayed_suffix_once(self):
        for cls in (CheckpointJournal, FastVerifiedJournal):
            path = self.root / cls.__name__
            with self.subTest(cls=cls):
                self.check_suffix(cls, path)

    def check_suffix(self, cls, path):
        count = len(self.rows)
        with closing(open_progress(cls, path)) as store:
            resume(store)
            store.commit_many(0, self.rows, b"first")
            store.commit_many(count, self.rows[:2], b"suffix")
        with closing(open_progress(cls, path)) as store:
            loaded = resume(store)
            expected = (count, self.rows[:2]) if cls is CheckpointJournal else (count + 2, ())
            self.assertEqual(loaded, expected)
            self.assertEqual(tuple(store.rows(0, 1)), self.rows[:1])
            sql = []
            store._db.set_trace_callback(sql.append)
            store.commit_many(count + 2, self.rows[2:], b"second")
            self.assert_no_log_reads(sql)
        with closing(open_progress(cls, path)) as store:
            self.assertEqual(resume(store), (2 * count, ()))
            self.assertEqual(tuple(store.rows(0, 2 * count)), self.rows * 2)
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            db.execute("UPDATE log SET body=x'ff' WHERE n=?", (2 * count,))
        with closing(open_progress(cls, path)) as store, self.assertRaises(FormatError):
            resume(store)

    def test_direct_checkpoint_writer_can_reopen_without_first_paging_history(self):
        path = self.root / "direct.db"
        with closing(CheckpointJournal(path, IDENTITY)) as store:
            store.commit_many(0, self.rows[:-1], b"partial")
        with closing(CheckpointJournal(path, IDENTITY)) as store:
            store.commit(len(self.rows) - 1, self.rows[-1], b"whole")
        with closing(CheckpointJournal(path, IDENTITY)) as store:
            self.assertEqual(store.load_checkpoint(len(self.rows)), (len(self.rows), b"whole"))
            self.assertEqual(tuple(store.rows(0, len(self.rows))), self.rows)
