"""Write optional diagnostics without using them to recover application state."""

from collections.abc import Iterator
from logging import INFO, Logger, getLogger
from pathlib import Path
from typing import Literal

from blind_fate import Gap, InvalidError, Result, Sample
from blind_fate.limits import DEFAULT_PAGE

from .contracts import E, HostError, Limits, Plugin, S, StaleWriterError, V
from .engine import DEFAULT_LIMITS, Runtime


def _check_mode(mode: object) -> None:
    if type(mode) is not str or mode not in ("debug", "errors", "off"):
        raise InvalidError("invalid_recording_mode")


class _VolatileStore:
    """Keep only the confirmed tip in memory for the owning Runtime."""

    def __init__(self, _path: Path, _identity: bytes):
        self._tip: tuple[int, bytes | None] = (0, None)

    def checkpoint(self) -> tuple[int, bytes | None]:
        return self._tip

    def rows(self, after: int, through: int) -> Iterator[bytes]:
        if after != through:
            raise HostError("history_disabled")
        return iter(())

    def commit(self, previous: int, result: bytes, checkpoint: bytes) -> None:
        self.commit_many(previous, (result,), checkpoint)

    def commit_many(self, previous: int, results: tuple[bytes, ...], checkpoint: bytes) -> None:
        if previous != self._tip[0]:
            raise StaleWriterError("commit_conflict")
        self._tip = (previous + len(results), checkpoint)

    def close(self) -> None:
        self._tip = (0, None)


class RecordingRuntime(Runtime[S, V, E]):
    """Run an in-memory session with optional write-only logging."""

    def __init__(
        self,
        plugin: Plugin[S, V, E],
        *,
        mode: Literal["debug", "errors", "off"],
        logger: Logger | None = None,
        limits: Limits = DEFAULT_LIMITS,
    ):
        _check_mode(mode)
        self._record_all = mode == "debug"
        self._diagnostic_error: str | None = None
        self._logger = logger
        if mode == "off":
            self._logger = None
        elif logger is None:
            self._logger = getLogger(__name__)
        try:
            super().__init__(plugin, Path(), limits=limits, store_factory=_VolatileStore)
        except Exception as error:
            self._report_exception("startup", error)
            raise

    @property
    def diagnostic_error(self) -> str | None:
        """Most recent exception raised while emitting diagnostics, if any."""
        return self._diagnostic_error

    def _emit(self, message: str, *args: object) -> str | None:
        if self._logger is None:
            return None
        try:
            self._logger.error(message, *args)
        except Exception as error:
            self._diagnostic_error = type(error).__name__
            return self._diagnostic_error
        return None

    def _report_exception(self, operation: str, error: Exception) -> None:
        failure = self._emit("%s failed (%s)", operation, type(error).__name__)
        if failure is not None:
            error.add_note(f"Diagnostic logging failed ({failure}).")

    def _emit_result(self, logger: Logger, row: Result[S, V, E]) -> None:
        try:
            if logger.isEnabledFor(INFO):
                logger.info("%s", self._codec.encode(row).decode("utf8"))
        except Exception as error:
            self._diagnostic_error = type(error).__name__

    def accept_many(self, items: tuple[Sample | Gap, ...]) -> tuple[Result[S, V, E], ...]:
        try:
            rows = super().accept_many(items)
        except Exception as error:
            self._report_exception("accept", error)
            raise
        logger = self._logger
        if logger is None:
            return rows
        for row in rows:
            if self._record_all:
                self._emit_result(logger, row)
            elif row.status == "failed" or row.entry.fault == "invalid_decoding":
                self._emit(
                    "accept offset=%d status=%s fault=%s", row.entry.offset, row.status, row.entry.fault
                )
        return rows

    def history(self, after: int = 0, limit: int = DEFAULT_PAGE) -> tuple[Result[S, V, E], ...]:
        raise HostError("history_disabled")

    def close(self) -> None:
        try:
            super().close()
        except Exception as error:
            self._report_exception("close", error)
            raise
