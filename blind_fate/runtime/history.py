"""读完记录或提前退出时关闭迭代器。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from blind_fate import InvalidError, Result, SessionConfig, ValueLimitError, ValueLimits
from blind_fate.limits import MAX_RECORD_BYTES
from blind_fate.validation import validate_result

from .codec import Codec
from .contracts import DEFAULT_VALUES, FormatError, Store, check_commit


def decode_result(
    codec: Codec,
    body: bytes,
    config: SessionConfig,
    offset: int,
    *,
    project: Callable[[object], tuple[tuple[str, object], ...] | None] | None = None,
    pending: bool = False,
    limits: ValueLimits = DEFAULT_VALUES,
) -> Result[Any, Any, Any]:
    row = codec.decode(body, Result)
    try:
        validate_result(row, config, offset, project=project, limits=limits)
    except ValueLimitError as exc:
        code = "invalid_position" if pending else "wrong_page"
        raise FormatError(f"{code} {exc}") from exc
    except InvalidError as exc:
        raise FormatError("invalid_position" if pending else "wrong_page") from exc
    check_commit(row, pending=pending)
    return row


def _checked_rows(rows: Iterator[bytes], remaining: int) -> Iterator[bytes]:
    for row in rows:
        if not remaining:
            raise FormatError("unexpected_record")
        if type(row) is not bytes or not 0 < len(row) <= MAX_RECORD_BYTES:
            raise FormatError("invalid_record")
        remaining -= 1
        yield row
    if remaining:
        raise FormatError("truncated_journal")


@contextmanager
def read_rows(store: Store, after: int, through: int) -> Iterator[Iterator[bytes]]:
    rows = store.rows(after, through)
    try:
        checked = _checked_rows(rows, through - after)
        if after == through:
            # A new session has no replay request, so the worker will not consume this iterator.
            next(checked, None)
        yield checked
    finally:
        close = getattr(rows, "close", None)
        if callable(close):
            close()
