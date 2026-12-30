"""Keep commit failures primary and report cleanup failure types without record data."""

from pathlib import Path
from traceback import format_exception
from unittest import TestCase
from unittest.mock import Mock, patch

from blind_fate import ClosedError
from blind_fate.runtime import BatchStore, Plugin, Runtime, StorageError
from blind_fate.runtime import engine as engine_module
from blind_fate.runtime.codec import Codec
from blind_fate.runtime.worker import Worker

from .support import CONFIG, Counter, new, read, sample


class CommitCleanupTests(TestCase):
    def setUp(self):
        self.reference = new()
        self.addCleanup(self.reference.close)
        self.codec = Codec(())
        self.persisted_rows = []
        self.persisted_head = None
        self.commit_error = None
        self.persist_before_error = False
        self.failure = StorageError("commit_unconfirmed")
        self.worker = Mock(spec=Worker, pid=123)
        self.worker.boot.return_value = self.codec.encode(self.reference.snapshot())
        self.worker.evaluate.side_effect = self.evaluate
        self.worker.evaluate_many.side_effect = lambda items, ms: (
            self.evaluate(item, ms) for item in items
        )
        self.store = Mock(spec=BatchStore)
        self.store.checkpoint.side_effect = lambda: (len(self.persisted_rows), self.persisted_head)
        self.store.rows.side_effect = lambda after, through: iter(self.persisted_rows[after:through])
        self.store.commit.side_effect = lambda previous, row, head: self.commit_rows(previous, (row,), head)
        self.store.commit_many.side_effect = self.commit_rows
        with patch.object(engine_module, "Worker", return_value=self.worker):
            self.runtime = Runtime(
                Plugin(CONFIG, read, Counter()),
                Path("unused-commit-cleanup.db"),
                store_factory=lambda path, identity: self.store,
            )
        self.addCleanup(self.runtime.close)
        self.runtime.accept(sample(1))
        self.before = self.runtime.snapshot()
        self.before_stats = self.runtime.stats()
        self.before_rows = tuple(self.persisted_rows)

    def evaluate(self, item, ms):
        body = self.codec.encode(self.reference.accept(item))
        head = self.codec.encode(self.reference.snapshot())
        return len(body).to_bytes(4) + body + head

    def commit_rows(self, previous, rows, head):
        self.assertEqual(previous, len(self.persisted_rows))
        if self.commit_error is None or self.persist_before_error:
            self.persisted_rows.extend(rows)
            self.persisted_head = head
        if self.commit_error is not None:
            raise self.commit_error

    def test_worker_close_failure_preserves_commit_error(self):
        self.check_failure(worker_fails=True)

    def test_store_close_failure_preserves_commit_error(self):
        self.check_failure(store_fails=True)

    def test_both_close_failures_note_only_final_cleanup_type(self):
        self.check_failure(worker_fails=True, store_fails=True)

    def test_batch_commit_failure_preserves_error_and_retry_ownership(self):
        self.check_failure(worker_fails=True, store_fails=True, batch=True)

    def test_committed_but_unacknowledged_failure_remains_storage_error(self):
        self.check_failure(worker_fails=True, store_fails=True, persisted=True)

    def test_batch_committed_but_unacknowledged_failure_remains_storage_error(self):
        self.check_failure(worker_fails=True, store_fails=True, persisted=True, batch=True)

    def test_successful_cleanup_preserves_original_commit_cause(self):
        self.failure.__cause__ = OSError("transaction acknowledgement failed")
        self.check_failure()

    def test_successful_cleanup_after_uncertain_commit_keeps_storage_error(self):
        self.check_failure(persisted=True)

    def test_existing_commit_cause_survives_worker_close_failure(self):
        self.failure.__cause__ = OSError("original transaction failure")
        self.check_failure(worker_fails=True)

    def test_existing_commit_cause_survives_store_close_failure(self):
        self.failure.__cause__ = OSError("original transaction failure")
        self.check_failure(store_fails=True)

    def test_existing_commit_cause_survives_both_close_failures(self):
        self.failure.__cause__ = OSError("original transaction failure")
        self.check_failure(worker_fails=True, store_fails=True)

    def test_suppressed_journal_context_survives_cleanup_failure(self):
        self.failure.__context__ = OSError("original sqlite failure")
        self.failure.__suppress_context__ = True
        self.check_failure(worker_fails=True, store_fails=True)

    def test_existing_cause_context_and_notes_survive_cleanup_failure(self):
        self.failure.__cause__ = ValueError("original transaction cause")
        self.failure.__context__ = OSError("original transaction context")
        self.failure.add_note("Existing commit diagnostic")
        self.check_failure(worker_fails=True, store_fails=True)

    def test_unsuppressed_commit_context_survives_cleanup_failure(self):
        self.failure.__context__ = OSError("original transaction context")
        self.check_failure(store_fails=True)

    def test_store_reusing_commit_exception_does_not_create_self_cause(self):
        self.failure.__cause__ = OSError("original transaction failure")
        self.commit_error = self.failure
        self.capture_diagnostics()
        with patch.object(self.store, "close", side_effect=self.failure):
            with self.assertRaises(StorageError) as caught:
                self.runtime.accept(sample(2))
            self.assertIs(caught.exception, self.failure)
            self.assert_diagnostics(caught.exception, StorageError)
            self.assertFalse(self.runtime._store_closed)
            self.assert_failed_state()
        self.runtime.close()
        self.assertTrue(self.runtime._store_closed)
        self.assert_failed_state()

    def test_with_single_commit_error_survives_persistent_cleanup_failure(self):
        self.check_context_commit_failure()

    def test_with_batch_commit_error_survives_persistent_cleanup_failure(self):
        self.check_context_commit_failure(batch=True)

    def test_with_single_commit_error_survives_successful_exit_retry(self):
        self.check_context_commit_failure(retry_succeeds=True)

    def test_with_batch_commit_error_survives_successful_exit_retry(self):
        self.check_context_commit_failure(batch=True, retry_succeeds=True)

    def check_context_commit_failure(self, *, batch=False, retry_succeeds=False):
        self.failure.__cause__ = OSError("original transaction failure")
        self.failure.__context__ = ValueError("original transaction context")
        self.capture_diagnostics()
        self.commit_error = self.failure
        worker_error = RuntimeError("SECRET_WORKER_RECORD")
        store_error = OSError("SECRET_STORE_RECORD")
        worker_effect = [worker_error, None] if retry_succeeds else worker_error
        store_effect = [store_error, None] if retry_succeeds else store_error
        items = (sample(2), sample(3)) if batch else (sample(2),)
        with (
            patch.object(self.worker, "close", side_effect=worker_effect) as worker_close,
            patch.object(self.store, "close", side_effect=store_effect) as store_close,
        ):
            with self.assertRaises(StorageError) as caught, self.runtime:
                self.runtime.accept_many(items)
            self.assertIs(caught.exception, self.failure)
            self.assert_diagnostics(caught.exception, OSError, cleanup_count=1 if retry_succeeds else 2)
            self.assertEqual(worker_close.call_count, 2)
            self.assertEqual(store_close.call_count, 2)
            self.assertIs(self.runtime._worker, None if retry_succeeds else self.worker)
            self.assertEqual(self.runtime._store_closed, retry_succeeds)
            self.assert_failed_state()
        self.runtime.close()
        self.assertIsNone(self.runtime._worker)
        self.assertTrue(self.runtime._store_closed)
        self.assertEqual(tuple(self.persisted_rows), self.before_rows)
        self.assert_failed_state()

    def test_with_body_error_survives_cleanup_failure(self):
        for error_type in (ValueError, SystemExit):
            with self.subTest(error_type=error_type):
                self.failure = error_type("body failed")
                self.failure.__cause__ = OSError("original body cause")
                self.failure.__context__ = RuntimeError("original body context")
                self.capture_diagnostics()
                with (
                    patch.object(self.worker, "close", side_effect=RuntimeError("SECRET_WORKER_RECORD")),
                    patch.object(self.store, "close", side_effect=OSError("SECRET_STORE_RECORD")),
                ):
                    with self.assertRaises(error_type) as caught, self.runtime:
                        raise self.failure
                    self.assertIs(caught.exception, self.failure)
                    self.assert_diagnostics(caught.exception, OSError)
                    self.assertIs(self.runtime._worker, self.worker)
                    self.assertFalse(self.runtime._store_closed)
                    self.assertFalse(self.runtime._lock.locked())
                self.assertEqual(self.runtime.stats().last_error, self.before_stats.last_error)
        self.runtime.close()
        self.assertIsNone(self.runtime._worker)
        self.assertTrue(self.runtime._store_closed)

    def test_with_body_error_survives_successful_cleanup(self):
        self.failure = ValueError("body failed")
        self.failure.__cause__ = OSError("original body cause")
        self.capture_diagnostics()
        with self.assertRaises(ValueError) as caught, self.runtime:
            raise self.failure
        self.assertIs(caught.exception, self.failure)
        self.assert_diagnostics(caught.exception, None)
        self.assertIsNone(self.runtime._worker)
        self.assertTrue(self.runtime._store_closed)
        self.assertEqual(self.runtime.stats().last_error, self.before_stats.last_error)

    def test_with_no_body_error_propagates_close_failure(self):
        cleanup = OSError("SECRET_STORE_RECORD")
        with patch.object(self.store, "close", side_effect=cleanup):
            with self.assertRaises(OSError) as caught, self.runtime:
                pass
            self.assertIs(caught.exception, cleanup)
            self.assertEqual(getattr(cleanup, "__notes__", []), [])
            self.assertIsNone(self.runtime._worker)
            self.assertFalse(self.runtime._store_closed)
            self.assertFalse(self.runtime._lock.locked())
        self.runtime.close()
        self.assertTrue(self.runtime._store_closed)

    def check_failure(self, *, worker_fails=False, store_fails=False, persisted=False, batch=False):
        worker_error = RuntimeError("SECRET_WORKER_RECORD") if worker_fails else None
        store_error = OSError("SECRET_STORE_RECORD") if store_fails else None
        self.capture_diagnostics()
        self.commit_error = self.failure
        self.persist_before_error = persisted
        items = (sample(2), sample(3)) if batch else (sample(2),)
        with (
            patch.object(self.worker, "close", side_effect=worker_error) as worker_close,
            patch.object(self.store, "close", side_effect=store_error) as store_close,
        ):
            with self.assertRaises(StorageError) as caught:
                self.runtime.accept_many(items)
            self.assertIs(caught.exception, self.failure)
            cleanup = store_error or worker_error
            self.assert_diagnostics(caught.exception, type(cleanup) if cleanup is not None else None)
            self.assert_cleanup_contexts(worker_error, store_error)
            worker_close.assert_called_once_with()
            store_close.assert_called_once_with()
            self.assertIs(self.runtime._worker, self.worker if worker_fails else None)
            self.assertIs(self.runtime._store, self.store)
            self.assertEqual(self.runtime._store_closed, not store_fails)
            self.assert_failed_state()

        expected_rows = len(self.before_rows) + (len(items) if persisted else 0)
        self.assertEqual(len(self.persisted_rows), expected_rows)
        self.assertEqual(tuple(self.persisted_rows[: len(self.before_rows)]), self.before_rows)
        self.assertEqual(self.store.commit.call_count, 1 + int(not batch))
        self.assertEqual(self.store.commit_many.call_count, int(batch))
        calls = (self.store.commit.call_count, self.store.commit_many.call_count)
        self.runtime.close()
        self.assertIsNone(self.runtime._worker)
        self.assertTrue(self.runtime._store_closed)
        self.assertEqual(self.worker.close.call_count, int(worker_fails))
        self.assertEqual(self.store.close.call_count, int(store_fails))
        self.runtime.close()
        self.assertEqual(self.worker.close.call_count, int(worker_fails))
        self.assertEqual(self.store.close.call_count, int(store_fails))
        self.assertEqual((self.store.commit.call_count, self.store.commit_many.call_count), calls)
        self.assertEqual(len(self.persisted_rows), expected_rows)
        self.assert_failed_state()

    def capture_diagnostics(self):
        self.original_cause = self.failure.__cause__
        self.original_context = self.failure.__context__
        self.original_suppression = self.failure.__suppress_context__
        self.original_notes = list(getattr(self.failure, "__notes__", ()))

    def assert_diagnostics(self, error, cleanup_type, *, cleanup_count=1):
        self.assertIs(error.__cause__, self.original_cause)
        self.assertIs(error.__context__, self.original_context)
        self.assertEqual(error.__suppress_context__, self.original_suppression)
        expected_notes = list(self.original_notes)
        if cleanup_type is not None:
            expected_notes.extend(
                [f"Resource cleanup failed ({cleanup_type.__name__}). Retry close()."] * cleanup_count
            )
        self.assertEqual(getattr(error, "__notes__", []), expected_notes)
        rendered = "".join(format_exception(error))
        self.assertNotIn("SECRET_WORKER_RECORD", rendered)
        self.assertNotIn("SECRET_STORE_RECORD", rendered)

    def assert_cleanup_contexts(self, worker_error, store_error):
        # Python supplies these contexts when cleanup raises. Runtime must not rewrite them.
        if worker_error is not None:
            self.assertIsNone(worker_error.__cause__)
            self.assertIs(worker_error.__context__, self.failure)
        if store_error is not None:
            self.assertIsNone(store_error.__cause__)
            self.assertIs(store_error.__context__, worker_error or self.failure)

    def assert_failed_state(self):
        self.assertEqual(self.runtime.snapshot(), self.before)
        stats = self.runtime.stats()
        self.assertTrue(stats.closed)
        self.assertEqual(stats.last_error, type(self.failure).__name__)
        self.assertEqual(stats.committed, self.before_stats.committed)
        self.assertEqual(stats.counts, self.before_stats.counts)
        self.assertEqual(stats.last_offset, self.before_stats.last_offset)
        self.assertEqual(stats.worker_total_ns, self.before_stats.worker_total_ns)
        self.assertEqual(stats.storage_total_ns, self.before_stats.storage_total_ns)
        self.assertEqual(stats.slowest_ns, self.before_stats.slowest_ns)
        self.assertEqual(stats.worker_replacements, self.before_stats.worker_replacements)
        with self.assertRaises(ClosedError):
            self.runtime.accept(sample(4))
