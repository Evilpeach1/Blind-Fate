"""边界值计数，包括容器节点及直接标量。"""

from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from blind_fate import (
    Change,
    Decoded,
    DivergedError,
    Gap,
    LimitViolation,
    Session,
    ValueLimitError,
    ValueLimits,
)
from blind_fate.runtime import Codec, FormatError, Limits, VerifiedJournal
from blind_fate.validation import validate_result
from blind_fate.values import InvalidError, immutable

from .support import CONFIG, new, read, sample
from .test_values import Point


def vector(item):
    return Decoded((0,) * int(item.content))


def nested(item):
    value = 1
    for _ in range(int(item.content)):
        value = (value,)
    return Decoded(value)


class Count:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(len(current.value))


class Growing:
    def initial(self):
        return (0, 0, 0)

    def advance(self, state, previous, current):
        return Change((1, 2), (Point(1, 2),) * current.value)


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
    def test_decoded_default_is_65536_including_root(self):
        host = new(vector, Count())
        for i, count in enumerate((4096, 65535), 1):
            row = host.accept(sample(i, str(count).encode()))
            self.assertEqual((row.status, row.state), ("accepted", count))
        rejected = host.accept(sample(3, b"65536"))
        self.assertEqual(rejected.notes, ("invalid_decoding",))
        self.assertEqual(host.limit_violations()[0].actual, 65537)

    def test_measure_before_acceptance_and_for_a_saved_decoded_value(self):
        limits = ValueLimits(decoded_nodes=6, max_depth=2)
        value = (Point(1, 2), False)
        usage = limits.measure_decoded(value)
        self.assertEqual((usage.nodes, usage.limit, usage.remaining_nodes), (5, 6, 1))
        self.assertEqual((usage.depth, usage.max_depth, usage.deepest_path), (2, 2, "Decoded.value[0].x"))
        self.assertIsNone(usage.node_overflow_path)
        self.assertIsNone(usage.depth_overflow_path)
        row = new(vector, Count()).accept(sample(1, b"6"))
        actual = limits.measure_decoded(row.entry.decoded.value)
        self.assertEqual(
            (actual.nodes, actual.remaining_nodes, actual.node_overflow_path), (7, 0, "Decoded.value[5]")
        )
        self.assertEqual(limits.measure_decoded(None).deepest_path, "Decoded.value")

    def test_measure_initial_and_change_separately_with_shared_roots(self):
        limits = ValueLimits(initial_nodes=5, state_nodes=4, events_nodes=3, change_nodes=6, max_depth=1)
        shared = (Point(1, 2),)
        initial = limits.measure_initial(shared)
        self.assertEqual((initial.nodes, initial.remaining_nodes), (4, 1))
        self.assertEqual(initial.depth_overflow_path, "initial[0].x")
        change = limits.measure_change(shared, shared)
        self.assertEqual((change.state.nodes, change.events.nodes, change.total.nodes), (4, 4, 8))
        self.assertEqual((change.state.limit, change.events.limit, change.total.limit), (4, 3, 6))
        self.assertEqual(change.events.node_overflow_path, "Change.events[0].y")
        self.assertEqual(change.total.node_overflow_path, "Change.events[0].x")
        self.assertEqual(change.total.deepest_path, "Change.state[0].x")
        with self.assertRaises(InvalidError):
            limits.measure_change(0, [])

    def test_limits_require_real_integers_with_room_for_roots(self):
        for name in ("decoded_nodes", "initial_nodes", "state_nodes", "events_nodes", "change_nodes"):
            for bad in (True, None, -1, 0, 1.0, 2**63):
                with self.subTest(name=name, bad=bad), self.assertRaises(InvalidError):
                    ValueLimits(**{name: bad})
        for depth in (-1, False, 1.0, 129):
            with self.assertRaises(InvalidError):
                ValueLimits(max_depth=depth)
        with self.assertRaises(InvalidError):
            ValueLimits(change_nodes=1)
        with self.assertRaises(InvalidError):
            Session(CONFIG, read, Sizes(), limits=None)
        with self.assertRaises(InvalidError):
            Limits(values=0)

    def test_initial_state_limit_is_independent_of_changes(self):
        limits = ValueLimits(initial_nodes=3, state_nodes=3)
        with self.assertRaises(ValueLimitError) as caught:
            Session(CONFIG, read, Growing(), limits=limits)
        self.assertEqual(caught.exception.violation, LimitViolation(0, "initial_nodes", 4, 3, "initial[2]"))
        limits = replace(limits, initial_nodes=4, change_nodes=4)
        host = Session(CONFIG, read, Growing(), limits=limits)
        rows = (host.accept(Gap()), host.accept(Gap()), host.accept(sample(1, b"0")))
        self.assertEqual([row.status for row in rows], ["gap", "gap", "accepted"])
        end = host.snapshot()
        restored = Session.recover(CONFIG, read, Growing(), rows, expected=end, limits=limits)
        self.assertEqual(restored.snapshot(), end)
        self.assertEqual(
            Session.resume(CONFIG, read, Growing(), (), base=end, expected=end, limits=limits).snapshot(),
            end,
        )

    def test_change_limits_are_independent_and_inclusive(self):
        exact = ValueLimits(state_nodes=3, events_nodes=7, change_nodes=10)
        item = sample(1, b"2")
        row = Session(CONFIG, read, Growing(), limits=exact).accept(item)
        self.assertEqual(row.status, "accepted")
        validate_result(row, CONFIG, 1, limits=exact)
        for field, limit, actual, path in (
            ("state_nodes", 2, 3, "Change.state[1]"),
            ("events_nodes", 6, 7, "Change.events[1].y"),
            ("change_nodes", 9, 10, "Change.events[1].y"),
            ("change_nodes", 3, 10, "Change.events"),
            ("change_nodes", 2, 10, "Change.state[1]"),
        ):
            limits = replace(exact, **{field: limit})
            host = Session(CONFIG, read, Growing(), limits=limits)
            failed = host.accept(item)
            self.assertEqual((failed.status, failed.state, failed.events), ("failed", (0, 0, 0), ()))
            expected = LimitViolation(1, field, actual, limit, path)
            self.assertEqual(host.limit_violations(), (expected,))
            with self.assertRaises(ValueLimitError) as caught:
                validate_result(row, CONFIG, 1, limits=limits)
            self.assertEqual(caught.exception.violation, expected)

    def test_zero_depth_and_deepest_change_path(self):
        limits = ValueLimits(max_depth=0)
        host = Session(CONFIG, read, Growing(), limits=replace(limits, max_depth=1))
        host.accept(sample(1, b"1"))
        self.assertEqual(
            host.limit_violations(),
            (LimitViolation(1, "max_depth", 2, 1, "Change.events[0].x", "Change.events[0].x"),),
        )
        host = Session(CONFIG, vector, Count(), limits=limits)
        self.assertEqual(host.accept(sample(1, b"0")).status, "accepted")
        self.assertEqual(host.accept(sample(2, b"1")).status, "rejected")
        self.assertEqual(host.limit_violations()[0].path, "Decoded.value[0]")

    def test_deep_overflow_shared_reference_and_cycle(self):
        host = new(nested, Count())
        host.accept(sample(1, b"1500"))
        self.assertEqual(host.limit_violations()[0].path, "Decoded.value" + "[0]" * 17)
        self.assertEqual(host.limit_violations()[0].deepest_path, "Decoded.value" + "[0]" * 1500)
        tree = 1
        for _ in range(40):
            tree = (tree, tree)
        with self.assertRaises(ValueLimitError) as caught:
            immutable(tree, depth=40)
        self.assertEqual(caught.exception.violation.actual, 2**41 - 1)
        cycle = Point(0, 1)
        object.__setattr__(cycle, "x", cycle)
        with self.assertRaisesRegex(InvalidError, "cyclic_value"):
            immutable(cycle)

    def test_replay_and_predecessor_enforce_custom_budget(self):
        host = new(vector, Count())
        row = host.accept(sample(1, b"6"))
        end = host.snapshot()
        limits = ValueLimits(decoded_nodes=5)
        with self.assertRaisesRegex(DivergedError, r"mismatch_at_1 .*decoded_nodes actual=7 limit=5"):
            Session.recover(CONFIG, vector, Count(), (row,), expected=end, limits=limits)
        with self.assertRaisesRegex(ValueLimitError, r"Snapshot.previous.value\[4\]"):
            Session.resume(CONFIG, vector, Count(), (), base=end, expected=end, limits=limits)

    def test_replay_reports_changed_rules_exceeding_limits(self):
        class More(Growing):
            def advance(self, state, previous, current):
                return Change((1, 2, 3))

        limits = ValueLimits(state_nodes=3)
        host = Session(CONFIG, read, Growing(), limits=limits)
        row = host.accept(sample(1))
        with self.assertRaisesRegex(DivergedError, "state_nodes actual=4 limit=3"):
            Session.recover(CONFIG, read, More(), (row,), expected=host.snapshot(), limits=limits)

    def test_decoded_nodes_report_full_size_and_first_excess(self):
        item = Point(1, (2, 3))

        def decode(_):
            return Decoded((item, item))

        limits = ValueLimits(decoded_nodes=4)
        host = Session(CONFIG, decode, Sizes(), limits=limits)
        row = host.accept(sample(1))
        self.assertEqual(
            (row.status, row.notes, row.entry.decoded), ("rejected", ("invalid_decoding",), None)
        )
        self.assertEqual(
            host.limit_violations(),
            (LimitViolation(1, "decoded_nodes", 11, 4, "Decoded.value[0].y[0]"),),
        )
        host.accept(Gap())
        self.assertEqual(host.limit_violations(), ())

    def test_default_combined_limit_reports_first_excess(self):
        host = new(rules=Sizes())
        host.accept(sample(1, b"2052"))
        self.assertEqual(
            host.limit_violations(),
            (LimitViolation(1, "change_nodes", 4101, 4096, "Change.events[2047]"),),
        )

    def test_depth_reports_deepest_branch(self):
        def decode(item):
            return Decoded(((1,), Point(2, ((3,),))))

        host = Session(CONFIG, decode, Sizes(), limits=ValueLimits(max_depth=1))
        host.accept(sample(1))
        self.assertEqual(
            host.limit_violations(),
            (LimitViolation(1, "max_depth", 4, 1, "Decoded.value[0][0]", "Decoded.value[1].y[0][0]"),),
        )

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
