"""可选运行层负责隔离插件进程和持久化处理结果。"""

from typing import TYPE_CHECKING

from .codec import Codec
from .contracts import (
    BatchStore,
    CheckpointStore,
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
    from .engine import Runtime
    from .journal import CheckpointJournal, VerifiedJournal

__all__ = (
    "CheckpointJournal",
    "CheckpointStore",
    "Codec",
    "VerifiedJournal",
    "VerifiedStore",
    "VersionedRules",
    "BatchStore",
    "DeadlineError",
    "FormatError",
    "HostError",
    "Latest",
    "Token",
    "Limits",
    "Plugin",
    "Runtime",
    "StaleWriterError",
    "Stats",
    "Store",
    "StorageError",
    "WorkerLostError",
)


def __getattr__(name: str) -> object:
    """只读查询和编解码无需加载写入或进程管理代码。"""
    if name == "Runtime":
        from .engine import Runtime

        return Runtime
    if name == "CheckpointJournal":
        from .journal import CheckpointJournal

        return CheckpointJournal
    if name == "VerifiedJournal":
        from .journal import VerifiedJournal

        return VerifiedJournal
    raise AttributeError(name)


def __dir__() -> list[str]:
    return sorted(__all__)
