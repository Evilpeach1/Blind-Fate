import ast
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import blind_fate
from blind_fate import Sample, runtime
from blind_fate.runtime import FormatError, Runtime, StorageError
from tests.sensor import build
from tools.hostgraph import host_edges
from tools.interface import check, describe


class SharedStore:
    """替换持久层的测试实现。确认后故意丢掉返回，检查下次读回。"""

    def __init__(self):
        self.rows_by_index = []
        self.head = None
        self.lost = True
        self.identity = None

    def open(self, path, identity):
        if self.identity is None:
            self.identity = identity
        if self.identity != identity:
            raise FormatError("scope")
        return self

    def checkpoint(self):
        return len(self.rows_by_index), self.head

    def rows(self, after, through):
        yield from self.rows_by_index[after:through]

    def commit(self, previous, result, checkpoint):
        if previous != len(self.rows_by_index):
            raise StorageError("conflict")
        self.rows_by_index.append(result)
        self.head = checkpoint
        if self.lost:
            self.lost = False
            raise StorageError("reply_lost")

    def close(self):
        pass


class SDK(TestCase):
    def test_pages_require_all_requested_rows_in_order(self):
        class PageStore(SharedStore):
            def rows(self, after, through):
                yield from self.rows_by_index

        store = PageStore()
        store.lost = False
        plugin = build()
        with Runtime(plugin, Path("unused"), store_factory=store.open) as host:
            received = host.accept(Sample(plugin.config.source, 1, 1, b"101"))
            host.accept(Sample(plugin.config.source, 2, 2, b"102"))
            first, last = store.rows_by_index
            with patch("blind_fate.runtime.engine.MAX_RECORD_BYTES", len(first)):
                self.assertEqual(host.history(), (received,))
            codec = runtime.Codec(plugin.records)
            wrong_offset = codec.encode(replace(received, entry=replace(received.entry, offset=True)))
            malformed = codec.encode(replace(received, entry=None))
            for rows in (
                [first],
                [first, last, last],
                [last, first],
                [first, b""],
                [wrong_offset, last],
                [malformed, last],
            ):
                with self.subTest(count=len(rows)), self.assertRaises(FormatError):
                    store.rows_by_index = rows
                    host.history()

        class InconsistentStore(PageStore):
            def checkpoint(self):
                return 0, None

        wrong = InconsistentStore()
        wrong.rows_by_index = [first]
        with self.assertRaises(FormatError), Runtime(plugin, Path("unused"), store_factory=wrong.open):
            self.fail("unexpected history ignored")

    def test_checkpoint_requires_integer_position_and_matching_presence_of_snapshot(self):
        class BadStore(SharedStore):
            def checkpoint(self):
                return self.position, self.head

        for position in (False, 0.0, -1, 1):
            store = BadStore()
            store.position = position
            with (
                self.subTest(position=position),
                self.assertRaises(FormatError),
                Runtime(build(), Path("unused"), store_factory=store.open),
            ):
                self.fail("invalid checkpoint accepted")

    def test_external_extension_and_storage(self):
        data = SharedStore()
        plugin = build()
        item = Sample(plugin.config.source, 5, 20, b"108")
        with Runtime(plugin, Path("unused"), store_factory=data.open) as first:
            with self.assertRaises(StorageError):
                first.accept(item)
            self.assertTrue(first.stats().closed)
            self.assertEqual(first.stats().last_error, "StorageError")
            self.assertEqual(first.stats().committed, 0)
        with Runtime(plugin, Path("unused"), store_factory=data.open) as app:
            self.assertEqual(app.snapshot().offset, 1)
            self.assertEqual(app.history()[0].entry.header.sequence, 5)
            result = app.accept(Sample(item.source, 6, 30, b"103"))
            self.assertEqual(result.events, ("raised",))
            self.assertEqual(app.accept(item).status, "rejected")
            self.assertEqual(len(app.history()), 3)

    def test_host_direction(self):
        for name, text in (
            ("worker", "import sqlite3"),
            ("journal", "from .worker import Worker"),
            ("codec", "import pickle"),
            ("contracts", "from blind_fate.session import Session"),
            ("worker", "from .engine import Runtime"),
            ("journal", "from blind_fate.runtime import Limits"),
        ):
            with self.subTest(code=text), self.assertRaises(ValueError):
                host_edges(name, ast.parse(text))

    def test_api_changes_are_detected(self):
        for package in (blind_fate, runtime):
            with TemporaryDirectory() as folder:
                root = Path(folder)
                file = root / (package.__name__ + ".api")
                api = "\n".join(describe(package))
                file.write_text(api, "utf8")
                self.assertEqual(check(root, package), [])
                for replacement in ("accept(self, other:", "accept(self, *, item:", "void(self, item:"):
                    file.write_text(api.replace("accept(self, item:", replacement), "utf8")
                    self.assertTrue(check(root, package))
                file.write_text(api.replace(" -> blind_fate.contracts.Result", " -> bool"), "utf8")
                self.assertTrue(check(root, package))

    def test_path_annotation_uses_public_name_and_still_detects_type_changes(self):
        api = "\n".join(describe(runtime))
        self.assertIn("path: pathlib.Path", api)
        self.assertIn("Callable[[pathlib.Path, bytes]", api)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            file = root / "blind_fate.runtime.api"
            file.write_text(api.replace("path: pathlib.Path", "path: str"), "utf8")
            self.assertTrue(check(root, runtime))

    def test_changed_checkpoint_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "temp.db"
            config = build()
            with Runtime(config, path) as app:
                app.accept(Sample(config.config.source, 1, 9, b"102"))
            with closing(sqlite3.connect(path, isolation_level=None)) as db:
                raw = db.execute("SELECT snap FROM tip").fetchone()[0]
                changed = raw.replace(b'"102"', b'"101"')
                self.assertNotEqual(raw, changed)
                db.execute("UPDATE tip SET snap=?", (changed,))
            with self.assertRaises(FormatError):
                Runtime(config, path)
