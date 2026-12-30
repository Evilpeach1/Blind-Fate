# 模块搭建与 Pluggy 插件

[首页](../README.md) · [English](plugins.en.md) · [只读事件插件](#只读事件插件) · [计算模块模板](#按能力选择模板) · [宿主装配](#在宿主中选择) · [发布前自测](#发布前自测清单) · [兼容表](compatibility.md)

## 给 AI 的模块实现提示词

把下面整段连同本仓库一起交给 AI。AI 必须先读取本节之后的完整规范、`docs/design.md`、`development-tools/tools/api/*.api`，再写代码。仓库规范优先于 AI 自己的猜测。

```text
你是 Blind Fate 模块维护工程师。先逐字阅读仓库中的 docs/plugins.md、docs/design.md、development-tools/tools/api/*.api、sdk/blind_fate_sdk/v2.py、sdk/hooks/blind_fate_hooks/v1.py、sdk/hooks/blind_fate_hooks/events.py。不要先写代码。

先确定交付哪些能力。独立计算模块只依赖 blind-fate-sdk>=2,<3，独立契约或事件插件只依赖 blind-fate-hooks>=1.1,<2。组合包声明实际使用的两项依赖。把计算入口和钩子入口放在各自的模块中，共用的包初始化代码不导入任何可选依赖。分别在最小环境实际导入入口并调用，组合包还要在独立宿主环境装配和重放。禁止依赖 blind-fate、blind-fate-bridge、内核私有模块或测试辅助代码。严格使用规范冻结的入口组、公开类型、字段名和函数签名，不发明别名、旧字段或兼容层。

decoder、ruleset 工厂必须是顶层同步无参函数。contract 入口加载实现 get_contract(schema) 钩子的模块或对象，钩子返回 Contract。计算工厂、解码器、规则以及契约解析和校验代码必须保持确定性，禁止读取时钟、随机数、环境变量、文件、网络或设备，禁止可变全局状态、线程、协程和生成器。decoder 对缺测、明确非法和真实故障分别使用 Reading(None, notes)、RejectError 和原样异常。ruleset 必须确定性运行，处理 previous 为 None，返回 Update，保持状态类型不变，events 和 notes 使用 tuple。Contract.accepts(value) 必须是顶层同步纯函数并返回严格 bool。

计算模块和契约校验器不得使用 Pluggy 包装或排序语义。get_contract 钩子禁止 wrapper、hookwrapper、tryfirst、trylast 和 specname。事件读取插件允许 wrapper、hookwrapper、tryfirst 和 trylast，禁止 specname。普通事件回调必须同步，包装器遵循 Pluggy 的单次 yield 协议，不受计算路径的生成器禁令约束。

事件消费者可以在显式调用期间执行文件、网络或设备操作，并自行管理进度、幂等与恢复，不能参与内核状态转换或写回内核存档。所有组件不得在导入时连接外部系统、执行外部动作或启动后台任务。直接调用 events.load 或 manager.hook 会在当前进程执行插件代码，需要进程隔离时使用独立读取命令。

按每条数据流独立选择，禁止全局开关。运行模式关闭开发日志，调试模式开启开发日志。两种模式都可以开启或关闭保存进度日志，共四种组合。默认都关闭。AI 开发或调试时才启用开发日志，结束后关闭。调试已有项目须沿用原进度开关、路径、存储工厂、来源和规则身份，不能让调试改变确认、重启恢复或历史重放行为。
宿主传产品项目根目录 root，运行层按需创建 logs/development/blind-fate.log 和 logs/progress/<流标识>.sqlite3。流标识由运行层根据 Source 生成。保留显式旧路径和存储插件，不移动旧库。保存进度日志供恢复与重放，运行时使用内存进度，启动先核验可用检查点，损坏、版本变化和显式核查按设计处理，绝不能通过提前确认或跳过核验提速。进度关闭时不建库，应用重启从头开始。产品模块自行管理业务日志。
调试装配时由宿主将同一 DevelopmentLog 交给 connect 和 RecordingRuntime。只用已注册且唯一选中的 decoder、rules 标识和真实阶段，未知则省略。禁止从业务载荷、来源名称、异常或注记中取身份。开发日志只记加载、启停、工作进程故障和恢复、通信或契约故障及内核错误。禁止记录正常消息、逐条摘要、业务拒绝、Result、原始载荷、解码值、状态、事件内容、注记、温度等业务数据和异常正文。使用标准时间、固定故障码、有界异步写入和独立滚动。队列满只丢开发记录并计数。开发日志不参与恢复。Bridge 2.1.2 需要运行层 0.4.6。SDK 的 RejectError 始终是业务拒绝。契约校验器明确返回假时才由 Bridge 报告 contract_rejected。两者使用原回执语义，禁止依据异常文字或回执猜测拒绝原因。
恢复时先按旧检查点的原版本和历史字节核验完整性，再决定能否复用。契约提供者、入口和校验函数的身份变化时全量重放。重放先检查解码值是否仍满足契约，包括预览以及业务拒绝过的值。诊断失败必须单独计数，禁止覆盖原异常或妨碍回收。空批次和跳号标记缺失必须在提交前拒绝。
验收四种组合、临时流和保存进度流并存、正常流量不增加日志、标识与隐私、慢磁盘、写入失败、队列满、资源回收、异常退出、旧库兼容和性能差异。区分模拟进程中断和真实断电。

自定义记录必须使用 dataclass(frozen=True, slots=True)，直接继承 object，字段全部参与初始化。禁止 bytes、float、dict、list、set、路径、句柄和自定义相等方法。记录类名、字段名和顺序属于持久化接口，结构变化必须新建 schema 和记录类型，不能修改旧 schema 或自动迁移。事件插件只能读取已提交 Result，不能影响写入者。

先列出读过的文件和冻结接口，再写实现和测试，按文末清单在独立环境安装并测试自己的模块。仓库自检不会自动覆盖外部插件。在仓库外单独激活开发环境，在仓库根目录执行 python -m pip install -r development-tools/requirements-dev.txt，运行 python -B -X utf8 development-tools/verify.py .。完整验证包含接口、回归、压力、变异和安装兼容性检查。门禁失败时修复根因，不能删断言、放宽检查或添加 noqa/type: ignore。最后报告改动文件、测试命令、真实输出、未验证事项和已知边界。不要声称完美或兼容未验证的版本。
```

使用 SQLite 保存结果的应用可以单独增加报表、统计和导出功能。原应用照常运行。事件插件由独立读取命令在单独进程中运行，按提交顺序读取结果。安装包本身不会启用插件。

## 运行模式与调试模式

| 模式 | 保存进度日志 | 开发日志 | 每条流的参数 |
| --- | --- | --- | --- |
| 运行模式 | 关 | 关 | 默认 |
| 运行模式 | 开 | 关 | `save_progress=True` |
| 调试模式 | 关 | 开 | `mode="debug"` |
| 调试模式 | 开 | 开 | `mode="debug", save_progress=True` |

下例使用本页组合包模板安装的入口。宿主先选择注册名，再由 Bridge 验证唯一性和契约。开发日志记录实际选中的解码器和规则，便于核对从解码器传给规则的那一步。宿主未提供注册证据时只显示已知处理阶段。将同一个 `DevelopmentLog` 用于同项目内多个调试实例，最后关闭它。工作进程不持有该日志。

```python
from pathlib import Path
from blind_fate import Sample, Source
from blind_fate.runtime import DevelopmentLog, RecordingRuntime
from blind_fate_bridge import connect

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    source = Source("demo", "local", 1, "meter", "synthetic")
    with DevelopmentLog(root) as logger:
        plugin = connect(source, decoder="sensor.percent", rules="sensor.percent", logger=logger)
        with RecordingRuntime(plugin, root=root, mode="debug", save_progress=True, logger=logger) as app:
            n = app.snapshot().offset + 1
            app.accept(Sample(source, n, n, b"7"))
    print(logger.diagnostic_error, logger.diagnostic_dropped)
```

上例只有一个按次序送入数字的模拟来源。真实设备按自身协议管理序号、采样时间与断线重连。位置与来源序号可能不同。运行模式省去 `DevelopmentLog`、两处 `logger` 参数和 `mode="debug"`，保持保存进度日志设置。已安装的 SDK、hooks 与独立插件的导入约束保持不变。存储扩展的逻辑路径按其原契约传入，参见[运行层说明](design.md#运行模式与调试模式)。

## 只读事件插件

只提供事件钩子时，可直接把带标记的模块作为入口。以下为独立事件包的写法。

```toml
[project.entry-points."blind_fate.events.v1"]
report = "blind_fate_summary"
```

在 `blind_fate_summary.py` 中编写同步函数。只有独立输出命令才使用标准输出，计算模块不能打印。

```python
from blind_fate_hooks.events import hookimpl


@hookimpl
def after_commit(result):
    print(result.entry.offset, result.status, len(result.events))
```

[Pluggy](https://pluggy.readthedocs.io/en/stable/) 提供插件管理、注册和调用接口。钩子名称与参数由宿主声明。这里的 `after_commit(result)` 定义在 [blind_fate_hooks.events](../sdk/hooks/blind_fate_hooks/events.py)。`hookimpl` 和 `hookspec` 直接使用 Pluggy 的标记。事件实现须同步，并按声明签名接收 `result`。读取端允许 Pluggy 的 `wrapper`、`hookwrapper`、`tryfirst` 和 `trylast` 标记，因为它运行在独立命令中，只读取已提交结果，不能改变写者状态或提交。禁止 `specname`，Python 方法名必须与冻结的 `after_commit` 钩子名一致。计算模块和契约校验器不允许这些顺序或包装语义。

在安装了 Bridge 和上述事件包的环境中，用独立进程读取已有 SQLite 存档。把路径替换为实际存档路径。`--after 0` 从第一条已提交结果开始，读到末尾后退出。需要继续等待新结果时追加 `--follow`。

```sh
blind-fate-events list
blind-fate-events run report "path/to/archive.sqlite3" --after 0
```

每次 `run` 只加载一个指定的入口。需要自己管理插件时，`blind_fate_bridge.events.load(name, distribution=...)` 返回原生 [PluginManager](https://pluggy.readthedocs.io/en/stable/api_reference.html)。直接在原应用中调用 `load` 或 `manager.hook` 会在当前进程执行插件代码。需要进程隔离时使用上面的命令。事件消费者异常会被读取命令报告，不会改变已经提交的回执或阻止写入者继续工作。

## 数据和失败处理

- 每条已提交的 `Result` 都会送给插件，包括拒绝和中断。只需要业务事件时，使用 `result.messages()` 取得 `(EventId, event)`。回滚的批次没有记录。恢复或查询原应用不会触发任何插件。
- 读取端无需导入应用里的自定义数据类。这些值会转成 `blind_fate.runtime.reader.Record`，`name` 为原类名，`dict(value.fields)` 可按字段名取值。数字、元组和内置类型保持原有表示。写入和恢复时仍须注册自定义类型。
- `--follow` 在末尾每 0.1 秒检查一次。每次查询结束即关闭连接，随后才调用插件。多个进程仍共享磁盘和系统资源。插件抛异常时命令报告插件名和失败位置并退出。插件卡住时可以单独终止它。
- 插件自行保存最后成功处理的 `result.entry.offset` 和 `result.entry.config`。重启时使用对应存档和 `--after`。未指定 `--after` 的 `--follow` 会跳过停机期间的记录。重试可能重复处理，写入外部系统时应使用会话和位置，或使用 `EventId` 去重。
- 只安装可信插件。运行命令以只读方式打开存档，进程仍有当前系统账户的权限。需要限制文件访问时使用单独的系统账户和文件权限。

## 计算模块的装配

解码器和规则分别使用 `blind_fate.decoder.v2` 与 `blind_fate.rules.v2`。校验器使用 `blind_fate.contract.v1` 和 `get_contract(schema)`。这些接口继续通过 `connect(source, decoder=..., rules=...)` 明确选择。同组同名的实现会被拒绝，避免悄悄替换原模块。变更规则语义时应使用新版本标识并验证历史数据。仅使用内存中的 `Session` 或自定义存储时，以上 SQLite 命令无法直接读取数据。

### 命名和版本

同一个模块要在 CPython 3.11 至 3.15 上使用时，按最低版本的语法编写。仅供类型检查的名字应写成字符串注解，或在模块开头使用 `from __future__ import annotations`。Pluggy 1.6 注册钩子时也会检查签名。注解里不要调用函数或执行外部操作。给泛型返回值标注类型时，使用 `reading: Reading[int] = Reading(7)`，避免依赖解释器给冻结实例写入额外类型信息。

使用装饰器时，声明的签名与实际接收参数的包装函数必须都能接收规定的调用。`functools.wraps` 公开的每一层、绑定方法、`partial` 和 `partialmethod` 的原始目标都须符合同步要求。记录的构造和初始化校验也必须同步完成。普通函数若在内部返回协程，装配时未必能识别，模块测试须直接核对返回值。

| 项目 | 示例及约束 |
| --- | --- |
| 发行包 | `blind-fate-sensor`，小写连字符，单独使用语义化版本。先确认包名与导入名不冲突。 |
| 导入名 | `blind_fate_sensor`，使用 snake_case。工厂、记录、校验函数和规则类放在可导入的模块顶层，避免依赖主脚本。 |
| 入口 | `sensor.percent`，完整匹配 `[a-z][a-z0-9._-]{0,63}`。名称发布后冻结。 |
| 数据契约 | `sensor.percent.v1`。契约入口名必须等于 schema。数据语义改变时另开 schema，不改已有行为。 |
| revision | 如 `v1`，与入口同样使用小写字母起头的代码。规则或数据含义变化时修改，等价优化可保持。 |
| 接口代际 | SDK v2 定义解码器和规则，hooks v1 定义两种钩子。发行包升级不能代替代际、schema 或 revision 的选择。 |

计算模块按自己使用的 SDK 声明依赖，契约和事件插件按 hooks 声明依赖。内核的兼容更新沿用这些约定，插件无需跟随内核包号升版。应用宿主使用 Bridge 装配。直接实现 Runtime 存储接口的扩展另行声明和验证它支持的宿主版本范围。当前代际和实测上游组合见[兼容表](compatibility.md)。

### 按能力选择模板

下面的模块读取 0 到 100 的整数百分比，连续读数产生差值事件。先在独立项目中创建 `pyproject.toml`、`blind_fate_sensor/__init__.py` 和空文件 `blind_fate_sensor/py.typed`。按表选择源码和配置，保持源码里的导入不变。发布前补齐一屏 README 和 `tests/`。

| 交付内容 | 在包内另建 | `dependencies` | 保留的入口组 |
| --- | --- | --- | --- |
| 解码器和规则 | `compute.py` | `["blind-fate-sdk>=2,<3"]` | `blind_fate.decoder.v2`、`blind_fate.rules.v2` |
| 契约 | `contract.py` | `["blind-fate-hooks>=1.1,<2"]` | `blind_fate.contract.v1` |
| 组合包 | `compute.py` 和 `contract.py` | 使用下方原文 | 全部三个 |

下面是组合包的完整配置。只交付部分能力时，按表替换 `dependencies`，删除未使用的整个入口组及其条目。入口名中的点号需用引号保护。单独测试计算模块无需安装契约。宿主调用 `connect` 时，需要为同一 schema 安装恰好一个契约提供者。若分开发行计算和契约，分别选用唯一的发行名、导入包名和目录，更新对应的 TOML 路径，保留相同的 schema。

#### `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "blind-fate-sensor"
version = "0.1.0"
requires-python = ">=3.11,<3.16"
dependencies = ["blind-fate-sdk>=2,<3", "blind-fate-hooks>=1.1,<2"]

[project.entry-points."blind_fate.decoder.v2"]
"sensor.percent" = "blind_fate_sensor.compute:decoder"

[project.entry-points."blind_fate.rules.v2"]
"sensor.percent" = "blind_fate_sensor.compute:ruleset"

[project.entry-points."blind_fate.contract.v1"]
"sensor.percent.v1" = "blind_fate_sensor.contract"

[tool.setuptools]
packages = ["blind_fate_sensor"]

[tool.setuptools.package-data]
blind_fate_sensor = ["py.typed"]
```

#### `blind_fate_sensor/__init__.py`

```python
SCHEMA = "sensor.percent.v1"


def accepts(value):
    return type(value) is int and 0 <= value <= 100
```

#### `blind_fate_sensor/contract.py`

```python
from blind_fate_hooks.v1 import Contract, hookimpl

from . import SCHEMA, accepts


@hookimpl
def get_contract(schema):
    return Contract(schema=SCHEMA, accepts=accepts)
```

#### `blind_fate_sensor/compute.py`

```python
from blind_fate_sdk.v2 import Decoder, Reading, RejectError, Ruleset, Update

from . import SCHEMA, accepts


def decode(frame):
    if frame.content == b"?":
        return Reading(None, ("missing",))
    if len(frame.content) > 3 or not frame.content.isdigit():
        raise RejectError
    value = int(frame.content)
    if not accepts(value):
        raise RejectError
    return Reading(value)


class Level:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        events = () if previous is None else (current.value - previous.value,)
        return Update(current.value, events)


def decoder():
    return Decoder(schema=SCHEMA, revision="v1", decode=decode, records=())


def ruleset():
    return Ruleset(schema=SCHEMA, revision="v1", rules=Level(), records=())
```

### 解码器和规则

- 解码工厂无参数，返回 `Decoder`。同步 `decode(frame)` 接收只读 `Frame.content`，大小 1 B–64 MiB。缺测用 `Reading(None, notes)`，结果为 `rejected/no_observation`。确定非法时抛 `RejectError`，得到 `rejected/decoder_rejected`。真实故障原样抛出，得到 `failed/decoder_failed`。禁止保留原始帧、来源对象、截图或设备句柄。解码注记最多 64 条，存于 `entry.decoded.notes`。
- 规则工厂无参数，返回 `Ruleset`。实现 `initial()` 和 `advance(state, previous, current)`。首条、跳号、中断、拒绝、失败后 `previous` 可以为 `None`。返回 `Update(state, events, notes)`，新旧状态类型必须完全一致。状态阶段用字段表达。事件、注记均为元组。把规则注记控制在 63 条内，以便跳号时插入 `sequence_gap`。无跳号时内核允许 64 条。
- 相同输入在独立进程中必须得到相同结果。用新值或 `dataclasses.replace` 更新状态。将时间、随机结果和外部观察显式作为输入，禁止在解码、规则或校验器中读取时钟、环境、文件、网络或设备。禁止可变全局缓存、导入即连接、后台线程、协程、生成器、标准输出和跨模块私有调用。
- 业务拒绝只用 SDK 的 `RejectError`。禁止吞掉异常或把宿主的 `InvalidError`、`UnavailableError`、`BusyError` 当作业务拒绝。宿主的 `BusyError` 表示竞争未获处理权，`UnavailableError` 表示依赖不可用，二者均不消费该输入。详见[失败语义](design.md#超限与失败处理)。

### 契约和记录

每个 schema 注册一个普通 `@hookimpl` 的 `get_contract(schema)`。返回同名 `Contract`，`accepts(value)` 为顶层纯函数，必须返回严格的 bool。范围外返回 False，异常按故障处理。契约禁止 `wrapper`、`hookwrapper`、`tryfirst`、`trylast` 和多实现。每次解析都建立本地管理器，状态路径只调用普通函数。读取插件可以使用独立 Pluggy 调用的包装器，不能参与状态转换或写回内核。回调返回值不影响提交，耗时处理放到读取端自己的工作队列。

可用值为 `None`、严格 bool、绝对值最多 128 位的整数、最多 1024 个字符的有效 Unicode 字符串、有限 Decimal（系数最多 64 位且调整指数绝对值最多 128）、元组及注册记录。记录必须是 `@dataclass(frozen=True, slots=True)`，直接继承 object，字段都参与初始化，不能自定义相等方法。将类型放入 `records`，解码与规则合并后同一类名只能指向同一类型。不要使用标量子类、浮点数、字节串、可变容器、路径或函数。映射可表示为有序键值对元组，小数也可用定点整数。

记录类名、字段名和顺序保存在结果中，是当前 schema 的持久化接口。发布后不要在原 schema 内重命名或重排。结构确需变化时，新增 schema 和新记录类名，并继续提供旧 schema 的实现供旧流读取。应用通过新的显式流身份承接新结构，不自动迁移或猜测旧字段。升级后的发行包可同时包含新旧入口，宿主负责保存并显式选择各流对应的 decoder/rules 入口名称，其工厂返回对应 schema。若宿主显式选择的旧入口已卸载，桥接层 connect 会在创建 Runtime 前报告缺失模块。connect 不根据旧库存档自动选择入口。旧库与所选配置的兼容性由存储层在打开时校验。

解码值每条默认最多 65,536 个节点。初始状态、新状态、整组事件各默认 4,096 个节点，新状态和整组事件合计默认最多 4,096 个。根深度为 0，默认最深 16。每个根和每次重复引用均计数，空事件元组占一个节点。应用宿主通过 [ValueLimits](design.md#limits) 分别调整六项预算，用 `limit_violations()` 查看实际用量、限制和路径。插件应在说明里给出所需预算，保持 SDK 接口不变。注解不会替代字段校验，整数须用 `type(value) is int` 排除布尔值。超限或非法转换不改变旧状态。

### 在宿主中选择

激活已安装桥接层的宿主环境。假设宿主项目与组合模板目录 `blind-fate-sensor` 同级，从宿主项目目录执行以下命令。不要把插件源码目录加入宿主的 `sys.path`，否则本地构建元数据和已安装的入口可能被重复发现，触发 `ambiguous_module`。

```sh
python -m pip install ../blind-fate-sensor
python -m pip check
blind-fate-modules query decoder sensor.percent
blind-fate-modules check sensor.percent sensor.percent
```

`query` 仅读元数据，应显示 `blind-fate-sensor`。`check` 实际装配并检查所选模块。宿主显式调用 `connect(source, decoder="sensor.percent", rules="sensor.percent")` 得到 `Plugin`，随后交给 `Runtime(plugin, path)`。新语义另选路径。未选择的模块不会执行。宿主自定义存储应使用 `Store`、`BatchStore`、`CheckpointStore` 或 `VerifiedStore`，按[检查点约定](design.md#检查点与重放)实现事务与恢复。

### 发布前自测清单

从仓库根目录调用 `python -B -X utf8 development-tools/verify.py . compat_check` 验证安装与回退。外部模块作者需在自己的项目中覆盖下列场景。

1. 在仅安装发行包声明依赖的干净环境中导入各入口，并调用计算工厂。仅依赖 SDK 的独立计算包，以及仅依赖 hooks 的独立契约或事件包，应分别验证对应最小依赖环境。组合包允许同时安装 SDK 与 hooks，不要求其共享模块在缺少已声明依赖时可导入。
2. 分别测试缺测、明确拒绝、真实故障，核对解码结果和异常类型。
3. 两个独立进程处理相同输入，比较编码字节。
4. 接收、重开、全量核对、追加、再重开。比较回执、事件、快照。
5. 测试首条、跳号、Gap 后的空前驱，确认没有跨中断推断。
6. 覆盖 63 条注记与跳号、节点边界、超深、超长、超限及失败保留旧状态。
7. 安装与卸载前后对比无关会话的结果和计数。断言查询没有把插件加入 `sys.modules`。重名、缺失和畸形模块在开库前拒绝。
8. 确认事件不可变，重放两次不会再次执行回调。回调异常、阻塞或退出不阻断写者。
9. 对声明范围内外分别断言 `is True` 和 `is False`。重复注册、错误 schema、异步校验和顺序标记必须在装配阶段失败。
