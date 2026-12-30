from dataclasses import replace
from unittest import TestCase

from blind_fate import Change, Decoded, DivergedError, Gap, InvalidError, Session

from .support import CONFIG, Counter, new, read, sample


def generate():
    return [
        sample(0),
        sample(1),
        sample(1),
        sample(2, b"io"),
        sample(3, b"?"),
        sample(4, b"42"),
        Gap(),
        sample(5, b"43"),
        sample(6),
        sample(7),
        sample(11),
        sample(12),
        sample(13, b"stop"),
    ]


class Recovery(TestCase):
    def test_pending_result_must_match_input_and_admission(self):
        from blind_fate.validation import matches_snapshot

        old, tip = self.snapshots[1:3]
        first, second, duplicate = self.data[:3]
        self.assertFalse(matches_snapshot(old, sample(3), second, tip))
        self.assertFalse(matches_snapshot(old, sample(1), replace(second, state=True), tip))
        changed = replace(duplicate, state=4)
        self.assertFalse(matches_snapshot(tip, sample(1), changed, replace(self.snapshots[3], state=4)))
        forged = replace(duplicate, notes=("clock_reversed",))
        self.assertFalse(matches_snapshot(tip, sample(1), forged, self.snapshots[3]))
        forged = replace(
            duplicate, notes=("rule_rejected",), entry=replace(duplicate.entry, decoded=first.entry.decoded)
        )
        self.assertFalse(matches_snapshot(tip, sample(1), forged, self.snapshots[3]))

    def test_maximum_offset_cannot_produce_an_unrecoverable_result(self):
        tip = replace(self.snapshots[1], offset=2**63 - 1)
        s = Session.resume(CONFIG, read, Counter(), (), base=tip, expected=tip)
        for item in (Gap(), sample(4)):
            with self.subTest(item=item), self.assertRaisesRegex(InvalidError, "^offset_exhausted$"):
                s.accept(item)
            self.assertEqual(s.snapshot(), tip)

    def setUp(self):
        s = new()
        self.snapshots = [s.snapshot()]
        self.data = []
        for x in generate():
            self.data.append(s.accept(x))
            self.snapshots.append(s.snapshot())

    def restart(self, rows, expected=None, rules=None):
        return Session.recover(
            CONFIG,
            read,
            rules or Counter(),
            iter(rows),
            expected=self.snapshots[len(rows)]
            if expected is None
            else replace(self.snapshots[-1], offset=expected),
        )

    def test_all_cut_points_and_exact_next_step(self):
        for n in range(len(self.data) + 1):
            with self.subTest(cut=n):
                restarted = self.restart(self.data[:n])
                self.assertEqual([restarted.accept(x) for x in generate()[n:]], self.data[n:])
                self.assertEqual(restarted.accept(sample(14)).events, (7, False))

    def test_truncated_history_is_identified_before_checkpoint_comparison(self):
        with self.assertRaisesRegex(DivergedError, "incomplete_history"):
            self.restart(self.data[:-1], len(self.data))

    def test_recovery_has_no_input_calls(self):
        calls = []

        def spy(x):
            calls.append(x)
            return read(x)

        s = Session.recover(CONFIG, spy, Counter(), self.data, expected=self.snapshots[-1])
        self.assertEqual(calls, [])
        self.assertEqual(s.accept(sample(13)).notes, ("old_sequence",))
        self.assertEqual(calls, [])
        self.assertEqual(s.accept(sample(14)).state, 7)
        self.assertEqual(len(calls), 1)

    def test_detached_revision_scope_and_order(self):
        for config in (
            replace(CONFIG, revision="counter.v2"),
            replace(CONFIG, source=replace(CONFIG.source, generation=9)),
        ):
            with self.assertRaises(DivergedError):
                Session.recover(config, read, Counter(), self.data, expected=self.snapshots[-1])
        for rows in (self.data[::-1], self.data[:1] + self.data, self.data[1:], self.data[:-1]):
            with self.assertRaises(DivergedError):
                self.restart(rows, len(self.data))
        for expected in (0, -1, True, 1):
            with self.assertRaises(DivergedError):
                self.restart(self.data, expected)

    def test_each_bad_record_blocks_recovery(self):
        first = self.data[0]
        e = first.entry
        for bad in (
            None,
            replace(first, state=True),
            replace(first, events=(7, 0)),
            replace(first, notes=("a",)),
            replace(first, status="failed"),
            replace(first, entry=replace(e, decoded=None)),
            replace(first, entry=replace(e, decoded=Decoded([1]))),
            replace(first, entry=replace(e, fault="ghost")),
            replace(first, entry=replace(e, header=replace(e.header, sequence=True))),
            replace(first, entry=replace(e, offset=True)),
        ):
            with self.subTest(record=bad), self.assertRaisesRegex(DivergedError, "mismatch_at_1"):
                self.restart([bad])
        dup = self.data[2]
        with self.assertRaisesRegex(DivergedError, "mismatch_at_3"):
            self.restart(self.data[:2] + [replace(dup, entry=replace(dup.entry, decoded=Decoded(2)))])

    def test_old_sequence_requires_a_preceding_sequence(self):
        row = self.data[2]
        forged = replace(row, entry=replace(row.entry, header=replace(row.entry.header, sequence=10)))
        with self.assertRaisesRegex(DivergedError, "mismatch_at_3"):
            self.restart([*self.data[:2], forged])

    def test_replay_preserves_clock_rejection_and_preview(self):
        session = new()
        rows = [
            session.accept(sample(2)),
            session.accept(replace(sample(3), sampled_ms=1)),
            session.accept(replace(sample(3), sampled_ms=None)),
            session.accept(replace(sample(4), sequence=None)),
        ]
        self.assertEqual(
            [row.notes for row in rows[1:]],
            [("clock_reversed",), ("old_sequence",), ("sequence_required",)],
        )
        expected = session.snapshot()
        restored = Session.recover(CONFIG, read, Counter(), rows, expected=expected)
        self.assertEqual(restored.snapshot(), expected)
        config = replace(CONFIG, source=replace(CONFIG.source, kind="preview"))
        preview = Session(config, read, Counter())
        row = preview.accept(replace(sample(1), source=config.source))
        self.assertEqual(row.status, "preview")
        saved = preview.snapshot()
        restored = Session.recover(config, read, Counter(), [row], expected=saved)
        self.assertEqual(restored.snapshot(), saved)

    def test_nondeterministic_rules(self):
        class Changed(Counter):
            def advance(self, state, previous, current):
                return Change(state + 1)

        with self.assertRaisesRegex(DivergedError, "mismatch_at_1"):
            self.restart(self.data, rules=Changed())

    def test_read_errors_surface_without_partial_return(self):
        def interrupted():
            yield self.data[0]
            raise OSError("config ended")

        with self.assertRaises(OSError):
            self.restart(interrupted(), 2)

    def test_recovered_instance_does_not_hold_history(self):
        original = list(self.data)
        s = self.restart(original)
        original.clear()
        self.assertEqual(s.snapshot().offset, len(self.data))
