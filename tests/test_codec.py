"""冻结 0.4.1 基线的线格式向量：实现变化不得改变输出字节。"""

import sqlite3
from contextlib import closing
from dataclasses import InitVar, dataclass, field, fields
from decimal import Decimal, localcontext
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate import Decoded, EventId, Gap, InvalidError, SessionConfig, Source
from blind_fate.runtime import Codec, FormatError, Plugin, Runtime

from .support import CONFIG, Counter, new, read, sample

IDENTITY = (
    b'["blind_fate.SessionConfig",{"source":["blind_fate.Source",{"run":"bench","scope":"counter",'
    b'"generation":1,"name":"local","kind":"synthetic"}],"revision":"counter.v1"}]'
)


def read_decimal(item):
    return Decoded(Decimal(item.content.decode("ascii")))


class StorageFormat(TestCase):
    def test_format_one_cannot_be_read_or_rewritten(self):
        from blind_fate.runtime.reader import Reader

        plugin = Plugin(CONFIG, read, Counter())
        with TemporaryDirectory() as folder:
            path = Path(folder) / "wrong.db"
            with Runtime(plugin, path) as host:
                host.accept(sample(1))
            with closing(sqlite3.connect(path, isolation_level=None)) as db:
                db.execute("PRAGMA user_version=1")
            before = path.read_bytes()
            with self.assertRaisesRegex(FormatError, "unsupported_journal"):
                Reader(path)
            with self.assertRaisesRegex(FormatError, "unsupported_journal"):
                Runtime(plugin, path)
            self.assertEqual(path.read_bytes(), before)

    def test_constructor_must_accept_exactly_the_stored_fields(self):
        @dataclass(frozen=True, slots=True)
        class NeedsArgument:
            value: int
            missing: InitVar[int]

        @dataclass(frozen=True, slots=True)
        class Computed:
            value: int = field(init=False, default=0)

        for cls in (NeedsArgument, Computed):
            with self.subTest(cls=cls), self.assertRaises(FormatError):
                Codec((cls,))

    def test_decimal_format_is_independent_of_caller_context(self):
        value = Decimal("1.50E+10")
        data = b'["decimal","1.50E+10"]'
        with localcontext(capitals=0, prec=1) as settings:
            codec = Codec(())
            self.assertEqual(codec.encode(value), data)
            self.assertEqual(codec.decode(data, Decimal).as_tuple(), value.as_tuple())
            self.assertEqual(settings.capitals, 0)

    def test_decimal_survives_restart_under_different_context(self):
        plugin = Plugin(CONFIG, read_decimal, Counter())
        with TemporaryDirectory() as folder:
            path = Path(folder) / "decimal.db"
            with Runtime(plugin, path) as host:
                first = host.accept(sample(1, b"1.50E+10"))
            with localcontext(capitals=0), Runtime(plugin, path) as restored:
                self.assertEqual(restored.history(), (first,))
                self.assertEqual(restored.accept(sample(2, b"2.50E-10")).state, 2)

    def test_json_must_not_merge_distinct_strings(self):
        codec = Codec(())
        symbol = "\U0001f600"
        self.assertEqual(codec.decode(codec.encode(symbol), str), symbol)
        pair = "\ud83d\ude00"
        self.assertNotEqual(symbol, pair)
        with self.assertRaises(FormatError):
            codec.encode((pair,))
        with self.assertRaises(InvalidError):
            Source(pair, "scope", 1, "name", "synthetic")
        s = new(lambda _: Decoded(pair))
        self.assertEqual(s.accept(sample(1)).notes, ("invalid_decoding",))

    def test_wire_format(self):
        codec = Codec(())
        self.assertEqual(codec.decode(IDENTITY, SessionConfig), CONFIG)
        with closing(new()) as session:
            result = session.accept(sample(1))
            values = (CONFIG, result, session.snapshot(), EventId(CONFIG, 1, 0), Gap())
        encoded = b"\n".join(map(codec.encode, values))
        self.assertEqual(
            sha256(encoded).hexdigest(), "f28839093c4d314ece78bfaba5bac860b6de6120cfdb9fa045a0437a3f0b234f"
        )
        for data, value in zip(encoded.splitlines(), values, strict=True):
            self.assertEqual(codec.decode(data, type(value)), value)

    def test_field_order_is_declaration_order(self):
        with (
            patch("blind_fate.runtime.codec.fields", lambda cls: fields(cls)[::-1]),
            self.assertRaisesRegex(FormatError, "schema_mismatch"),
        ):
            Codec(())

    def test_missing_attribute_is_rejected(self):
        with (
            patch("blind_fate.runtime.codec.fields", lambda cls: fields(cls)[1:]),
            self.assertRaisesRegex(FormatError, "schema_mismatch"),
        ):
            Codec(())

    def test_unknown_version_preserves_file(self):
        plugin = Plugin(CONFIG, read, Counter())
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            with Runtime(plugin, path) as host:
                host.accept(sample(1))
            with closing(sqlite3.connect(path, isolation_level=None)) as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (2,))
                self.assertEqual(db.execute("SELECT config FROM tip").fetchone(), (IDENTITY,))
                db.execute("PRAGMA user_version=77")
            before = path.read_bytes()
            with self.assertRaisesRegex(FormatError, "unsupported_journal"):
                Runtime(plugin, path)
            self.assertEqual(path.read_bytes(), before)
