import os
import subprocess
import sys
from functools import wraps
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch

import pluggy

from blind_fate import Gap
from blind_fate.runtime import Plugin, Runtime
from tools.interface import check

from .support import CONFIG, Counter, read, sample
from .test_plugins import ROOT, SDK, TOOL_ROOT

EVENTS = """[blind_fate.events.v1]
report = tests.event_plugin
wrapped = tests.event_plugin:wrapped
aliased = tests.event_plugin:aliased
failure = tests.event_plugin:failure
blocked = tests.event_plugin:blocked
wrong = tests.event_plugin:wrong
asynchronous = tests.event_plugin:asynchronous
default = tests.event_plugin:default
missing_result = tests.event_plugin:missing
deferred = tests.event_plugin:deferred
crash = tests.event_plugin:crash
unused = must_not_import
"""


class Events(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        paths = [str(p) for p in (self.folder, SDK, SDK / "bridge", SDK / "hooks", ROOT, TOOL_ROOT)]
        self.enterContext(patch.object(sys, "path", paths + sys.path))
        from blind_fate_bridge import ModuleError, events

        self.error = ModuleError
        self.events = events
        self.install("example", EVENTS)
        self.path = self.folder / "state.db"
        self.plugin = Plugin(CONFIG, read, Counter())
        self.ready = self.folder / "ready"
        self.env = dict(os.environ, PYTHONPATH=os.pathsep.join(paths), TEST_READY=str(self.ready))
        self.cli = [sys.executable, "-B", "-m", "blind_fate_bridge.events"]

    def install(self, name, entries):
        info = self.folder / (name + "-1.dist-info")
        info.mkdir()
        (info / "METADATA").write_text(f"Name: {name}\nVersion: 1\n", "utf8")
        (info / "entry_points.txt").write_text(entries, "utf8")

    def command(self, *args):
        return subprocess.run(
            [*self.cli, *args], cwd=self.folder, env=self.env, capture_output=True, timeout=15, check=False
        )

    def test_real_pluggy_manager_and_registration_are_local(self):
        self.assertEqual(check(TOOL_ROOT / "tools" / "api", self.events), [])
        self.assertEqual(self.events.PROJECT, "blind_fate_events_v1")
        self.assertEqual(self.events.GROUP, "blind_fate.events.v1")
        first = self.events.load("report")
        second = self.events.load("report")
        self.assertIs(type(first), pluggy.PluginManager)
        first.unregister(name="report")
        self.assertFalse(first.has_plugin("report"))
        self.assertTrue(second.has_plugin("report"))
        self.assertNotIn("must_not_import", sys.modules)
        for name, code in (
            ("wrong", "invalid_plugin"),
            ("asynchronous", "synchronous_required"),
            ("default", "invalid_signature"),
            ("missing_result", "invalid_signature"),
            ("aliased", "invalid_signature"),
            ("missing", "missing_plugin"),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(self.error, code):
                self.events.load(name)

    def test_wrapper_signatures_are_checked_before_delivery(self):
        from blind_fate_hooks.events import hookimpl

        for option in ("wrapper", "hookwrapper"):
            with self.subTest(option=option):

                @hookimpl(**{option: True})
                def after_commit(result, *, required):
                    yield

                with (
                    patch("tests.event_plugin.after_commit", after_commit),
                    self.assertRaisesRegex(self.error, "invalid_signature"),
                ):
                    self.events.load("report")

    def test_event_declarations_cannot_forward_a_coroutine(self):
        from blind_fate_hooks.events import hookimpl

        async def delayed(result):
            raise AssertionError("loading must not call plugins")

        @hookimpl
        @wraps(delayed)
        def forwarding(result):
            return delayed(result)

        with (
            patch("tests.event_plugin.after_commit", forwarding),
            self.assertRaisesRegex(self.error, "synchronous_required"),
        ):
            self.events.load("report")

    def test_only_synchronous_wrappers_may_yield(self):
        from blind_fate_hooks.events import hookimpl

        @hookimpl
        def generator(result):
            yield

        @hookimpl
        async def asynchronous(result):
            yield

        for callback in (generator, asynchronous):
            with (
                self.subTest(callback=callback),
                patch("tests.event_plugin.after_commit", callback),
                self.assertRaisesRegex(self.error, "synchronous_required"),
            ):
                self.events.load("report")

        calls = []
        for option in ("wrapper", "hookwrapper"):

            @hookimpl(**{option: True})
            def after_commit(result, *, suffix="done"):
                calls.append(result)
                yield
                calls.append(suffix)

            with patch("tests.event_plugin.after_commit", after_commit):
                self.events.load("report").hook.after_commit(result=option)
        self.assertEqual(calls, ["wrapper", "done", "hookwrapper", "done"])

    def test_duplicate_name_requires_explicit_selection_before_import(self):
        self.install("other", "[blind_fate.events.v1]\nreport = must_not_import\n")
        with self.assertRaisesRegex(self.error, "ambiguous_plugin"):
            self.events.load("report")
        manager = self.events.load("report", distribution="Example")
        self.assertTrue(manager.has_plugin("report"))
        self.assertNotIn("must_not_import", sys.modules)

    def test_imports_do_not_activate_unrelated_components(self):
        code = """
import sys
from blind_fate_bridge import ModuleError, providers, query
providers()
try:
    query("decoder", "uninstalled")
except ModuleError as error:
    if error.code != "missing_module":
        raise
else:
    raise AssertionError("missing provider was accepted")
for name in ("pluggy", "blind_fate"):
    if name in sys.modules:
        raise AssertionError(name)
from blind_fate_bridge import events
events.load("report")
for name in ("blind_fate_sdk.v2", "blind_fate_hooks.v1", "blind_fate_bridge.assembly",
             "blind_fate_bridge.adapter", "blind_fate.runtime.worker", "blind_fate.runtime.engine",
             "blind_fate.runtime.journal"):
    if name in sys.modules:
        raise AssertionError(name)
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=self.folder,
            env=self.env,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unexecuted_coroutine_cannot_count_as_delivered(self):
        with Runtime(self.plugin, self.path) as writer:
            writer.accept(sample(1))
        result = self.command("run", "deferred", self.path, "--after", "0")
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"plugin_failed deferred 1", result.stderr)
        self.assertNotIn(b"RuntimeWarning", result.stderr)

    def test_native_pluggy_wrapper_and_argument_selection(self):
        with Runtime(self.plugin, self.path) as writer:
            writer.accept(sample(1))
        report = self.command("run", "wrapped", self.path, "--after", "0")
        self.assertEqual(report.returncode, 0, report.stderr)
        self.assertEqual(report.stdout.splitlines(), [b"before 1", b"after 1"])

    def test_failing_and_blocked_plugins_do_not_block_writes_or_siblings(self):
        with Runtime(self.plugin, self.path) as writer:
            first = writer.accept(sample(1))
            self.assertEqual(self.command("run", "failure", self.path, "--after", "0").returncode, 2)
            self.assertEqual(self.command("run", "crash", self.path, "--after", "0").returncode, 37)
            self.start_blocked()
            rest = writer.accept_many((Gap(), sample(3)))
            self.assertEqual(writer.history(), (first, *rest))
            report = self.command("run", "report", self.path, "--after", "1")
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertEqual(report.stdout.splitlines(), [b"2 gap", b"3 accepted"])
            self.assertIsNone(self.blocked.poll())
        with Runtime(self.plugin, self.path) as restored:
            self.assertEqual(restored.history(), (first, *rest))

    def start_blocked(self):
        self.blocked = self.enterContext(
            subprocess.Popen(
                [*self.cli, "run", "blocked", self.path, "--after", "0", "--follow"],
                cwd=self.folder,
                env=self.env,
            )
        )
        self.addCleanup(self.blocked.kill)
        deadline = monotonic() + 10
        while not self.ready.exists() and self.blocked.poll() is None and monotonic() < deadline:
            sleep(0.02)
        self.assertTrue(self.ready.exists())

    def test_follow_starts_at_current_end_and_processes_new_commits(self):
        with Runtime(self.plugin, self.path) as writer:
            writer.accept(sample(1))
            with (
                patch.object(self.events, "sleep", side_effect=self.commit),
                patch("builtins.print") as output,
                self.assertRaises(KeyboardInterrupt),
            ):
                self.writer = writer
                self.events.run("report", self.path, follow=True)
            output.assert_called_once_with(2, "accepted", flush=True)

    def commit(self, delay):
        if self.writer.snapshot().offset == 2:
            raise KeyboardInterrupt
        self.writer.accept(sample(2))
