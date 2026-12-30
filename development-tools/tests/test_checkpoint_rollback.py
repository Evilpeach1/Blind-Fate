"""Checkpoint caches must follow the transaction outcome, including failed COMMIT."""

import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from blind_fate import ClosedError, Session
from blind_fate.limits import CHECKPOINT_INTERVAL
from blind_fate.runtime import CheckpointJournal, Codec, Limits, Plugin, Runtime, StorageError
from blind_fate.runtime.codec import identity

from .support import CONFIG, Counter, read, sample

IDENTITY = b"checkpoint-rollback-v1"


class FailingCheckpointJournal(CheckpointJournal):
    failure = None

    def _after_append(self, offset, checkpoint, results):
        super()._after_append(offset, checkpoint, results)
        if self.failure is not None:
            raise self.failure


class CheckpointRollback(TestCase):
    @contextmanager
    def prepare(self, store_type, anchor, size):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "checkpoint.db"
            with closing(store_type(path, IDENTITY)) as store:
                previous = anchor + CHECKPOINT_INTERVAL - size
                rows = tuple(f"old-{n}".encode() for n in range(1, previous + 1))
                if anchor:
                    store.commit_many(0, rows[:anchor], b"old-anchor")
                store.commit_many(anchor, rows[anchor:], b"old-tip")
                yield path, store, rows

    def database_state(self, path):
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            tip = db.execute("SELECT * FROM tip").fetchall()
            rows = db.execute("SELECT * FROM log ORDER BY n").fetchall()
            anchor = (
                db.execute("SELECT * FROM anchor").fetchall()
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='anchor'").fetchone()
                else None
            )
            return tip, rows, anchor

    def append(self, store, previous, rows):
        if len(rows) == 1:
            store.commit(previous, rows[0], b"new-tip")
        else:
            store.commit_many(previous, rows, b"new-tip")

    def assert_rollback_and_retry(self, path, store, rows, size, before, saved):
        previous = len(rows)
        self.assertFalse(store._db.in_transaction)
        self.assertEqual(self.database_state(path), before)
        self.assertEqual(store.checkpoint(), (previous, b"old-tip"))
        self.assertEqual((store._checkpoint_offset, store._digest), saved)
        # Retry with different bytes so a digest containing rolled-back rows cannot pass.
        retry = tuple(f"retry-{n}".encode() for n in range(size))
        self.append(store, previous, retry)
        offset = previous + size
        digest = sha256(IDENTITY).digest()
        for body in rows + retry:
            digest = sha256(digest + body).digest()
        self.assertEqual((store._checkpoint_offset, store._digest), (offset, digest))
        self.assertEqual(store.checkpoint(), (offset, b"new-tip"))
        self.assertEqual(tuple(store.rows(0, offset)), rows + retry)
        store.close()
        with closing(CheckpointJournal(path, IDENTITY)) as reopened:
            self.assertEqual(reopened.checkpoint(), (offset, b"new-tip"))
            self.assertEqual(reopened.load_checkpoint(offset), (offset, b"new-tip"))
            self.assertEqual((reopened._checkpoint_offset, reopened._digest), (offset, digest))
            self.assertEqual(tuple(reopened.rows(0, offset)), rows + retry)

    def test_read_lock_causes_commit_failure_without_advancing_checkpoint_cache(self):
        for anchor in (0, CHECKPOINT_INTERVAL):
            for size in (1, 3):
                with (
                    self.subTest(anchor=anchor, size=size),
                    self.prepare(CheckpointJournal, anchor, size) as (path, store, rows),
                ):
                    before = self.database_state(path)
                    saved = store._checkpoint_offset, store._digest
                    statements = []
                    store._db.execute("PRAGMA busy_timeout=0")
                    store._db.set_trace_callback(statements.append)
                    try:
                        with closing(sqlite3.connect(path, isolation_level=None)) as reader:
                            reader.execute("BEGIN")
                            reader.execute("SELECT n FROM tip").fetchall()
                            try:
                                with self.assertRaisesRegex(StorageError, "commit_unconfirmed"):
                                    self.append(store, len(rows), (b"aborted",) * size)
                            finally:
                                reader.rollback()
                    finally:
                        store._db.set_trace_callback(None)
                    self.assertIn("COMMIT", statements)
                    self.assertIn("ROLLBACK", statements)
                    self.assert_rollback_and_retry(path, store, rows, size, before, saved)

    def test_exception_after_index_write_restores_checkpoint_cache(self):
        for exception in (RuntimeError, KeyboardInterrupt, sqlite3.OperationalError):
            for anchor in (0, CHECKPOINT_INTERVAL):
                for size in (1, 3):
                    with (
                        self.subTest(exception=exception.__name__, anchor=anchor, size=size),
                        self.prepare(FailingCheckpointJournal, anchor, size) as (path, store, rows),
                    ):
                        before = self.database_state(path)
                        saved = store._checkpoint_offset, store._digest
                        store.failure = exception("after_index")
                        expected = StorageError if exception is sqlite3.OperationalError else exception
                        with self.assertRaises(expected):
                            self.append(store, len(rows), (b"aborted",) * size)
                        store.failure = None
                        self.assert_rollback_and_retry(path, store, rows, size, before, saved)

    def test_runtime_closes_when_commit_and_rollback_fail(self):
        for size in (1, 3):
            with self.subTest(size=size):
                self.assert_runtime_rollback_failure(size)

    def assert_runtime_rollback_failure(self, size):
        with (
            TemporaryDirectory() as folder,
            closing(Session(CONFIG, read, Counter())) as reference,
        ):
            path = Path(folder) / "runtime.db"
            codec = Codec(())
            config_identity = identity(codec, CONFIG, Limits().values)
            anchor = CHECKPOINT_INTERVAL
            previous = 2 * CHECKPOINT_INTERVAL - size
            anchor_rows = tuple(codec.encode(reference.accept(sample(n))) for n in range(1, anchor + 1))
            anchor_head = codec.encode(reference.snapshot())
            tail = tuple(codec.encode(reference.accept(sample(n))) for n in range(anchor + 1, previous + 1))
            old_snapshot = reference.snapshot()
            old_head = codec.encode(old_snapshot)
            with closing(CheckpointJournal(path, config_identity)) as seeded:
                seeded.commit_many(0, anchor_rows, anchor_head)
                seeded.commit_many(anchor, tail, old_head)
            before = self.database_state(path)
            items = tuple(sample(n) for n in range(previous + 1, previous + size + 1))
            rows = tuple(reference.accept(item) for item in items)
            tip = reference.snapshot()
            candidate = rows, tuple(codec.encode(row) for row in rows), tip, codec.encode(tip)
            expected_digest = sha256(config_identity).digest()
            for body in anchor_rows + tail + candidate[1]:
                expected_digest = sha256(expected_digest + body).digest()

            # Replace worker startup/replay and candidate preparation to isolate storage failure.
            # Runtime commit/stop, SQLite locking/authorizer, and checkpoint verification stay real.
            worker = Mock(spec=["boot", "close", "pid"])
            worker.boot.return_value = old_head
            with (
                patch("blind_fate.runtime.engine.Worker", return_value=worker),
                Runtime(Plugin(CONFIG, read, Counter()), path, store_factory=CheckpointJournal) as host,
                patch.object(host, "_prepare", return_value=candidate) as prepare,
            ):
                store = host._store
                saved = store._checkpoint_offset, store._digest
                self.assertEqual(saved[0], anchor)
                transactions = []
                commit_cache = []
                rollback_active = []

                def authorize(action, operation, argument, database, source):
                    if action == sqlite3.SQLITE_TRANSACTION:
                        transactions.append(operation)
                        if operation == "COMMIT":
                            commit_cache.append((store._checkpoint_offset, store._digest))
                        if operation == "ROLLBACK":
                            rollback_active.append(store._db.in_transaction)
                            return sqlite3.SQLITE_DENY
                    return sqlite3.SQLITE_OK

                store._db.execute("PRAGMA busy_timeout=0")
                store._db.set_authorizer(authorize)
                with closing(sqlite3.connect(path, isolation_level=None)) as reader:
                    reader.execute("BEGIN")
                    self.assertEqual(
                        reader.execute("SELECT n,snap FROM tip").fetchone(), (previous, old_head)
                    )
                    with self.assertRaisesRegex(StorageError, "^commit_unconfirmed$") as failure:
                        if size == 1:
                            host.accept(items[0])
                        else:
                            host.accept_many(items)
                    rollback_error = failure.exception.__context__
                    self.assertIsInstance(rollback_error, sqlite3.DatabaseError)
                    self.assertEqual(rollback_error.sqlite_errorcode, sqlite3.SQLITE_AUTH)
                    self.assertEqual(rollback_error.__context__.sqlite_errorcode, sqlite3.SQLITE_BUSY)
                    self.assertEqual(
                        reader.execute("SELECT n,snap FROM tip").fetchone(), (previous, old_head)
                    )
                    self.assertEqual(self.database_state(path), before)
                self.assertIn("COMMIT", transactions)
                self.assertIn("ROLLBACK", transactions)
                self.assertEqual(rollback_active, [True])
                self.assertEqual(commit_cache, [(previous + size, expected_digest)])
                self.assertEqual((store._checkpoint_offset, store._digest), saved)
                self.assertTrue(host.stats().closed)
                self.assertEqual(host.stats().committed, 0)
                self.assertEqual(host.stats().worker_replacements, 0)
                self.assertEqual(host.snapshot(), old_snapshot)
                worker.close.assert_called_once_with()
                with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed database"):
                    store._db.execute("SELECT 1")
                with self.assertRaisesRegex(ClosedError, "^runtime_closed$"):
                    host.accept(items[0])
                with self.assertRaisesRegex(ClosedError, "^runtime_closed$"):
                    host.accept_many(items)
                prepare.assert_called_once_with(items)
            with closing(CheckpointJournal(path, config_identity)) as reopened:
                self.assertEqual(reopened.checkpoint(), (previous, old_head))
                self.assertEqual(reopened.load_checkpoint(previous), (anchor, anchor_head))
                self.assertEqual((reopened._checkpoint_offset, reopened._digest), saved)
                self.assertEqual(tuple(reopened.rows(0, previous)), anchor_rows + tail)
            self.assertEqual(self.database_state(path), before)
