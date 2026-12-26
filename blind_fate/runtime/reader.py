"""独立进程只读查询 SQLite 中已提交的结果。返回前释放所有数据库资源。"""

import sqlite3
from contextlib import closing
from pathlib import Path

from blind_fate import Invalid, Result, SessionConfig

from .codec import ReaderCodec, Record
from .contracts import APP_ID, FORMAT_VERSION, MAX_RECORD_BYTES, FormatError, StorageError
from .history import decode_result

__all__ = ["Reader", "Record"]


def _fields(value: object) -> object:
    """只计算原记录的字段值，不额外计算只读表示中的名称和包装元组。"""
    if type(value) is Record:
        return tuple(item for _, item in value.fields)
    return value


def _query(db: sqlite3.Connection, after: int | None) -> tuple[bytes, int, bytes | None]:
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("BEGIN")
    app = db.execute("PRAGMA application_id").fetchone()[0]
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if (app, version) != (APP_ID, FORMAT_VERSION):
        raise FormatError("unsupported_journal")
    row = db.execute(
        "SELECT config, n, (SELECT body FROM log WHERE n=?+1 AND length(body)<=?) "
        "FROM tip WHERE id=1 AND (snap IS NULL)=(n=0) "
        "AND n=coalesce((SELECT max(n) FROM log),0) "
        "AND NOT EXISTS(SELECT 1 FROM log WHERE n<=0)",
        (after, MAX_RECORD_BYTES),
    ).fetchone()
    if row is None or type(row[0]) is not bytes or type(row[1]) is not int or row[1] < 0:
        raise FormatError("inconsistent_tip")
    return row[0], row[1], row[2]


def _read(path: Path, after: int | None = None) -> tuple[bytes, int, bytes | None]:
    uri = path.as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=0.75, isolation_level=None)) as db:
            return _query(db, after)
    except sqlite3.Error as exc:
        raise StorageError("journal_read") from exc


class Reader:
    """绑定到指定会话。每次只取一条记录，调用方保留上次成功处理的位置。"""

    def __init__(self, path: Path):
        self._path = path.resolve()
        self._codec = ReaderCodec()
        self._identity, self._offset, _ = _read(self._path)
        self._config = self._codec.decode(self._identity, SessionConfig)

    @property
    def config(self) -> SessionConfig:
        return self._config

    @property
    def offset(self) -> int:
        count, _ = self._get()
        return count

    def _get(self, after: int | None = None) -> tuple[int, bytes | None]:
        identity, count, body = _read(self._path, after)
        if identity != self._identity:
            raise FormatError("config_mismatch")
        if count < self._offset:
            raise FormatError("truncated_journal")
        self._offset = count
        return count, body

    def read(self, after: int = 0) -> Result[object, object, object] | None:
        """返回 after 之后的一条记录。已读到末尾时返回 None。"""
        if type(after) is not int or not 0 <= after < 2**63:
            raise Invalid("invalid_page")
        count, body = self._get(after)
        if after > count:
            raise Invalid("invalid_page")
        if after == count:
            return None
        if body is None:
            raise FormatError("journal_gap")
        return decode_result(self._codec, body, self._config, after + 1, project=_fields)
