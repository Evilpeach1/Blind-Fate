"""可选运行层的公共契约。注册项和选项都没有全局状态。"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Generic, Protocol, TypeVar, runtime_checkable

from blind_fate import Decoded, Entry, FullReplay, Invalid, Result, Rules, Sample, SessionConfig, Snapshot

S = TypeVar("S")
V = TypeVar("V")
E = TypeVar("E")
MAX_RECORD_BYTES = 64 * 1024 * 1024
FORMAT_VERSION = 2
APP_ID = 0x42464146  # ASCII "BFAF"


class VersionedRules(FullReplay):
    """Require full replay unless the host has a verified checkpoint for this exact revision."""

    __slots__ = ()
    replay_revision: str


class HostError(RuntimeError):
    """运行层故障。以已提交的位置为准。"""


class WorkerLost(HostError):
    """工作进程已失效。此请求未提交。"""


class Deadline(WorkerLost):
    """超时的进程已隔离，不能继续向其发送数据。"""


class StorageError(HostError):
    """存储不可靠或确认状态不明。重新打开后读回核对。"""


class StaleWriter(StorageError):
    """本地会话落后于持久化位置。本次没有提交。"""


class FormatError(HostError):
    """结构、注册类型或版本不兼容。"""


def check_commit(result: Result[S, V, E], *, pending: bool = False) -> None:
    """解码异常可以落盘。规则执行失败的结果只能出现在同步会话里。"""
    if type(result.entry) is not Entry:
        raise FormatError("unexpected_entry")
    if result.status != "failed" or result.entry.fault is not None:
        return
    if pending:
        raise WorkerLost("rule_failure_uncommitted")
    raise FormatError("rule_failure_uncommitted")


@dataclass(frozen=True, slots=True)
class Plugin(Generic[S, V, E]):
    config: SessionConfig
    decode: Callable[[Sample], Decoded[V]]
    rules: Rules[S, V, E]
    records: tuple[type[object], ...] = ()


@dataclass(frozen=True, slots=True)
class Limits:
    startup_ms: int = 15000
    request_ms: int = 2000

    def __post_init__(self) -> None:
        if any(type(x) is not int or not 1 <= x <= 600000 for x in (self.startup_ms, self.request_ms)):
            raise Invalid("invalid_deadline")


@dataclass(frozen=True, slots=True)
class Stats:
    committed: int
    counts: tuple[tuple[str, int], ...]
    last_offset: int
    worker_pid: int
    worker_total_ns: int
    storage_total_ns: int
    slowest_ns: int
    last_error: str | None
    closed: bool


class Store(Protocol):
    def checkpoint(self) -> tuple[int, bytes | None]: ...
    def rows(self, after: int, through: int) -> Iterator[bytes]: ...
    def commit(self, previous: int, result: bytes, checkpoint: bytes) -> None: ...
    def close(self) -> None: ...


@runtime_checkable
class BatchStore(Store, Protocol):
    def commit_many(self, previous: int, results: tuple[bytes, ...], checkpoint: bytes) -> None: ...


@runtime_checkable
class CheckpointStore(Store, Protocol):
    def load_checkpoint(self, through: int) -> tuple[int, bytes | None]: ...


@runtime_checkable
class VerifiedStore(CheckpointStore, Protocol):
    """只返回已按当前规则版本验证过的检查点。运行层核对最终快照后才调用 confirm。"""

    def bind(self, revision: str) -> None: ...
    def confirm(self, count: int, head: bytes | None) -> None: ...


@dataclass(frozen=True, slots=True)
class Response(Generic[S, V, E]):
    result: Result[S, V, E]
    snapshot: Snapshot[S, V]
    body: bytes
    head: bytes
