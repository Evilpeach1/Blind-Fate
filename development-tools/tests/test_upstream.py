import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from unittest import TestCase

from blind_fate import ClosedError, DivergedError, FullReplay, Gap, InvalidError, Session
from blind_fate.runtime import (
    CheckpointJournal,
    DeadlineError,
    FormatError,
    Latest,
    Limits,
    Plugin,
    Runtime,
)

from .support import CONFIG, Counter, new, read, sample
from .test_host import plugin


def wrong(item, extra):
    raise AssertionError


class Delay(Counter):
    def advance(self, state, previous, current):
        sleep(2)
        return super().advance(state, previous, current)


class Boundary(TestCase):
    def test_checkpoint_state_cannot_change_without_an_accepted_input(self):
        for items in (
            (Gap(),),
            (sample(1, b""),),
            (sample(1),),
            (Gap(), replace(sample(2), sampled_ms=None)),
        ):
            with self.subTest(items=items), closing(new()) as app:
                for item in items:
                    app.accept(item)
                valid = app.snapshot()
                restored = Session.resume(CONFIG, read, Counter(), (), base=valid, expected=valid)
                self.assertEqual(restored.snapshot(), valid)
                impossible = replace(valid, state=99, previous=None)
                with self.assertRaises(DivergedError):
                    Session.resume(CONFIG, read, Counter(), (), base=impossible, expected=impossible)

    def test_before_connect(self):
        async def async_reader(item):
            return item

        class Bad(Counter):
            def advance(self, state, previous):
                raise AssertionError

        for decoder, rules in (
            (wrong, Counter()),
            (async_reader, Counter()),
            (None, Counter()),
            (read, Bad()),
        ):
            with self.assertRaises(InvalidError):
                Session(CONFIG, decoder, rules)
        with TemporaryDirectory() as root:
            path = Path(root) / "bad.db"
            with self.assertRaises(InvalidError):
                Runtime(Plugin(CONFIG, wrong, Counter()), path)
            self.assertFalse(path.exists())

    def test_mandatory_replay_and_mismatched_config(self):
        class Guard(Counter, FullReplay):
            pass

        class Impostor:
            def __eq__(self, other):
                return True

        live = new()
        row = live.accept(sample(1))
        end = live.snapshot()
        for rules, base in (
            (Guard(), end),
            (Counter(), replace(end, config=Impostor())),
            (Counter(), replace(end, previous=replace(end.previous, config=Impostor()))),
        ):
            with self.assertRaises(DivergedError):
                Session.resume(CONFIG, read, rules, (), base=base, expected=end)
        self.assertEqual(Session.recover(CONFIG, read, Guard(), (row,), expected=end).snapshot(), end)

    def test_each_checkpoint_preserves_state_and_previous(self):
        s = new()
        rows = []
        snaps = []
        for item in (
            sample(1),
            sample(2),
            Gap(),
            sample(3),
            sample(5),
            sample(6),
            sample(7, b"io"),
            sample(8),
        ):
            rows.append(s.accept(item))
            snaps.append(s.snapshot())
        for index, snap in enumerate(snaps, 1):
            r = Session.resume(CONFIG, read, Counter(), rows[index:], base=snap, expected=snaps[-1])
            self.assertEqual(r.accept(sample(9)).events, (7, True))
        end = snaps[-1]
        for base in (
            replace(end, stopped=True),
            replace(end, highest_ms=True),
            replace(end, highest_sequence=None),
            replace(end, highest_sequence=0),
            replace(end, state=True),
            replace(end, offset=0),
        ):
            with self.assertRaises(DivergedError):
                Session.resume(CONFIG, read, Counter(), (), base=base, expected=end)
        preview = replace(CONFIG, source=replace(CONFIG.source, kind="preview"))
        with self.assertRaises(DivergedError):
            Session.resume(
                preview,
                read,
                Counter(),
                (),
                base=replace(end, config=preview),
                expected=replace(end, config=preview),
            )


class StorageLifetime(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "large.db"

    def test_overdue_startup_unlocks_immediately(self):
        with Runtime(plugin(), self.path) as host:
            for n in range(1, 641, 32):
                rows = host.accept_many(
                    tuple(sample(j, b"7" if j == 1 else b"7" * 300) for j in range(n, n + 32))
                )
                self.assertEqual(rows[-1].state, 1)
        with (
            self.assertRaises(DeadlineError),
            Runtime(Plugin(CONFIG, read, Delay()), self.path, limits=Limits(startup_ms=450)),
        ):
            self.fail("unexpected successful restore")
        with closing(sqlite3.connect(self.path, timeout=0, isolation_level=None)) as db:
            db.execute("BEGIN EXCLUSIVE")
            db.execute("ROLLBACK")

    def test_full_and_accelerated_recovery_and_corruption(self):
        with Runtime(plugin(), self.path, store_factory=CheckpointJournal) as host:
            for i in range(1, 513, 32):
                host.accept_many(tuple(sample(j) for j in range(i, i + 32)))
            host.accept(sample(513))
            expected = host.snapshot()
        for options in ({}, {"store_factory": CheckpointJournal}):
            with Runtime(plugin(), self.path, **options) as app:
                self.assertEqual(app.snapshot(), expected)
                self.assertEqual(app.history(512)[0].events, (7, True))
                self.assertEqual(app.stats().startup_mode, "full_replay" if not options else "checkpoint")
                self.assertEqual(app.stats().startup_replay_rows, 513 if not options else 1)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            self.assertEqual(db.execute("SELECT n FROM anchor").fetchone(), (512,))
            db.execute("UPDATE log SET body=x'37' WHERE n=2")
        with self.assertRaisesRegex(FormatError, "checkpoint_checksum_mismatch"):
            Runtime(plugin(), self.path, store_factory=CheckpointJournal)

    def test_small_old_journal_fallback(self):
        with Runtime(plugin(), self.path) as old:
            old.accept(sample(1))
        with Runtime(plugin(), self.path, store_factory=CheckpointJournal) as app:
            self.assertEqual(app.accept(sample(2)).events, (7, True))


class LatestTests(TestCase):
    def test_expiry_while_pending_and_limits(self):
        with self.assertRaisesRegex(InvalidError, "invalid_config"):
            Latest(replace(CONFIG, source=replace(CONFIG.source, kind="preview")))
        ticks = iter((1, 2))
        channel = Latest(CONFIG, clock_ns=lambda: next(ticks))
        for seq in (-1, 2**63, True, None):
            with self.subTest(seq=seq), self.assertRaisesRegex(InvalidError, "invalid_sequence"):
                channel.offer(sample(seq), until_ns=2)
        self.assertEqual(channel.offer(sample(2**63 - 1), until_ns=2), "ready")
        self.assertIsNone(channel.take())
        self.assertIsNone(channel.take())

    def test_source_label_cannot_substitute_an_equality_hook(self):
        class Unknown:
            def __eq__(self, other):
                return True

        rt = Latest(CONFIG, clock_ns=lambda: 1)
        with self.assertRaises(InvalidError):
            rt.offer(replace(sample(1), source=Unknown()), until_ns=5)
        self.assertEqual(rt.offer(sample(1), until_ns=5), "ready")

    def test_unavailable_clock_revokes_the_whole_channel(self):
        times = iter([1])
        rt = Latest(CONFIG, clock_ns=lambda: next(times))
        rt.offer(sample(1), until_ns=7)
        with self.assertRaisesRegex(InvalidError, "monotonic_clock_failed"):
            rt.take()
        self.assertIsNone(rt.take())
        with self.assertRaises(ClosedError):
            rt.offer(sample(2), until_ns=8)

    def test_order_expiry_and_identity(self):
        now = [5]
        rt = Latest(CONFIG, clock_ns=lambda: now[0])
        self.assertEqual(rt.offer(sample(1), until_ns=10), "ready")
        first, _ = rt.take()
        self.assertIsNone(rt.take())
        self.assertEqual(rt.offer(sample(2), until_ns=10), "replaced")
        self.assertFalse(rt.claim(first))
        second, _ = rt.take()
        self.assertFalse(rt.claim(replace(second)))
        now[0] = 10
        self.assertFalse(rt.claim(second))
        self.assertEqual(rt.offer(sample(3), until_ns=10), "expired")
        self.assertEqual(rt.offer(sample(3), until_ns=99), "old")
        self.assertIsNone(rt.take())
        rt.offer(sample(4), until_ns=20)
        rt.invalidate()
        self.assertIsNone(rt.take())
        rt.close()
        with self.assertRaises(ClosedError):
            rt.offer(sample(5), until_ns=20)

    def test_invalid_update_consumes_sequence_but_preserves_pending_and_active(self):
        rt = Latest(CONFIG, clock_ns=lambda: 1)
        self.assertEqual(rt.offer(sample(1), until_ns=10), "ready")
        with self.assertRaisesRegex(InvalidError, "^invalid_snapshot$"):
            rt.offer(sample(2, b""), until_ns=10)
        self.assertEqual(rt.offer(sample(2), until_ns=10), "old")
        pending = rt.take()
        self.assertIsNotNone(pending)
        token, frame = pending
        self.assertEqual(frame, sample(1))
        with self.assertRaisesRegex(InvalidError, "^invalid_time$"):
            rt.offer(replace(sample(3), sampled_ms=0), until_ns=10)
        self.assertEqual(rt.offer(sample(3), until_ns=10), "old")
        self.assertTrue(rt.claim(token))

    def test_expired_update_revokes_old_frame(self):
        rt = Latest(CONFIG, clock_ns=lambda: 5)
        self.assertEqual(rt.offer(sample(1), until_ns=10), "ready")
        self.assertEqual(rt.offer(sample(2), until_ns=5), "expired")
        self.assertEqual(rt.offer(sample(2), until_ns=10), "old")
        self.assertIsNone(rt.take())

    def test_burst_and_single_claim(self):
        channel = Latest(CONFIG, clock_ns=lambda: 1)
        for i in range(10000):
            channel.offer(sample(i), until_ns=10)
        token, latest = channel.take()
        self.assertEqual(latest.sequence, 9999)
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(channel.claim, [token] * 128)), 1)

    def test_clock_reset_wrong_scope_and_stop(self):
        ticks = iter([3, 4, 1])
        channel = Latest(CONFIG, clock_ns=lambda: next(ticks))
        with self.assertRaises(InvalidError):
            channel.offer(replace(sample(1), source=replace(CONFIG.source, generation=7)), until_ns=10)
        channel.offer(sample(1), until_ns=10)
        token, _ = channel.take()
        with self.assertRaises(InvalidError):
            channel.claim(token)
        self.assertFalse(channel.claim(token))
        with self.assertRaises(ClosedError):
            channel.offer(sample(2), until_ns=10)
