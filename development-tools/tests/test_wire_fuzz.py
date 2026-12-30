"""Property-style regression tests for runtime framing and canonical decoding."""

from dataclasses import astuple
from unittest import TestCase

from hypothesis import given, settings
from hypothesis import strategies as st

from blind_fate import LimitViolation
from blind_fate.runtime import Codec, FormatError
from blind_fate.runtime.worker import unpack_response


def _assert_code(test: TestCase, operation, code: str) -> None:
    with test.assertRaises(FormatError) as caught:
        operation()
    test.assertEqual(caught.exception.args, (code,))


class CodecInputTests(TestCase):
    @settings(max_examples=512, deadline=None, database=None)
    @given(st.binary(max_size=512))
    def test_random_bytes_are_canonical_or_a_stable_format_error(self, data: bytes) -> None:
        codec = Codec(())
        try:
            value = codec.decode(data, tuple)
        except FormatError as exc:
            self.assertEqual(exc.args, ("invalid_record",))
        else:
            self.assertIs(type(value), tuple)
            self.assertEqual(codec.encode(value), data)

    @settings(max_examples=256, deadline=None, database=None)
    @given(
        st.sampled_from((None, False, True, 0, -1, "", "value", (), (1, "value"))),
        st.binary(max_size=64),
    )
    def test_trailing_bytes_are_rejected(self, value: object, tail: bytes) -> None:
        codec = Codec(())
        wire = codec.encode(value) + b" " + tail
        _assert_code(self, lambda: codec.decode(wire, type(value)), "invalid_record")

    @settings(max_examples=256, deadline=None, database=None)
    @given(st.data())
    def test_truncated_canonical_values_are_rejected(self, data) -> None:
        value = data.draw(st.sampled_from((None, False, True, 0, -1, "", "value", (), (1, "value"))))
        codec = Codec(())
        wire = codec.encode(value)
        cut = data.draw(st.integers(min_value=0, max_value=len(wire) - 1))
        _assert_code(self, lambda: codec.decode(wire[:cut], type(value)), "invalid_record")


class ResponseFrameInputTests(TestCase):
    @settings(max_examples=256, deadline=None, database=None)
    @given(st.binary(max_size=3))
    def test_truncated_diagnostic_prefix_is_stable(self, suffix: bytes) -> None:
        _assert_code(self, lambda: unpack_response(Codec(()), b"!" + suffix, 1), "invalid_response")

    @settings(max_examples=256, deadline=None, database=None)
    @given(st.data())
    def test_declared_length_beyond_frame_is_rejected(self, data) -> None:
        payload = data.draw(st.binary(max_size=128))
        tail = data.draw(st.binary(max_size=128))
        available = len(payload) + len(tail)
        declared = data.draw(st.integers(min_value=available + 1, max_value=2**32 - 1))
        frame = b"!" + declared.to_bytes(4) + payload + tail
        _assert_code(self, lambda: unpack_response(Codec(()), frame, 1), "invalid_response")

    @settings(max_examples=512, deadline=None, database=None)
    @given(
        st.integers(min_value=0, max_value=2**32 - 1),
        st.binary(max_size=256),
        st.binary(max_size=256),
    )
    def test_random_diagnostic_payloads_have_stable_failures(
        self, declared: int, payload: bytes, tail: bytes
    ) -> None:
        frame = b"!" + declared.to_bytes(4) + payload + tail
        try:
            rest, violation = unpack_response(Codec(()), frame, 1)
        except FormatError as exc:
            self.assertIn(exc.args, (("invalid_record",), ("invalid_response",)))
        else:
            self.assertIs(type(violation), LimitViolation)
            self.assertEqual(rest, frame[5 + declared :])

    @settings(max_examples=256, deadline=None, database=None)
    @given(st.integers(min_value=0, max_value=2**31), st.binary(max_size=128))
    def test_valid_diagnostic_frame_preserves_trailing_data(self, offset: int, tail: bytes) -> None:
        violation = LimitViolation(offset, "decoded_nodes", 2, 1, "state", None)
        detail = Codec(()).encode(astuple(violation))
        frame = b"!" + len(detail).to_bytes(4) + detail + tail
        rest, actual = unpack_response(Codec(()), frame, offset)
        self.assertEqual(actual, violation)
        self.assertEqual(rest, tail)

    @settings(max_examples=256, deadline=None, database=None)
    @given(st.data())
    def test_truncated_diagnostic_frame_never_leaks_parser_errors(self, data) -> None:
        violation = LimitViolation(1, "decoded_nodes", 2, 1, "state", None)
        detail = Codec(()).encode(astuple(violation))
        frame = b"!" + len(detail).to_bytes(4) + detail
        cut = data.draw(st.integers(min_value=1, max_value=len(frame) - 1))
        _assert_code(self, lambda: unpack_response(Codec(()), frame[:cut], 1), "invalid_response")
