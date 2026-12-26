"""边界值计数，包括容器节点及直接标量。"""

from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate import Change, Gap, Session
from blind_fate.runtime import Codec, FormatError, VerifiedJournal
from blind_fate.validation import validate_result
from blind_fate.values import InvalidError, immutable

from .support import CONFIG, new, read, sample
from .test_values import Point


class Sizes:
    def initial(self):
        return ()

    def advance(self, state, previous, current):
        return Change((current.value,) * 2047, (True,) * current.value)


@dataclass(frozen=True, slots=True)
class Custom:
    value: int

    def __eq__(self, other):
        return True


class Budget(TestCase):
    def test_combined_limit_and_recovery(self):
        host = new(rules=Sizes())
        first = host.accept(sample(1, b"2047"))
        self.assertEqual(first.status, "accepted")
        second = host.accept(sample(2, b"2048"))
        self.assertEqual(second.notes, ("invalid_transition",))
        self.assertEqual((second.state, second.events), (first.state, ()))
        restored = Session.recover(CONFIG, read, Sizes(), (first, second), expected=host.snapshot())
        self.assertEqual(restored.snapshot(), host.snapshot())

    def test_readers_apply_same_limit(self):
        row = new(rules=Sizes()).accept(sample(1, b"2047"))
        validate_result(row, CONFIG, 1)
        with self.assertRaises(InvalidError):
            validate_result(replace(row, events=row.events + (1,)), CONFIG, 1)

    def test_initial_state_survives_gap(self):
        class Large(Sizes):
            def initial(self):
                return (1,) * 4095

        host = new(rules=Large())
        row = host.accept(Gap())
        self.assertEqual(
            Session.recover(CONFIG, read, Large(), (row,), expected=host.snapshot()).snapshot(),
            host.snapshot(),
        )

    def test_custom_equality_cannot_mask_changes(self):
        with self.assertRaises(InvalidError):
            immutable(Custom(1))
        with self.assertRaises(FormatError):
            Codec((Custom,))

    def test_revision_must_be_utf8(self):
        with (
            TemporaryDirectory() as folder,
            closing(VerifiedJournal(Path(folder) / "db", b"x")) as db,
            self.assertRaises(Exception) as caught,
        ):
            db.bind("\ud800")
        self.assertIs(type(caught.exception), FormatError)
        self.assertEqual(str(caught.exception), "invalid_replay_revision")

    def test_rules_protocol_stubs_are_not_implementations(self):
        from blind_fate import Rules

        class Incomplete(Rules):
            pass

        with self.assertRaises(TypeError):
            Rules()
        self.assertIsNone(Incomplete().initial())
        self.assertIsNone(Incomplete().advance(0, None, None))

    def test_nested_value_limits(self):
        for leaf in ((), 0, Point(1, 2)):
            n = 15 if type(leaf) is Point else 16
            tree = leaf
            for _ in range(n):
                tree = (tree,)
            immutable(tree)
            with self.assertRaises(InvalidError):
                immutable((tree,))

    def test_root_and_repeated_record_slots_count(self):
        x = Point(1, 2)
        immutable((x,) * 1365)
        with self.assertRaises(InvalidError):
            immutable((x,) * 1365 + (0,))

    def test_nested_bad_scalar(self):
        for bad in (2**129, "z" * 1025, bytearray(b"x"), float("nan")):
            with self.assertRaises(InvalidError):
                immutable((Point(1, bad),))
