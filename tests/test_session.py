import sys
import weakref
from dataclasses import FrozenInstanceError, replace
from unittest import TestCase

from blind_fate import (
    BusyError,
    Change,
    ClosedError,
    Decoded,
    EventId,
    Gap,
    InvalidError,
    Sample,
    Session,
    SessionConfig,
    Source,
)

from .support import CONFIG, SOURCE, Counter, Edge, Latch, new, read, sample


class SessionTests(TestCase):
    def test_source_identity(self):
        for kw in (
            dict(run=""),
            dict(scope=1),
            dict(name=" " * 2),
            dict(generation=True),
            dict(generation=-1),
            dict(generation=2**63),
            dict(kind="device"),
            dict(name="a" * 129),
        ):
            with self.subTest(kw=kw), self.assertRaises(InvalidError):
                replace(SOURCE, **kw)
        for rev in ("", "V 1", "v" * 65):
            with self.assertRaises(InvalidError):
                SessionConfig(SOURCE, rev)
        with self.assertRaises(InvalidError):
            Session(None, read, Counter())
        with self.assertRaises(InvalidError):
            Gap("fatal input")

    def test_equal_clock_is_allowed(self):
        s = new()
        a = s.accept(sample(1))
        b = s.accept(replace(sample(2), sampled_ms=1))
        self.assertEqual(a.events, (7, False))
        self.assertEqual(b.events, (7, True))
        self.assertEqual(b.messages(), ((EventId(CONFIG, 2, 0), 7), (EventId(CONFIG, 2, 1), True)))
        self.assertEqual(s.snapshot().highest_sequence, 2)
        self.assertEqual(s.snapshot().highest_ms, 1)
        with self.assertRaises(FrozenInstanceError):
            a.state = 5

    def test_strict_order_with_rejected_clock(self):
        s = new()
        s.accept(sample(10))
        for n, ms, reason in [
            (11, 2, "clock_reversed"),
            (11, 20, "old_sequence"),
            (12, None, "clock_required"),
            (12, 20, "old_sequence"),
            (13, True, "clock_required"),
            (13, 10, "old_sequence"),
        ]:
            r = s.accept(Sample(SOURCE, n, ms, b"1"))
            self.assertEqual((r.notes, r.state, r.events), ((reason,), 1, ()))
        self.assertEqual(s.snapshot().highest_sequence, 13)
        self.assertEqual(s.snapshot().highest_ms, 10)
        self.assertEqual(s.accept(sample(14)).events, (7, False))

    def test_sequence_is_never_inferred(self):
        s = new()
        for n in (True, None, -1, 1.2, 2**63, "17"):
            self.assertEqual(s.accept(Sample(SOURCE, n, 1, b"7")).notes, ("sequence_required",))
        self.assertIsNone(s.snapshot().highest_sequence)
        self.assertEqual(s.accept(sample(0)).events, (7, False))

    def test_foreign_readers_never_run(self):
        calls = []

        def decode(item):
            calls.append(item.sequence)
            return read(item)

        s = new(decode)
        s.accept(sample(1))
        for kv in (
            dict(run="2"),
            dict(scope="2"),
            dict(generation=2),
            dict(kind="recording"),
            dict(name="2"),
        ):
            alt = replace(SOURCE, **kv)
            r = s.accept(Sample(alt, 99999, 99999, b"io"))
            self.assertEqual((r.entry.header.source, r.notes), (alt, ("foreign_source",)))
        self.assertEqual(s.accept(sample(2)).events, (7, False))
        self.assertEqual(calls, [1, 2])

    def test_jumps_gaps_and_duplicates_break_adjacency(self):
        s = new()
        s.accept(sample(0))
        jumped = s.accept(sample(3))
        self.assertEqual((jumped.events, jumped.notes), ((7, False), ("sequence_gap",)))
        self.assertEqual(s.accept(sample(3)).status, "rejected")
        self.assertEqual(s.accept(sample(4)).events, (7, False))
        self.assertEqual(s.accept(Gap()).status, "gap")
        self.assertEqual(s.accept(sample(5)).events, (7, False))

    def test_invalid_input_never_creates_a_gap(self):
        s = new()
        before = s.snapshot()
        for item in (None, 1, {}, {"a": 1}, "x", object(), Sample(None, 1, 1, b"x")):
            with self.subTest(item=item):
                with self.assertRaisesRegex(InvalidError, "^invalid_input$"):
                    s.accept(item)
                self.assertEqual(s.snapshot(), before)
        first = s.accept(sample(1))
        with self.assertRaisesRegex(InvalidError, "^invalid_input$"):
            s.accept(None)
        second = s.accept(sample(2))
        self.assertEqual((second.entry.offset, second.events), (2, (7, True)))
        gap = s.accept(Gap("invalid_input"))
        self.assertEqual((gap.status, gap.notes), ("gap", ("invalid_input",)))
        saved = s.snapshot()
        restored = Session.recover(CONFIG, read, Counter(), (first, second, gap), expected=saved)
        self.assertEqual(restored.snapshot(), saved)

    def test_sequence_gap_counts_towards_note_limit(self):
        class Notes(Counter):
            def advance(self, state, previous, current):
                return Change(state + 1, ("updated",), ("a",) * current.value)

        s = new(rules=Notes())
        first = s.accept(sample(1, b"64"))
        self.assertEqual((first.status, first.notes), ("accepted", ("a",) * 64))
        jumped = s.accept(sample(3, b"63"))
        self.assertEqual((jumped.status, jumped.notes), ("accepted", ("sequence_gap",) + ("a",) * 63))
        overflow = s.accept(sample(5, b"64"))
        self.assertEqual((overflow.status, overflow.notes), ("failed", ("invalid_transition",)))
        self.assertEqual((overflow.state, overflow.events), (2, ()))
        saved = s.snapshot()
        self.assertEqual((saved.state, saved.highest_sequence, saved.previous), (2, 5, None))
        rows = (first, jumped, overflow)
        self.assertEqual(Session.recover(CONFIG, read, Notes(), rows, expected=saved).snapshot(), saved)

    def test_preview_is_not_evidence(self):
        source = replace(SOURCE, kind="preview")
        s = Session(SessionConfig(source, "v1"), read, Counter())
        for n in (1, 1, None):
            r = s.accept(Sample(source, n, None, b"9"))
            self.assertEqual((r.status, r.state, r.events, r.entry.decoded.value), ("preview", 0, (), 9))
        self.assertIsNone(s.snapshot().highest_sequence)

    def test_faults_consume_sequence_and_preserve_state(self):
        s = new()
        for i, (data, status, note) in enumerate(
            (
                (b"", "rejected", "invalid_payload"),
                (bytearray(3), "rejected", "invalid_payload"),
                (b"stop", "rejected", "decoder_rejected"),
                (b"io", "failed", "decoder_failed"),
                (b"?", "rejected", "no_observation"),
                (b"42", "rejected", "rule_rejected"),
                (b"43", "failed", "rule_failed"),
            )
        ):
            n = i * 2 + 1
            r = s.accept(sample(n, data))
            self.assertEqual((r.state, r.events, r.status, r.notes), (i, (), status, (note,)))
            self.assertNotIn("SECRET", repr(r))
            self.assertEqual(s.accept(sample(n)).notes, ("old_sequence",))
            self.assertEqual(s.accept(sample(n + 1)).events, (7, False))

    def test_busy_is_not_a_lost_input(self):
        def decode(item):
            for op in (lambda: s.accept(sample(8)), s.snapshot, s.close):
                with self.assertRaises(BusyError):
                    op()
            return read(item)

        s = new(decode)
        self.assertEqual(s.accept(sample(1)).entry.offset, 1)
        self.assertEqual(s.accept(sample(2)).events, (7, True))
        self.assertEqual(s.close(), s.close())
        self.assertTrue(s.snapshot().stopped)
        with self.assertRaises(ClosedError):
            s.accept(sample(3))

    def test_swap_domain_without_changing_runtime(self):
        config = SessionConfig(Source("r", "switch", 0, "relay", "recording"), "relay.v1")
        s = Session(config, lambda i: Decoded(i.content == b"1"), Edge())
        actual = [
            s.accept(Sample(config.source, i, i, data)).events
            for i, data in enumerate((b"1", b"1", b"1", b"0", b"0"))
        ]
        self.assertEqual(actual, [(), ("on",), (), (), ("off",)])
        self.assertEqual(s.close().state, Latch(False, 2))

    def test_no_retained_sample_or_pixels(self):
        raw = b"PRIVATE_PIXELS" * 30000
        s = new(lambda item: Decoded(len(item.content)))
        refs = sys.getrefcount(raw)
        x = sample(1, raw)
        ref = weakref.ref(x)
        result = s.accept(x)
        self.assertNotIn("PRIVATE", repr(x) + repr(result) + repr(s.snapshot()))
        del x
        self.assertIsNone(ref())
        self.assertEqual(sys.getrefcount(raw), refs)

    def test_sample_size_boundary(self):
        s = new(lambda item: Decoded(1))
        self.assertEqual(s.accept(sample(1, bytes(64 * 1024**2))).status, "accepted")
        self.assertEqual(s.accept(sample(2, bytes(64 * 1024**2 + 1))).notes, ("invalid_payload",))

    def test_core_does_not_call_result_consumers(self):
        s = new()
        result = s.accept(sample(1))
        with self.assertRaises(RuntimeError):
            for _ in result.messages():
                raise RuntimeError("consumer_crash")
        self.assertEqual(s.accept(sample(2)).state, 2)
