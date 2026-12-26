"""一个工作进程配一个监视线程，所有请求共用。在期限内完成才允许提交。"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from threading import Condition, Thread
from time import perf_counter_ns

from .contracts import DeadlineError, WorkerLostError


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
