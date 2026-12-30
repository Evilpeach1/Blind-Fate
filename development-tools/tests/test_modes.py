"""The two log choices are independent, including across restarts and failed workers."""

import os
import sqlite3
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate import Gap, InvalidError, Session
from blind_fate.runtime import (
    Codec,
    FastVerifiedJournal,
    FormatError,
    HostError,
    Plugin,
    RecordingRuntime,
    Runtime,
    VerifiedJournal,
    WorkerLostError,
)
from blind_fate.runtime.reader import Reader
from blind_fate.runtime.worker import CONTRACT_REJECTED, Worker

from . import test_durable
from .support import CONFIG, SOURCE, Counter, read, sample
from .test_fast_journal import FastRules, read_database, read_or_exit


def configured():
    return Plugin(CONFIG, read_or_exit, FastRules("v1"))


def crash(root, save_progress, mode):
    writer = RecordingRuntime(configured(), root=root, mode=mode, save_progress=save_progress)
    writer.accept_many((sample(1), Gap(), sample(2)))
    os._exit(86)


class InterruptedJournal(FastVerifiedJournal):
    def _after_append(self, offset, checkpoint, results):
        super()._after_append(offset, checkpoint, results)
        if self._db.in_transaction:
            os._exit(87)
        os._exit(98)


def interrupt(root, path, mode):
    with RecordingRuntime(
        configured(), root=root, path=path, mode=mode, save_progress=True, store_factory=InterruptedJournal
    ) as writer:
        writer.accept_many((sample(2), sample(3)))
    os._exit(99)


class Modes(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.plugin = configured()
        self.logs = self.root / "logs"
        self.log = self.logs / "development" / "blind-fate.log"
        name = sha256(Codec(()).encode(SOURCE)).hexdigest()
        self.path = self.logs / "progress" / f"{name}.sqlite3"

    def test_default_allocates_no_storage_or_diagnostics(self):
        with (
            patch.object(sqlite3, "connect", side_effect=AssertionError("opened SQLite")),
            patch("blind_fate.runtime.engine.identity", side_effect=AssertionError("computed identity")),
            patch("blind_fate.runtime.recording.Diagnostics", side_effect=AssertionError("allocated")),
            patch("blind_fate.runtime.diagnostics.Queue", side_effect=AssertionError("allocated")),
            RecordingRuntime(self.plugin, root=self.root) as host,
        ):
            self.assertEqual(host.accept(sample(1)).entry.offset, 1)
            self.assertEqual(host.stats().storage_total_ns, 0)
            self.assertEqual(host.diagnostic_dropped, 0)
            with self.assertRaisesRegex(HostError, "history_disabled"):
                host.history()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_all_choices_and_same_product_concurrent_sessions(self):
        for mode in ("off", "debug"):
            with self.subTest(mode=mode):
                self.check_pair(mode)

    def check_pair(self, mode):
        root = self.root / mode
        root.mkdir()
        with (
            RecordingRuntime(self.plugin, root=root, mode=mode, save_progress=True) as saved,
            RecordingRuntime(self.plugin, root=root, mode=mode) as temporary,
        ):
            for i in range(1, 5):
                self.assertEqual(temporary.accept(sample(i)), saved.accept(sample(i)))
            self.assertEqual(temporary.snapshot(), saved.snapshot())
            self.assertEqual(len(saved.history()), 4)
            with self.assertRaisesRegex(HostError, "history_disabled"):
                temporary.history()
        self.assertEqual((root / self.log.relative_to(self.root)).exists(), mode == "debug")
        self.assertEqual(list(root.rglob("*.sqlite3")), [root / self.path.relative_to(self.root)])
        with RecordingRuntime(self.plugin, root=root, save_progress=True) as saved:
            self.assertEqual(saved.snapshot().offset, 4)
            self.assertEqual(saved.stats().startup_mode, "verified_checkpoint")
            self.assertEqual(saved.stats().startup_replay_rows, 0)
        with RecordingRuntime(self.plugin, root=root) as temporary:
            self.assertEqual(temporary.snapshot().offset, 0)

    def test_debug_does_not_change_committed_bytes_or_startup_checks(self):
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as normal:
            previous = normal.accept_many((sample(1), Gap(), sample(2)))
        before = read_database(self.path)
        with RecordingRuntime(self.plugin, root=self.root, mode="debug", save_progress=True) as debug:
            self.assertEqual(debug.history(), previous)
            self.assertEqual(read_database(self.path), before)
            self.assertEqual(debug.stats().startup_replay_rows, 0)
            added = debug.accept(sample(3))
            tip = debug.snapshot()
        self.log.write_bytes(b"invalid data \xff")
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as restored:
            self.assertEqual(restored.snapshot(), tip)
            self.assertEqual(restored.history(), (*previous, added))
        self.assertEqual(self.log.read_bytes(), b"invalid data \xff")
        independent = self.root / "independent.db"
        with Runtime(self.plugin, independent, store_factory=FastVerifiedJournal) as other:
            other.accept_many((sample(1), Gap(), sample(2), sample(3)))
        self.assertEqual(read_database(self.path), read_database(independent))
        self.assertEqual(Reader(self.path).read_many(0), (*previous, added))

    def test_restart_after_host_exit_for_each_combination(self):
        for index, choice in enumerate(((False, "off"), (False, "debug"), (True, "off"), (True, "debug"))):
            with self.subTest(choice=choice):
                self.check_crash(self.root / str(index), *choice)

    def test_crash_after_both_index_writes_before_commit(self):
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as host:
            first = host.accept(sample(1))
            tip = host.snapshot()
        before = read_database(self.path)
        for mode in ("debug", "off"):
            test_durable.Durable.assert_crash(self, interrupt, (self.root, self.path, mode), 87)
            with RecordingRuntime(self.plugin, root=self.root, mode=mode, save_progress=True) as restored:
                self.assertEqual(restored.snapshot(), tip)
                self.assertEqual(restored.history(), (first,))
                self.assertEqual(restored.stats().startup_replay_rows, 0)
            self.assertEqual(read_database(self.path), before)
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as host:
            self.assertEqual(host.accept(sample(2)).entry.offset, 2)

    def check_crash(self, root, save_progress, mode):
        root.mkdir()
        test_durable.Durable.assert_crash(self, crash, (root, save_progress, mode), 86)
        with RecordingRuntime(self.plugin, root=root, save_progress=save_progress) as host:
            self.assertEqual(host.snapshot().offset, 3 if save_progress else 0)
            self.assertEqual(host.snapshot().state, 2 if save_progress else 0)
            self.assertEqual(host.accept(sample(3)).entry.offset, 4 if save_progress else 1)
        self.assertEqual((root / "logs/progress").exists(), save_progress)

    def test_two_sources_and_untrusted_names(self):
        sources = (SOURCE, replace(SOURCE, name="../bad/温度", scope="C:/project"))
        for source in sources:
            plugin = Plugin(replace(CONFIG, source=source), read, Counter())
            with RecordingRuntime(plugin, root=self.root, save_progress=True, mode="debug") as host:
                self.assertEqual(host.snapshot().offset, 0)
                host.accept(replace(sample(1), source=source))
        files = list(self.path.parent.iterdir())
        self.assertEqual(len(files), 2)
        for path in files:
            self.assertRegex(path.name, r"^[0-9a-f]{64}\.sqlite3$")
        self.assertNotIn("温度", self.log.read_text("utf8"))

    def test_custom_storage_path_never_relocated(self):
        old = self.root / "old.db"
        with Runtime(self.plugin, old) as before:
            first = before.accept(sample(1))
        with RecordingRuntime(
            self.plugin,
            root=self.root,
            mode="debug",
            save_progress=True,
            path=old,
            store_factory=VerifiedJournal,
        ) as debug:
            self.assertEqual(debug.history(), (first,))
            second = debug.accept(sample(2))
        self.assertFalse(self.path.parent.exists())
        with Runtime(self.plugin, old) as old_host:
            self.assertEqual(old_host.history(), (first, second))

    def test_revision_change_and_corrupt_current_tail_are_checked(self):
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as host:
            host.accept(sample(1))
        changed = replace(self.plugin, rules=FastRules("v2"))
        with RecordingRuntime(changed, root=self.root, save_progress=True, mode="debug") as host:
            self.assertEqual(host.stats().startup_replay_rows, 1)
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            db.execute("UPDATE log SET body=x'01' WHERE n=1")
        with self.assertRaisesRegex(FormatError, "fast_checkpoint_mismatch"):
            RecordingRuntime(changed, root=self.root, save_progress=True, mode="debug")

    def test_invalid_options_do_not_touch_the_filesystem(self):
        for opts in ({"save_progress": 1}, {"path": self.path}, {"store_factory": VerifiedJournal}):
            with self.subTest(opts=opts), self.assertRaises(InvalidError):
                RecordingRuntime(self.plugin, root=self.root, **opts)
        self.assertFalse(self.logs.exists())

    def test_replacement_never_uses_progress_files(self):
        for enabled in (False, True):
            with (
                self.subTest(enabled=enabled),
                RecordingRuntime(self.plugin, root=self.root, mode="debug", save_progress=enabled) as host,
            ):
                host.accept(sample(1))
                before = host.snapshot()
                with (
                    patch.object(FastVerifiedJournal, "rows", side_effect=AssertionError("read history")),
                    self.assertRaises(WorkerLostError),
                ):
                    host.accept_many((sample(2), sample(3, b"exit")))
                self.assertEqual(host.snapshot(), before)
                self.assertEqual(host.stats().worker_replacements, 1)
                host.accept(sample(2))
        self.assertIn("worker_disconnected", self.log.read_text("utf8"))
        self.assertIn("recovered", self.log.read_text("utf8"))

    def test_contract_signal_is_invalid_in_run_mode_or_on_a_successful_result(self):
        for mode, item in (("off", sample(1, b"stop")), ("debug", sample(1))):
            with self.subTest(mode=mode):
                self.check_invalid_signal(mode, item)

    def check_invalid_signal(self, mode, item):
        codec = Codec(())
        with closing(Session(CONFIG, read, Counter())) as local:
            body = codec.encode(local.accept(item))
            data = (len(body) | CONTRACT_REJECTED).to_bytes(4) + body + codec.encode(local.snapshot())
        with (
            RecordingRuntime(self.plugin, root=self.root, mode=mode, save_progress=True) as host,
            patch.object(Worker, "evaluate", return_value=data),
        ):
            with self.assertRaisesRegex(FormatError, "invalid_response"):
                host.accept(item)
            self.assertEqual(host.history(), ())
            self.assertEqual(host.stats().worker_replacements, 1)
            self.assertEqual(host.snapshot().offset, 0)
