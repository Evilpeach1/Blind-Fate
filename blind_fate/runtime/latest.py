"""每个会话只保留最新的实时快照。需要逐条处理的事件请使用 Session。"""

from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock
from time import perf_counter_ns

from blind_fate import ClosedError, InvalidError, Sample, SessionConfig, Source
from blind_fate.limits import MAX_BYTES, MAX_STAMP


@dataclass(frozen=True, slots=True, eq=False)
class Token:
    """只在本进程有效。只保留版本和期限，不持有原始载荷。"""

    config: SessionConfig
    sequence: int
    until_ns: int


class Latest:
    def __init__(self, config: SessionConfig, *, clock_ns: Callable[[], int] = perf_counter_ns):
        if type(config) is not SessionConfig or config.source.kind == "preview" or not callable(clock_ns):
            raise InvalidError("invalid_config")
        self._config = config
        self._clock = clock_ns
        self._lock = Lock()
        self._pending: Sample | None = None
        self._active: Token | None = None
        self._sequence = -1
        self._sampled = -1
        self._now = -1
        self._closed = False

    def _time(self) -> int:
        try:
            now = self._clock()
        except Exception:
            self._closed = True
            self._clear()
            raise InvalidError("monotonic_clock_failed") from None
        if type(now) is not int or now < 0 or now < self._now:
            self._closed = True
            self._clear()
            raise InvalidError("monotonic_clock_failed")
        self._now = now
        return now

    def _clear(self) -> None:
        self._active = None
        self._pending = None

    def offer(self, sample: Sample, *, until_ns: int) -> str:
        """先占用新序号。新帧校验失败时保留上一帧及其令牌，校验通过后即使已过期也撤销旧令牌。"""
        with self._lock:
            if self._closed:
                raise ClosedError("latest_closed")
            if (
                type(sample) is not Sample
                or type(sample.source) is not Source
                or sample.source != self._config.source
            ):
                raise InvalidError("foreign_snapshot")
            n = sample.sequence
            if type(n) is not int or not 0 <= n <= MAX_STAMP:
                raise InvalidError("invalid_sequence")
            if n <= self._sequence:
                return "old"
            self._sequence = n
            self._validate(sample, until_ns)
            if self._time() >= until_ns:
                self._clear()
                return "expired"
            replaced = self._active is not None
            self._active = Token(self._config, n, until_ns)
            self._pending = sample
            return "replaced" if replaced else "ready"

    def _validate(self, sample: Sample, until_ns: int) -> None:
        ms = sample.sampled_ms
        if type(ms) is not int or not max(0, self._sampled) <= ms <= MAX_STAMP:
            raise InvalidError("invalid_time")
        if (
            type(until_ns) is not int
            or type(sample.content) is not bytes
            or not 0 < len(sample.content) <= MAX_BYTES
        ):
            raise InvalidError("invalid_snapshot")
        self._sampled = ms

    def take(self) -> tuple[Token, Sample] | None:
        with self._lock:
            if self._active is None or self._pending is None:
                return None
            if self._time() >= self._active.until_ns:
                self._clear()
                return None
            frame, self._pending = self._pending, None
            return self._active, frame

    def claim(self, token: Token) -> bool:
        """在外部接收者使用结果前调用一次。不会调用设备或保证物理执行。"""
        with self._lock:
            if self._active is not token or self._active is None or self._pending is not None:
                return False
            self._clear()
            return self._time() < token.until_ns

    def invalidate(self) -> None:
        with self._lock:
            self._clear()

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._clear()
