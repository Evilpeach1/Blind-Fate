"""Real confirm COMMIT failures must unwind Runtime startup and release its resources."""

import multiprocessing
import sqlite3
from contextlib import ExitStack, closing
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate.runtime import Plugin, Runtime, StorageError, VerifiedJournal, VersionedRules

from .support import CONFIG, Counter, read, sample


class ConfirmRules(Counter, VersionedRules):
    replay_revision = "confirm-lock-v1"


class LockedConfirmJournal(VerifiedJournal):
    """Arrange a real read lock and observe cleanup without replacing storage operations."""

    def __init__(self, path, identity, *, reader, opened, cleanup):
        super().__init__(path, identity)
        self.reader = reader
        self.worker = None
        self.statements = []
        self.transactions = []
        self.close_states = []
        opened.append(self)
        cleanup.callback(self.cleanup_resources)

    def capture_worker(self, worker):
        self.worker = worker
        self.process = worker._process
        self.pid = worker.pid
        self.threads = (worker._monitor._thread, worker._execution._thread)
        self.ports = (worker._port, worker._execution._port)
        self.running_state = self.resource_state()
        self.worker_was_alive = self.process.is_alive()

    def resource_state(self):
        return (
            tuple(thread.is_alive() for thread in self.threads),
            tuple(port.closed for port in self.ports),
            self.process._closed,
        )

    def trace(self, statement):
        # SQLite suppresses trace callback exceptions. Assertions stay in the test.
        self.statements.append(statement)
        if statement in ("COMMIT", "ROLLBACK"):
            self.transactions.append((statement, self._db.in_transaction, self._anchor))

    def confirm(self, count, head):
        self.anchor_before = self._anchor
        self.checked_before = self._checked
        # Runtime has finished real worker replay. Do not lock the earlier open transaction.
        self.reader.execute("BEGIN")
        self.locked_tip = self.reader.execute("SELECT n,snap FROM tip WHERE id=1").fetchone()
        self._db.execute("PRAGMA busy_timeout=0")
        self._db.set_trace_callback(self.trace)
        super().confirm(count, head)

    def close(self):
        if self.worker is not None:
            self.close_states.append((self.resource_state(), self._db.in_transaction))
        super().close()

    def cleanup_resources(self):
        # This fallback runs after the assertions, so it cannot hide failed startup cleanup.
        with ExitStack() as cleanup:
            cleanup.callback(self._db.close)
            if self.worker is not None:
                if not self.process._closed:
                    cleanup.callback(self.worker._stop_process)
                cleanup.callback(self.worker._port.close)
                cleanup.callback(self.worker._execution.close)
                cleanup.callback(self.worker._monitor.close)


class ObservedRuntime(Runtime):
    def _boot(self, config, rules):
        # Capture the actual worker. Startup, replay and the constructor ExitStack stay real.
        self._store.capture_worker(self._active_worker())
        return super()._boot(config, rules)


def persisted(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None)) as db:
        db.execute("BEGIN")
        tip = db.execute("SELECT config,n,snap FROM tip WHERE id=1").fetchone()
        rows = db.execute("SELECT n,body FROM log ORDER BY n").fetchall()
        schema = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='verified_tip'"
        ).fetchone()
        anchor = db.execute("SELECT * FROM verified_tip").fetchall() if schema else None
        return tip, rows, schema, anchor


class VerifiedConfirmFailure(TestCase):
    def seed(self, plugin, path, existing):
        with Runtime(plugin, path) as host:
            rows = (host.accept(sample(1)),)
            snapshot = host.snapshot()
        if existing:
            # Startup confirms position 1. One new result leaves that index behind tip 2.
            with Runtime(plugin, path, store_factory=VerifiedJournal) as host:
                rows += (host.accept(sample(2)),)
                snapshot = host.snapshot()
        return rows, snapshot

    def assert_commit_failure(self, failure, store, before, existing):
        self.assertIsInstance(failure.__context__, sqlite3.OperationalError)
        self.assertEqual(failure.__context__.sqlite_errorcode & 0xFF, sqlite3.SQLITE_BUSY)
        count = before[0][1]
        self.assertEqual(store.locked_tip, before[0][1:])
        self.assertTrue(store.reader.in_transaction)
        self.assertEqual(store.anchor_before, int(existing))
        self.assertEqual(store.checked_before, count)
        self.assertIn("BEGIN IMMEDIATE", store.statements)
        self.assertTrue(
            any(sql.startswith("INSERT OR REPLACE INTO verified_tip") for sql in store.statements)
        )
        self.assertEqual(store.transactions, [("COMMIT", True, count), ("ROLLBACK", True, count)])

    def assert_startup_resources_closed(self, store):
        self.assertTrue(store.worker_was_alive)
        self.assertGreater(store.pid, 0)
        self.assertEqual(store.running_state, ((True, True), (False, False), False))
        self.assertEqual(
            tuple(thread.name for thread in store.threads),
            ("blind-fate-deadline", "blind-fate-execution"),
        )
        closed = ((False, False), (True, True), True)
        self.assertEqual(store.resource_state(), closed)
        # Constructor ExitStack must finish worker.close before entering store.close.
        self.assertEqual(store.close_states, [(closed, False)])
        with self.assertRaisesRegex(ValueError, "closed"):
            store.process.is_alive()
        self.assertNotIn(store.pid, [child.pid for child in multiprocessing.active_children()])
        with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed database"):
            store._db.execute("SELECT 1")

    def assert_reopen(self, plugin, path, rows, snapshot, before, existing):
        # Releasing our reader must leave no lock from the failed constructor.
        with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
            db.execute("BEGIN EXCLUSIVE")
            db.execute("ROLLBACK")
        with Runtime(plugin, path, store_factory=VerifiedJournal) as restored:
            self.assertEqual(restored.snapshot(), snapshot)
            self.assertEqual(restored.history(), rows)
            self.assertEqual(restored.stats().committed, 0)
            self.assertEqual(restored.stats().startup_replay_rows, 1)
            mode = "verified_checkpoint" if existing else "full_replay"
            self.assertEqual(restored.stats().startup_mode, mode)
        after = persisted(path)
        self.assertEqual(after[:2], before[:2])
        expected_anchor = snapshot.offset, ConfirmRules.replay_revision.encode(), before[0][2]
        self.assertEqual(after[3][0][1:4], expected_anchor)
        # Independently load and verify the newly confirmed checkpoint and its actual history.
        with closing(VerifiedJournal(path, before[0][0])) as store:
            store.bind(ConfirmRules.replay_revision)
            self.assertEqual(store.load_checkpoint(snapshot.offset), (snapshot.offset, before[0][2]))

    def test_confirm_commit_lock_failure_unwinds_startup(self):
        for existing in (False, True):
            with self.subTest(existing=existing):
                self.assert_confirm_failure(existing)

    def assert_confirm_failure(self, existing):
        with TemporaryDirectory() as folder, ExitStack() as cleanup:
            path = Path(folder) / "confirm.db"
            plugin = Plugin(CONFIG, read, ConfirmRules())
            rows, snapshot = self.seed(plugin, path, existing)
            before = persisted(path)
            self.assertEqual(before[2] is not None, existing)
            original_bytes = path.read_bytes()
            reader = cleanup.enter_context(
                closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None))
            )
            opened = []
            factory = partial(LockedConfirmJournal, reader=reader, opened=opened, cleanup=cleanup)
            # No Runtime context manager is entered. Only its constructor ExitStack can clean up.
            with self.assertRaisesRegex(StorageError, "^verified_commit$") as failure:
                ObservedRuntime(plugin, path, store_factory=factory)
            self.assertEqual(len(opened), 1)
            store = opened[0]
            self.assert_commit_failure(failure.exception, store, before, existing)
            self.assert_startup_resources_closed(store)
            # Keep the exception and our read lock alive through all cleanup assertions.
            self.assertEqual(persisted(path), before)
            self.assertEqual(path.read_bytes(), original_bytes)
            reader.rollback()
            self.assertEqual(path.read_bytes(), original_bytes)
            self.assert_reopen(plugin, path, rows, snapshot, before, existing)
