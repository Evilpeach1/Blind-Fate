"""The opt-in fast checkpoint preserves journal compatibility and atomic writes."""

import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate import ClosedError, Gap
from blind_fate.runtime import (
    Codec,
    FastVerifiedJournal,
    FormatError,
    Plugin,
    Runtime,
    StorageError,
    VerifiedJournal,
    VersionedRules,
    WorkerLostError,
)

from .support import CONFIG, Counter, read, sample


class FastRules(Counter, VersionedRules):
    def __init__(self, revision):
        self.replay_revision = revision


def read_or_exit(item):
    if item.content == b"exit":
        os._exit(88)
    return read(item)


@contextmanager
def track_reads():
    connect = sqlite3.connect
    statements = []

    def traced(*args, **kwargs):
        db = connect(*args, **kwargs)
        db.set_trace_callback(statements.append)
        return db

    with patch.object(sqlite3, "connect", side_effect=traced):
        yield statements


def read_database(path):
    uri = path.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        return (
            db.execute("SELECT * FROM log ORDER BY n").fetchall(),
            db.execute("SELECT * FROM tip").fetchall(),
            db.execute("SELECT * FROM verified_tip").fetchall(),
            db.execute("SELECT * FROM fast_tip_v1").fetchall(),
        )


class FastJournal(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.db"

    def open(self, revision="fast.v1", *, store=FastVerifiedJournal, path=None):
        return Runtime(
            Plugin(CONFIG, read_or_exit, FastRules(revision)),
            self.path if path is None else path,
            store_factory=store,
        )

    def seed(self, *, store=FastVerifiedJournal):
        with self.open(store=store) as host:
            history = host.accept_many((sample(1), Gap(), sample(2)))
            return history, host.snapshot()

    def assert_replay(self, runtime, mode, rows):
        self.assertEqual((runtime.stats().startup_mode, runtime.stats().startup_replay_rows), (mode, rows))

    def assert_indexes(self, position):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            self.assertEqual(db.execute("SELECT n FROM verified_tip").fetchall(), [(position,)])
            self.assertEqual(db.execute("SELECT n FROM fast_tip_v1").fetchall(), [(position,)])

    def assert_fast_start(self, tip, revision="fast.v1"):
        original = FastVerifiedJournal._iter_rows

        def without_scan(store, after, through):
            self.assertEqual(after, through, "fast startup asked storage to scan the journal")
            return original(store, after, through)

        with (
            track_reads() as statements,
            patch.object(FastVerifiedJournal, "_iter_rows", autospec=True, side_effect=without_scan),
            self.open(revision) as runtime,
        ):
            self.assert_replay(runtime, "verified_checkpoint", 0)
            self.assertEqual(runtime.snapshot(), tip)
        for statement in statements:
            normalized = "".join(statement.lower().split())
            self.assertFalse("count(" in normalized and "fromlog" in normalized, statement)

    def test_legacy_history_is_replayed_once_and_each_commit_refreshes_both_indexes(self):
        with Runtime(Plugin(CONFIG, read_or_exit, FastRules("fast.v1")), self.path) as old:
            history = old.accept_many((sample(1), Gap(), sample(2)))
            original_tip = old.snapshot()
        with self.open() as runtime:
            self.assert_replay(runtime, "full_replay", len(history))
            self.assertEqual(runtime.snapshot(), original_tip)
            self.assert_indexes(original_tip.offset)
            last = runtime.accept(sample(3))
            self.assert_indexes(last.entry.offset)
            batch = runtime.accept_many((sample(4), sample(5)))
            tip = runtime.snapshot()
            self.assert_indexes(tip.offset)
            self.assertEqual(runtime.history(), history + (last,) + batch)
        self.assert_fast_start(tip)
        with self.open("fast.v2") as changed:
            self.assert_replay(changed, "full_replay", tip.offset)
            self.assertEqual(changed.snapshot(), tip)
        self.assert_fast_start(tip, "fast.v2")

    def test_old_verified_checkpoint_is_checked_once_before_fast_start(self):
        history, tip = self.seed(store=VerifiedJournal)
        with self.open(store=VerifiedJournal) as old:
            self.assert_replay(old, "full_replay", len(history))
            self.assertEqual(old.snapshot(), tip)
        original = FastVerifiedJournal._iter_rows
        scanned = []

        def trace_scan(store, after, through):
            if after < through:
                scanned.append((after, through))
            return original(store, after, through)

        with (
            patch.object(FastVerifiedJournal, "_iter_rows", autospec=True, side_effect=trace_scan),
            self.open() as upgraded,
        ):
            self.assert_replay(upgraded, "verified_checkpoint", 0)
            self.assertEqual(upgraded.snapshot(), tip)
        self.assertEqual(scanned, [(0, tip.offset)])
        self.assert_indexes(tip.offset)
        self.assert_fast_start(tip)

    def test_legacy_append_leaves_fast_index_stale_and_requires_replay(self):
        history, tip = self.seed()
        with Runtime(Plugin(CONFIG, read_or_exit, FastRules("fast.v1")), self.path) as old:
            self.assert_replay(old, "full_replay", tip.offset)
            self.assertEqual(old.history(), history)
            added = old.accept(sample(3))
            new_tip = old.snapshot()
        self.assert_indexes(tip.offset)
        with self.open() as refreshed:
            self.assert_replay(refreshed, "full_replay", new_tip.offset)
            self.assertEqual(refreshed.history(), history + (added,))
            self.assertEqual(refreshed.snapshot(), new_tip)
        self.assert_indexes(new_tip.offset)
        self.assert_fast_start(new_tip)

    def test_legacy_reverification_under_different_revision_at_same_position(self):
        _, tip = self.seed()
        with self.open("fast.v2", store=VerifiedJournal) as old_verified:
            self.assert_replay(old_verified, "full_replay", tip.offset)
            self.assertEqual(old_verified.snapshot(), tip)
        with self.open() as runtime:
            self.assert_replay(runtime, "full_replay", tip.offset)
            self.assertEqual(runtime.snapshot(), tip)
        self.assert_fast_start(tip)

    def test_missing_replay_revision_uses_full_verification(self):
        history, tip = self.seed()
        with self.open("") as runtime:
            self.assert_replay(runtime, "verified_fallback", tip.offset)
            self.assertEqual(runtime.history(), history)
        self.assert_fast_start(tip)

    def test_corrupted_current_checkpoint_or_tail_is_refused(self):
        _, tip = self.seed()
        wrong_snapshot = Codec(()).encode(replace(tip, state=tip.state + 1))
        saved = self.path.read_bytes()
        for label, sql, values in (
            ("fast", "UPDATE fast_tip_v1 SET digest=zeroblob(length(digest))", ()),
            ("verified", "UPDATE verified_tip SET body=?", (wrong_snapshot,)),
            ("tip", "UPDATE tip SET snap=?", (wrong_snapshot,)),
            ("tail", "UPDATE log SET body=x'30' WHERE n=(SELECT max(n) FROM log)", ()),
        ):
            with self.subTest(corruption=label):
                path = self.path.with_name(label + ".db")
                path.write_bytes(saved)
                with closing(sqlite3.connect(path, isolation_level=None)) as db:
                    db.execute(sql, values)
                before = path.read_bytes()
                with self.assertRaisesRegex(FormatError, "^fast_checkpoint_mismatch$"):
                    self.open(path=path)
                self.assertEqual(path.read_bytes(), before)

    def test_verified_journal_still_checks_earlier_history(self):
        history, tip = self.seed()
        with self.open(store=VerifiedJournal) as verified:
            self.assert_replay(verified, "verified_checkpoint", 0)
            self.assertEqual(verified.snapshot(), tip)
            self.assertEqual(verified.history(), history)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("UPDATE log SET body=x'30' WHERE n=1")
        with self.assertRaisesRegex(FormatError, "^verified_history_changed$"):
            self.open(store=VerifiedJournal)

    def test_failed_checkpoint_write_rolls_back_entire_batch(self):
        history, tip = self.seed()
        before = read_database(self.path)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            for operation in ("INSERT", "UPDATE"):
                db.execute(
                    f"CREATE TRIGGER interrupt_{operation} AFTER {operation} ON fast_tip_v1 "
                    "BEGIN DELETE FROM log WHERE n=new.n; END"
                )
        with self.open() as runtime:
            with self.assertRaises(StorageError):
                runtime.accept_many((sample(3), sample(4)))
            self.assertTrue(runtime.stats().closed)
            self.assertEqual(runtime.stats().worker_pid, 0)
            self.assertEqual(runtime.snapshot(), tip)
            self.assertEqual(runtime.stats().committed, 0)
            with self.assertRaisesRegex(ClosedError, "^runtime_closed$"):
                runtime.accept(sample(3))
        self.assertEqual(read_database(self.path), before)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            for operation in ("INSERT", "UPDATE"):
                db.execute(f"DROP TRIGGER interrupt_{operation}")
        with self.open() as retry:
            self.assert_replay(retry, "verified_checkpoint", 0)
            self.assertEqual(retry.history(), history)
            appended = retry.accept_many((sample(3), sample(4)))
        with self.open(store=VerifiedJournal) as restored:
            self.assertEqual(restored.history(), history + appended)

    def test_worker_exit_before_commit_preserves_both_indexes_and_allows_retry(self):
        history, tip = self.seed()
        before = read_database(self.path)
        with self.open() as runtime:
            with self.assertRaises(WorkerLostError):
                runtime.accept_many((sample(3), sample(4, b"exit")))
            self.assertEqual(runtime.stats().worker_replacements, 1)
            self.assertEqual(runtime.snapshot(), tip)
            self.assertEqual(runtime.history(), history)
            self.assertEqual(read_database(self.path), before)
            appended = runtime.accept_many((sample(3), sample(4)))
            new_tip = runtime.snapshot()
        self.assert_indexes(new_tip.offset)
        self.assert_fast_start(new_tip)
        with self.open(store=VerifiedJournal) as verified:
            self.assertEqual(verified.history(), history + appended)
