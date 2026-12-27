"""分别监控工作进程执行与管道交互。在期限内完成才允许提交。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Condition, Event, Thread
from time import perf_counter_ns
from typing import Protocol

from .contracts import DeadlineError, WorkerLostError


class DeadlinePort(Protocol):
    def poll(self, timeout: float = 0.0) -> bool: ...
    def recv_bytes(self, maxlength: int | None = None) -> bytes: ...
    def close(self) -> None: ...


class ExecutionDeadline:
    """Monitor execution independently of result decoding and pipe backpressure."""

    def __init__(self, port: DeadlinePort, expire: Callable[[], None]):
        self._port = port
        self._expire = expire
        self._expired = Event()
        self._cancel = Event()
        self._signal = Condition()
        self._completed_count = 0
        self._confirmed_count = 0
        self._stopped = False
        self._failed = False
        self._thread = Thread(target=self._watch, daemon=True, name="blind-fate-execution")
        self._thread.start()

    def _watch(self) -> None:
        try:
            self._receive()
        except (EOFError, BrokenPipeError):
            pass
        except OSError:
            self._failed = True
            self._expire()
        finally:
            with self._signal:
                self._stopped = True
                self._signal.notify_all()

    def _receive(self) -> None:
        while self._available(None):
            frame = self._port.recv_bytes(8)
            if len(frame) != 8:
                raise OSError("invalid execution start")
            end = int.from_bytes(frame)
            if not self._available(end):
                self._timeout()
                return
            if self._port.recv_bytes(0) != b"":
                raise OSError("invalid execution completion")
            with self._signal:
                self._completed_count += 1
                self._signal.notify_all()

    def _available(self, end: int | None) -> bool:
        while not self._cancel.is_set():
            remaining = 0.05 if end is None else max(0.0, (end - perf_counter_ns()) / 1e9)
            if self._port.poll(min(0.05, remaining)):
                return True
            if end is not None and perf_counter_ns() >= end:
                # The monitor may resume after done queued during a scheduling
                # pause following the empty poll. Recheck without waiting.
                return self._port.poll(0.0)
        return False

    def _timeout(self) -> None:
        if not self._cancel.is_set():
            self._expired.set()
            self._expire()

    def check(self) -> None:
        if self._expired.is_set():
            raise DeadlineError("worker_deadline")
        if self._failed:
            raise WorkerLostError("worker_disconnected")

    def confirm(self) -> None:
        with self._signal:
            while self._confirmed_count == self._completed_count and not self._stopped:
                self._signal.wait()
            self.check()
            if self._confirmed_count == self._completed_count:
                raise WorkerLostError("worker_disconnected")
            self._confirmed_count += 1

    def close(self) -> None:
        self._cancel.set()
        self._thread.join()
        self._port.close()


class Watchdog:
    """监视线程触发超时后永久退出，后续 guard 结束时仍会抛出 DeadlineError，须新建实例。"""

    def __init__(self, expire: Callable[[], None]):
        self._expire = expire
        self._signal = Condition()
        self._end: int | None = None
        self._expired = False
        self._closed = False
        self._thread = Thread(target=self._watch, daemon=True, name="blind-fate-deadline")
        self._thread.start()

    def _watch(self) -> None:
        with self._signal:
            while not self._closed:
                if self._end is None:
                    self._signal.wait()
                    continue
                wait_ns = self._end - perf_counter_ns()
                if wait_ns > 0:
                    self._signal.wait(wait_ns / 1e9)
                    continue
                self._expired = True
                break
        if self._expired:
            self._expire()

    @contextmanager
    def guard(self, ms: int) -> Iterator[None]:
        end = perf_counter_ns() + ms * 1_000_000
        with self._signal:
            self._end = end
            self._signal.notify()
        disconnected = False
        try:
            yield
        except (EOFError, OSError):
            disconnected = True
        finally:
            with self._signal:
                self._end = None
                self._signal.notify()
        if self._expired or perf_counter_ns() >= end:
            raise DeadlineError("worker_deadline")
        if disconnected:
            raise WorkerLostError("worker_disconnected")

    def close(self) -> None:
        with self._signal:
            self._closed = True
            self._signal.notify()
        self._thread.join()
