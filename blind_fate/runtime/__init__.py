"""可选运行层负责隔离插件进程和持久化处理结果。"""

from typing import TYPE_CHECKING

from .codec import Codec
from .contracts import (
    BatchStore,
    CheckpointStore,
    ContractError,
    DeadlineError,
    FormatError,
    HostError,
    Limits,
    Plugin,
    StaleWriterError,
    Stats,
    StorageError,
    Store,
    VerifiedStore,
    VersionedRules,
    WorkerLostError,
)
from .latest import Latest, Token

if TYPE_CHECKING:
    from .diagnostics import DevelopmentLog
    from .engine import Runtime
    from .fast_journal import FastVerifiedJournal
    from .journal import CheckpointJournal, VerifiedJournal
    from .recording import RecordingRuntime

__all__ = (
    "CheckpointJournal",
    "CheckpointStore",
    "ContractError",
    "Codec",
    "FastVerifiedJournal",
    "VerifiedJournal",
    "VerifiedStore",
    "VersionedRules",
    "BatchStore",
    "DeadlineError",
    "DevelopmentLog",
    "FormatError",
    "HostError",
    "Latest",
    "Token",
    "Limits",
    "Plugin",
    "RecordingRuntime",
    "Runtime",
    "StaleWriterError",
    "Stats",
    "Store",
    "StorageError",
    "WorkerLostError",
)


def __getattr__(name: str) -> object:
    """只读查询和编解码无需加载写入或进程管理代码。"""
    if name == "DevelopmentLog":
        from .diagnostics import DevelopmentLog

        return DevelopmentLog
    if name == "Runtime":
        from .engine import Runtime

        return Runtime
    if name == "CheckpointJournal":
        from .journal import CheckpointJournal

        return CheckpointJournal
    if name == "VerifiedJournal":
        from .journal import VerifiedJournal

        return VerifiedJournal
    if name == "FastVerifiedJournal":
        from .fast_journal import FastVerifiedJournal

        return FastVerifiedJournal
    if name == "RecordingRuntime":
        from .recording import RecordingRuntime

        return RecordingRuntime
    raise AttributeError(name)


def __dir__() -> list[str]:
    return sorted(__all__)
