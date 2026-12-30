"""Choose progress storage and development logging independently for each runtime."""

from collections.abc import Callable
from logging import Logger
from pathlib import Path
from typing import Literal

from blind_fate import InvalidError, Result, SessionConfig
from blind_fate.limits import DEFAULT_PAGE

from .contracts import E, HostError, Limits, Plugin, S, Store, V
from .diagnostics import DevelopmentLog, Diagnostics
from .engine import DEFAULT_LIMITS, Runtime
from .fast_journal import FastVerifiedJournal
from .journal import Journal
from .paths import check_path, progress_path


def _check_options(
    mode: str, save_progress: bool, root: Path | None, path: Path | None, store_factory: object
) -> None:
    if type(mode) is not str or mode not in ("debug", "errors", "off"):
        raise InvalidError("invalid_recording_mode")
    if type(save_progress) is not bool or root is not None and not isinstance(root, Path):
        raise InvalidError("invalid_configuration")
    if not save_progress and (path is not None or store_factory is not None):
        raise InvalidError("invalid_configuration")
    if path is not None and not isinstance(path, Path):
        raise InvalidError("invalid_configuration")
    if store_factory is not None and (path is None or not callable(store_factory)):
        raise InvalidError("invalid_configuration")
    if path is not None and (
        store_factory is None or isinstance(store_factory, type) and issubclass(store_factory, Journal)
    ):
        check_path(root or Path.cwd(), path)


def _storage(
    config: SessionConfig,
    root: Path | None,
    save_progress: bool,
    path: Path | None,
    store_factory: Callable[[Path, bytes], Store] | None,
) -> tuple[Path | None, Callable[[Path, bytes], Store] | None]:
    if not save_progress:
        return None, None
    if path is None:
        return progress_path(root or Path.cwd(), config.source), FastVerifiedJournal
    if store_factory is not None:
        return path, store_factory
    return path, Journal


class RecordingRuntime(Runtime[S, V, E]):
    """Use a managed local progress file, an explicit store, or just the in-memory snapshot."""

    def __init__(
        self,
        plugin: Plugin[S, V, E],
        *,
        mode: Literal["debug", "errors", "off"] = "off",
        logger: Logger | DevelopmentLog | None = None,
        limits: Limits = DEFAULT_LIMITS,
        root: Path | None = None,
        save_progress: bool = False,
        path: Path | None = None,
        store_factory: Callable[[Path, bytes], Store] | None = None,
    ):
        _check_options(mode, save_progress, root, path, store_factory)
        if (
            type(plugin) is not Plugin
            or type(plugin.config) is not SessionConfig
            or type(limits) is not Limits
        ):
            raise InvalidError("invalid_runtime")
        self._diagnostics = None
        if mode != "off":
            self._diagnostics = Diagnostics(
                plugin.config.revision, root, logger, errors_only=mode == "errors"
            )
        try:
            location, factory = _storage(plugin.config, root, save_progress, path, store_factory)
            self._start(plugin, location, limits, factory, self._diagnostics)
        except BaseException as error:
            self._finish("startup", error)
            raise
        if self._diagnostics is not None:
            self._diagnostics.lifecycle("startup", "started")

    @property
    def diagnostic_error(self) -> str | None:
        """Last asynchronous writer error, including any close timeout."""
        return self._diagnostics.logger.diagnostic_error if self._diagnostics is not None else None

    @property
    def diagnostic_dropped(self) -> int:
        """Development records lost to overload or a failed writer."""
        return self._diagnostics.logger.diagnostic_dropped if self._diagnostics is not None else 0

    def history(self, after: int = 0, limit: int = DEFAULT_PAGE) -> tuple[Result[S, V, E], ...]:
        try:
            return super().history(after, limit)
        except HostError as error:
            if self._store is not None and self._diagnostics is not None:
                self._diagnostics.failure("history", error)
            raise

    def _finish(self, stage: str, error: BaseException | None) -> None:
        if self._diagnostics is None:
            return
        if error is None:
            self._diagnostics.lifecycle(stage, "stopped")
        else:
            self._diagnostics.failure(stage, error)
        self._diagnostics.close()

    def _stop(self) -> None:
        if self._closed:
            super()._stop()
            return
        try:
            super()._stop()
        except BaseException as error:
            self._finish("close", error)
            raise
        self._finish("close", None)
