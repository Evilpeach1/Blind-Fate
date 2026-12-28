> **AI 已经让不会编程的人拥有了开发软件的能力。接下来，谁来解决他们维护软件的问题？**

# Blind Fate

*遵从那盲目的命运。*

### 让不懂代码的人，也能长期维护自己用 AI 开发的软件。

[English](README.md) · [版本与兼容](docs/compatibility.md) · [生态全景](docs/ecosystem.md) · [给 AI 的第一条消息](#给-ai-的第一条消息) · [快速开始](#从安装到恢复) · [架构设计](docs/design.md) · [更新记录](CHANGELOG.md)

## 为什么做 Blind Fate

刚开始用 AI 写软件，你只要说清楚想做什么。几个月后，换了个模型，开了个新对话，你还得想办法告诉它，**哪些地方千万别改**。

有些规矩是你和上一个 AI 来回试了十几次才定下来的。你记得当时终于把问题修好了，可现在要从几百轮聊天里翻出那几句话，连你自己也不知道从哪儿找。要是看不懂代码，AI 说一声“原有功能不受影响”，你拿什么核对？

**如果我把聊天记录全删了，只把项目交给另一个 AI，它还能看懂，接着往下做吗？**

我做 Blind Fate，是想把这些规矩留在项目里。哪怕几年后换了个 AI，你还能指着一个例子说：“上次就是这儿出了问题。你再跑一次，给我看看。”

## 我想搭建的生态

我希望 Blind Fate 的项目越做越大，内核依然可靠。内核专心把少数基础工作做好，把公开接口和行为保持稳定。配套的版本化 SDK 为插件和应用模块定好接口。存储后端、旧逻辑适配器、报表，以及每个应用自己的功能，都可以独立开发，成为同一个生态里的组件。

你把想做的功能告诉 AI，它可以先找已有模块，也可以按匹配的 SDK 接口开发一个新模块。这样每个项目都能继续扩展，内核也不用塞进所有新需求。内核保持稳定，能力由插件和模块一点点长出来。

现在已经有两个独立扩展。[`blind-fate-compat`](https://github.com/Evilpeach1/blind-fate-compat) 帮助把已有的纯 Python 状态逻辑接入 SDK v2。[`blind-fate-store-postgresql`](https://github.com/Evilpeach1/blind-fate-store-postgresql) 为多个写入者提供共享 PostgreSQL 存储。它们目前支持的版本和安装方式见[生态全景页](docs/ecosystem.md)。两个插件都采用 MIT 许可。

## 欢迎一起做

我真心希望有更多开发者一起把这个生态做起来。如果你正在做插件、适配器、存储后端，或是一个能接入 Blind Fate 的应用模块，欢迎来聊。真实项目的接入经验、仔细的 bug 报告、示例和小型 PR，都会让这个项目更扎实。

可以先读[生态全景](docs/ecosystem.md)和[模块开发指南](docs/plugins.md)。有想法时欢迎开 Issue 讨论，也欢迎带着测试和可运行示例提交 PR。我很愿意听听你想做什么，以及现有接口在哪些地方还不够顺手。

## 换个 AI，怎么接着做？

Blind Fate 是一个 Python 状态内核。具体规则由你的应用决定，内核负责按顺序处理输入，运行时可以把每一步的结果保存下来。

比如，你让 Claude 用 Blind Fate 写了个报警程序。几个月后，你想让 Codex 加张报表，看看上周一共响过几次。只要告诉它怎么读 SQLite 里已经保存的记录、哪个字段表示报警，它就可以单独写一个报表插件，原来判断何时报警的代码一行都不用改。

| 接手时想知道的事 | 项目里可以直接看的东西 |
| --- | --- |
| 新功能写在哪儿？ | 先看[模块规范](docs/plugins.md)和[报表插件的源码](examples/report/)，再[试着跑一次报表](docs/plugins.md#试运行报表)。 |
| 哪些接口可以用？改这里会影响谁？ | [公开接口](tools/api/)列出参数和返回类型，[依赖图](docs/CODEGRAPH.md)标出内核各模块之间的关系。 |
| 改完以后，原来的行为还一样吗？ | 用[测试](tests/)检查约定好的场景，用[历史重放](tests/replay_demo.py)逐条核对存档里的结果。 |

当初为什么定这条规则，还得有人写下来。每次改完，我建议让 AI 在项目里留下一个能跑的例子，再用一两句话解释它为什么应该得到这个结果。下次换对话时，这些文件还在。

## 给 AI 的第一条消息

让你的 AI 编程工具打开项目和 Blind Fate 仓库。把最后一行换成自己的需求，就可以从这里开始。

```text
我想用 Blind Fate 维护这个 Python 项目。我不会写代码，请用我能核对的例子解释你的改动。

先读 README.zh-CN.md、docs/plugins.md、docs/design.md 和 examples/report/。
看完现有项目后，告诉我哪些功能已经有了，这次准备改哪里，哪些旧行为要保留。
如果有拿不准的业务规则，先问我。

能用独立模块完成的功能，优先用公开接口来写。需要改内核时，先解释原因。
动手前，先用一个例子记下原来的行为。改完后运行测试，把实际结果给我看。
如果有可用的历史存档，用副本做重放检查。告诉我哪些情况还没验证。

最后，把这次确定的规则、相关文件和复测命令写进应用的文档，方便下一个 AI 接手。

这次我想做的是……
```

已经确定要写哪种模块了？[这里有完整的模块实现提示词](docs/plugins.md#给-ai-的模块实现提示词)。

## 试一次，看看它能查出什么

[传感器示例](tests/sensor.py)有条规矩，**连续两次**超过 100 才报警。程序先读到 101，重启后又读到 102。照规矩，第二次才响。

假如 AI 把规则改成一次超限就响呢？两版程序最后都在报警，也都只响了一次。光看报表里的总数，你发现不了问题。用同一个会话标识重新打开存档，Blind Fate 默认会拿新规则重放旧记录。第一条就对不上，程序会拒绝打开这份存档。

再试试只把 `> 100` 改成 `>= 100`。这次重放通过了，因为两条读数都大于 100。换成 100 和 101 再测，才看得出那个等号的影响。

使用带 SQLite 的 CPython 3.11 至 3.15，在仓库根目录运行下面的命令。[演示程序](tests/replay_demo.py)会依次运行这两个实验，无需安装第三方包，退出时自动删除临时存档。

```sh
python -B -X utf8 -m tests.replay_demo
```

## 目前能用到哪一步

Blind Fate 采用 [MIT 许可](LICENSE)。内置 SQLite 日志在本机运行，每份存档只允许一个写入者。[PostgreSQL 插件](https://github.com/Evilpeach1/blind-fate-store-postgresql)支持多个进程或主机写入同一个数据库和 schema。数据库复制、高可用和故障切换由部署负责。

项目还在早期。上面的实验只验证了几种具体情况。一个项目做上几年，中间换过好几个 AI，用 Blind Fate 维护起来能省多少力气，还得在实际项目里试。你要是有过这样的经历，欢迎[聊聊哪次交接最让你头疼](https://github.com/Evilpeach1/Blind-Fate/issues)。

## 从安装到恢复

准备 CPython 3.11 至 3.15。内置日志和只读查询要求 SQLite 3.37.0 或以上。用 `python -c "import sqlite3; print(sqlite3.sqlite_version)"` 查看当前解释器链接的版本。需要 AI 手册、示例和自测时，请使用完整仓库副本。

在仓库外激活一个全新虚拟环境。从单独解压或克隆的源码副本根目录执行 `python -m pip install .`，再运行 `python -m pip check`。本地构建可能留下 `build/` 和 `*.egg-info/` 目录，导致仓库自检失败。内核和运行层只用标准库。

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

每条 `Decoded.value` 默认可容纳 65,536 个节点。要扩大到 131,072，可从 `blind_fate` 导入 `ValueLimits`，设置 `values = ValueLimits(decoded_nodes=131_072)`。创建和恢复 `Session` 时传 `limits=values`，创建和重开 `Runtime` 时传 `limits=Limits(values=values)`，其中 `Limits` 来自 `blind_fate.runtime`。自定义预算请使用新库。处理后用 `limit_violations()` 查看超限位置和用量。[值预算说明](docs/design.md#limits)列出了初始状态、新状态、事件、总量和深度的参数。

## 输入通道与保证

| 通道 | 内核保证 | 调用方职责 |
| --- | --- | --- |
| `Latest` | 单槽只保留最新有效帧，过期或失效的令牌无法领取，成功领取至多一次 | 可覆盖帧走 Latest。使用同一单调时钟，在执行前调用 `latest.claim(token)`，返回假就丢弃结果。 |
| `Session` | 同步处理，纯规则在相同输入下产生相同结果，失败保留旧状态 | 需要恢复时自行保存回执和快照。遇到 `BusyError` 保持原顺序重试。 |
| `Runtime` | 只交付已提交结果，每批 1–32 条在同一事务提交，默认隔离工作进程 | 必须落盘的事件才进 Runtime。存储异常后重新打开核对最后提交位置，外部动作按事件标识去重。 |

有效新序号先占用再检查时间。毫秒值可相等。拒绝、失败、跳号、中断及预览都会切断相邻观察。未知值用 `None`。重放使用已保存的解码值，不重新解码或重发事件。独立读取器从旧位置重试可能重复交付。格式 2 不自动改写其他格式。

### 选择记录范围

现有的 `Runtime(plugin, path)` 继续保存可恢复的存档。需要诊断日志开关时，在应用启动时为 `RecordingRuntime` 选择一种模式。

| 模式 | 写入内容 |
| --- | --- |
| `debug` | 每条已确认结果的 JSON，以及未成功的操作异常。 |
| `errors` | 只发出故障诊断。 |
| `off` | 关闭诊断。 |

```python
import logging
from logging.handlers import RotatingFileHandler

from blind_fate.runtime import RecordingRuntime

logger = logging.getLogger("myapp.blind_fate")
logger.setLevel(logging.INFO)
handler = RotatingFileHandler(
    "blind-fate.log", maxBytes=1_048_576, backupCount=2, encoding="utf-8", delay=True
)
logger.addHandler(handler)

with RecordingRuntime(plugin, mode="errors", logger=logger) as app:
    result = app.accept(item)
```

启动不读取诊断日志。三种模式都只在内存中保留业务状态，应用重启时从头开始。工作进程单独故障时，仍可在当前应用进程里从内存快照恢复。上例把日志追加到滚动文件。保存调试回执时，logger 和处理器须允许 INFO。诊断不含原始输入或异常正文。详见[记录模式](docs/design.md#记录模式)。

### 恢复长历史

默认 `Journal` 启动时重放全部历史。历史较长时，未继承 `FullReplay` 的原生规则可用 `CheckpointJournal`。`connect()` 装配的规则会跳过这种检查点。此时可从 `blind_fate.runtime` 导入 `VerifiedJournal`，使用 `Runtime(plugin, path, store_factory=VerifiedJournal)`。短日志首次重开时可能仍需全量重放。已有检查点且重放版本匹配时，运行层逐行读取并核验检查点覆盖的记录，只重放剩余部分。

希望长期使用后也能快速打开时，可以从 `blind_fate.runtime` 导入 `FastVerifiedJournal`，使用 `Runtime(plugin, path, store_factory=FastVerifiedJournal)`。每次提交都会更新快启点。同一个 `VersionedRules.replay_revision` 下再次启动时，只核对最新快照和末条回执，不扫描旧记录。旧库首次建立快启点或重放版本变化时仍需核验。完整历史可用 `VerifiedJournal` 在副本上核对。详见[从已核验的最新提交快启](docs/design.md#从已核验的最新提交快启)。

重开非空的 `VerifiedJournal` 后，`writer.stats().startup_mode` 为 `verified_checkpoint` 表示使用了检查点。缺少检查点或版本变化时为 `full_replay`，`connect()` 无法确定重放版本时为 `verified_fallback`，两种情况都重放全部历史。`startup_replay_rows` 统计实际重放行数，含中断记录。`worker_replacements` 统计成功替换工作进程的次数。`startup_ms` 限制工作进程启动和重放时间，不含宿主开库和检查点核验。详见[检查点与重放](docs/design.md#检查点与重放)。

## 给现有应用加模块

在安装用的源码副本根目录执行 `python -m pip install . ./sdk ./sdk/hooks ./sdk/bridge`，再运行 `python -m pip check` 和 `blind-fate-modules list` 查看依赖和入口。只写解码器或规则时安装 SDK 即可。只写契约或事件读取插件时安装 hooks 即可。选择名称和代际后才装配，重复或缺失的提供者不会被自动替换。

[可安装示例](examples/report/) 用单独进程读取已提交回执。安装、卸载或停止读取器都不要求改写原程序或数据库。新语义使用新的数据身份和独立的库。操作步骤、失败处理、自测清单见[插件规范](docs/plugins.md)。

## 安全与适用范围

只加载可信本地代码。内置 SQLite 日志每份只允许一个写入者；PostgreSQL 插件要求多个写入者共用一个数据库和 schema。工作进程隔离超时和崩溃，仍继承当前账户权限。数据库防范意外损坏和冲突写入，无法防御同时篡改历史与摘要的写者。安全问题请私下联系仓库所有者，附上最小复现和合成数据。

业务模型、游戏引擎、渲染、界面、识别、设备、运维和网络由应用或模块负责。内核不负责集群协调或跨主机数据库复制。PostgreSQL 插件允许多个写入者共用一个数据库，高可用和故障切换仍由数据库部署负责。现在还没有插件市场。

日志只追加，不压缩或删除已提交历史。恢复、分页和事件位置依赖完整日志。需要归档的应用应把归档内容放在活动库之外，并自行划定留存边界。

## 参与维护

使用干净的工作副本，在仓库外单独创建并激活开发环境。从工作副本根目录执行 `python -m pip install -r requirements-dev.txt`，再运行 `python -B -X utf8 -m tools.verify`。先用失败测试复现问题，检查[依赖图](docs/CODEGRAPH.md)、签名与[版本规则](docs/design.md)，再提交修复。用 `python -B -S -m tools.bench` 复测本机吞吐。
