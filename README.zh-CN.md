# Blind Fate

[让 AI 写一个模块](docs/plugins.md) · [试运行报表](docs/plugins.md#试运行报表) · [设计与限制](docs/design.md) · [English](README.md)

Blind Fate 是给人和 AI 一起维护 Python 项目用的状态内核。换个 AI 接手时，你可以让它单独写一个插件，再用旧记录检查改动有没有影响原来的结果。

比如，给报警程序加张报表。把[模块说明](docs/plugins.md)和[报表示例](examples/report/)交给 AI，让它写一个从 SQLite 读取已提交结果的插件。报表在单独的进程里运行，原来的报警代码可以一行不动。

拿[传感器示例](tests/sensor.py)来说，连续两次超过 100 才报警。第一次读到 101，程序重启，第二次读到 102。报表应该只在第二条显示报警。如果有人把规则改成一次超限就报警，再用同一会话标识打开这份存档，默认重放会发现第一条结果对不上，拒绝继续。

用带 SQLite 的 Python 3.12 或 3.13，在仓库根目录运行[重放演示](tests/replay_demo.py)。无需安装依赖，退出时会自动删除临时数据库。

```sh
python -B -X utf8 -m tests.replay_demo
```

如果把 `> 100` 改成 `>= 100` 呢？101 和 102 对两套规则都算超限，重放会通过。演示最后用 100 和 101 再测一次，差异才显现。每份本地存档只允许一个写入者。

## 从安装到恢复

准备带 SQLite 的 Python 3.12 或 3.13。在空虚拟环境中，从仓库根目录执行 `python -m pip install .`。内核和可选运行层只用标准库。

将下面的代码保存为仓库外的 `quickstart.py`，运行 `python quickstart.py`。先由同步会话算出结果，再让独立工作进程处理相同输入并提交。重新打开数据库时，运行层会重放并核对历史。

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from blind_fate import Change, Decoded, Sample, Session, SessionConfig, Source
from blind_fate.runtime import Plugin, Runtime


def decode(sample):
    return Decoded(int(sample.content))


class Total:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(state + current.value, (current.value,))


if __name__ == "__main__":
    source = Source("run", "local", 1, "meter", "synthetic")
    config = SessionConfig(source, "total.v1")
    item = Sample(source, 1, 10, b"7")
    session = Session(config, decode, Total())
    expected = session.accept(item)
    session.close()
    plugin = Plugin(config, decode, Total())
    with TemporaryDirectory() as folder:
        path = Path(folder) / "total.db"
        with Runtime(plugin, path) as writer:
            committed = writer.accept(item)
            assert committed == expected
        with Runtime(plugin, path) as restored:
            assert restored.history() == (expected,)
            print(committed.status, restored.snapshot().state, committed.events)
```

预期输出为 `accepted 7 (7,)`。示例退出时删除临时库。实际应用应使用固定路径，重新打开后从新序号继续。工作进程需要可导入的函数与类。把启动代码放在主程序保护条件内。

## 输入通道与保证

| 通道 | 内核保证 | 调用方职责 |
| --- | --- | --- |
| `Latest` | 单槽只保留最新有效帧，过期或失效的令牌无法领取，成功领取至多一次 | 可覆盖帧走 Latest。使用同一单调时钟，在执行前调用 `latest.claim(token)`，返回假就丢弃结果。 |
| `Session` | 同步处理，纯规则在相同输入下产生相同结果，失败保留旧状态 | 需要恢复时自行保存回执和快照。遇到 `BusyError` 保持原顺序重试。 |
| `Runtime` | 只交付已提交结果，每批 1–32 条在同一事务提交，默认隔离工作进程 | 必须落盘的事件才进 Runtime。存储异常后重新打开核对最后提交位置，外部动作按事件标识去重。 |

有效新序号先占用再检查时间。毫秒值可相等。拒绝、失败、跳号、中断及预览都会切断相邻观察。未知值用 `None`。重放使用已保存的解码值，不重新解码或重发事件。独立读取器从旧位置重试可能重复交付。格式 2 不自动改写其他格式。

默认 `Journal` 启动时会重放全部历史，并受 `startup_ms` 时限约束。长历史可显式使用 `CheckpointJournal`，或使用带规则版本的 `VerifiedJournal`。通过 `Runtime.stats().startup_mode` 和 `startup_replay_rows` 检查实际启动路径与重新执行规则的记录数。这些模式仍需读取历史来核对连续性或完整性。

## 给现有应用加模块

在需要装配的环境执行 `python -m pip install ./sdk ./sdk/hooks ./sdk/bridge`，再用 `blind-fate-modules list` 查看入口。只写解码器或规则时安装 SDK 即可。只写契约或事件读取插件时安装 hooks 即可。选择名称和代际后才装配，重复或缺失的提供者不会被自动替换。

[可安装示例](examples/report/) 用单独进程读取已提交回执。安装、卸载或停止读取器都不要求改写原程序或数据库。新语义使用新的数据身份和独立的库。操作步骤、失败处理、自测清单见[插件规范](docs/plugins.md)。

## 安全与适用范围

只加载可信本地代码。工作进程隔离超时和崩溃，仍继承当前账户权限。数据库防范意外损坏和冲突写入，无法防御同时篡改历史与摘要的写者。安全问题请私下联系仓库所有者，附上最小复现和合成数据。

业务模型、游戏引擎、渲染、界面、识别、设备、运维和网络由应用或模块负责。内核不提供插件市场、多机共写、集群协调或跨机复制。跨机数据由外部系统分区，每个分区交给一个本地写者。

日志只追加，不压缩或删除已提交历史。恢复、分页和事件位置依赖完整日志。需要归档的应用应把归档内容放在活动库之外，并自行划定留存边界。

## 参与维护

从根目录执行 `python -m pip install -r requirements-dev.txt`，再运行 `python -B -X utf8 -m tools.verify`。先用失败测试复现问题，检查[依赖图](docs/CODEGRAPH.md)、签名与[版本规则](docs/design.md)，再提交修复。用 `python -B -S -m tools.bench` 复测本机吞吐。
