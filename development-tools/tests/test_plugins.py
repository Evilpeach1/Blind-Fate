"""Verify package discovery, validation and replay through the public SDK."""

import sys
from dataclasses import dataclass, replace
from functools import partial, partialmethod, wraps
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING
from unittest import TestCase
from unittest.mock import patch

from blind_fate.runtime import DevelopmentLog, RecordingRuntime, Runtime
from tools.interface import check

from .support import SOURCE, sample

if TYPE_CHECKING or sys.version_info < (3, 14):
    from typing import Any

ROOT = Path.cwd().resolve()
TOOL_ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / "sdk"
ENTRIES = """[blind_fate.decoder.v2]
test.number = tests.test_plugins:decoder
[blind_fate.rules.v2]
test.sum = tests.test_plugins:ruleset
[blind_fate.contract.v1]
test.number = tests.test_plugins:validator
"""


def decode(frame):
    from blind_fate_sdk.v2 import Reading, RejectError

    if frame.content == b"reject":
        raise RejectError("contract_rejected")
    return Reading(int(frame.content))


def decoder():
    from blind_fate_sdk.v2 import Decoder

    return Decoder(schema="test.number", revision="v1", decode=decode)


def typed_decoder() -> Any:
    return replace(decoder(), decode=typed_decode)


def typed_decode(frame: Any, /):
    return decode(frame)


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


def incompatible_rules():
    return replace(ruleset(), schema="private.schema")


def local_decoder():
    return replace(decoder(), decode=lambda frame: decode(frame))


def local_rules():
    class Local(Sum):
        pass

    return replace(ruleset(), rules=Local())


def local_record():
    @dataclass(frozen=True, slots=True)
    class Local:
        value: int

    return replace(decoder(), records=(Local,))


def conflicting_decoder():
    from tests.sensor import Reading

    return replace(decoder(), records=(Reading,))


@dataclass(frozen=True, slots=True)
class Reading:
    other: str


def conflicting_rules():
    return replace(ruleset(), records=(Reading,))


def bad_signature():
    return replace(decoder(), decode=decoder)


def needs_option(frame: Any, *, option: Any):
    return decode(frame)


def incomplete_decoder():
    return replace(decoder(), decode=needs_option)


async def async_decoder():
    return decoder()


def generator():
    yield decoder()


class Check:
    @staticmethod
    def validate(value):
        return True


def non_boolean(value):
    return 1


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
        self.entries = info / "entry_points.txt"
        self.entries.write_text(ENTRIES, encoding="utf8")

    def connect(self):
        return self.bridge.connect(SOURCE, decoder="test.number", rules="test.sum")

    def check_error(self, code):
        with self.assertRaises(self.bridge.ModuleError) as caught:
            self.connect()
        self.assertEqual(caught.exception.code, code)

    def test_activation_must_fail_before_spawn(self):
        for factory, replacement, code in (
            ("decoder", "local_decoder", "activation_failed"),
            ("ruleset", "local_rules", "activation_failed"),
            ("decoder", "local_record", "invalid_record"),
            ("decoder", "bad_signature", "invalid_signature"),
            ("decoder", "incomplete_decoder", "invalid_signature"),
            ("decoder", "async_decoder", "synchronous_required"),
            ("decoder", "generator", "synchronous_required"),
        ):
            with self.subTest(replacement=replacement):
                self.entries.write_text(ENTRIES.replace(":" + factory, ":" + replacement), "utf8")
                self.check_error(code)
        self.entries.write_text(ENTRIES, "utf8")
        self.assertEqual(self.connect().config.source, SOURCE)

    def test_factory_and_decoder_do_not_require_type_imports(self):
        self.entries.write_text(ENTRIES.replace(":decoder", ":typed_decoder"), "utf8")
        plugin = self.connect()
        self.assertEqual(plugin.decode(sample(1)).value, 7)

    def test_partial_rules_are_checked_before_activation(self):
        class Deferred:
            async def __call__(self, option, state, previous, current):
                raise AssertionError("assembly must not run rules")

        class Immediate:
            def __call__(self, option, state, previous, current):
                raise AssertionError("assembly must not run rules")

        with patch.object(Sum, "advance", staticmethod(partial(Deferred(), 1))):
            self.check_error("synchronous_required")
        with patch.object(Sum, "advance", staticmethod(partial(Immediate(), 1))):
            self.assertEqual(self.connect().config.source, SOURCE)

    def test_partial_method_rules_cannot_hide_a_deferred_call(self):
        class Step:
            async def __call__(self, rules, option, state, previous, current):
                raise AssertionError("assembly must not run rules")

            def __get__(self, instance, owner):
                return lambda *args: self(instance, *args)

        def step(rules, option, state, previous, current):
            raise AssertionError("assembly must not run rules")

        with patch.object(Sum, "advance", partialmethod(Step(), 1)):
            self.check_error("synchronous_required")
        with patch.object(Sum, "advance", partialmethod(step, 1)):
            self.assertEqual(self.connect().config.source, SOURCE)

    def test_declared_and_bound_rules_must_execute_synchronously(self):
        class Deferred:
            async def __call__(self, cls, state, previous, current):
                raise AssertionError("assembly must not run rules")

        async def delayed(self, state, previous, current):
            raise AssertionError("assembly must not run rules")

        @wraps(delayed)
        def forwarding(*args, **kwargs):
            return delayed(*args, **kwargs)

        for callback in (classmethod(Deferred()), forwarding):
            with self.subTest(callback=callback), patch.object(Sum, "advance", callback):
                self.check_error("synchronous_required")
        self.assertEqual(self.connect().config.source, SOURCE)

    def test_broken_rule_descriptors_fail_only_the_selected_provider(self):
        def broken(self):
            raise RuntimeError("private detail")

        for name in ("initial", "advance"):
            with self.subTest(name=name), patch.object(Sum, name, property(broken)):
                with self.assertRaises(self.bridge.ModuleError) as caught:
                    self.connect()
                self.assertEqual(caught.exception.code, "activation_failed")
                self.assertNotIn("private detail", str(caught.exception))
        self.assertEqual(self.connect().config.source, SOURCE)

    def test_decorated_decoder_must_accept_the_actual_call(self):
        original = decode

        @wraps(original)
        def extra_option(frame, *, option):
            raise AssertionError("activation must not run the decoder")

        @wraps(original)
        def forwarding(*args, **kwargs):
            return original(*args, **kwargs)

        with patch(__name__ + ".decode", extra_option):
            self.check_error("invalid_signature")
        with patch(__name__ + ".decode", forwarding):
            self.assertEqual(self.connect().decode(sample(1)).value, 7)

    def test_contract_must_be_present_and_unique(self):
        self.entries.write_text(ENTRIES.split("[blind_fate.contract")[0], "utf8")
        self.check_error("missing_module")

    def test_same_schema_cannot_hide_a_different_record(self):
        text = ENTRIES.replace(":decoder", ":conflicting_decoder").replace(":ruleset", ":conflicting_rules")
        self.entries.write_text(text, "utf8")
        self.check_error("record_name_conflict")

    def test_unselected_provider_is_not_imported(self):
        module = self.folder / "sentinel_module.py"
        module.write_text("raise AssertionError('imported')", "utf8")
        self.entries.write_text(
            ENTRIES.replace(
                "[blind_fate.rules.v2]", "test.other = sentinel_module:bad\n[blind_fate.rules.v2]"
            ),
            "utf8",
        )
        self.assertTrue(self.bridge.providers())
        self.assertEqual(self.bridge.query("decoder", "test.other").api, 2)
        self.assertNotIn("sentinel_module", sys.modules)
        self.assertEqual(self.connect().config.source, SOURCE)
        self.assertNotIn("sentinel_module", sys.modules)
        with self.assertRaisesRegex(self.bridge.ModuleError, "activation_failed"):
            self.bridge.connect(SOURCE, decoder="test.other", rules="test.sum")
        self.assertEqual(self.connect().config.source, SOURCE)

    def test_order_flags_are_not_contracts(self):
        from blind_fate_hooks.v1 import Contract, hookimpl

        for options in ({"tryfirst": True}, {"trylast": True}, {"specname": "get_contract"}):
            with self.subTest(options=options):

                class Marked:
                    @hookimpl(**options)
                    def get_contract(self, schema):
                        return Contract(schema=schema, accepts=accepts)

                with patch(__name__ + ".validator", Marked()):
                    self.check_error("unsupported_contract_hook")

        class Aliased:
            @hookimpl(specname="get_contract")
            def lookup(self, schema):
                return Contract(schema=schema, accepts=accepts)

        with patch(__name__ + ".validator", Aliased()):
            self.check_error("unsupported_contract_hook")

    def test_validator_must_be_importable_by_name(self):
        from blind_fate_hooks.v1 import Contract, hookimpl

        class Nested:
            @hookimpl
            def get_contract(self, schema):
                return Contract(schema=schema, accepts=Check.validate)

        with patch(__name__ + ".validator", Nested()):
            self.check_error("top_level_validator_required")
        with patch.object(accepts, "__module__", "__main__"):
            self.check_error("top_level_validator_required")

    def test_validator_must_return_bool(self):
        from blind_fate_hooks.v1 import Contract, hookimpl

        from blind_fate import Session

        class Wrong:
            @hookimpl
            def get_contract(self, schema):
                return Contract(schema=schema, accepts=non_boolean)

        with patch(__name__ + ".validator", Wrong()):
            plugin = self.connect()
        row = Session(plugin.config, plugin.decode, plugin.rules).accept(sample(1))
        self.assertEqual((row.status, row.entry.fault, row.state), ("failed", "decoder_failed", 0))

    def test_plugin_api(self):
        self.assertEqual(check(TOOL_ROOT / "tools" / "api", self.bridge), [])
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

    def test_development_log_uses_selected_providers_only(self):
        source = replace(SOURCE, name="private.source", scope="product")
        with DevelopmentLog(self.folder) as logger:
            plugin = self.bridge.connect(source, decoder="test.number", rules="test.sum", logger=logger)
            with RecordingRuntime(plugin, mode="debug", logger=logger) as host:
                host.accept(replace(sample(1, b"321987654"), source=source))
                denied = host.accept(replace(sample(2, b"-1"), source=source))
                self.assertEqual(denied.entry.fault, "decoder_rejected")
                host.accept(replace(sample(3, b"private.value"), source=source))
                host.accept(sample(4))
                rejected = host.accept(replace(sample(5, b"reject"), source=source))
                self.assertEqual(rejected.entry.fault, denied.entry.fault)
            self.entries.write_text(ENTRIES.replace(":ruleset", ":incompatible_rules"), "utf8")
            with self.assertRaisesRegex(self.bridge.ModuleError, "schema_mismatch"):
                self.bridge.connect(source, decoder="test.number", rules="test.sum", logger=logger)
            with self.assertRaisesRegex(self.bridge.ModuleError, "missing_module"):
                self.bridge.connect(source, decoder="private.unregistered", rules="test.sum", logger=logger)
        text = (self.folder / "logs/development/blind-fate.log").read_text("utf8")
        self.assertIn("loaded decoder=test.number rules=test.sum", text)
        self.assertIn("stage=contract failed code=schema_mismatch", text)
        self.assertIn(
            "stage=contract failed code=contract_rejected offset=2 decoder=test.number rules=test.sum", text
        )
        self.assertEqual(text.count("contract_rejected"), 1)
        self.assertNotIn("offset=5", text)
        self.assertIn("stage=selection failed code=missing_module", text)
        self.assertIn(
            "stage=decoder failed code=decoder_failed offset=3 decoder=test.number rules=test.sum", text
        )
        self.assertNotIn("private", text)
        self.assertNotIn("321987654", text)
        self.assertNotIn("decoder_rejected", text)
        self.assertNotIn("foreign_source", text)

    def test_contract_rejection_never_changes_the_journal_or_the_next_item(self):
        plugin = self.connect()
        items = (sample(1, b"-1"), sample(2, b"reject"), sample(3))
        path = self.folder / "old.db"
        with Runtime(plugin, path) as normal:
            before = normal.accept_many(items)
            tip = normal.snapshot()
        with RecordingRuntime(plugin, root=self.folder, mode="debug", save_progress=True) as debug:
            self.assertEqual(debug.accept_many(items), before)
            self.assertEqual(debug.snapshot(), tip)
        (saved,) = (self.folder / "logs/progress").glob("*.sqlite3")
        with Runtime(plugin, saved) as restored:
            self.assertEqual(restored.history(), before)
            self.assertEqual(restored.snapshot(), tip)
        text = (self.folder / "logs/development/blind-fate.log").read_text("utf8")
        self.assertEqual(text.count("failed"), 1)
        self.assertIn("stage=contract failed code=contract_rejected offset=1", text)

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
        self.check_error("ambiguous_module")
