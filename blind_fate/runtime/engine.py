"""运行插件进程，提交成功后返回处理结果。"""

from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Lock
from time import perf_counter_ns
from types import TracebackType
from typing import Generic, Self

from blind_fate import (
    BusyError,
    ClosedError,
    FullReplay,
    Gap,
    InvalidError,
    LimitViolation,
    Result,
    Sample,
    Session,
    SessionConfig,
    Snapshot,
    Source,
)
from blind_fate.limits import (
    DEFAULT_PAGE,
    MAX_BATCH,
    MAX_BATCH_BYTES,
    MAX_BYTES,
    MAX_PAGE,
    MAX_RECORD_BYTES,
    MAX_STAMP,
)
from blind_fate.validation import matches_snapshot

from .codec import Codec, identity
from .contracts import (
    BatchStore,
    CheckpointStore,
    E,
    FormatError,
    Limits,
    Plugin,
    Response,
    S,
    Stats,
    Store,
    V,
    VerifiedStore,
    VersionedRules,
    WorkerLostError,
)
from .history import decode_result, read_rows
from .journal import Journal
from .worker import Worker, unpack_response

DEFAULT_LIMITS = Limits()


def _note_cleanup_error(error: BaseException, cleanup: BaseException) -> None:
    error.add_note(f"Resource cleanup failed ({type(cleanup).__name__}). Retry close().")


def _check_item(item: Sample | Gap) -> None:
    if type(item) is Gap:
        return
    if type(item) is not Sample or type(item.source) is not Source:
        raise InvalidError("invalid_input")
    if type(item.content) is not bytes or len(item.content) > MAX_BYTES:
        raise InvalidError("invalid_transport_payload")
    if any(type(v) not in (int, type(None)) for v in (item.sequence, item.sampled_ms)):
        raise InvalidError("invalid_transport_stamp")


class Runtime(Generic[S, V, E]):
    """每个实例持有一个存储连接、一个工作进程和最后一次提交的位置。"""

    def __init__(
        self,
        plugin: Plugin[S, V, E],
        path: Path,
        *,
        limits: Limits = DEFAULT_LIMITS,
        store_factory: Callable[[Path, bytes], Store] = Journal,
    ):
        if (
            type(plugin) is not Plugin
            or type(plugin.config) is not SessionConfig
            or type(limits) is not Limits
        ):
            raise InvalidError("invalid_runtime")
        self._plugin = plugin
        Session.validate_plugins(plugin.decode, plugin.rules)
        self._codec = Codec(plugin.records)
        self._limits = limits
        self._violations: list[LimitViolation] = []
        self._lock = Lock()
        self._closed = False
        self._store_closed = False
        self._last_error: str | None = None
        self._counts: Counter[str] = Counter()
        self._worker_ns = self._storage_ns = self._slowest = 0
        self._startup_mode = "empty"
        self._startup_replay_rows = 0
        self._worker_replacements = 0
        self._last_replacement_error: str | None = None
        self._worker: Worker | None = None
        with ExitStack() as stack:
            self._store: Store = store_factory(path, identity(self._codec, plugin.config, limits.values))
            stack.callback(self._store.close)
            worker = Worker(plugin, limits.values)
            self._worker = worker
            stack.callback(worker.close)
            self._checkpoint = self._boot(plugin.config, plugin.rules)
            stack.pop_all()

    def _boot(self, config: SessionConfig, rules: object) -> Snapshot[S, V]:
        count, head = self._store.checkpoint()
        self._validate_checkpoint(count, head)
        offset, base = 0, None
        verified = self._store if isinstance(self._store, VerifiedStore) else None
        revision = (
            rules.replay_revision if verified is not None and isinstance(rules, VersionedRules) else ""
        )
        if verified is not None and revision != "":
            verified.bind(revision)
            offset, base = self._load_checkpoint(count)
        elif verified is None and not isinstance(rules, FullReplay):
            offset, base = self._load_checkpoint(count)
        with read_rows(self._store, offset, count) as rows:
            data = self._active_worker().boot(head, rows, self._limits.startup_ms, base)
        snap = self._codec.decode(data, Snapshot)
        if (
            snap.config != config
            or snap.offset != count
            or snap.stopped
            or head is not None
            and head != data
        ):
            raise FormatError("wrong_checkpoint")
        if verified is not None and revision != "":
            verified.confirm(count, head)
        self._startup_mode = self._replay_mode(count, offset, verified, rules, revision)
        self._startup_replay_rows = count - offset
        return snap

    def _replay_mode(
        self, count: int, offset: int, verified: VerifiedStore | None, rules: object, revision: str
    ) -> str:
        if count == 0:
            return "empty"
        if verified is not None and isinstance(rules, VersionedRules) and revision == "":
            return "verified_fallback"
        if offset == 0:
            return "full_replay"
        return "verified_checkpoint" if verified is not None else "checkpoint"

    def _active_worker(self) -> Worker:
        worker = self._worker
        if worker is None:
            raise WorkerLostError("worker_unavailable")
        return worker

    def _replace_worker(self) -> None:
        self._close_worker()
        worker = Worker(self._plugin, self._limits.values)
        self._worker = worker
        checkpoint = self._codec.encode(self._checkpoint)
        base = self._base_checkpoint(checkpoint)
        restored = worker.boot(checkpoint, (), self._limits.startup_ms, base)
        if restored != checkpoint:
            raise FormatError("wrong_checkpoint")

    def _base_checkpoint(self, checkpoint: bytes) -> bytes | None:
        if self._checkpoint.offset:
            return checkpoint
        return None

    def _validate_checkpoint(self, offset: int, blob: bytes | None) -> None:
        if type(offset) is not int or not 0 <= offset <= MAX_STAMP or (offset == 0) != (blob is None):
            raise FormatError("invalid_checkpoint")
        if blob is None:
            return
        snapshot = self._codec.decode(blob, Snapshot)
        if type(snapshot.offset) is not int or snapshot.offset != offset or snapshot.stopped is not False:
            raise FormatError("checkpoint_offset_mismatch")

    def _load_checkpoint(self, count: int) -> tuple[int, bytes | None]:
        if not isinstance(self._store, CheckpointStore):
            return 0, None
        offset, blob = self._store.load_checkpoint(count)
        self._validate_checkpoint(offset, blob)
        if offset > count:
            raise FormatError("invalid_checkpoint")
        return offset, blob

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        try:
            self.close()
        except BaseException as cleanup:
            if exc is None:
                raise
            _note_cleanup_error(exc, cleanup)

    @contextmanager
    def _exclusive(self) -> Iterator[None]:
        if not self._lock.acquire(blocking=False):
            raise BusyError("runtime_busy")
        try:
            yield
        finally:
            self._lock.release()

    def _stop(self) -> None:
        self._closed = True
        try:
            self._close_worker()
        finally:
            if not self._store_closed:
                self._store.close()
                self._store_closed = True

    def _close_worker(self) -> None:
        if self._worker is not None:
            self._worker.close()
            self._worker = None

    def _stop_after_commit_error(self, error: BaseException) -> None:
        try:
            self._stop()
        except BaseException as cleanup:
            _note_cleanup_error(error, cleanup)

    def close(self) -> None:
        with self._exclusive():
            self._stop()

    def snapshot(self) -> Snapshot[S, V]:
        """最后一次本实例已确认的快照。关闭连接不封存逻辑流。"""
        with self._exclusive():
            return self._checkpoint

    def stats(self) -> Stats:
        with self._exclusive():
            return Stats(
                self._counts.total(),
                tuple(sorted(self._counts.items())),
                self._checkpoint.offset,
                self._worker.pid if self._worker is not None else 0,
                self._worker_ns,
                self._storage_ns,
                self._slowest,
                self._last_error,
                self._closed,
                self._startup_mode,
                self._startup_replay_rows,
                self._worker_replacements,
                self._last_replacement_error,
            )

    def limit_violations(self) -> tuple[LimitViolation, ...]:
        """Violations from the latest accept or accept_many call, in input order."""
        with self._exclusive():
            return tuple(self._violations)

    def _decode_candidate(
        self, item: Sample | Gap, previous: Snapshot[S, V], data: bytes
    ) -> Response[S, V, E]:
        data, violation = unpack_response(self._codec, data, previous.offset + 1)
        if violation is not None:
            self._violations.append(violation)
        split = 4 + int.from_bytes(data[:4])
        if not 4 < split < len(data):
            raise FormatError("invalid_response")
        body, head = data[4:split], data[split:]
        try:
            row = decode_result(
                self._codec,
                body,
                previous.config,
                previous.offset + 1,
                pending=True,
                limits=self._limits.values,
            )
        except WorkerLostError as exc:
            if violation is None:
                raise
            raise WorkerLostError(f"{exc} {violation}") from exc
        snap = self._codec.decode(head, Snapshot)
        if not matches_snapshot(previous, item, row, snap):
            raise FormatError("wrong_tip")
        return Response(row, snap, body, head)

    def accept(self, item: Sample | Gap) -> Result[S, V, E]:
        """单次接纳和落盘，调用期间不会等待其他输入。"""
        return self.accept_many((item,))[0]

    def _prepare(
        self, items: tuple[Sample | Gap, ...]
    ) -> tuple[tuple[Result[S, V, E], ...], tuple[bytes, ...], Snapshot[S, V], bytes]:
        rows = []
        encoded = []
        total = 0
        tip = self._checkpoint
        if len(items) > 1:
            data_rows = self._active_worker().evaluate_many(items, self._limits.request_ms)
        else:
            data_rows = iter((self._active_worker().evaluate(items[0], self._limits.request_ms),))
        for item, data in zip(items, data_rows, strict=True):
            response = self._decode_candidate(item, tip, data)
            tip = response.snapshot
            body = response.body
            total += len(body)
            if total > MAX_BATCH_BYTES:
                raise InvalidError("batch_result_too_large")
            rows.append(response.result)
            encoded.append(body)
        return tuple(rows), tuple(encoded), tip, response.head

    def _check_batch(self, items: tuple[Sample | Gap, ...]) -> None:
        if type(items) is not tuple or not 1 <= len(items) <= MAX_BATCH:
            raise InvalidError("invalid_batch")
        if self._checkpoint.offset + len(items) > MAX_STAMP:
            raise InvalidError("offset_exhausted")
        for item in items:
            _check_item(item)
        if sum(len(x.content) for x in items if type(x) is Sample) > MAX_BATCH_BYTES:
            raise InvalidError("batch_input_too_large")
        if len(items) > 1 and not isinstance(self._store, BatchStore):
            raise InvalidError("batch_not_supported")

    def accept_many(self, items: tuple[Sample | Gap, ...]) -> tuple[Result[S, V, E], ...]:
        """只适用于已就绪的连续输入。数据库全批提交后才返回所有处理结果。"""
        with self._exclusive():
            self._violations.clear()
            if self._closed:
                raise ClosedError("runtime_closed")
            self._check_batch(items)
            start = perf_counter_ns()
            try:
                rows, encoded, tip, head = self._prepare(items)
            except Exception as exc:
                self._last_error = type(exc).__name__
                self._last_replacement_error = type(exc).__name__
                try:
                    self._replace_worker()
                    self._worker_replacements += 1
                except BaseException as replacement_error:
                    try:
                        self._stop()
                    except BaseException as close_error:
                        self._last_error = type(close_error).__name__
                        raise
                    self._last_error = type(replacement_error).__name__
                    raise
                raise
            except BaseException as exc:
                self._last_error = type(exc).__name__
                self._stop()
                raise
            middle = perf_counter_ns()
            try:
                self._commit(encoded, head)
                self._checkpoint = tip
            except BaseException as exc:
                self._last_error = type(exc).__name__
                self._stop_after_commit_error(exc)
                raise
            end = perf_counter_ns()
            self._worker_ns += middle - start
            self._storage_ns += end - middle
            self._slowest = max(self._slowest, end - start)
            self._counts.update(r.status for r in rows)
            return rows

    def _commit(self, encoded: tuple[bytes, ...], head: bytes) -> None:
        if len(encoded) == 1:
            self._store.commit(self._checkpoint.offset, encoded[0], head)
            return
        if not isinstance(self._store, BatchStore):
            raise InvalidError("batch_not_supported")
        self._store.commit_many(self._checkpoint.offset, encoded, head)

    def history(self, after: int = 0, limit: int = DEFAULT_PAGE) -> tuple[Result[S, V, E], ...]:
        """读取本实例确认过的处理结果。无自动重发。"""
        with self._exclusive():
            if self._closed:
                raise ClosedError("runtime_closed")
            if (
                type(after) is not int
                or not 0 <= after <= self._checkpoint.offset
                or type(limit) is not int
                or not 1 <= limit <= MAX_PAGE
            ):
                raise InvalidError("invalid_page")
            end = min(self._checkpoint.offset, after + limit)
            with read_rows(self._store, after, end) as rows:
                return self._page(rows, after)

    def _page(self, rows: Iterator[bytes], after: int) -> tuple[Result[S, V, E], ...]:
        result: list[Result[S, V, E]] = []
        used = 0
        for index, data in enumerate(rows, after + 1):
            if used + len(data) > MAX_RECORD_BYTES:
                break
            result.append(
                decode_result(self._codec, data, self._checkpoint.config, index, limits=self._limits.values)
            )
            used += len(data)
        return tuple(result)
