"""第三方扩展示例，只依赖两包的公开导出。"""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from blind_fate import Change, Decoded, Observation, Sample, SessionConfig, Source
from blind_fate.runtime import Plugin, Runtime


@dataclass(frozen=True, slots=True)
class Reading:
    number: Decimal
    unit: str = "kPa"


def decode(item: Sample) -> Decoded[Reading]:
    if not item.content.isdigit():
        return Decoded(None, ("unreadable",))
    return Decoded(Reading(Decimal(item.content.decode("ascii"))))


class Alarm:
    def initial(self) -> bool:
        return False

    def advance(
        self, state: bool, previous: Observation[Reading] | None, current: Observation[Reading]
    ) -> Change[bool, str]:
        high = current.value.number > 100
        if previous is None or (previous.value.number > 100) != high or high == state:
            return Change(state)
        return Change(high, ("raised" if high else "cleared",))


def build() -> Plugin[bool, Reading, str]:
    source = Source("demo", "sensor", 1, "offline", "synthetic")
    return Plugin(SessionConfig(source, "sensor.v1"), decode, Alarm(), (Reading,))


def demo(path: Path) -> None:
    plugin = build()
    with Runtime(plugin, path) as app:
        first = app.accept(Sample(plugin.config.source, 1, 10, b"101"))
        print("收到第一条读数。确认位置", first.entry.offset)
    with Runtime(plugin, path) as restored:
        print("恢复成功，最近确认位置", restored.snapshot().offset)
        row = restored.accept(Sample(plugin.config.source, 2, 20, b"102"))
        print("连续两条超限，事件", row.events)
        print("本次运行统计", restored.stats())
        if row.events != ("raised",) or restored.history() != (first, row):
            raise RuntimeError("demo_failed")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        demo(Path(folder) / "sensor.sqlite3")
