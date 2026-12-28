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
from blind_fate.runtime import Codec, HostError, Plugin, RecordingRuntime, Runtime, WorkerLostError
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
            for part in parts:
                self.assertIn(str(part), record.getMessage())
            self.assertEqual(record.levelno, logging.ERROR)
            self.assertIsNone(record.exc_info)
            self.assertNotIn(PRIVATE_DETAIL, str(record.__dict__))
            self.assertNotIn(PRIVATE_INPUT.decode("ascii"), str(record.__dict__))

    def assert_recorded(self, *rows):
        codec = Codec(self.plugin.records)
        self.assertEqual(
            [
                (record.levelno, record.getMessage())
                for record in self.capture.records
                if record.levelno < logging.ERROR
            ],
            [(logging.INFO, codec.encode(row).decode("utf-8")) for row in rows],
        )

    def test_debug_appends_without_reading_previous_diagnostics(self):
        path = self.path.with_name("debug.log")
        sentinel = b"non-journal data: \xff\n"
        path.write_bytes(sentinel)
        seen = ()
        for items in (
            (sample(1), Gap(), sample(2, PRIVATE_INPUT)),
            (sample(1, b"99"), sample(2, b"invalid_decoded_value")),
        ):
            before = path.read_bytes()
            with (
                append_to(self.logger, path) as handler,
                patch.object(handler, "_open", wraps=handler._open) as opened,
                RecordingRuntime(self.plugin, mode="debug", logger=self.logger) as host,
            ):
                opened.assert_not_called()
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(host.snapshot().offset, 0)
                self.assertEqual(host.stats().startup_replay_rows, 0)
                rows = host.accept_many(items)
                self.assertEqual([row.entry.offset for row in rows], list(range(1, len(items) + 1)))
                seen += rows
            self.assert_recorded(*seen)
        codec = Codec(self.plugin.records)
        self.assertEqual(path.read_bytes().splitlines(), [sentinel.rstrip(b"\n"), *map(codec.encode, seen)])
        self.assert_diagnostics()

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
        self.assert_recorded(*(rows + retried if mode == "debug" else ()))
        if mode == "errors":
            self.assert_diagnostics(
                ("accept", 4, "decoder_failed"),
                ("accept", 5, "invalid_decoding"),
                ("accept", "WorkerLostError"),
            )
        elif mode == "debug":
            self.assert_diagnostics(("accept", "WorkerLostError"))
        else:
            self.assert_diagnostics()

    def test_invalid_choice_fails_before_runtime_start(self):
        with (
            patch.object(
                Runtime, "__init__", side_effect=AssertionError("invalid options started runtime")
            ),
            self.assertRaisesRegex(InvalidError, "^invalid_recording_mode$"),
        ):
            RecordingRuntime(self.plugin, mode="DEBUG", logger=self.logger)

    def test_startup_and_close_report_only_exception_type(self):
        error = RuntimeError(PRIVATE_DETAIL)
        with patch.object(Runtime, "__init__", side_effect=error):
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
        self.assert_recorded()

    def test_broken_diagnostic_handler_preserves_returns_and_exceptions(self):
        self.logger.addHandler(BrokenHandler())
        with RecordingRuntime(self.plugin, mode="debug", logger=self.logger) as host:
            self.assertIsNone(host.diagnostic_error)
            first = host.accept(sample(1, PRIVATE_INPUT))
            self.assertEqual(first.status, "failed")
            self.assertEqual(host.diagnostic_error, "OSError")
            with self.assertRaisesRegex(WorkerLostError, "^rule_failure_uncommitted$") as caught:
                host.accept(sample(2, b"43"))
            self.assertEqual(caught.exception.__notes__, ["Diagnostic logging failed (OSError)."])
            self.assertEqual(host.snapshot().offset, 1)
            second = host.accept(sample(2))
            self.assertEqual(second.entry.offset, 2)
        self.assert_recorded(first, second)
        self.assert_diagnostics(("accept", "WorkerLostError"))
