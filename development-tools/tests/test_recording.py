"""Recording choices preserve runtime guarantees and keep diagnostics separate."""

import logging
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate import Decoded, Gap, InvalidError
from blind_fate.runtime import HostError, Plugin, RecordingRuntime, Runtime, WorkerLostError
from blind_fate.runtime.worker import Worker

from .support import CONFIG, Counter, read, sample

PRIVATE_DETAIL = "private-exception-detail"
PRIVATE_INPUT = b"private-decoder-input"


def recording_read(item):
    if item.content == PRIVATE_INPUT:
        raise RuntimeError(PRIVATE_DETAIL)
    if item.content == b"invalid_decoded_value":
        return Decoded([1])
    if item.content == b"exit":
        os._exit(91)
    return read(item)


@contextmanager
def append_to(logger, path):
    handler = logging.FileHandler(path, mode="a", encoding="utf-8", delay=True)
    logger.addHandler(handler)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        handler.close()


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


class BrokenHandler(logging.Handler):
    def emit(self, record):
        raise OSError(PRIVATE_DETAIL)


class Recording(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.db"
        self.plugin = Plugin(CONFIG, recording_read, Counter())
        self.logger = logging.Logger("test-recording", level=logging.INFO)
        self.capture = Capture()
        self.logger.addHandler(self.capture)

    def assert_diagnostics(self, *expected):
        errors = [record for record in self.capture.records if record.levelno >= logging.ERROR]
        self.assertEqual(len(errors), len(expected))
        for record, parts in zip(errors, expected, strict=True):
            self.assert_record(record, parts)

    def assert_record(self, record, parts):
        for part in parts:
            self.assertIn(str(part), record.getMessage())
        self.assertEqual(record.levelno, logging.ERROR)
        self.assertIsNone(record.exc_info)
        self.assertNotIn(PRIVATE_DETAIL, str(record.__dict__))
        self.assertNotIn(PRIVATE_INPUT.decode("ascii"), str(record.__dict__))

    def assert_lifecycle(self, *messages):
        self.assertEqual(
            [r.getMessage() for r in self.capture.records if r.levelno == logging.INFO],
            list(messages),
        )

    def test_debug_appends_without_reading_previous_diagnostics(self):
        path = self.path.with_name("debug.log")
        sentinel = b"non-journal data: \xff\n"
        path.write_bytes(sentinel)
        for items in (
            (sample(1), Gap(), sample(2, PRIVATE_INPUT)),
            (sample(1, b"99"), sample(2, b"invalid_decoded_value")),
        ):
            with (
                append_to(self.logger, path),
                RecordingRuntime(self.plugin, mode="debug", logger=self.logger) as host,
            ):
                self.assertEqual(host.snapshot().offset, 0)
                self.assertEqual(host.stats().startup_replay_rows, 0)
                rows = host.accept_many(items)
                self.assertEqual([row.entry.offset for row in rows], list(range(1, len(items) + 1)))
        self.assert_lifecycle(*("stage=startup started", "stage=close stopped") * 2)
        self.assert_diagnostics(("decoder", 3, "decoder_failed"), ("contract", 2, "invalid_decoding"))
        self.assertEqual(
            path.read_bytes().splitlines(),
            [sentinel.rstrip(b"\n"), *(record.getMessage().encode() for record in self.capture.records)],
        )

    def test_successes_gaps_and_business_rejections_never_reach_the_logger(self):
        with RecordingRuntime(self.plugin, mode="debug", logger=self.logger) as host:
            result = host.accept(sample(1, b"987654321"))
            rows = host.accept_many((sample(2, b"42"), sample(3, b"stop"), sample(4, b"?"), Gap("private")))
            self.assertEqual(result.events, (987654321, False))
            self.assertEqual([row.status for row in rows], ["rejected", "rejected", "rejected", "gap"])
            self.assertEqual(host.diagnostic_dropped, 0)
        self.assert_lifecycle("stage=startup started", "stage=close stopped")
        self.assert_diagnostics()
        for record in self.capture.records:
            self.assertEqual(record.args, ())
            self.assertIsNone(record.exc_info)
            self.assertNotIn("987654321", repr(vars(record)))
            self.assertNotIn("private", repr(vars(record)))
            self.assertNotIn("sensor.missing", repr(vars(record)))

    def test_recording_modes_do_not_open_legacy_storage(self):
        with Runtime(self.plugin, self.path) as original:
            first = original.accept(sample(10))
            tip = original.snapshot()
        saved = self.path.read_bytes()
        for mode in ("debug", "errors", "off"):
            with (
                self.subTest(mode=mode),
                patch.object(sqlite3, "connect", side_effect=AssertionError("diagnostics opened SQLite")),
            ):
                self.capture.records.clear()
                self.exercise_ephemeral_mode(mode)
                self.assertEqual(self.path.read_bytes(), saved)
                with RecordingRuntime(self.plugin, mode=mode, logger=self.logger) as fresh:
                    self.assertEqual((fresh.snapshot().offset, fresh.snapshot().state), (0, 0))
        with Runtime(self.plugin, self.path) as restored:
            self.assertEqual(restored.snapshot(), tip)
            self.assertEqual(restored.history(), (first,))
        self.assertEqual(self.path.read_bytes(), saved)

    def exercise_ephemeral_mode(self, mode):
        with RecordingRuntime(self.plugin, mode=mode, logger=self.logger) as host:
            self.assertEqual(host.snapshot().offset, 0)
            with self.assertRaisesRegex(HostError, "^history_disabled$"):
                host.history()
            rows = host.accept_many(
                (
                    sample(1),
                    sample(1),
                    sample(2, b"?"),
                    sample(3, PRIVATE_INPUT),
                    sample(4, b"invalid_decoded_value"),
                )
            )
            self.assertEqual(
                tuple((row.entry.offset, row.status, row.entry.fault) for row in rows),
                (
                    (1, "accepted", None),
                    (2, "rejected", None),
                    (3, "rejected", None),
                    (4, "failed", "decoder_failed"),
                    (5, "rejected", "invalid_decoding"),
                ),
            )
            tip = host.snapshot()
            before = host.stats()
            with self.assertRaises(WorkerLostError):
                host.accept_many((sample(5, PRIVATE_INPUT), sample(6, b"exit")))
            self.assertEqual(host.snapshot(), tip)
            self.assertEqual(host.stats().committed, before.committed)
            self.assertEqual(host.stats().worker_replacements, before.worker_replacements + 1)
            retried = host.accept_many((sample(5), sample(6)))
            self.assertEqual(tuple(row.entry.offset for row in retried), (6, 7))
            self.assertEqual(tuple(row.state for row in retried), (2, 3))
        if mode == "debug":
            self.assert_lifecycle("stage=startup started", "stage=worker recovered", "stage=close stopped")
        else:
            self.assert_lifecycle()
        if mode == "off":
            self.assert_diagnostics()
            return
        self.assert_diagnostics(
            ("decoder", 4, "decoder_failed"),
            ("contract", 5, "invalid_decoding"),
            ("decoder", 6, "decoder_failed"),
            ("worker", "worker_disconnected"),
        )

    def test_invalid_choice_fails_before_runtime_start(self):
        with (
            patch.object(Runtime, "_start", side_effect=AssertionError("invalid options started runtime")),
            self.assertRaisesRegex(InvalidError, "^invalid_recording_mode$"),
        ):
            RecordingRuntime(self.plugin, mode="DEBUG", logger=self.logger)

    def test_startup_and_close_report_only_exception_type(self):
        error = RuntimeError(PRIVATE_DETAIL)
        with patch.object(Runtime, "_start", side_effect=error):
            for mode in ("off", "errors"):
                with self.subTest(mode=mode), self.assertRaises(RuntimeError) as failed:
                    RecordingRuntime(self.plugin, mode=mode, logger=self.logger)
                self.assertIs(failed.exception, error)
        host = RecordingRuntime(self.plugin, mode="errors", logger=self.logger)
        self.addCleanup(host.close)
        with patch.object(Worker, "close", side_effect=error), self.assertRaises(RuntimeError) as failed:
            host.close()
        self.assertIs(failed.exception, error)
        host.close()
        self.assert_diagnostics(("startup", "RuntimeError"), ("close", "RuntimeError"))
        self.assert_lifecycle()

    def test_broken_diagnostic_handler_preserves_returns_and_exceptions(self):
        self.logger.addHandler(BrokenHandler())
        with RecordingRuntime(self.plugin, mode="debug", logger=self.logger) as host:
            first = host.accept(sample(1, PRIVATE_INPUT))
            self.assertEqual(first.status, "failed")
            with self.assertRaisesRegex(WorkerLostError, "^rule_failure_uncommitted$") as caught:
                host.accept(sample(2, b"43"))
            self.assertEqual(caught.exception.args, ("rule_failure_uncommitted",))
            self.assertEqual(host.snapshot().offset, 1)
            self.assertEqual(host.accept(sample(2)).entry.offset, 2)
        self.assertEqual(host.diagnostic_error, "OSError")
        self.assertEqual(host.diagnostic_dropped, 5)
        self.assert_lifecycle("stage=startup started", "stage=worker recovered", "stage=close stopped")
        self.assert_diagnostics(("decoder", "decoder_failed"), ("rules", "rule_failure_uncommitted"))
