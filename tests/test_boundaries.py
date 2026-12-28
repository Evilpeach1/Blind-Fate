import sys
import weakref
from dataclasses import dataclass, make_dataclass, replace
from functools import partial, partialmethod, wraps
from typing import TYPE_CHECKING
from unittest import TestCase

from blind_fate import Decoded, DivergedError, Gap, InvalidError, Session

from .support import CONFIG, Counter, Edge, new, read, sample

if TYPE_CHECKING or sys.version_info < (3, 14):
    from numbers import Integral

    from blind_fate import Sample


class Review(TestCase):
    def test_invalid_rule_descriptors_fail_during_validation(self):
        class Broken(Counter):
            @property
            def advance(self):
                raise RuntimeError("private detail")

        with self.assertRaisesRegex(InvalidError, "^plugin_signature$"):
            Session.validate_plugins(read, Broken())

    def test_partial_callables_must_be_synchronous_before_admission(self):
        class Deferred:
            async def __call__(self, option, item):
                return read(item)

        class Sequence:
            def __call__(self, option, item):
                yield read(item)

        class Read:
            def __call__(self, option, item):
                return read(item)

        for callback in (Deferred(), Sequence()):
            with (
                self.subTest(callback=callback),
                self.assertRaisesRegex(InvalidError, "synchronous_value_required"),
            ):
                new(partial(callback, True))
        self.assertEqual(new(partial(Read(), True)).accept(sample(1)), new().accept(sample(1)))

    def test_partial_methods_are_checked_before_binding(self):
        class Deferred:
            async def __call__(self, instance, option, *args):
                raise AssertionError("validation must not invoke the callback")

            def __get__(self, instance, owner):
                return lambda *args: self(instance, *args)

        class Binding:
            def __get__(self, instance, owner):
                async def delayed(option, state, previous, current):
                    raise AssertionError("validation must not invoke the callback")

                return delayed

        class Rules(Counter):
            advance = partialmethod(Deferred(), 1)

        class Bound(Counter):
            advance = partialmethod(Binding(), 1)

        class Decoder:
            __call__ = partialmethod(Deferred(), 1)

        for decoder, rules in ((read, Rules()), (read, Bound()), (Decoder(), Counter())):
            with (
                self.subTest(rules=rules),
                self.assertRaisesRegex(InvalidError, "synchronous_value_required"),
            ):
                Session.validate_plugins(decoder, rules)

    def test_bound_callbacks_cannot_hide_a_deferred_call(self):
        class Deferred:
            async def __call__(self, receiver, *args):
                raise AssertionError("validation must not run callbacks")

        class Delayed(partial):
            async def __call__(self, item):
                raise AssertionError("validation must not run callbacks")

        class Decoder:
            delayed = partialmethod(Deferred(), 1)
            immediate = partialmethod(lambda self, option, item: read(item), 1)

        class Rules(Counter):
            advance = classmethod(Deferred())

        for decoder, rules in ((Decoder().delayed, Counter()), (Delayed(read), Counter()), (read, Rules())):
            with (
                self.subTest(decoder=decoder, rules=rules),
                self.assertRaisesRegex(InvalidError, "synchronous_value_required"),
            ):
                Session.validate_plugins(decoder, rules)
        self.assertEqual(new(Decoder().immediate).accept(sample(1)), new().accept(sample(1)))

    def test_wrapped_record_checks_must_finish_before_decoding(self):
        from blind_fate.runtime import Codec, FormatError

        class Deferred:
            async def __call__(self, cls):
                raise AssertionError("registration must not run checks")

        async def validate(record):
            raise ValueError("invalid observation")

        @wraps(validate)
        def forwarding(record):
            return validate(record)

        for callback in (classmethod(Deferred()), forwarding):
            record = make_dataclass(
                "Reading", [("value", int)], frozen=True, slots=True, namespace={"__post_init__": callback}
            )
            with self.subTest(callback=callback), self.assertRaisesRegex(FormatError, "invalid_record"):
                Codec((record,))

    def test_partial_record_checks_cannot_silently_skip_validation(self):
        from blind_fate.runtime import Codec, FormatError

        async def deferred(record, minimum):
            raise AssertionError("registration must not construct records")

        class Deferred:
            async def __call__(self, record, minimum):
                raise AssertionError("registration must not construct records")

            def __get__(self, instance, owner):
                return lambda *args: self(instance, *args)

        def check(record, minimum):
            if record.value < minimum:
                raise ValueError("below minimum")

        for callback in (deferred, Deferred(), check):
            record = make_dataclass(
                "Reading",
                [("value", int)],
                frozen=True,
                slots=True,
                namespace={"__post_init__": partialmethod(callback, 0)},
            )
            if callback is not check:
                with self.subTest(callback=callback), self.assertRaisesRegex(FormatError, "invalid_record"):
                    Codec((record,))
                continue
            codec = Codec((record,))
            self.assertEqual(codec.decode(codec.encode(record(1)), record), record(1))
            with self.assertRaisesRegex(FormatError, "invalid_record"):
                codec.decode(b'["record.Reading",{"value":-1}]', record)

    def test_record_construction_must_complete_synchronously(self):
        from blind_fate.runtime import Codec, FormatError

        async def deferred(self, *args, **kwargs):
            raise AssertionError("must reject before decoding")

        def sequence(self, *args, **kwargs):
            yield self

        for name in ("__new__", "__init__", "__post_init__"):
            for callback in (deferred, sequence):
                cls = make_dataclass(
                    "Reading", [("value", int)], namespace={name: callback}, frozen=True, slots=True
                )
                with (
                    self.subTest(name=name, callback=callback),
                    self.assertRaisesRegex(FormatError, "invalid_record"),
                ):
                    Codec((cls,))

    def test_decorated_callbacks_must_accept_the_actual_call(self):
        def decode(item: Sample) -> Decoded[Integral]:
            return read(item)

        @wraps(decode)
        def extra_option(item, *, option):
            raise AssertionError("validation must not run the decoder")

        @wraps(decode)
        def forwarding(*args, **kwargs):
            return decode(*args, **kwargs)

        def requires_option(item, *, option):
            raise AssertionError("validation must not run the decoder")

        @wraps(requires_option)
        def missing_option(*args, **kwargs):
            return requires_option(*args, **kwargs)

        class Rules(Counter):
            @wraps(Counter.advance)
            def advance(self, state, previous, current, *, option):
                raise AssertionError("validation must not run rules")

        self.assertEqual(new(forwarding).accept(sample(1)), new().accept(sample(1)))
        for fn, rules in ((extra_option, Counter()), (missing_option, Counter()), (read, Rules())):
            with self.subTest(fn=fn, rules=rules), self.assertRaisesRegex(InvalidError, "plugin_signature"):
                Session.validate_plugins(fn, rules)

    def test_decorated_callbacks_must_be_synchronous_at_every_layer(self):
        @wraps(read)
        async def delayed(item):
            return read(item)

        @wraps(delayed)
        def forwarding(item):
            return delayed(item)

        for callback in (delayed, forwarding):
            with (
                self.subTest(callback=callback),
                self.assertRaisesRegex(InvalidError, "synchronous_value_required"),
            ):
                new(callback)

        forwarding.__wrapped__ = forwarding
        with self.assertRaisesRegex(InvalidError, "plugin_signature"):
            new(forwarding)

    def test_record_initializer_must_accept_the_stored_fields(self):
        from blind_fate.runtime import Codec, FormatError

        @dataclass(frozen=True, slots=True)
        class Reading:
            function: Integral

            def __new__(cls, **kwargs):
                return object.__new__(cls)

        @dataclass(frozen=True, slots=True)
        class Incomplete:
            value: Integral

            def __new__(cls, value, **kwargs):
                raise AssertionError("registration must not allocate a record")

            def __init__(self, value, *, required):
                raise AssertionError("registration must not initialize a record")

        @dataclass(frozen=True, slots=True)
        class Decorated:
            value: Integral

            @wraps(Incomplete.__new__)
            def __init__(self, value, *, required):
                raise AssertionError("registration must not initialize a record")

        codec = Codec((Reading,))
        value = Reading(function=7)
        self.assertEqual(codec.decode(codec.encode(value), Reading), value)
        for cls in (Incomplete, Decorated):
            with self.subTest(cls=cls), self.assertRaisesRegex(FormatError, "invalid_record"):
                Codec((cls,))

    def test_record_initializers_receive_only_their_bound_arguments(self):
        from blind_fate.runtime import Codec

        def allocate(cls, value):
            item = object.__new__(cls)
            object.__setattr__(item, "value", value)
            return item

        def static_init(*, value):
            pass

        def class_init(cls, *, value):
            pass

        for initializer in (staticmethod(static_init), classmethod(class_init)):
            with self.subTest(initializer=initializer):
                cls = make_dataclass(
                    "Reading",
                    [("value", int)],
                    namespace={"__new__": allocate, "__init__": initializer},
                    frozen=True,
                    slots=True,
                )
                item = cls(value=7)
                codec = Codec((cls,))
                self.assertEqual(codec.decode(codec.encode(item), cls), item)

    def test_parameter_binding_does_not_require_type_imports(self):
        def decode(item: Sample, /) -> Decoded[Integral]:
            return read(item)

        def invalid(*, item: Sample):
            return read(item)

        def missing_option(item: Sample, *, option: Integral):
            return read(item)

        self.assertEqual(new(decode).accept(sample(1)), new().accept(sample(1)))
        for fn in (invalid, missing_option):
            with self.subTest(fn=fn), self.assertRaisesRegex(InvalidError, "plugin_signature"):
                new(fn)

    def test_record_binding_does_not_require_type_imports(self):
        from blind_fate.runtime import Codec, FormatError

        @dataclass(frozen=True, slots=True, kw_only=True)
        class Reading:
            value: Integral

        codec = Codec((Reading,))
        value = Reading(value=7)
        self.assertEqual(codec.decode(codec.encode(value), Reading), value)

        @dataclass(frozen=True, slots=True)
        class Incomplete:
            value: Integral

            def __init__(self, value: Integral, *, option: Integral):
                raise AssertionError("record registration must not run constructors")

        with self.assertRaisesRegex(FormatError, "invalid_record"):
            Codec((Incomplete,))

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
