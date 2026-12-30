"""每个文件对应一份会话配置。记录位置、快照和处理结果在同一个事务内提交。"""

import sqlite3
from collections.abc import Generator, Iterator
from contextlib import ExitStack, closing, contextmanager
from hashlib import sha256
from pathlib import Path

from blind_fate import InvalidError
from blind_fate.limits import CHECKPOINT_INTERVAL, MAX_REVISION, MAX_STAMP
from blind_fate.values import valid_text

from .contracts import APP_ID, FORMAT_VERSION, FormatError, StaleWriterError, StorageError


@contextmanager
def _transaction(db: sqlite3.Connection) -> Iterator[None]:
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    finally:
        if db.in_transaction:
            db.execute("ROLLBACK")


def write_journal_index(db: sqlite3.Connection, sql: str, values: tuple[object, ...]) -> None:
    """索引写入也在原事务中。必须恰好写一行，不能由触发器代写或改写其他表。"""
    before = db.total_changes
    cursor = db.execute(sql, values)
    if cursor.rowcount != 1 or db.total_changes != before + 1:
        raise StorageError("unexpected_journal_changes")


def checkpoint_seal(revision: bytes, digest: bytes, data: bytes) -> bytes:
    return sha256(sha256(revision).digest() + digest + data).digest()


def _prepare(db: sqlite3.Connection, identity: bytes) -> None:
    db.execute("PRAGMA trusted_schema=OFF")
    db.execute("PRAGMA synchronous=EXTRA")
    if (
        db.execute("PRAGMA journal_mode").fetchone()[0] != "delete"
        or db.execute("PRAGMA synchronous").fetchone()[0] != 3
    ):
        raise StorageError("durability_unavailable")
    with _transaction(db):
        app = db.execute("PRAGMA application_id").fetchone()[0]
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if app == version == 0 and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
            db.execute(f"PRAGMA application_id={APP_ID}")
            db.execute(f"PRAGMA user_version={FORMAT_VERSION}")
            db.execute(
                "CREATE TABLE tip(id INTEGER PRIMARY KEY CHECK(id=1), config BLOB NOT NULL, n INTEGER NOT NULL, snap BLOB) STRICT"
            )
            db.execute("CREATE TABLE log(n INTEGER PRIMARY KEY, body BLOB NOT NULL) STRICT")
            db.execute("INSERT INTO tip VALUES(1,?,0,NULL)", (identity,))
        elif (app, version) != (APP_ID, FORMAT_VERSION):
            raise FormatError("unsupported_journal")
        if db.execute("SELECT config FROM tip WHERE id=1").fetchone() != (identity,):
            raise FormatError("config_mismatch")


class Journal:
    def __init__(self, path: Path, identity: bytes):
        try:
            with ExitStack() as stack:
                db = sqlite3.connect(path, timeout=0.75, isolation_level=None, check_same_thread=False)
                stack.callback(db.close)
                _prepare(db, identity)
                stack.pop_all()
        except sqlite3.Error:
            raise StorageError("journal_open") from None
        self._db = db
        self._identity = identity

    def checkpoint(self) -> tuple[int, bytes | None]:
        try:
            row = self._db.execute(
                "SELECT config,n,snap,(SELECT max(n) FROM log),(SELECT count(*) FROM log) FROM tip WHERE id=1"
            ).fetchone()
            if (
                not row
                or row[0] != self._identity
                or row[1] != row[4]
                or row[1] != (row[3] or 0)
                or ((row[2] is None) != (row[1] == 0))
            ):
                raise FormatError("inconsistent_tip")
            if row[2] is None:
                return 0, None
            return row[1], bytes(row[2])
        except sqlite3.Error:
            raise StorageError("journal_read") from None

    def rows(self, after: int, through: int) -> Iterator[bytes]:
        return self._iter_rows(after, through)

    def _iter_rows(self, after: int, through: int) -> Generator[bytes, None, None]:
        if after == through:
            return
        try:
            cursor = self._db.execute(
                "SELECT n,body FROM log WHERE n>? AND n<=? ORDER BY n", (after, through)
            )
            with closing(cursor):
                for index, payload in cursor:
                    after += 1
                    if after != index:
                        raise FormatError("journal_gap")
                    yield bytes(payload)
            if after != through:
                raise FormatError("truncated_journal")
        except sqlite3.Error:
            raise StorageError("journal_read") from None

    def _fold(self, start: int, end: int, digest: bytes) -> bytes:
        with closing(self._iter_rows(start, end)) as rows:
            for body in rows:
                digest = sha256(digest + body).digest()
        return digest

    def commit(self, previous: int, result: bytes, checkpoint: bytes) -> None:
        self.commit_many(previous, (result,), checkpoint)

    def _insert(self, previous: int, results: tuple[bytes, ...]) -> sqlite3.Cursor:
        if len(results) == 1:
            return self._db.execute("INSERT INTO log VALUES(?,?)", (previous + 1, results[0]))
        return self._db.executemany("INSERT INTO log VALUES(?,?)", enumerate(results, previous + 1))

    def commit_many(self, previous: int, results: tuple[bytes, ...], checkpoint: bytes) -> None:
        if not results:
            raise InvalidError("invalid_batch")
        try:
            with _transaction(self._db):
                before = self._db.total_changes
                update = self._db.execute(
                    "UPDATE tip SET n=n+?,snap=? WHERE id=1 AND config=? AND n=?",
                    (len(results), checkpoint, self._identity, previous),
                )
                if update.rowcount != 1:
                    raise StaleWriterError("commit_conflict")
                inserted = self._insert(previous, results)
                # A trigger can ignore an insert or change a row without raising a SQLite error.
                if inserted.rowcount != len(results) or self._db.total_changes - before != 1 + len(results):
                    raise StorageError("unexpected_journal_changes")
                self._after_append(previous + len(results), checkpoint, results)
        except sqlite3.Error:
            raise StorageError("commit_unconfirmed") from None

    def _after_append(self, offset: int, checkpoint: bytes, results: tuple[bytes, ...]) -> None:
        """可选的存储索引与当前处理结果共用事务。"""

    def close(self) -> None:
        self._db.close()


class CheckpointJournal(Journal):
    """可选的检查点索引。保留所有历史，核验检查点之前的历史字节，重放之后的记录。"""

    def __init__(self, path: Path, identity: bytes):
        super().__init__(path, identity)
        self._checkpoint_offset = 0
        self._checked = 0
        self._digest = sha256(identity).digest()

    def commit_many(self, previous: int, results: tuple[bytes, ...], checkpoint: bytes) -> None:
        saved = self._checkpoint_offset, self._checked, self._digest
        try:
            super().commit_many(previous, results, checkpoint)
        except BaseException:
            # The cache follows the whole transaction, including COMMIT and rollback.
            self._checkpoint_offset, self._checked, self._digest = saved
            raise

    def rows(self, after: int, through: int) -> Iterator[bytes]:
        # Extend the prefix during recovery. Paging an already covered range is read-only.
        with closing(self._iter_rows(after, through)) as rows:
            for index, body in enumerate(rows, after + 1):
                if index == self._checked + 1:
                    self._digest = sha256(self._digest + body).digest()
                    self._checked = index
                yield body

    def load_checkpoint(self, through: int) -> tuple[int, bytes | None]:
        try:
            if not self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='anchor'"
            ).fetchone():
                return 0, None
            row = self._db.execute("SELECT n,body,checksum FROM anchor WHERE id=1").fetchone()
            if not row or not 0 < row[0] <= through:
                raise FormatError("invalid_anchor")
            n, body, checksum = row
            digest = self._fold(0, n, sha256(self._identity).digest())
            if sha256(digest + body).digest() != checksum:
                raise FormatError("checkpoint_checksum_mismatch")
            self._checkpoint_offset = self._checked = n
            self._digest = digest
            return n, bytes(body)
        except sqlite3.Error:
            raise StorageError("checkpoint_read") from None

    def _after_append(self, offset: int, checkpoint: bytes, results: tuple[bytes, ...]) -> None:
        previous = offset - len(results)
        # Direct Store users can reopen and append without first requesting recovery rows.
        if self._checked < previous:
            self._digest = self._fold(self._checked, previous, self._digest)
        for body in results:
            self._digest = sha256(self._digest + body).digest()
        self._checked = offset
        if offset - self._checkpoint_offset < CHECKPOINT_INTERVAL:
            return
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS anchor(id INTEGER PRIMARY KEY CHECK(id=1), n INTEGER NOT NULL, body BLOB NOT NULL, checksum BLOB NOT NULL) STRICT"
        )
        write_journal_index(
            self._db,
            "INSERT OR REPLACE INTO anchor VALUES(1,?,?,?)",
            (offset, checkpoint, sha256(self._digest + checkpoint).digest()),
        )
        self._checkpoint_offset = offset


class VerifiedJournal(Journal):
    """Trust only a completed replay in the same application revision. Always hash the actual rows."""

    def __init__(self, path: Path, identity: bytes):
        super().__init__(path, identity)
        self._tag = b""
        self._digest = sha256(identity).digest()
        self._checked = 0
        self._anchor = 0
        self._scanning = True

    def bind(self, revision: str) -> None:
        if not valid_text(revision, MAX_REVISION):
            raise FormatError("invalid_replay_revision")
        self._tag = revision.encode("utf8")

    def _absorb(self, offset: int, body: bytes) -> None:
        if offset != self._checked + 1:
            raise FormatError("noncontiguous_audit")
        self._digest = sha256(self._digest + body).digest()
        self._checked = offset

    def _seal(self, data: bytes) -> bytes:
        return checkpoint_seal(self._tag, self._digest, data)

    def _verify_prefix(self, through: int) -> tuple[int, bytes, bytes, bytes] | None:
        """A revision controls reuse. Only the original seal can certify the stored bytes."""
        try:
            if not self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='verified_tip'"
            ).fetchone():
                return None
            row = self._db.execute("SELECT n,revision,body,seal FROM verified_tip WHERE id=1").fetchone()
            if not row or type(row[0]) is not int or not 0 < row[0] <= through:
                raise FormatError("bad_verified_tip")
            n, revision, body, seal = row
            if any(type(field) is not bytes for field in (revision, body, seal)):
                raise FormatError("bad_verified_tip")
            digest = self._fold(0, n, sha256(self._identity).digest())
            if checkpoint_seal(revision, digest, body) != seal:
                raise FormatError("verified_history_changed")
            return n, revision, body, digest
        except sqlite3.Error:
            raise StorageError("verified_read") from None

    def load_checkpoint(self, through: int) -> tuple[int, bytes | None]:
        verified = self._verify_prefix(through)
        if verified is None or not self._tag or verified[1] != self._tag:
            return 0, None
        n, _, body, self._digest = verified
        self._checked = self._anchor = n
        return n, body

    def rows(self, after: int, through: int) -> Iterator[bytes]:
        # Without a usable revision the host never calls load_checkpoint or confirm.
        # Check the existing seal once, even when replay cannot create a replacement.
        if self._scanning and not self._tag and after == 0:
            self._verify_prefix(MAX_STAMP)
            self._scanning = False
        with closing(self._iter_rows(after, through)) as rows:
            for i, raw in enumerate(rows, after + 1):
                if self._scanning and self._tag:
                    self._absorb(i, raw)
                yield raw

    def confirm(self, count: int, head: bytes | None) -> None:
        self._scanning = False
        if not self._tag or head is None or count == self._anchor:
            return
        if count != self._checked:
            raise FormatError("incomplete_audit")
        try:
            with _transaction(self._db):
                tip = self._db.execute("SELECT n,snap FROM tip WHERE id=1").fetchone()
                if tip != (count, head):
                    raise StaleWriterError("changed_during_replay")
                self._write(count, head)
        except sqlite3.Error:
            raise StorageError("verified_commit") from None

    def _write(self, n: int, data: bytes) -> None:
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS verified_tip(id INTEGER PRIMARY KEY CHECK(id=1),n INTEGER NOT NULL,revision BLOB NOT NULL,body BLOB NOT NULL,seal BLOB NOT NULL) STRICT"
        )
        write_journal_index(
            self._db,
            "INSERT OR REPLACE INTO verified_tip VALUES(1,?,?,?,?)",
            (n, self._tag, data, self._seal(data)),
        )
        self._anchor = n

    def commit_many(self, previous: int, results: tuple[bytes, ...], checkpoint: bytes) -> None:
        if not self._tag:
            super().commit_many(previous, results, checkpoint)
            return
        saved = self._checked, self._digest, self._anchor
        try:
            for i, raw in enumerate(results, previous + 1):
                self._absorb(i, raw)
            super().commit_many(previous, results, checkpoint)
        except BaseException:
            self._checked, self._digest, self._anchor = saved
            raise

    def _after_append(self, offset: int, checkpoint: bytes, results: tuple[bytes, ...]) -> None:
        if self._tag and offset - self._anchor >= CHECKPOINT_INTERVAL:
            self._write(offset, checkpoint)
