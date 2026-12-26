import weakref
from dataclasses import replace
from unittest import TestCase

from blind_fate import Decoded, DivergedError, Gap, InvalidError, Session

from .support import CONFIG, Counter, Edge, new, read, sample


class Review(TestCase):
    def test_same_source_event_is_stable_across_retries(self):
        a, b = new(), new()
        first = a.accept(sample(31))
        before = b.accept(Gap())
        second = b.accept(sample(31))
        self.assertEqual(first.messages(), second.messages())
        self.assertEqual(before.messages(), ())
        other = new().accept(sample(91))
        self.assertNotEqual(first.messages()[0][0], other.messages()[0][0])
        with self.assertRaises(InvalidError):
            replace(before, events=(1,)).messages()

    def test_changed_predecessor_cannot_change_next_step(self):
        def decode(x):
            return Decoded(x.content == b"1")

        s = Session(CONFIG, decode, Edge())
        row = s.accept(sample(1, b"1"))
        altered = replace(row, entry=replace(row.entry, decoded=Decoded(False)))
        with self.assertRaisesRegex(DivergedError, "checkpoint_mismatch"):
            Session.recover(CONFIG, decode, Edge(), [altered], expected=s.snapshot())

    def test_closed_checkpoint_cannot_reopen(self):
        s = new()
        rows = [s.accept(sample(1))]
        with self.assertRaisesRegex(DivergedError, "invalid_checkpoint"):
            Session.recover(CONFIG, read, Counter(), rows, expected=s.close())

    def test_close_releases_plugin_instances(self):
        class Reader:
            def __call__(self, item):
                return read(item)

        decoder, rules = Reader(), Counter()
        refs = weakref.ref(decoder), weakref.ref(rules)
        s = new(decoder, rules)
        del decoder, rules
        s.accept(sample(1))
        self.assertTrue(all(r() is not None for r in refs))
        self.assertIsNone(s.close().previous)
        self.assertTrue(all(r() is None for r in refs))

    def test_recover_requires_original_scope(self):
        s = new()
        row = s.accept(sample(1))
        unexpected = replace(row, entry=replace(row.entry, config=replace(CONFIG, revision="counter.v2")))
        with self.assertRaisesRegex(DivergedError, "mismatch_at_1"):
            Session.recover(CONFIG, read, Counter(), [unexpected], expected=s.snapshot())

    def test_visibility_of_scope_does_not_open_a_device(self):
        class Eavesdrop(Counter):
            def advance(self, state, previous, current):
                if hasattr(current, "content") or hasattr(current, "session") or hasattr(current, "send"):
                    raise RuntimeError("privilege leak")
                return super().advance(state, previous, current)

        self.assertEqual(new(rules=Eavesdrop()).accept(sample(1)).status, "accepted")
