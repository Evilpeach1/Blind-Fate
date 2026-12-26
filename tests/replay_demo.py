"""从仓库根目录运行 python -B -X utf8 -m tests.replay_demo，演示规则变动与重放的边界。"""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from blind_fate import Change, Sample, Session
from blind_fate.runtime import FormatError, Runtime
from tests.sensor import build


class FirstHigh:
    """模拟交接时丢掉了“连续两次”这个条件。"""

    def initial(self):
        return False

    def advance(self, state, previous, current):
        high = current.value.number > 100
        if high == state:
            return Change(state)
        return Change(high, ("raised" if high else "cleared",))


class Inclusive:
    """另一种误改。仍要求连续两次，却把大于写成了大于等于。"""

    def initial(self):
        return False

    def advance(self, state, previous, current):
        high = current.value.number >= 100
        if previous is None or (previous.value.number >= 100) != high or high == state:
            return Change(state)
        return Change(high, ("raised" if high else "cleared",))


def boundary_test(plugin):
    session = Session(plugin.config, plugin.decode, plugin.rules)
    try:
        session.accept(Sample(plugin.config.source, 1, 10, b"100"))
        return session.accept(Sample(plugin.config.source, 2, 20, b"101")).events
    finally:
        session.close()


def check_bytes(path, saved):
    if path.read_bytes() != saved:
        raise RuntimeError("存档发生变化")


def run(path):
    original = build()
    source = original.config.source
    with Runtime(original, path) as app:
        first = app.accept(Sample(source, 1, 10, b"101"))
    with Runtime(original, path) as app:
        second = app.accept(Sample(source, 2, 20, b"102"))
    if first.events != () or second.events != ("raised",):
        raise RuntimeError("示例行为与预期不一致")
    saved = path.read_bytes()
    print("原规则  连续两次超过 100 才报警", flush=True)
    print("读数    101 → 重启 → 102", flush=True)

    # 另一个进程只用公开读取接口，无需导入传感器的业务规则。
    report = """
import sys
from pathlib import Path
from blind_fate.runtime.reader import Reader
rows = Reader(Path(sys.argv[1])).read_many(after=0, limit=2)
if [row.events for row in rows] != [(), ("raised",)]:
    raise RuntimeError("报表结果不符")
print("报表    " + "，".join(f"第 {r.entry.offset} 条有 {len(r.events)} 个事件" for r in rows))
"""
    subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "-c", report, str(path)],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )
    check_bytes(path, saved)
    print("核对    读取前后存档逐字节相同", flush=True)

    # 保留原来的会话标识，只更改规则，使默认重放可以暴露差异。
    changed = replace(original, rules=FirstHigh())
    try:
        with Runtime(changed, path):
            raise RuntimeError("重放未发现这次规则变化")
    except FormatError as error:
        if str(error) != "incompatible_data":
            raise
        print(f"误改    一次超限就报警，重放拒绝打开存档（{error}）", flush=True)
    check_bytes(path, saved)
    with Runtime(original, path) as app:
        if app.history() != (first, second) or app.snapshot().offset != 2:
            raise RuntimeError("恢复后历史不符")
    check_bytes(path, saved)
    print("恢复    换回原规则，读回两条记录，报警仍在第 2 条")

    inclusive = replace(original, rules=Inclusive())
    with Runtime(inclusive, path) as app:
        if app.history() != (first, second):
            raise RuntimeError("历史读数不符")
    check_bytes(path, saved)
    print("盲点    把 > 100 改成 >= 100，旧记录 101、102 仍能通过重放")
    if boundary_test(original) != () or boundary_test(inclusive) != ("raised",):
        raise RuntimeError("边界用例结果不符")
    print("补测    换成 100、101，原规则没有报警，改过的规则报警了")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        run(Path(temp) / "sensor.db")
