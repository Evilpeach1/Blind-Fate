import sqlite3
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate import Change, Decoded, Gap, InvalidError, Sample
from blind_fate.runtime import Codec, FormatError, Plugin, Runtime, StorageError, WorkerLostError
from blind_fate.runtime.reader import Reader, Record

from .sensor import Reading, build
from .support import CONFIG, Counter, new, read, sample


def maximum(item):
    return Decoded((Reading(Decimal(1)),) * 1365)


class Count:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(len(current.value))


class ReadOnly(TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "记录 #100%.db"
        self.plugin = Plugin(CONFIG, read, Counter())

    def test_absent_and_unrelated_files_are_never_initialized(self):
        with self.assertRaises(StorageError):
            Reader(self.path)
        self.assertFalse(self.path.exists())
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE other(n)")
        before = self.path.read_bytes()
        with self.assertRaisesRegex(FormatError, "unsupported_journal"):
            Reader(self.path)
        self.assertEqual(self.path.read_bytes(), before)

    def test_committed_results_only(self):
        with Runtime(self.plugin, self.path) as writer:
            reader = Reader(self.path)
            self.assertEqual(reader.config, CONFIG)
            self.assertIsNone(reader.read())
            rows = writer.accept_many((sample(1), Gap(), sample(3, b"42")))
            self.assertEqual(reader.offset, 3)
            self.assertEqual(tuple(reader.read(i) for i in range(3)), rows)
            self.assertEqual(reader.read_many(), rows)
            self.assertEqual(reader.read_many(1, 2), rows[1:])
            self.assertEqual(reader.read_many(3), ())
            self.assertEqual(reader.read().messages(), rows[0].messages())
            self.assertIsNone(reader.read(3))
            for after in (False, 1.0, -1, 4, 2**63 - 1, 2**63):
                with self.subTest(after=after), self.assertRaises(InvalidError):
                    reader.read(after)
            for limit in (False, 0, 1001):
                with self.subTest(limit=limit), self.assertRaises(InvalidError):
                    reader.read_many(0, limit)
            with self.assertRaises(WorkerLostError):
                writer.accept_many((sample(4), sample(5, b"43")))
            self.assertIsNone(reader.read(3))
        with Runtime(self.plugin, self.path) as restored:
            self.assertEqual(restored.history(), rows)
            self.assertEqual(restored.accept(sample(4)), reader.read(3))

    def test_read_many_uses_one_connection_and_closes_before_return(self):
        with Runtime(self.plugin, self.path) as writer:
            expected = writer.accept_many(tuple(sample(index) for index in range(1, 8)))
        reader = Reader(self.path)
        connect = sqlite3.connect
        with patch("blind_fate.runtime.reader.sqlite3.connect", wraps=connect) as opened:
            self.assertEqual(reader.read_many(limit=7), expected)
            opened.assert_called_once()

    def test_custom_types_do_not_require_application_imports(self):
        plugin = build()
        item = Sample(plugin.config.source, 1, 1, b"101")
        with Runtime(plugin, self.path) as writer:
            expected = writer.accept(item)
        before = self.path.read_bytes()
        row = Reader(self.path).read()
        self.assertEqual(
            row.entry.decoded.value, Record("Reading", (("number", Decimal(101)), ("unit", "kPa")))
        )
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(FormatError):
            Codec(()).decode(Codec((Reading,)).encode(expected), type(expected))
        with Runtime(plugin, self.path) as writer:
            self.assertEqual(writer.history(), (expected,))

    def test_changed_session_and_wrong_position_are_rejected(self):
        with Runtime(self.plugin, self.path) as writer:
            writer.accept_many((sample(1), sample(2)))
        reader = Reader(self.path)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("UPDATE log SET body=(SELECT body FROM log WHERE n=2) WHERE n=1")
            with self.assertRaisesRegex(FormatError, "wrong_page"):
                reader.read()
            db.execute("DELETE FROM log WHERE n=1")
            with self.assertRaisesRegex(FormatError, "journal_gap"):
                reader.read()
            changed = replace(CONFIG, revision="counter.v2")
            db.execute("UPDATE tip SET config=?", (Codec(()).encode(changed),))
            with self.assertRaisesRegex(FormatError, "config_mismatch"):
                reader.read()
            with self.assertRaisesRegex(FormatError, "wrong_page"):
                Reader(self.path).read(1)

    def test_original_record_size_is_preserved(self):
        plugin = Plugin(CONFIG, maximum, Count(), (Reading,))
        with Runtime(plugin, self.path) as writer:
            expected = writer.accept(sample(1))
            self.assertEqual(expected.status, "accepted")
            self.assertEqual(writer.history(), (expected,))
            result = Reader(self.path).read()
            self.assertEqual(len(result.entry.decoded.value), 1365)
            self.assertTrue(all(type(value) is Record for value in result.entry.decoded.value))

    def test_readers_reject_invalid_results_before_delivery(self):
        codec = Codec(())
        with (
            Runtime(self.plugin, self.path) as writer,
            closing(sqlite3.connect(self.path, isolation_level=None)) as db,
        ):
            first = writer.accept(sample(1))
            reader = Reader(self.path)
            invalid = (
                replace(first, status="bogus"),
                replace(first, status="rejected", notes=("rule_rejected",)),
                replace(first, notes=("a",) * 65),
                replace(first, events="invalid"),
                replace(first, state=2**128),
                replace(first, entry=replace(first.entry, decoded=Decoded("x" * 1025))),
                replace(first, entry=replace(first.entry, header=Gap())),
                replace(first, entry=replace(first.entry, fault="decoder_failed")),
                replace(first, entry=replace(first.entry, decoded=None)),
                replace(
                    first,
                    status="rejected",
                    events=(),
                    notes=("old_sequence",),
                    entry=replace(first.entry, decoded=None),
                ),
                replace(
                    first,
                    status="rejected",
                    events=(),
                    notes=("wrong",),
                    entry=replace(first.entry, decoded=None),
                ),
                replace(
                    first, entry=replace(first.entry, header=replace(first.entry.header, sequence=None))
                ),
                replace(
                    first, entry=replace(first.entry, header=replace(first.entry.header, sequence=True))
                ),
            )
            for index, row in enumerate(invalid):
                db.execute("UPDATE log SET body=?", (codec.encode(row),))
                with self.subTest(index=index), self.assertRaises(FormatError):
                    reader.read()
                with self.subTest(index=index), self.assertRaises(FormatError):
                    writer.history()
            db.execute("UPDATE log SET body=?", (codec.encode(first),))
            self.assertEqual(reader.read(), first)

    def test_reader_refuses_missing_and_rewound_history(self):
        with Runtime(self.plugin, self.path) as writer:
            writer.accept(sample(1))
        reader = Reader(self.path)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("UPDATE tip SET n=0, snap=NULL")
            with self.assertRaisesRegex(FormatError, "inconsistent_tip"):
                reader.read()
            db.execute("DELETE FROM log")
            with self.assertRaisesRegex(FormatError, "truncated_journal"):
                reader.read()
            self.assertEqual(Reader(self.path).offset, 0)

    def test_rule_failure_cannot_be_reintroduced_through_recovery(self):
        local = new()
        failed = local.accept(sample(1, b"43"))
        self.assertEqual(failed.notes, ("rule_failed",))
        with Runtime(self.plugin, self.path) as writer:
            writer.accept(sample(1))
        codec = Codec(())
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("UPDATE tip SET snap=?", (codec.encode(local.snapshot()),))
            db.execute("UPDATE log SET body=?", (codec.encode(failed),))
        with self.assertRaisesRegex(FormatError, "rule_failure_uncommitted"):
            Reader(self.path).read()
        with self.assertRaises(FormatError), Runtime(self.plugin, self.path):
            self.fail("rule failure was replayed")
