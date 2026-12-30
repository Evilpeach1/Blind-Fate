"""Shared persistence contracts for every built-in Store implementation."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate.limits import CHECKPOINT_INTERVAL
from blind_fate.runtime import CheckpointJournal, FormatError, Runtime, StaleWriterError, StorageError
from blind_fate.runtime.journal import Journal, VerifiedJournal

from .support import sample
from .test_host import plugin

IDENTITY = b"store-contract-v1"
STORES = (Journal, CheckpointJournal, VerifiedJournal)


class StoreContract(TestCase):
    """The append-only and recovery guarantees shared by the journal stores."""

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "journal.db"

    def path_for_store(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return Path(folder.name) / "journal.db"

    def open_store(self, store_type, path=None):
        store = store_type(self.path if path is None else path, IDENTITY)
        if isinstance(store, VerifiedJournal):
            store.bind("store-contract.v1")
            self.assertEqual(tuple(store.rows(0, 0)), ())
            store.confirm(0, None)
        self.addCleanup(store.close)
        return store

    def cache_state(self, store):
        if isinstance(store, VerifiedJournal):
            return store._checked, store._digest, store._anchor
        if isinstance(store, CheckpointJournal):
            return store._checkpoint_offset, store._checked, store._digest
        return None

    def assert_disk_state(self, path, rows, head):
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            self.assertEqual(
                db.execute("SELECT config,n,snap FROM tip WHERE id=1").fetchone(),
                (IDENTITY, len(rows), head),
            )
            self.assertEqual(
                db.execute("SELECT n,body FROM log ORDER BY n").fetchall(),
                list(enumerate(rows, 1)),
            )

    def assert_reopened_at_index(self, store_type, path, rows, head):
        with closing(store_type(path, IDENTITY)) as reopened:
            count = len(rows)
            self.assertEqual(reopened.checkpoint(), (count, head))
            if isinstance(reopened, VerifiedJournal):
                reopened.bind("store-contract.v1")
            if isinstance(reopened, CheckpointJournal | VerifiedJournal):
                self.assertEqual(reopened.load_checkpoint(count), (count, head))
            if isinstance(reopened, VerifiedJournal):
                reopened.confirm(count, head)
            self.assertEqual(tuple(reopened.rows(0, count)), rows)

    def test_single_commit_is_atomic_and_visible(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                store.commit(0, b"one", b"checkpoint-1")
                self.assertEqual(store.checkpoint(), (1, b"checkpoint-1"))
                self.assertEqual(tuple(store.rows(0, 1)), (b"one",))

    def test_single_commit_failure_rolls_back_tip_and_row(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute(
                        """
                        CREATE TRIGGER reject_insert
                        BEFORE INSERT ON log
                        BEGIN SELECT RAISE(ABORT, 'contract failure'); END
                        """
                    )

                with self.assertRaises(StorageError):
                    store.commit(0, b"one", b"checkpoint-1")

                self.assertEqual(store.checkpoint(), (0, None))
                self.assertEqual(tuple(store.rows(0, 0)), ())

    def test_commit_and_batch_commit_are_visible_as_complete_rows(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                store.commit_many(0, (b"one",), b"checkpoint-1")
                store.commit_many(1, (b"two", b"three"), b"checkpoint-3")

                self.assertEqual(store.checkpoint(), (3, b"checkpoint-3"))
                self.assertEqual(tuple(store.rows(0, 3)), (b"one", b"two", b"three"))

    def test_batch_failure_rolls_back_tip_and_every_insert(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                previous = CHECKPOINT_INTERVAL - 2
                original = tuple(f"old-{n}".encode() for n in range(1, previous + 1))
                store.commit_many(0, original, b"old-tip")
                saved = self.cache_state(store)
                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute(
                        f"""
                        CREATE TRIGGER reject_second
                        BEFORE INSERT ON log WHEN new.n = {previous + 2}
                        AND EXISTS (SELECT 1 FROM log WHERE n = {previous + 1})
                        BEGIN SELECT RAISE(ABORT, 'contract failure'); END
                        """
                    )

                # The trigger can abort only after the first batch row exists.
                with self.assertRaisesRegex(StorageError, "^commit_unconfirmed$") as failure:
                    store.commit_many(previous, (b"aborted-prefix", b"aborted-last"), b"aborted-tip")
                self.assertIs(type(failure.exception), StorageError)
                self.assertIsInstance(failure.exception.__context__, sqlite3.IntegrityError)
                self.assertEqual(
                    failure.exception.__context__.sqlite_errorcode, sqlite3.SQLITE_CONSTRAINT_TRIGGER
                )
                self.assertFalse(store._db.in_transaction)
                if saved is not None:
                    self.assertEqual(self.cache_state(store), saved)
                self.assertEqual(store.checkpoint(), (previous, b"old-tip"))
                self.assertEqual(tuple(store.rows(0, previous)), original)
                self.assert_disk_state(path, original, b"old-tip")

                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute("DROP TRIGGER reject_second")
                retry = (b"retry-prefix", b"retry-last")
                store.commit_many(previous, retry, b"retry-tip")
                expected = original + retry
                self.assertEqual(store.checkpoint(), (len(expected), b"retry-tip"))
                self.assertEqual(tuple(store.rows(0, len(expected))), expected)
                self.assert_disk_state(path, expected, b"retry-tip")
                store.close()
                self.assert_reopened_at_index(store_type, path, expected, b"retry-tip")

    def test_stale_batch_writer_preserves_winner_and_restores_cache(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                winner = self.open_store(store_type, path)
                stale = self.open_store(store_type, path)
                self.assertIsNot(winner._db, stale._db)
                self.assertEqual(winner.checkpoint(), (0, None))
                self.assertEqual(stale.checkpoint(), (0, None))
                saved = self.cache_state(stale)
                expected = tuple(f"winner-{n}".encode() for n in range(1, CHECKPOINT_INTERVAL + 1))
                winner.commit_many(0, expected, b"winner-tip")
                winner_cache = self.cache_state(winner)

                with self.assertRaisesRegex(StaleWriterError, "^commit_conflict$") as failure:
                    stale.commit_many(0, (b"loser-prefix", b"loser-last"), b"loser-tip")
                self.assertIs(type(failure.exception), StaleWriterError)
                self.assertFalse(stale._db.in_transaction)
                if saved is not None:
                    self.assertEqual(self.cache_state(stale), saved)
                    self.assertEqual(self.cache_state(winner), winner_cache)
                self.assertEqual(winner.checkpoint(), (len(expected), b"winner-tip"))
                self.assertEqual(tuple(winner.rows(0, len(expected))), expected)
                self.assert_disk_state(path, expected, b"winner-tip")
                stale.close()
                winner.close()
                self.assert_reopened_at_index(store_type, path, expected, b"winner-tip")

    def test_gap_and_truncation_are_rejected(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                store.commit_many(0, (b"one", b"two", b"three"), b"checkpoint-3")

                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute("DELETE FROM log WHERE n = 2")
                with self.assertRaisesRegex(FormatError, "journal_gap"):
                    tuple(store.rows(0, 3))

                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute("INSERT INTO log VALUES(2, ?)", (b"two",))
                    db.execute("DELETE FROM log WHERE n = 3")
                with self.assertRaisesRegex(FormatError, "truncated_journal"):
                    tuple(store.rows(0, 3))

    def test_committed_history_survives_close_and_reopen(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                store.commit_many(0, (b"one", b"two"), b"checkpoint-2")
                store.close()

                reopened = store_type(path, IDENTITY)
                self.addCleanup(reopened.close)
                if isinstance(reopened, VerifiedJournal):
                    reopened.bind("store-contract.v1")
                self.assertEqual(reopened.checkpoint(), (2, b"checkpoint-2"))
                self.assertEqual(tuple(reopened.rows(0, 2)), (b"one", b"two"))

    def test_checkpoint_indexes_survive_reopen_and_verify_history(self):
        for store_type in (CheckpointJournal, VerifiedJournal):
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                store = self.open_store(store_type, path)
                rows = tuple(f"row-{n}".encode() for n in range(1, 257))
                store.commit_many(0, rows, b"checkpoint-256")
                store.close()

                reopened = store_type(path, IDENTITY)
                self.addCleanup(reopened.close)
                if isinstance(reopened, VerifiedJournal):
                    reopened.bind("store-contract.v1")
                self.assertEqual(
                    reopened.load_checkpoint(256),
                    (256, b"checkpoint-256"),
                )
                if isinstance(reopened, VerifiedJournal):
                    reopened.confirm(256, b"checkpoint-256")
                self.assertEqual(tuple(reopened.rows(255, 256)), (rows[-1],))

    def test_corrupt_record_is_rejected_by_runtime_for_each_store(self):
        for store_type in STORES:
            with self.subTest(store=store_type.__name__):
                path = self.path_for_store()
                with Runtime(plugin(), path, store_factory=store_type) as host:
                    host.accept(sample(1))
                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute("UPDATE log SET body = ? WHERE n = 1", (b"{}",))
                with self.assertRaises(FormatError):
                    Runtime(plugin(), path, store_factory=store_type)
