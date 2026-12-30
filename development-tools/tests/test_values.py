from dataclasses import dataclass, field
from decimal import Decimal
from inspect import signature
from unittest import TestCase

from blind_fate import Change, Decoded, InvalidError
from blind_fate.runtime import Codec, FormatError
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
    def test_generated_and_user_equality_in_dynamic_modules_are_distinct(self):
        namespace = {"dataclass": dataclass}
        exec(
            """
@dataclass(frozen=True, slots=True)
class Generated:
    value: int

@dataclass(frozen=True, slots=True)
class Custom:
    value: int
    def __eq__(self, other):
        return True

@dataclass(frozen=True, slots=True)
class Disabled:
    value: int
    __eq__ = None

class Comparison:
    __code__ = 1
    def __call__(self, other):
        return True

@dataclass(frozen=True, slots=True)
class CallableEquality:
    value: int
    __eq__ = Comparison()
""",
            namespace,
        )
        self.assertEqual(record_fields(namespace["Generated"]), ("value",))
        for name in ("Custom", "Disabled", "CallableEquality"):
            with self.subTest(name=name):
                cls = namespace[name]
                with self.assertRaisesRegex(InvalidError, "custom_equality"):
                    immutable(cls(1))
                with self.assertRaisesRegex(FormatError, "invalid_record"):
                    Codec((cls,))

    def test_slot_documentation_preserves_declared_order_and_bytes(self):
        options = {"doc": "Count in units"} if "doc" in signature(field).parameters else {}

        @dataclass(frozen=True, slots=True)
        class Reading:
            count: int = field(**options)
            code: str

        value = Reading(2, "m")
        immutable(value)
        self.assertEqual(record_fields(Reading, init=True), ("count", "code"))
        codec = Codec((Reading,))
        data = b'["record.Reading",{"count":2,"code":"m"}]'
        self.assertEqual(codec.encode(value), data)
        self.assertEqual(codec.decode(data, Reading), value)

    def test_hidden_storage_survives_forged_slot_declarations(self):
        for slots in (
            ("value", "hidden"),
            {"value": "count", "hidden": None},
            ("value", "value"),
            ("value", "__dict__"),
            ("value", "__weakref__"),
        ):
            with self.subTest(slots=slots):

                @dataclass(frozen=True)
                class Extra:
                    __slots__ = slots
                    value: int

                with self.assertRaisesRegex(InvalidError, "hidden_storage"):
                    record_fields(Extra)
                Extra.__slots__ = ("value",)
                with self.assertRaisesRegex(InvalidError, "hidden_storage"):
                    record_fields(Extra)

    def test_record_slots_match_the_field_descriptors(self):
        @dataclass(frozen=True)
        class Documented:
            __slots__ = {"z": "last", "a": None}
            z: int
            a: int

        self.assertEqual(record_fields(Documented), ("z", "a"))
        for slots in (("a", "z"), {"a": None, "z": "last"}, ["z", "a"]):
            Documented.__slots__ = slots
            with self.assertRaisesRegex(InvalidError, "hidden_storage"):
                record_fields(Documented)
        Documented.__slots__ = ("z", "a")
        for descriptor in (Documented.a, Point.x, 0):
            Documented.z = descriptor
            with self.assertRaisesRegex(InvalidError, "hidden_storage"):
                record_fields(Documented)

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
