"""一次启动对应唯一子进程和管道。仅父进程读写数据库。"""

import os
from collections.abc import Iterable, Iterator
from contextlib import closing, suppress
from dataclasses import astuple
from multiprocessing import context, get_context, parent_process
from threading import Thread
from typing import Any, Protocol

from blind_fate import (
    DivergedError,
    FullReplay,
    Gap,
    LimitViolation,
    Result,
    Rules,
    Sample,
    Session,
    Snapshot,
    ValueLimitError,
    ValueLimits,
)
from blind_fate.limits import MAX_RECORD_BYTES

from .codec import Codec
from .contracts import FormatError, Plugin, WorkerLostError, check_commit
from .deadline import Watchdog


class Port(Protocol):
    def fileno(self) -> int: ...
    def recv_bytes(self, maxlength: int | None = None) -> bytes: ...
    def send_bytes(self, buf: bytes) -> None: ...
    def recv(self) -> Any: ...
    def close(self) -> None: ...


class _WindowsPipe:
    """启动时直接把管道句柄复制到子进程，子进程提前退出时由系统回收。"""

    def __init__(self, port: Port):
        self.port = port

    def __reduce__(self) -> tuple[type[Port], tuple[int]]:
        process = context.get_spawning_popen()
        if process is None:
            raise WorkerLostError("spawn_required")
        return type(self.port), (process.duplicate_for_child(self.port.fileno()),)


def _wire_rows(port: Port) -> Iterator[bytes]:
    while row := port.recv_bytes(MAX_RECORD_BYTES):
        yield row


def _results(codec: Codec, rows: Iterator[bytes]) -> Iterator[Result[Any, Any, Any]]:
    for row in rows:
        result = codec.decode(row, Result)
        check_commit(result)
        yield result


class _ReplayRules:
    """Allow resume from a checkpoint explicitly trusted by the owning runtime."""

    def __init__(self, rules: Rules[Any, Any, Any]):
        self.initial = rules.initial
        self.advance = rules.advance


def _start(
    port: Port, plugin: Plugin[Any, Any, Any], codec: Codec, limits: ValueLimits
) -> Session[Any, Any, Any]:
    expected = port.recv_bytes(MAX_RECORD_BYTES)
    if not expected:
        return Session(plugin.config, plugin.decode, plugin.rules, limits=limits)
    base = port.recv_bytes(MAX_RECORD_BYTES)
    rows = _wire_rows(port)
    rules = plugin.rules
    if base and isinstance(rules, FullReplay):
        rules = _ReplayRules(rules)
    try:
        return Session.resume(
            plugin.config,
            plugin.decode,
            rules,
            _results(codec, rows),
            expected=codec.decode(expected, Snapshot),
            base=codec.decode(base, Snapshot) if base else None,
            limits=limits,
        )
    except Exception:
        # Finish the framed request without decoding or running any more rules.
        # Otherwise a broken pipe may mask an earlier replay rejection.
        for _ in rows:
            pass
        raise


def _stop_if_orphaned() -> None:
    parent = parent_process()
    if parent is not None:
        parent.join()
        os._exit(79)


def _evaluate(port: Port, session: Session[Any, Any, Any], codec: Codec) -> None:
    row = session.accept(port.recv())
    body = codec.encode(row)
    head = codec.encode(session.snapshot())
    prefix = b""
    violations = session.limit_violations()
    if violations:
        detail = codec.encode(astuple(violations[0]))
        prefix = b"!" + len(detail).to_bytes(4) + detail
    if len(prefix) + len(body) + len(head) + 4 > MAX_RECORD_BYTES:
        raise FormatError("oversized_response")
    port.send_bytes(prefix + len(body).to_bytes(4) + body + head)


def unpack_response(codec: Codec, data: bytes, offset: int) -> tuple[bytes, LimitViolation | None]:
    # Normal frames start with a 32-bit length below 64 MiB. Diagnostics never enter the log.
    if not data.startswith(b"!"):
        return data, None
    if len(data) < 5:
        raise FormatError("invalid_response")
    end = 5 + int.from_bytes(data[1:5])
    if end > len(data):
        raise FormatError("invalid_response")
    fields = codec.decode(data[5:end], tuple)
    if (
        len(fields) != 6
        or tuple(map(type, fields[:5])) != (int, str, int, int, str)
        or type(fields[5]) not in (str, type(None))
        or fields[0] != offset
    ):
        raise FormatError("invalid_response")
    return data[end:], LimitViolation(*fields)


def _run(port: Port, plugin: Plugin[Any, Any, Any], limits: ValueLimits) -> None:
    codec = Codec(plugin.records)
    with closing(_start(port, plugin, codec, limits)) as session:
        port.send_bytes(codec.encode(session.snapshot()))
        while True:
            _evaluate(port, session, codec)


def serve(port: Port, plugin: Plugin[Any, Any, Any], limits: ValueLimits) -> None:
    Thread(target=_stop_if_orphaned, daemon=True).start()
    with closing(port), suppress(EOFError, OSError):
        try:
            _run(port, plugin, limits)
        except (EOFError, OSError):
            return
        except ValueLimitError as exc:
            port.send_bytes(b"!limit" + str(exc).encode("utf8"))
        except DivergedError as exc:
            cause = exc.__cause__
            detail = str(cause).encode("utf8") if isinstance(cause, ValueLimitError) else b""
            port.send_bytes(b"!format" + detail)
        except FormatError:
            port.send_bytes(b"!format")
        except Exception:
            port.send_bytes(b"!plugin")


def _reply(port: Port) -> bytes:
    data = port.recv_bytes(MAX_RECORD_BYTES)
    if data.startswith(b"!format"):
        raise FormatError(("incompatible_data " + data[7:].decode("utf8")).rstrip())
    if data.startswith(b"!limit"):
        raise WorkerLostError("worker_failed " + data[6:].decode("utf8"))
    if data == b"!plugin":
        raise WorkerLostError("worker_failed")
    return data


class Worker:
    def __init__(self, plugin: Plugin[Any, Any, Any], limits: ValueLimits):
        ctx = get_context("spawn")
        self._port, remote = ctx.Pipe()
        endpoint = _WindowsPipe(remote) if os.name == "nt" else remote
        self._process = ctx.Process(target=serve, args=(endpoint, plugin, limits), daemon=True)
        try:
            self._process.start()
        except Exception:
            self._port.close()
            raise WorkerLostError("spawn_failed") from None
        finally:
            remote.close()
        self.pid = self._process.pid or 0

        self._monitor = Watchdog(self._process.kill)

    def boot(
        self, checkpoint: bytes | None, rows: Iterable[bytes], ms: int, base: bytes | None = None
    ) -> bytes:
        with self._monitor.guard(ms):
            self._port.send_bytes(checkpoint or b"")
            if checkpoint is None:
                return _reply(self._port)
            self._port.send_bytes(base or b"")
            for row in rows:
                self._port.send_bytes(row)
            self._port.send_bytes(b"")
            return _reply(self._port)

    def evaluate(self, item: Sample | Gap, ms: int) -> bytes:
        with self._monitor.guard(ms):
            self._port.send(item)
            return _reply(self._port)

    def close(self) -> None:
        self._monitor.close()
        self._port.close()
        self._process.join(0.3)
        if self._process.is_alive():
            self._process.kill()
            self._process.join(2)
        if self._process.is_alive():
            raise WorkerLostError("worker_exit_failed")
        self._process.close()
