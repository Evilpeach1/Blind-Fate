from dataclasses import dataclass, field
from decimal import Decimal
from unittest import TestCase

from blind_fate import Change, Decoded, InvalidError
from blind_fate.values import (
    ValueLimits,
    _failure,
    _Measurement,
    identical,
    immutable,
    record_fields,
)

from .support import Counter, new, sample


class Base:
    pass


@dataclass(frozen=True, slots=True)
class Hidden(Base):
    value: int


@dataclass(frozen=True)
class Loose:
    value: int


@dataclass(frozen=True, slots=True)
class Point:
    x: int
    y: int


def give(value):
    return lambda item: value


class Values(TestCase):
    def test_defensive_measurement_paths_and_non_init_fields(self):
        @dataclass(frozen=True, slots=True)
        class Later:
            value: int
            hidden: int = field(init=False, default=0)

        with self.assertRaisesRegex(InvalidError, "non_init_fields"):
            record_fields(Later, init=True)
        measure = _Measurement(None)
        measure.measure(((1,),))
        with self.assertRaisesRegex(InvalidError, "invalid_value_path"):
            measure.select(((1,),), 5)
        with self.assertRaisesRegex(InvalidError, "invalid_value_path"):
            measure.branch((), 1)
        usage = ValueLimits().measure_decoded(0)
        with self.assertRaisesRegex(InvalidError, "invalid_value_path"):
            _failure(usage, "decoded_nodes", 1)

    def test_hidden_fields_are_blocked(self):
        hidden = Hidden(1)
        vars(hidden)["image"] = bytearray(128)
        for value in (hidden, Loose(1), memoryview(b"raw"), b"pixels", ("ok", {}), [], object(), lambda: 0):
            with self.assertRaises(InvalidError):
                immutable(value)

    def test_size_limits(self):
        deep = ()
        for _ in range(17):
            deep = (deep,)
        for bad in (
            deep,
            ("x",) * 4096,
            ((1,) * 2020, (1,) * 2074),
            Decimal("NaN"),
            Decimal("Inf"),
            Decimal("9" * 80),
            Decimal("1e200"),
            2**128,
            "x" * 1025,
        ):
            with self.assertRaises(InvalidError):
                immutable(bad)
        immutable((2**128 - 1, True, False, None, Decimal("0.001"), Point(1, 2)))

    def test_same_shape_does_not_skip_validation_of_later_values(self):
        with self.assertRaises(InvalidError):
            immutable((Point(1, 2), Point(3, bytearray(10))))

    def test_type_sensitive_comparison(self):
        self.assertFalse(identical(1, True))
        self.assertFalse(identical((1,), (1, 2)))
        self.assertFalse(identical(Decimal("1.0"), Decimal("1.00")))
        self.assertFalse(identical(Point(2, 1), Point(2, True)))
        self.assertTrue(identical(Point(2, 1), Point(2, 1)))

    def test_unsafe_decoders_do_not_leak_results(self):
        for value in (
            None,
            Decoded({"list": []}),
            Decoded(1, ["ok"]),
            Decoded(1, ("bad note",)),
            Decoded(1, ("ok",) * 65),
            Decoded(b"RAW_BUFFER"),
        ):
            r = new(give(value)).accept(sample(1))
            self.assertEqual(r.notes, ("invalid_decoding",))
            self.assertIsNone(r.entry.decoded)

    def test_bad_transition_rolls_back(self):
        for change in (
            None,
            Change(True),
            Change(5, []),
            Change(5, (bytearray(2),)),
            Change(2, (), ("BAD",)),
        ):

            class Bad(Counter):
                def advance(self, state, previous, current, output=change):
                    return output

            r = new(rules=Bad()).accept(sample(1))
            self.assertEqual(
                (r.status, r.state, r.events, r.notes), ("failed", 0, (), ("invalid_transition",))
            )

    def test_bad_initial_state_cannot_start(self):
        class Bad(Counter):
            def initial(self):
                return []

        with self.assertRaises(InvalidError):
            new(rules=Bad())
