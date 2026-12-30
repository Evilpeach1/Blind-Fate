"""Bounded, write-only development logging. No application records enter the queue."""

from contextlib import suppress
from logging import ERROR, INFO, Formatter, Logger, LogRecord
from logging.handlers import RotatingFileHandler
from pathlib import Path
from queue import Full, Queue
from threading import Event, Lock, Thread, current_thread
from types import TracebackType
from typing import Self

from blind_fate import InvalidError
from blind_fate.values import code, natural

from .contracts import FormatError, HostError, StorageError, WorkerLostError
from .paths import development_path

# Only fixed protocol codes may cross the diagnostic boundary, even for third-party exceptions.
_MODULE_ERRORS = frozenset(
    {
        "missing_module",
        "ambiguous_module",
        "unsupported_api",
        "invalid_identifier",
        "invalid_source",
        "not_callable",
        "synchronous_required",
        "invalid_signature",
        "activation_failed",
        "expected_decoder",
        "expected_ruleset",
        "schema_mismatch",
        "invalid_records",
        "invalid_record",
        "record_name_conflict",
        "missing_contract_hook",
        "unsupported_contract_hook",
        "invalid_contract",
        "wrong_contract",
        "top_level_validator_required",
        "invalid_contract_plugin",
    }
)
_RUNTIME_ERRORS = frozenset(
    {
        "Exception",
        "WorkerLostError",
        "StorageError",
        "FormatError",
        "HostError",
        "InvalidError",
        "OSError",
        "RuntimeError",
        "invalid_runtime",
        "invalid_configuration",
        "invalid_input",
        "invalid_transport_payload",
        "invalid_transport_stamp",
        "invalid_record",
        "duplicate_record",
        "unregistered_record",
        "invalid_batch",
        "batch_input_too_large",
        "batch_result_too_large",
        "batch_not_supported",
        "invalid_decoding",
        "contract_rejected",
        "invalid_payload",
        "decoder_failed",
        "plugin_signature",
        "not_callable",
        "synchronous_value_required",
        "offset_exhausted",
        "runtime_closed",
        "runtime_busy",
        "spawn_failed",
        "spawn_required",
        "worker_deadline",
        "worker_disconnected",
        "worker_failed",
        "worker_exit_failed",
        "worker_unavailable",
        "rule_failure_uncommitted",
        "invalid_response",
        "invalid_position",
        "wrong_tip",
        "wrong_checkpoint",
        "checkpoint_offset_mismatch",
        "incompatible_data",
        "unsupported_journal",
        "config_mismatch",
        "inconsistent_tip",
        "journal_gap",
        "durability_unavailable",
        "journal_open",
        "journal_read",
        "commit_conflict",
        "commit_unconfirmed",
        "unexpected_journal_changes",
        "invalid_anchor",
        "checkpoint_checksum_mismatch",
        "checkpoint_read",
        "invalid_replay_revision",
        "noncontiguous_audit",
        "bad_verified_tip",
        "verified_history_changed",
        "verified_read",
        "incomplete_audit",
        "changed_during_replay",
        "verified_commit",
        "fast_checkpoint_mismatch",
        "fast_checkpoint_read",
        "wrong_page",
        "invalid_page",
        "unexpected_record",
        "truncated_journal",
    }
)


def error_code(error: BaseException) -> str:
    if not isinstance(error, HostError | InvalidError | RuntimeError | OSError):
        return "Exception"
    name = error.args[0] if error.args else None
    if type(name) is str and name.partition(" ")[0] in _RUNTIME_ERRORS:
        return name.partition(" ")[0]
    for kind in (
        WorkerLostError,
        StorageError,
        FormatError,
        HostError,
        InvalidError,
        OSError,
        RuntimeError,
    ):
        if isinstance(error, kind):
            return kind.__name__
    return "Exception"


class _FileHandler(RotatingFileHandler):
    def emit(self, record: LogRecord) -> None:
        """Rotate by encoded size and surface write errors to the queue consumer."""
        path = Path(self.baseFilename)
        line = (self.format(record) + self.terminator).encode()
        if path.exists() and path.stat().st_size + len(line) > self.maxBytes:
            self.doRollover()
        with path.open("ab") as output:
            output.write(line)


def _file_handler(root: Path) -> RotatingFileHandler:
    handler = _FileHandler(
        development_path(root), maxBytes=1_048_576, backupCount=2, encoding="utf-8", delay=True
    )
    handler.setFormatter(Formatter("%(asctime)s %(levelname)s pid=%(process)d %(message)s"))
    return handler


class DevelopmentLog:
    """Share a single rotating file writer across a project's explicitly selected modules."""

    def __init__(self, root: Path, *, logger: Logger | None = None):
        if not isinstance(root, Path):
            raise InvalidError("invalid_configuration")
        self._root = root.absolute()
        self._logger = logger
        self._handler: RotatingFileHandler | None = None
        self._queue: Queue[LogRecord | None] = Queue(maxsize=256)
        self._lock = Lock()
        self._closed = Event()
        self._dropped = 0
        self._error: str | None = None
        self._modules: dict[str, tuple[str, str]] = {}
        self._thread = Thread(target=self._run, daemon=True, name="blind-fate-development")
        try:
            self._thread.start()
        except (OSError, RuntimeError) as error:
            self._failed(error)
            self._closed.set()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    @property
    def diagnostic_error(self) -> str | None:
        with self._lock:
            return self._error

    @property
    def diagnostic_dropped(self) -> int:
        with self._lock:
            return self._dropped

    def _failed(self, error: Exception) -> None:
        with self._lock:
            self._error = type(error).__name__

    def _write(self, record: LogRecord) -> None:
        if self._logger is not None and self._logger.isEnabledFor(record.levelno):
            self._logger.handle(record)
        if self._logger is not None:
            return
        if self._handler is None:
            self._handler = _file_handler(self._root)
        self._handler.handle(record)

    def _run(self) -> None:
        try:
            while not self._closed.is_set() or not self._queue.empty():
                record = self._queue.get()
                if record is None:
                    return
                self._deliver(record)
        finally:
            self._release()

    def _deliver(self, record: LogRecord) -> None:
        try:
            self._write(record)
        except Exception as error:
            # User-supplied logging handlers can raise arbitrary exceptions.
            self.handle_error(error)

    def handle_error(self, error: Exception) -> None:
        """Account for one failed delivery without calling a handler again."""
        with self._lock:
            self._error = type(error).__name__
            self._dropped += 1

    def _release(self) -> None:
        if self._handler is None:
            return
        try:
            self._handler.close()
        except OSError as error:
            self._failed(error)

    def _send(self, level: int, message: str) -> None:
        record = LogRecord("blind_fate.runtime.recording", level, "", 0, message, (), None)
        with self._lock:
            if self._closed.is_set() or current_thread() is self._thread:
                self._dropped += 1
                return
            try:
                self._queue.put_nowait(record)
            except Full:
                self._dropped += 1

    def close(self) -> None:
        with self._lock:
            self._closed.set()
            # A full queue already guarantees a wakeup. The consumer drains it before exiting.
            with suppress(Full):
                self._queue.put_nowait(None)
        if current_thread() is self._thread or not self._thread.is_alive():
            return
        self._thread.join(timeout=1.0)
        if self._thread.is_alive():
            self._failed(TimeoutError())

    def loaded(self, revision: str, decoder: str, rules: str) -> None:
        """Bind only the two registered providers that completed assembly together."""
        if not code(revision) or not code(decoder) or not code(rules):
            raise InvalidError("invalid_configuration")
        self._modules[revision] = (decoder, rules)
        self._send(INFO, f"stage=assembly loaded decoder={decoder} rules={rules}")

    def load_failed(self, stage: str, failure: str, decoder: str = "", rules: str = "") -> None:
        if type(stage) is not str or stage not in ("selection", "decoder", "rules", "contract", "assembly"):
            stage = "assembly"
        reason = failure if type(failure) is str and failure in _MODULE_ERRORS else "activation_failed"
        message = f"stage={stage} failed code={reason}"
        if code(decoder):
            message += f" decoder={decoder}"
        if code(rules):
            message += f" rules={rules}"
        self._send(ERROR, message)

    def report(
        self, revision: str, stage: str, event: str, *, failure: str = "", offset: int | None = None
    ) -> None:
        if type(stage) is not str or stage not in (
            "startup",
            "close",
            "accept",
            "worker",
            "decoder",
            "rules",
            "contract",
            "storage",
            "history",
        ):
            raise InvalidError("invalid_configuration")
        if type(event) is not str or event not in ("started", "stopped", "recovered", "failed"):
            raise InvalidError("invalid_configuration")
        if type(failure) is not str or failure and failure not in _RUNTIME_ERRORS:
            raise InvalidError("invalid_configuration")
        if offset is not None and not natural(offset):
            raise InvalidError("invalid_configuration")
        message = f"stage={stage} {event}"
        if failure:
            message += " code=" + failure
        if offset is not None:
            message += f" offset={offset}"
        if revision in self._modules:
            decoder, rules = self._modules[revision]
            message += f" decoder={decoder} rules={rules}"
        self._send(ERROR if failure else INFO, message)


class Diagnostics:
    """Report observed operations for a single runtime without access to product values."""

    def __init__(
        self, revision: str, root: Path | None, logger: Logger | DevelopmentLog | None, *, errors_only: bool
    ):
        self.revision = revision
        self.errors_only = errors_only
        self._owned = not isinstance(logger, DevelopmentLog)
        self.logger = (
            logger
            if isinstance(logger, DevelopmentLog)
            else DevelopmentLog(root or Path.cwd(), logger=logger)
        )

    def close(self) -> None:
        if self._owned:
            self.logger.close()

    def lifecycle(self, stage: str, event: str) -> None:
        if not self.errors_only:
            self._report(stage, event)

    def _report(self, stage: str, event: str, failure: str = "", offset: int | None = None) -> None:
        try:
            self.logger.report(self.revision, stage, event, failure=failure, offset=offset)
        except Exception as error:
            # A custom reporter can fail synchronously, before anything reaches the queue.
            self.logger.handle_error(error)

    def failure(self, stage: str, error: BaseException) -> None:
        reason = error_code(error)
        if isinstance(error, WorkerLostError) and reason == "rule_failure_uncommitted":
            stage = "rules"
        elif isinstance(error, WorkerLostError):
            stage = "worker"
        elif isinstance(error, StorageError):
            stage = "storage"
        self._report(stage, "failed", reason)

    def fault(self, reason: str, offset: int) -> None:
        if reason == "decoder_failed":
            stage = "decoder"
        elif reason in ("invalid_decoding", "contract_rejected"):
            stage = "contract"
        elif reason == "invalid_payload":
            stage = "accept"
        else:
            return
        self._report(stage, "failed", reason, offset)
