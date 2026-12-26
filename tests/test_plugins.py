"""Verify package discovery, validation and replay through the public SDK."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate.runtime import Runtime
from tools.interface import check

from .support import SOURCE, sample

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "sdk"
ENTRIES = """[blind_fate.decoder.v2]
test.number = tests.test_plugins:decoder
[blind_fate.rules.v2]
test.sum = tests.test_plugins:ruleset
[blind_fate.contract.v1]
test.number = tests.test_plugins:validator
"""


def decode(frame):
    from blind_fate_sdk.v2 import Reading

    return Reading(int(frame.content))


def decoder():
    from blind_fate_sdk.v2 import Decoder

    return Decoder(schema="test.number", revision="v1", decode=decode)


def accepts(value):
    return type(value) is int and value >= 0


class Sum:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        from blind_fate_sdk.v2 import Update

        return Update(state + current.value)


def ruleset():
    from blind_fate_sdk.v2 import Ruleset

    return Ruleset(schema="test.number", revision="v1", rules=Sum())


class Plugins(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        paths = [str(p) for p in (self.folder, SDK, SDK / "bridge", SDK / "hooks")]
        self.enterContext(patch.object(sys, "path", paths + sys.path))
        import blind_fate_bridge
        from blind_fate_hooks.v1 import Contract, hookimpl

        self.bridge = blind_fate_bridge

        class Validator:
            @hookimpl
            def get_contract(self, schema):
                return Contract(schema=schema, accepts=accepts)

        self.enterContext(patch(__name__ + ".validator", Validator(), create=True))
        info = self.folder / "test_plugin-1.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Name: test-plugin\nVersion: 1\n", encoding="utf8")
        (info / "entry_points.txt").write_text(ENTRIES, encoding="utf8")

    def test_plugin_api(self):
        self.assertEqual(check(ROOT / "tools" / "api", self.bridge), [])
        self.assertEqual(self.bridge.query("decoder", "test.number").api, 2)
        with self.assertRaisesRegex(self.bridge.ModuleError, "unsupported_api"):
            self.bridge.query("decoder", "test.number", api=99)
        with self.assertRaisesRegex(self.bridge.ModuleError, "missing_module"):
            self.bridge.connect(SOURCE, decoder="test.number", rules="test.unknown")

    def test_discovery_and_replay(self):
        plugin = self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")
        path = self.folder / "state.db"
        with Runtime(plugin, path) as host:
            self.assertEqual(host.accept(sample(1)).state, 7)
            self.assertEqual(host.accept(sample(2, b"-1")).status, "rejected")
        with Runtime(plugin, path) as host:
            self.assertEqual(host.snapshot().state, 7)
            self.assertEqual(host.accept(sample(3)).state, 14)

    def test_optional_packages_cannot_change_the_selected_modules_or_history(self):
        before = self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")
        info = self.folder / "extra-1.dist-info"
        info.mkdir()
        (info / "METADATA").write_text("Name: extra\nVersion: 1\n", "utf8")
        path = info / "entry_points.txt"
        path.write_text("[blind_fate.events.v1]\ntest.number = must_not_import\n", "utf8")
        selected = self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")
        self.assertEqual(selected.config, before.config)
        self.assertEqual(selected.rules.replay_revision, before.rules.replay_revision)
        path.write_text("[other]\nmalformed\n", "utf8")
        with self.assertLogs("blind_fate_bridge.catalog", level="WARNING"):
            selected = self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")
        self.assertEqual(selected.config, before.config)
        path.write_text("[blind_fate.decoder.v2]\ntest.number = must_not_import\n", "utf8")
        with self.assertRaisesRegex(self.bridge.ModuleError, "ambiguous_module"):
            self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")
        path.write_text("[blind_fate.contract.v1]\ntest.number = must_not_import\n", "utf8")
        with self.assertRaisesRegex(self.bridge.ModuleError, "ambiguous_contract"):
            self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")
