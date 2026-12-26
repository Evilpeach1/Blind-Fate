"""History acceleration must never accept an unverified checkpoint or consume a lost request."""

import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate import DivergedError, Session, UnavailableError
from blind_fate.runtime import (
    CheckpointJournal,
    FormatError,
    Plugin,
    Runtime,
    StorageError,
    VerifiedJournal,
    VerifiedStore,
    VersionedRules,
    WorkerLostError,
)

from .support import CONFIG, Counter, read, sample
from .test_sdk import SharedStore


class Audited(Counter, VersionedRules):
    def __init__(self, version, earliest=0):
        self.replay_revision = version
        self.earliest = earliest

    def advance(self, state, previous, current):
        if current.point.sequence < self.earliest:
            raise ValueError("unexpected_replay")
        return super().advance(state, previous, current)


class Offline(Audited):
    def advance(self, state, previous, current):
        raise UnavailableError("offline")


class MemoryStore(SharedStore):
    """A trusted in-memory store independent of the SQLite implementation."""

    def __init__(self):
        super().__init__()
        self.lost = False
        self.calls = []
        self.verified = {}

    def bind(self, revision):
        self.calls.append(("bind", revision))
        self.revision = revision

    def load_checkpoint(self, through):
        self.calls.append(("load", through))
        return self.verified.get(self.revision, (0, None))

    def confirm(self, count, head):
        self.calls.append(("confirm", count))
        self.verified[self.revision] = (count, head)


class Recovery(TestCase):
    def test_checkpoint_trigger_cannot_commit_a_partial_batch(self):
        for store, table in ((CheckpointJournal, "anchor"), (VerifiedJournal, "verified_tip")):
            rules = Counter() if store is CheckpointJournal else Audited("a")
            plugin = Plugin(CONFIG, read, rules)
            with self.subTest(table=table), TemporaryDirectory() as folder:
                path = Path(folder) / "trigger.db"
                with Runtime(plugin, path, store_factory=store) as writer:
                    for start in range(1, 481, 32):
                        writer.accept_many(tuple(sample(i) for i in range(start, start + 32)))
                    expected = writer.snapshot()
                    with closing(sqlite3.connect(path, isolation_level=None)) as db:
                        db.execute(
                            f"CREATE TRIGGER lost AFTER INSERT ON {table} "
                            "BEGIN DELETE FROM log WHERE n=new.n; END"
                        )
                    with self.assertRaisesRegex(StorageError, "unexpected_journal_changes"):
                        writer.accept_many(tuple(sample(i) for i in range(481, 513)))
                with Runtime(plugin, path) as restored:
                    self.assertEqual(restored.snapshot(), expected)
                    self.assertEqual(len(restored.history(478)), 2)

    def test_confirm_cannot_modify_the_log(self):
        plugin = Plugin(CONFIG, read, Audited("a"))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "trigger.db"
            with Runtime(plugin, path) as writer:
                first = writer.accept(sample(1))
            with Runtime(plugin, path, store_factory=VerifiedJournal) as writer:
                second = writer.accept(sample(2))
            with closing(sqlite3.connect(path, isolation_level=None)) as db:
                db.execute(
                    "CREATE TRIGGER lost AFTER INSERT ON verified_tip "
                    "BEGIN DELETE FROM log WHERE n=new.n; END"
                )
            with (
                self.assertRaisesRegex(StorageError, "unexpected_journal_changes"),
                Runtime(plugin, path, store_factory=VerifiedJournal),
            ):
                self.fail("unexpected write during confirm")
            with Runtime(plugin, path) as restored:
                self.assertEqual(restored.history(), (first, second))

    def test_unavailable_during_replay_does_not_imply_corruption(self):
        with closing(Session(CONFIG, read, Counter())) as live:
            inputs = tuple(sample(i) for i in range(1, 33))
            rows = tuple(live.accept(item) for item in inputs)
            saved = live.snapshot()
        with self.assertRaises(UnavailableError):
            Session.recover(CONFIG, read, Offline("a"), rows, expected=saved)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "replay.db"
            with Runtime(Plugin(CONFIG, read, Counter()), path) as host:
                host.accept_many(inputs)
            original = path.read_bytes()
            with self.assertRaises(WorkerLostError):
                Runtime(Plugin(CONFIG, read, Offline("a")), path, store_factory=VerifiedJournal)
            self.assertEqual(path.read_bytes(), original)
            with Runtime(Plugin(CONFIG, read, Audited("a")), path, store_factory=VerifiedJournal) as host:
                self.assertEqual(host.snapshot(), saved)
                self.assertEqual(host.history(), rows)

    def test_unavailable_does_not_consume_input(self):
        def broken(item):
            raise UnavailableError()

        class Lost(Counter):
            def advance(self, *args):
                raise UnavailableError()

        for decoder, fn in ((broken, Counter()), (read, Lost())):
            s = Session(CONFIG, decoder, fn)
            with self.assertRaises(UnavailableError):
                s.accept(sample(1))
            self.assertEqual(s.snapshot().offset, 0)

    def test_raw_session_cannot_claim_an_unverified_base(self):
        rules = Audited("a")
        with closing(Session(CONFIG, read, rules)) as host:
            host.accept(sample(1))
            snap = host.snapshot()
        with self.assertRaisesRegex(DivergedError, "full_replay_required"):
            Session.resume(CONFIG, read, rules, (), base=snap, expected=snap)

    def test_verified_store_binds_before_load_and_confirms_only_after_success(self):
        store = MemoryStore()
        self.assertIsInstance(store, VerifiedStore)

        def open_as(rules):
            store.calls.clear()
            return Runtime(Plugin(CONFIG, read, rules), Path("unused"), store_factory=store.open)

        with open_as(Counter()) as original:
            original.accept(sample(1))
            saved = original.snapshot()
        self.assertEqual(store.calls, [])
        with open_as(Audited("a")) as first:
            self.assertEqual(first.snapshot(), saved)
            self.assertEqual(first.stats().startup_mode, "full_replay")
            self.assertEqual(first.stats().startup_replay_rows, 1)
        self.assertEqual(store.calls, [("bind", "a"), ("load", 1), ("confirm", 1)])
        with open_as(Audited("a", 2)) as fast:
            self.assertEqual(fast.snapshot(), saved)
            self.assertEqual(fast.stats().startup_mode, "verified_checkpoint")
            self.assertEqual(fast.stats().startup_replay_rows, 0)
        with open_as(Audited("", 0)) as fallback:
            self.assertEqual(fallback.stats().startup_mode, "verified_fallback")
            self.assertEqual(fallback.stats().startup_replay_rows, 1)
        with self.assertRaises(FormatError):
            open_as(Audited("b", 2))
        self.assertEqual(store.calls, [("bind", "b"), ("load", 1)])
        with self.assertRaises(FormatError):
            open_as(Audited("", 2))
        self.assertEqual(store.calls, [])

    def test_versioned_and_tampered_history(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "trusted.db"

            def open_as(tag, earliest=0):
                return Runtime(
                    Plugin(CONFIG, read, Audited(tag, earliest)), path, store_factory=VerifiedJournal
                )

            with open_as("a") as host:
                for start in range(1, 257, 32):
                    host.accept_many(tuple(sample(i) for i in range(start, start + 32)))
                last = host.accept(sample(257))
                expected = host.snapshot()
            with open_as("a", 257) as fast:
                self.assertEqual(fast.snapshot(), expected)
                self.assertEqual(fast.history(256), (last,))
            with self.assertRaises(FormatError):
                open_as("b", 257)
            with open_as("b") as changed:
                self.assertEqual(changed.snapshot(), expected)
            with closing(sqlite3.connect(path, isolation_level=None)) as db:
                db.execute("UPDATE log SET body=x'30' WHERE n=1")
            with self.assertRaisesRegex(FormatError, "verified_history_changed"):
                open_as("b")
