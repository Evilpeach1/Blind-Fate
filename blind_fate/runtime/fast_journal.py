"""Resume verified SQLite streams without reading the covered prefix on startup."""

import sqlite3
from hashlib import sha256

from .contracts import FormatError, StorageError
from .journal import VerifiedJournal, checkpoint_seal, write_journal_index


class FastVerifiedJournal(VerifiedJournal):
    """Trust the last atomically verified tip for a matching replay revision."""

    def checkpoint(self) -> tuple[int, bytes | None]:
        try:
            row = self._db.execute(
                "SELECT config,n,snap,(SELECT min(n) FROM log),(SELECT max(n) FROM log) FROM tip WHERE id=1"
            ).fetchone()
        except sqlite3.Error as error:
            raise StorageError("journal_read") from error
        if not row or row[0] != self._identity:
            raise FormatError("inconsistent_tip")
        _, count, head, first, last = row
        if (count, head, first, last) == (0, None, None, None):
            return 0, None
        if type(count) is not int or count < 1 or type(head) is not bytes or first != 1 or last != count:
            raise FormatError("inconsistent_tip")
        return count, head

    def load_checkpoint(self, through: int) -> tuple[int, bytes | None]:
        if not self._tag:
            return 0, None
        try:
            if not self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fast_tip_v1'"
            ).fetchone():
                return self._load_legacy(through)
            row = self._db.execute("SELECT n,revision,digest,tail FROM fast_tip_v1 WHERE id=1").fetchone()
            if not row or type(row[0]) is not int or not 0 < row[0] <= through:
                raise FormatError("fast_checkpoint_mismatch")
            n, revision, digest, tail = row
            if n < through:
                self._verify_prefix(through)
                return 0, None
            return self._match(through, revision, digest, tail)
        except sqlite3.Error as error:
            raise StorageError("fast_checkpoint_read") from error

    def _load_legacy(self, through: int) -> tuple[int, bytes | None]:
        # The legacy index can be reused after verifying its actual prefix once.
        offset, body = super().load_checkpoint(through)
        self._anchor = 0
        return offset, body

    def _match(self, through: int, tag: bytes, digest: bytes, tail: bytes) -> tuple[int, bytes | None]:
        row = self._db.execute(
            "SELECT n,revision,body,seal,(SELECT snap FROM tip WHERE id=1 AND n=?),"
            "(SELECT body FROM log WHERE n=?) FROM verified_tip WHERE id=1",
            (through, through),
        ).fetchone()
        if not row:
            raise FormatError("fast_checkpoint_mismatch")
        n, revision, body, seal, head, last = row
        if revision != tag:
            # An older host may have re-verified the same history under another revision.
            self._verify_prefix(through)
            return 0, None
        if (
            n != through
            or type(body) is not bytes
            or body != head
            or type(digest) is not bytes
            or len(digest) != 32
            or type(tag) is not bytes
            or checkpoint_seal(tag, digest, body) != seal
            or type(last) is not bytes
            or sha256(last).digest() != tail
        ):
            raise FormatError("fast_checkpoint_mismatch")
        if tag != self._tag:
            self._verify_prefix(through)
            return 0, None
        self._digest = digest
        self._checked = self._anchor = through
        return through, body

    def _read_tail(self, n: int) -> bytes:
        # Only startup confirmation of an older or reverified journal needs this lookup.
        row = self._db.execute("SELECT body FROM log WHERE n=?", (n,)).fetchone()
        if not row or type(row[0]) is not bytes:
            raise FormatError("fast_checkpoint_mismatch")
        return row[0]

    def _write(self, n: int, data: bytes, last: bytes | None = None) -> None:
        super()._write(n, data)
        tail = self._read_tail(n) if last is None else last
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS fast_tip_v1("
            "id INTEGER PRIMARY KEY CHECK(id=1),n INTEGER NOT NULL,revision BLOB NOT NULL,"
            "digest BLOB NOT NULL,tail BLOB NOT NULL) STRICT"
        )
        write_journal_index(
            self._db,
            "INSERT OR REPLACE INTO fast_tip_v1 VALUES(1,?,?,?,?)",
            (n, self._tag, self._digest, sha256(tail).digest()),
        )

    def _after_append(self, offset: int, checkpoint: bytes, results: tuple[bytes, ...]) -> None:
        if self._tag:
            self._write(offset, checkpoint, results[-1])
