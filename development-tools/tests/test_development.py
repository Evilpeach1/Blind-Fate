"""Adversarial development sinks must never control progress or execution."""

from contextlib import closing
from logging import INFO, Handler, Logger
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, current_thread
from unittest import TestCase
from unittest.mock import patch

from blind_fate import InvalidError
from blind_fate.runtime import DevelopmentLog, Plugin, RecordingRuntime, Runtime, StorageError, diagnostics
from blind_fate.runtime.journal import Journal

from .support import CONFIG, Counter, read, sample


class Blocked(Handler):
    def __init__(self):
        super().__init__()
        self.entered = Event()
        self.release_write = Event()
        self.writer = None
        self.writes = 0
        self.timed_out = False

    def emit(self, record):
        self.writer = current_thread()
        self.entered.set()
        self.timed_out = not self.release_write.wait(20) or self.timed_out
        self.writes += 1


class Recursive(Handler):
    def emit(self, record):
        self.log.report("v1", "worker", "failed", failure="worker_failed")


class Development(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.log = self.root / "logs/development/blind-fate.log"
        self.plugin = Plugin(CONFIG, read, Counter())
        self.logger = Logger("test", INFO)

    def test_full_queue_and_stalled_handler_do_not_block_accept_or_confirmation(self):
        handler = Blocked()
        self.logger.addHandler(handler)
        path = self.root / "old.db"
        with RecordingRuntime(
            self.plugin, mode="debug", logger=self.logger, root=self.root, path=path, save_progress=True
        ) as host:
            try:
                self.assertTrue(handler.entered.wait(5))
                self.assertIsNot(handler.writer, current_thread())
                # Every malformed decoder invocation is a distinct observed failure.
                for i in range(0, 288, 32):
                    host.accept_many(tuple(sample(n, b"io") for n in range(i, i + 32)))
                self.assertEqual(host.diagnostic_dropped, 32)
                self.assertEqual(host.accept(sample(288)).state, 1)
                self.assertEqual(host.snapshot().offset, 289)
                self.assertEqual(len(host.history(287)), 2)
                self.assertEqual(handler.writes, 0)
            finally:
                handler.release_write.set()
        self.assertFalse(handler.timed_out)
        self.assertFalse(handler.writer.is_alive())
        self.assertIsNone(host.diagnostic_error)
        self.assertEqual(handler.writes + host.diagnostic_dropped, 290)
        with Runtime(self.plugin, path) as restored:
            self.assertEqual(restored.snapshot(), host.snapshot())

    def test_close_timeout_is_observable_and_writer_releases_after_unblock(self):
        handler = Blocked()
        self.logger.addHandler(handler)
        log = DevelopmentLog(self.root, logger=self.logger)
        try:
            log.report("v1", "startup", "started")
            self.assertTrue(handler.entered.wait(5))
            log.close()
            self.assertEqual(log.diagnostic_error, "TimeoutError")
            self.assertFalse(handler.timed_out)
        finally:
            handler.release_write.set()
            log.close()
        self.assertFalse(handler.writer.is_alive())
        self.assertEqual(handler.writes, 1)

    def test_handler_cannot_recursively_log_errors(self):
        handler = Recursive()
        self.logger.addHandler(handler)
        with DevelopmentLog(self.root, logger=self.logger) as log:
            handler.log = log
            log.report("v1", "startup", "started")
            log.report("v1", "close", "stopped")
        self.assertEqual(log.diagnostic_dropped, 2)

    def test_unavailable_background_thread_does_not_disable_progress(self):
        with patch.object(diagnostics.Thread, "start", side_effect=RuntimeError("private")):
            logger = DevelopmentLog(self.root)
        with (
            logger,
            RecordingRuntime(
                self.plugin, mode="debug", logger=logger, root=self.root, save_progress=True
            ) as host,
        ):
            result = host.accept(sample(1))
        self.assertEqual(logger.diagnostic_error, "RuntimeError")
        self.assertEqual(logger.diagnostic_dropped, 2)
        self.assertFalse(self.log.exists())
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as saved:
            self.assertEqual(saved.history(), (result,))

    def test_failed_file_open_does_not_disrupt_progress(self):
        self.log.parent.mkdir(parents=True)
        self.log.mkdir()
        with RecordingRuntime(self.plugin, mode="debug", root=self.root, save_progress=True) as host:
            result = host.accept(sample(1))
        self.assertEqual(host.diagnostic_error, "OSError")
        self.assertEqual(host.diagnostic_dropped, 2)
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as restored:
            self.assertEqual(restored.history(), (result,))

    def test_rotation_and_old_log_bytes_do_not_affect_saved_progress(self):
        with RecordingRuntime(self.plugin, root=self.root, save_progress=True) as saved:
            saved.accept(sample(1))
        (progress,) = (self.root / "logs/progress").iterdir()
        before = progress.read_bytes()
        for _ in range(3):
            self.log.parent.mkdir(parents=True, exist_ok=True)
            self.log.write_bytes(b"\xff" * 1_048_576)
            with RecordingRuntime(self.plugin, root=self.root, mode="debug") as host:
                self.assertEqual(host.snapshot().offset, 0)
            self.assertIsNone(host.diagnostic_error)
        self.assertEqual(
            sorted(path.name for path in self.log.parent.iterdir()),
            ["blind-fate.log", "blind-fate.log.1", "blind-fate.log.2"],
        )
        self.assertEqual(progress.read_bytes(), before)
        self.assertRegex(self.log.read_text("utf8"), r"^\d{4}-\d{2}-\d{2} \d\d:\d\d:\d\d,")
        self.assertEqual(len(self.log.read_bytes().splitlines()), 2)

    def test_ordinary_traffic_writes_only_lifecycle_events(self):
        with RecordingRuntime(self.plugin, root=self.root, mode="debug") as host:
            for i in range(0, 1024, 32):
                host.accept_many(tuple(sample(n) for n in range(i, i + 32)))
            self.assertEqual(host.snapshot().state, 1024)
        self.assertEqual(host.diagnostic_dropped, 0)
        lines = self.log.read_text("utf8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].endswith("stage=startup started"))
        self.assertTrue(lines[-1].endswith("stage=close stopped"))

    def test_handler_write_failure_is_counted_without_masking_storage_failure(self):
        error = StorageError("commit_unconfirmed private-text")
        with (
            patch.object(diagnostics.RotatingFileHandler, "handle", side_effect=OSError("private-text")),
            patch.object(Journal, "commit", side_effect=error),
            RecordingRuntime(self.plugin, root=self.root, mode="debug", save_progress=True) as host,
            self.assertRaises(StorageError) as caught,
        ):
            host.accept(sample(1))
        self.assertIs(caught.exception, error)
        self.assertEqual(host.diagnostic_error, "OSError")
        self.assertEqual(host.diagnostic_dropped, 3)
        self.assertEqual(host.snapshot().offset, 0)

    def test_invalid_log_paths_cannot_overwrite_progress(self):
        self.log.parent.mkdir(parents=True)
        self.log.write_bytes(b"original")
        for mode in ("debug", "off"):
            with self.subTest(mode=mode), self.assertRaisesRegex(InvalidError, "invalid_configuration"):
                RecordingRuntime(self.plugin, root=self.root, path=self.log, save_progress=True, mode=mode)
        self.assertEqual(self.log.read_bytes(), b"original")

    def test_unrecognized_codes_and_sources_do_not_enter_diagnostics(self):
        with DevelopmentLog(self.root) as log:
            with self.assertRaises(InvalidError):
                log.loaded("v1", "invalid\nother", "rules")
            log.load_failed("unknown", "secret", "bad\nsource", "temperature=75")
            with self.assertRaises(InvalidError):
                log.report("v1", "worker", "failed", failure="private_detail")
            with self.assertRaises(InvalidError):
                log.report("v1", "worker", "failed", offset="private")
            with self.assertRaises(InvalidError):
                log.report("v1", "temperature", "failed")
        self.assertEqual(len(self.log.read_text("utf8").splitlines()), 1)
        self.assertTrue(
            self.log.read_text("utf8").strip().endswith("stage=assembly failed code=activation_failed")
        )

    def test_shared_writer_keeps_independent_runtime_lifetimes(self):
        with (
            DevelopmentLog(self.root) as logger,
            closing(RecordingRuntime(self.plugin, mode="debug", logger=logger)) as first,
        ):
            with RecordingRuntime(
                self.plugin, mode="debug", logger=logger, root=self.root, save_progress=True
            ) as second:
                self.assertEqual(first.accept(sample(1)), second.accept(sample(1)))
            first.accept(sample(2, b"io"))
        self.assertEqual(len(self.log.read_text("utf8").splitlines()), 5)
        self.assertIn("decoder_failed offset=2", self.log.read_text("utf8"))
