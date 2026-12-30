"""一次启动对应唯一子进程和管道。仅父进程读写数据库。"""

import os
from collections.abc import Callable, Iterable, Iterator
from contextlib import ExitStack, closing, contextmanager, suppress
from dataclasses import astuple, replace
from multiprocessing import context, get_context, parent_process
from threading import Semaphore, Thread
from time import perf_counter_ns
from typing import Any, Protocol

from blind_fate import (
    Decoded,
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
from .contracts import ContractError, DeadlineError, FormatError, Plugin, WorkerLostError, check_commit
from .deadline import ExecutionDeadline, Watchdog

# Lengths are bounded to 64 MiB. The high bit marks a typed contract rejection
# without changing the frame size, the canonical result or the stored checkpoint.
CONTRACT_REJECTED = 1 << 31


class _Decoder:
    """Observe only the explicit contract exception, inside the isolated process."""

    def __init__(self, decode: Callable[[Sample], Decoded[Any]]):
        self.decode = decode
        self.rejected = False

    def __call__(self, sample: Sample) -> Decoded[Any]:
        try:
            return self.decode(sample)
        except ContractError:
            self.rejected = True
            raise


class Port(Protocol):
    def fileno(self) -> int: ...
    def poll(self, timeout: float = 0.0) -> bool: ...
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
        self.validate_replay = getattr(rules, "validate_replay", None)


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


def _stop_if_orphaned(exit_claim: Semaphore) -> None:
    parent = parent_process()
    if parent is None:
        return
    parent.join()
    if exit_claim.acquire(blocking=False):
        os._exit(79)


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


def _run(
    port: Port, control: Port, plugin: Plugin[Any, Any, Any], limits: ValueLimits, debug: bool
) -> None:
    codec = Codec(plugin.records)
    decoder = _Decoder(plugin.decode) if debug else None
    if decoder is not None:
        Session.validate_plugins(plugin.decode, plugin.rules)
        plugin = replace(plugin, decode=decoder)
    with closing(_start(port, plugin, codec, limits)) as session:
        port.send_bytes(codec.encode(session.snapshot()))
        while True:
            _evaluate_request(port, control, session, codec, port.recv(), decoder)


def _evaluate_request(
    port: Port,
    control: Port,
    session: Session[Any, Any, Any],
    codec: Codec,
    request: Any,
    decoder: _Decoder | None,
) -> None:
    ms, items = request
    for item in items:
        end = perf_counter_ns() + ms * 1_000_000
        control.send_bytes(end.to_bytes(8))
        response = _evaluate_item(session, codec, item, end, decoder)
        control.send_bytes(b"")
        port.send_bytes(response)


def _evaluate_item(
    session: Session[Any, Any, Any], codec: Codec, item: Any, end: int, decoder: _Decoder | None
) -> bytes:
    row = session.accept(item)
    body = codec.encode(row)
    head = codec.encode(session.snapshot())
    prefix = b""
    violations = session.limit_violations()
    if violations:
        detail = codec.encode(astuple(violations[0]))
        prefix = b"!" + len(detail).to_bytes(4) + detail
    if len(prefix) + len(body) + len(head) + 4 > MAX_RECORD_BYTES:
        raise FormatError("oversized_response")
    size = len(body)
    if decoder is not None and decoder.rejected:
        size |= CONTRACT_REJECTED
        decoder.rejected = False
    response = prefix + size.to_bytes(4) + body + head
    if perf_counter_ns() >= end:
        raise DeadlineError("worker_deadline")
    return response


def serve(
    port: Port, control: Port, plugin: Plugin[Any, Any, Any], limits: ValueLimits, debug: bool = False
) -> None:
    exit_claim = Semaphore(1)
    Thread(target=_stop_if_orphaned, args=(exit_claim,), daemon=True).start()
    with closing(control), closing(port), suppress(EOFError, OSError):
        try:
            _run(port, control, plugin, limits, debug)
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
        except DeadlineError:
            port.send_bytes(b"!deadline")
        except Exception:
            port.send_bytes(b"!plugin")
        finally:
            # EOF and parent death can race. Only one path may own process exit.
            exit_claim.acquire()


def _reply(port: Port) -> bytes:
    data = port.recv_bytes(MAX_RECORD_BYTES)
    if data == b"!deadline":
        raise DeadlineError("worker_deadline")
    if data.startswith(b"!format"):
        raise FormatError(("incompatible_data " + data[7:].decode("utf8")).rstrip())
    if data.startswith(b"!limit"):
        raise WorkerLostError("worker_failed " + data[6:].decode("utf8"))
    if data == b"!plugin":
        raise WorkerLostError("worker_failed")
    return data


class Worker:
    def __init__(self, plugin: Plugin[Any, Any, Any], limits: ValueLimits, *, debug: bool = False):
        self._process_closed = False
        ctx = get_context("spawn")
        with ExitStack() as cleanup:
            self._port, remote = ctx.Pipe()
            cleanup.callback(self._port.close)
            cleanup.callback(remote.close)
            control, sender = ctx.Pipe(duplex=False)
            cleanup.callback(control.close)
            cleanup.callback(sender.close)
            endpoint = _WindowsPipe(remote) if os.name == "nt" else remote
            signals = _WindowsPipe(sender) if os.name == "nt" else sender
            self._process = ctx.Process(
                target=serve, args=(endpoint, signals, plugin, limits, debug), daemon=True
            )
            try:
                self._process.start()
            except Exception:
                self._process.close()
                raise WorkerLostError("spawn_failed") from None
            cleanup.callback(self._stop_process)
            remote.close()
            sender.close()
            self.pid = self._process.pid or 0
            self._monitor = Watchdog(self._process.kill)
            cleanup.callback(self._monitor.close)
            self._execution = ExecutionDeadline(control, self._process.kill)
            cleanup.pop_all()

    @contextmanager
    def _guard(self, ms: int) -> Iterator[None]:
        try:
            with self._monitor.guard(ms):
                yield
        except WorkerLostError:
            self._execution.check()
            raise
        self._execution.check()

    def boot(
        self, checkpoint: bytes | None, rows: Iterable[bytes], ms: int, base: bytes | None = None
    ) -> bytes:
        with self._guard(ms):
            self._port.send_bytes(checkpoint or b"")
            if checkpoint is None:
                return _reply(self._port)
            self._port.send_bytes(base or b"")
            for row in rows:
                self._port.send_bytes(row)
            self._port.send_bytes(b"")
            return _reply(self._port)

    def evaluate(self, item: Sample | Gap, ms: int) -> bytes:
        with self._guard(ms):
            self._port.send((ms, (item,)))
            reply = _reply(self._port)
            self._execution.confirm()
            return reply

    def evaluate_many(self, items: tuple[Sample | Gap, ...], ms: int) -> Iterator[bytes]:
        """Send once and consume bounded replies in order, validating before reading more."""
        with self._guard(ms):
            self._port.send((ms, items))
        for _ in items:
            with self._guard(ms):
                reply = _reply(self._port)
                self._execution.confirm()
            yield reply

    def close(self) -> None:
        self._monitor.close()
        self._execution.close()
        self._port.close()
        self._stop_process()

    def _stop_process(self) -> None:
        if self._process_closed:
            return
        self._process.join(0.3)
        if self._process.is_alive():
            self._process.kill()
            self._process.join(2)
        if self._process.is_alive():
            raise WorkerLostError("worker_exit_failed")
        self._process.close()
        self._process_closed = True
