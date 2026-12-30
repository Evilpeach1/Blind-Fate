# Blind Fate 接口约定

[首页](../README.md) · [English](design.en.md) · [最小示例](#最小示例) · [输入和结果](#输入和结果) · [值预算](#limits) · [失败处理](#超限与失败处理) · [检查点与重放](#检查点与重放) · [错误码](#错误码表) · [安全边界](../SECURITY.zh-CN.md)

## 支持范围

发行包、接口代际和外部插件实测范围见[兼容表](compatibility.md)。

支持 CPython 3.11 至 3.15。核心与可选运行层同包。内置日志和只读查询使用标准库 `sqlite3`，格式 2 的 `STRICT` 表要求其链接 SQLite 3.37.0 或以上。用 `python -c "import sqlite3; print(sqlite3.sqlite_version)"` 核对当前解释器。独立开发模块只装 SDK，声明钩子只装 hooks。桥接层装配这三者。`development-tools/fixtures/` 中的安装测试材料不发布。

### ADR 4 · 跨 Python 版本运行

同一应用升级解释器时须能重新装配模块、恢复存档并继续提交。四个发行包与安装测试材料使用同一 Python 范围。下限 3.11 对应冻结记录的弱引用槽、`Self` 和异常附注。以 3.11 语法编写代码，使用标准库 `TypeAlias` 和 `TypeVar`。公开参数、类型关系、SQLite 格式 2 和模块代际保持不变。签名检查统一解释器对泛型的显示差异，参数顺序、位置限定、默认值和注解仍受六份接口快照约束。

仅比较绑定后的签名会漏掉静态方法与实例方法的差异，字段顺序也不能推断泛型参数顺序。接口快照显式列出已有的类型参数及顺序，标明类方法和静态方法。检查器按类型结构核对约束、嵌套注解和字面值。此次扩充的是检查范围，无需应用迁移。回退检查器时须一起还原对应快照。

扩展 Python 安装范围时，四个受影响的包各增加了一次补丁版本。会话与桥接层分别实现签名校验会让同一插件在两处得到不同判定。桥接层在激活时复用内核 0.4.4 首次提供的 `blind_fate.validation.is_synchronous` 和 `bind_arguments`，Bridge 2.1.1 的内核依赖下界为 0.4.4。Bridge 2.1.2 为区分契约与业务拒绝，使用 0.4.6 新增的 `ContractError`，依赖下界随之升到 0.4.6。查询元数据不加载内核。装配和恢复测试覆盖两条调用路径。回退时组合使用此前核验过的内核与桥接包，保持原来的数据身份，在支持两组包的解释器上重开原库。

装配时核对调用参数。Python 3.14 起，内核和桥接层使用标准库的字符串注解格式读取签名，避免求值仅为类型检查导入的名称。装饰器的公开签名和实际接收参数的外层函数都要通过检查。同步检查遍历 `__wrapped__` 指向的各层、绑定方法和可调用对象的 `__call__`。`functools.partial` 和 `partialmethod` 按绑定后的参数检查签名，同时检查原始目标。仅看绑定后的方法可能漏掉异步校验器。读取规则方法时若插件属性出错，会话以 `plugin_signature` 拒绝，桥接层以 `activation_failed` 拒绝。签名检查不会试跑解码或规则，无法证明插件内部一定正确转发参数。

自定义记录的 `__new__`、`__init__` 和 `__post_init__` 必须同步完成，防止重建时跳过校验。类同时定义 `__new__` 和 `__init__` 时，还要单独核对初始化参数。检查在记录注册时完成，失败沿用 `invalid_record`，不会打开存储。

记录校验核对字段顺序、实际槽位和存储空间。带说明的字段按同一名称编码，说明文字不进入存档。动态模块和数据类生成的方法可能共用文件名，因此还要对照当前解释器生成的相等方法。上述检查不改变字段注解的校验范围、调用约定或已提交字节。

CI 在 Windows 和 Ubuntu 的每个解释器上分别运行 Pluggy 1.6 和 1.7 的验证。跨版本演练在同一份临时库上逐版重开、追加、降版并再次重开，将历史与快照的规范字节同各解释器独立执行的 Session 对照，同时检查事件和自定义记录投影。可用以下命令复跑，将参数替换为本机两个或更多不同小版本解释器的路径。

```sh
python -B -X utf8 development-tools/verify.py . compat_check --interpreters python3.11 python3.12 python3.13 python3.14 python3.15
```

实际升级前先关闭写者，备份存档，在目标环境安装相同代际和语义的模块并重放副本。回退时关闭新进程，用原解释器和模块重开核对。父子进程须使用同一安装环境，演练不覆盖第三方原生扩展或改变了 schema 的模块。

## Throughput & scope

Blind Fate 的内核是保守稳定的权威状态层，面向可信模块，不是高频输入的数据面。内置 SQLite journal 在本机运行，每份 journal 只允许一个写者。可覆盖帧走 `Latest`，只有必须落盘的事件才进 `Runtime`。内核不实现网络、集群协调或跨机复制。需要多个进程或主机共同写入时，可使用独立的 PostgreSQL 插件，让它们连接同一个数据库和 schema。数据库复制、高可用与故障切换由部署负责。

以下是历史基准样本，当前复跑命令为 `python -B -X utf8 development-tools/verify.py . bench`，不用于计算后文批量 IPC 改动的提升比例。测量日期为 2026-12-26，Windows 10 10.0.19045，Python 3.12.0，Intel64 Family 6 Model 94 Stepping 3，SQLite 3.42.0。全部以默认 `journal_mode=delete`、`synchronous=EXTRA` 运行。Session 的输入是每条 1 字节整数 `1`，规则状态分别是单个整数与 64 个整数的元组。Runtime 使用单个整数状态和临时 SQLite 文件。脚本检查最终状态及 Runtime 重开后的快照。磁盘、文件系统与热身状态会影响结果，数据不构成跨机器性能承诺。

| 路径 | 状态与批次 | 实测 |
| --- | --- | --- |
| `Session.accept` | 单整数状态，50,000 条 | 38,874.6 条/秒，25.72 µs/条 |
| `Session.accept` | 64 整数元组，50,000 条 | 26,211.8 条/秒，38.15 µs/条 |
| `Runtime.accept` | 单整数状态，200 次独立提交 | 69.0 条/秒，14.484 ms/条 |
| `Runtime.accept_many` | 32 条/批，50 批 | 808.9 条/秒，1.236 ms/条，39.560 ms/批 |

单机优化先使用 `Latest` 分离可覆盖帧，再通过现有 `accept_many` 合并事务。提高批量上限或改变编码格式必须开新接口或文件格式代际。默认同步接口、确定性校验和持久性不因吞吐放宽。CI 只执行基准冒烟，不设随机器波动的性能阈值。任何热路径改动都应在提交说明记录相同脚本、条件下的前后数据。

批量 IPC 的同批次对照使用 `python -B -X utf8 development-tools/verify.py . bench --compare-ipc`，每轮对比 32 条输入逐条发送和整批发送，均只提交一次事务，按 AB、BA、AB、BA 顺序运行四轮。计时外逐字节比较完整有序日志与 tip，检查重开快照、已提交数量及无工作进程替换。该命令只在基准进程临时替换传输方法，不改变正式运行接口。并行测试、磁盘负载和进程调度均会影响结果。

在上述机器上启用独立执行监控与逐条完成确认后，一次无并行项目测试的四轮对照得到以下数据。本机日期为 2026-12-26，UTC 为 2026-12-27。每种路径每轮 1,600 条，均使用 32 条批次、相同编码、宿主核验与持久性设置。输入构造、启动、关闭及恢复不计时，数据库提交计入。收益包括发送次数减少、序列化组织及父子进程流水重叠，不能据此推断其他工作负载或旧版本的性能。

| 轮次 | 逐条 IPC，条/秒 | 批量 IPC，条/秒 |
| --- | --- | --- |
| 1 | 756.5 | 962.7 |
| 2 | 722.4 | 937.4 |
| 3 | 700.0 | 968.5 |
| 4 | 700.2 | 958.1 |

逐轮配对的吞吐提升为 27.3% 至 38.4%，中位数为 33.3%。两条路径的吞吐中位数分别为 711.3 和 960.4 条/秒。输出中的 `worker_us/row` 包含 IPC、完成确认及宿主解码与核验。监控自身相对旧实现的独立成本尚未在这一对照中测量。

`accept_many` 将已就绪输入一次发送，按顺序逐条接收并核验回复，达到批次结果上限就停止接收并替换工作进程。工作进程通过独立单向控制管道报告每条输入的执行期限和完成，宿主独立线程监控计算及编码，超时即终止工作进程，不等待宿主完成上一条结果的核验。完成信号先于结果发送，管道背压不计入规则计算时间。宿主逐条等待独立监控确认完成信号后才交付候选结果，避免最后一条结果提交与期限判定发生竞争。工作进程自身也在返回候选结果前检查期限，宿主交互看门狗覆盖发送和接收阻塞。该时限不提供操作系统实时调度或宿主核验耗时保证。任何一条失败均不提交整批，持久化格式与公开签名保持不变。

内部 IPC 仅用于同一安装版本新启动的父子进程，不提供跨版本通信接口。本次调整请求分帧并增加执行监控管道，不改变日志编码、SQLite 格式或外部模块契约。升级前关闭旧 Runtime，升级后以新进程恢复已有日志。

## ADR 1 · 冻结首个基线

**问题。** 分别验证状态和事件会让一次转换占用两份预算。局部函数和有顺序偏好的契约实现可能在装配后才暴露错误。单看源码测试也无法发现漏打包和依赖漂移。

**决定。** 在 0.4.1 首次冻结时统一状态与事件的节点预算，拒绝自定义相等语义，装配阶段检查可导入性和无序的单一契约。缺失和重复提供者统一报 `missing_module` 和 `ambiguous_module`。读取插件在独立进程中运行。依赖按范围声明，四个隔离环境从 wheel 检查实际安装效果。

**版本与回退。** 文件标识、字段顺序、入口组和公开签名保持不变。冻结后不再收紧本代预算。升级失败时停写、保留原库，在同格式下恢复已核验的包组合并全量重放。新格式须显式另建库。

**验证。** 精确边界与越界各测一次，核对失败不改状态、重放和只读检查一致。注入错误签名与重复入口，在打开数据库前拒绝。安装和卸载附加插件前后比较回执、事件和快照字节。

## 输入和结果

### ADR 2 · 提交前核对

位置超出可恢复范围，或工作进程返回的快照与回执不同，都会让下一次恢复失败。首次冻结时将位置限定在 0 至 2^63−1，0 只表示初始位置。超出时先报 `InvalidError("offset_exhausted")`，不调用解码器。宿主按上一条已核对的快照与输入头检查候选结果、序号、时间、前驱与状态，异常报 `FormatError("wrong_tip")`，整批不提交。规则仍只在工作进程执行。无需修改格式或签名。以最大位置和不一致响应做故障注入，失败后按最后已提交位置重开。

- `Source` 区分运行实例、作用范围、来源版本、名称和类型。来源重连并重置序号时更换 `generation`。`SessionConfig` 确定来源和业务规则版本。
- `Session.accept` 和 `Runtime.accept` 只接收类型为 `Sample` 或 `Gap` 的对象。传入其他对象或 `Sample.source` 类型错误时抛出 `InvalidError("invalid_input")`。此时序号和 `offset` 保持不变，前后两次有效观察仍可视为连续。只有显式提交 `Gap` 才会返回 `gap`。已有的 `Gap("invalid_input")` 记录仍可重放。
- `Sample.sequence` 和 `Sample.sampled_ms` 是非负 63 位整数。序号严格递增，采样时间以毫秒为单位，允许相等。合法新序号会在检查时间之前被占用。`Gap` 表示中断。
- 应用持有原始输入，直到处理完成。内核不自动保存截图。解码器只读当前输入，返回 `Decoded`，未知值使用 `None`。规则只接收不可变数据，不能读取时钟、调用设备或写入外部系统。
- `Result` 包含状态、原因、更新后的数据和事件。中断、拒绝、失败、预览和跳号都会打断连续观察。相邻观察是否可用由内核决定。
- `BusyError` 表示本次调用未处理输入。调用方负责保持顺序。存储失败时先重新打开数据库核对已提交位置，避免重复执行外部操作。历史重放不会再次解码原始输入或再次发布事件。
- `Latest` 只适用于允许覆盖的实时快照。`until_ns` 表示截止时间，单位为纳秒，必须使用同一个单调时钟。来源匹配时，`offer` 先占用新序号，再校验时间、内容和期限。校验失败时保留上一帧及其令牌，再次使用该序号会返回 `old`。如果新帧通过校验但已过期，`offer` 会清除上一帧、撤销旧令牌并返回 `expired`。单调时钟异常会清空并关闭通道。取出帧后，用 `claim` 确认结果仍有效。每个令牌只能成功使用一次。

## Limits

以下上限均包含边界值。1 MiB = 1,048,576 字节。

| 项目 | 限额与计数方式 |
| --- | --- |
| [解码结果、状态和事件](../blind_fate/values.py) | `Decoded.value` 每条默认 65,536 个节点。初始状态、新状态、整组事件各默认 4,096 个节点，新状态与事件合计默认 4,096 个。各棵树从深度 0 开始，默认最深 16。六项均由宿主配置。 |
| 标量 | 允许 `None`、`bool`、长度最多 1024 个字符的 `str`、绝对值最多 128 位二进制的 `int`。字符串和来源名称须能按 UTF-8 严格编码。仅允许有限 `Decimal`，系数最多 64 位十进制数字，`adjusted()` 在 −128 到 128 之间。 |
| 容器与记录 | 仅支持元组和直接继承 `object` 的冻结数据类，后者的 `slots` 必须与字段一致。持久化时还须注册自定义记录类型。 |
| 原因码 | `Decoded.notes` 和 `Result.notes` 都必须是元组，各自最多 64 条。每条须完整匹配 `[a-z][a-z0-9._-]{0,63}`。序号不连续时，内核会在结果中加入 `sequence_gap`，因此规则最多可以返回 63 条原因码。 |
| [单条输入](../blind_fate/transition.py) | `Sample.content` 为 1 字节至 64 MiB 的 `bytes`。进入解码前的载荷检查失败产生 `rejected / invalid_payload`。运行层对非 `bytes` 或超过 64 MiB 的输入提前抛出 `InvalidError("invalid_transport_payload")`。 |
| [批次](../blind_fate/runtime/engine.py) | `accept_many` 接收含 1–32 条输入的元组。原始载荷合计最多 64 MiB，编码后的 `Result` 合计另限 64 MiB。多条提交需要 `BatchStore`。 |
| [进程间通信](../blind_fate/runtime/worker.py) | 工作进程每次返回的回执、快照和表示回执长度的 4 个字节，合计最多 64 MiB。计算整批回执的总大小时，只统计编码后的回执。 |
| [超时时间](../blind_fate/runtime/contracts.py) | 工作进程处理每条输入的时限由 `Limits.request_ms` 指定，默认 2000 ms（2 秒）。启动时交给 Worker 的启动和规则重放时限由 `startup_ms` 指定，默认 15000 ms（15 秒）。该时限不覆盖宿主进程在打开 Store 时进行的 SQLite 读取、检查点核验或摘要哈希 I/O。两者均须为 1–600000 的整数。阻塞通信的超时退出依赖操作系统成功终止工作进程并关闭其管道端点，不能无条件保证调用在有限时间内返回，详见[威胁模型](#威胁模型与非目标)。 |
| 历史记录分页 | `history(after=0, limit=100)` 从 `after` 的下一条开始，`limit` 范围为 1–1000。每页回执编码后合计最多 64 MiB。实际返回的条数可能少于请求条数。读取下一页时，将最后一条记录的 `entry.offset` 作为 `after` 传入。 |

### ADR 3 · 按会话配置值预算

解码器可以输出大数组，规则可以只保留一个计数。将解码预算从 4,096 提高到 65,536 后，两者仍独立计量。每次处理重新计数。根、元组、记录和标量各占一个节点。每个字段值或元素按出现次数计数，包括重复引用。字段名、注记和外层 `Decoded`、`Change` 不占值预算。

| `ValueLimits` 参数 | 默认值 | 计量范围 |
| --- | ---: | --- |
| `decoded_nodes` | 65,536 | 单条 `Decoded.value`，也用于快照前驱的值 |
| `initial_nodes` | 4,096 | 每次启动时 `rules.initial()` 的返回值 |
| `state_nodes` | 4,096 | 一次 `Change.state` |
| `events_nodes` | 4,096 | 整个 `Change.events`，空元组也占一个节点 |
| `change_nodes` | 4,096 | 新状态与整组事件的总和，至少为 2 |
| `max_depth` | 16 | 以上各棵树的最大深度，允许 0–128。0 允许标量和没有子节点的容器。上限为递归编解码和比较保留栈空间。 |

节点预算为正整数，最大为 2^63−1。布尔值、浮点数和超出范围的配置抛出 `InvalidError("invalid_value_limits")`。状态与事件须同时满足分项和总量。例如 4,096 节点的新状态即使没有事件，仍需把 `change_nodes` 设为至少 4,097。初始状态不受这两项限制。没有变更的回执只保留原状态。单独读取时按可能的初始状态或已接受状态检查，重放时还会核对与前一状态的值和类型是否一致。

```python
from blind_fate import Session, ValueLimits
from blind_fate.runtime import Limits, Runtime

values = ValueLimits(
    decoded_nodes=131_072,
    initial_nodes=8_192,
    state_nodes=8_192,
    events_nodes=2_048,
    change_nodes=10_240,
    max_depth=32,
)
session = Session(plugin.config, plugin.decode, plugin.rules, limits=values)
row = session.accept(item)
for issue in session.limit_violations():
    print(issue.offset, issue.name, issue.actual, issue.limit, issue.path)

with Runtime(plugin, path, limits=Limits(values=values)) as writer:
    rows = writer.accept_many(items)
    for issue in writer.limit_violations():
        print(issue)
```

手工恢复时向 `Session.recover` 或 `Session.resume` 传入相同的 `limits=values`。Runtime 的默认配置仍以原 `SessionConfig` 字节标识存储。自定义配置用现有元组编码保存 `(SessionConfig, 按声明顺序排列的参数名值对元组)` 作为存储标识。只读 `Reader(path)` 自动读取它。重开同一个库必须使用相同预算，否则报 `config_mismatch`，不会重写历史。更换自定义预算请使用新库。超时不参与标识。SQLite 表、内置记录字段与 SDK 协议保持不变。旧程序无法读取自定义标识或超过旧上限的记录，回退前应保留升级前的库副本。

### 超限与失败处理

`Session.limit_violations()` 和 `Runtime.limit_violations()` 返回最近一次 `accept` 或 `accept_many` 的诊断元组，按输入顺序排列。下一次调用会清空，调用方若需留存应及时读取。每条超限输入报告一项，不保存原始内容，不改变回执的原因码。诊断不写入历史，批次回滚时的 offset 只表示候选位置。

- 节点超限时，`actual` 是该项的完整用量，`path` 指向按先根顺序访问的第一个越界节点。先看状态，再看事件，元组下标从 0 开始，记录按字段顺序。分项与总量同时越界时，报告先达到的限制，同一节点优先分项。例子为 `value_limit offset=3 decoded_nodes actual=70001 limit=65536 path=Decoded.value[65535]`。
- 深度超限时优先报告最深路径和实际深度，并列取第一条。例如 `Change.events[1].payload[0]` 的深度为 3。只在超限后额外遍历以确定完整用量和路径。
- 初始状态超限时，`Session` 构造抛出 `ValueLimitError`，可查看 `exc.violation`，offset 为 0。Runtime 启动失败时在 `WorkerLostError` 中给出详情。解码超限产生 `rejected / invalid_decoding`，规则超限产生 `failed / invalid_transition`，Runtime 的规则异常也包含超限详情。查看历史及重放遇到不合规记录时，在原异常中附上对应诊断。

| 情况 | 调用结果 | 后续处理 |
| --- | --- | --- |
| 批次长度或输入总量超限 | `InvalidError("invalid_batch")` 或 `InvalidError("batch_input_too_large")` | 尚未交给工作进程，原实例可继续使用。 |
| 整批回执编码后超过 64 MiB | `InvalidError("batch_result_too_large")` | 工作进程已处理部分或全部输入，但数据库没有提交这一批记录。Runtime 从最后已提交快照替换工作进程，再抛出异常。减小批次后可在同一实例重试。 |
| 规则的 `advance` 抛出普通异常，或返回非法变更（包括跳号时给出 64 条原因码） | `Session` 返回 `failed`，原因分别为 `rule_failed` 或 `invalid_transition`，保留旧状态且无事件。 | `Session` 消耗本次输入并打断连续观察。`Runtime` 则抛出 `WorkerLostError("rule_failure_uncommitted")`，整批未提交。Runtime 从最后已提交快照替换工作进程，调用方可在修复或更换输入后重试。 |
| 工作进程超时 | 正常超时恢复路径抛出 `DeadlineError`，终止失败时可能持续阻塞，见[威胁模型](#威胁模型与非目标)。 | 成功终止超时进程并解除阻塞交互后，Runtime 从最后已提交快照启动替代工作进程，超时请求未提交，调用方可决定是否重试。 |

规则主动抛出 `InvalidError` 表示拒绝，产生 `rejected / rule_rejected`。解码器的普通异常产生 `failed / decoder_failed`，运行层可提交该回执。规则暂时无法执行时可抛出 `UnavailableError`。同步会话会传递异常，不消耗输入。重放过程中也会传递该异常。使用 `Runtime` 时，工作进程会退出，调用方收到 `WorkerLostError`。`Runtime` 在提交前准备结果的普通异常后，会尝试从最近已确认的内存快照替换工作进程，替换成功后重抛原异常。这包括工作进程错误、宿主响应核验失败和回执大小超限。替换失败后执行关闭，关闭成功时传播替换异常，关闭自身失败时传播关闭异常，较早异常通过 Python 异常上下文关联。此恢复路径的 `stats().last_error` 记录最终传播异常的类型。

SQLite 提交错误的结果可能不确定，此时 Runtime 拒绝后续业务输入并执行关闭，调用方必须重开并检查历史后再决定如何继续。提交失败路径始终优先传播原始提交异常对象，`stats().last_error` 与该主异常的类型一致。Runtime 使用 Python 的正常重抛行为，不手动修改原异常的 cause、context 或上下文抑制标志。若关闭也失败，通过原提交异常的 `add_note` 追加清理失败类型和显式重试 `close()` 的提示，不记录清理异常正文、记录内容或清理异常对象链。工作进程和 Store 均关闭失败时，note 仅记录最终的 Store 清理异常类型。原提交异常已有的 note 保留。失败后内存快照、确认的提交计数和分类计数保持不变，即使存储已提交但确认丢失，也不能据此断定事务已回滚。

`with Runtime(...)` 退出时仍通过带锁的 `close()` 重试尚未成功完成的回收。若 with 体已有异常，包括提交异常、普通业务异常或 `SystemExit`，退出清理失败也保留该原异常对象，仅追加相同格式的清理失败类型和重试提示，不手动修改异常链。提交失败清理与退出清理分别失败时，各追加一条 note。退出重试成功时仍传播 with 体原异常。若 with 体正常结束，退出清理异常照常传播。退出清理不更新 `last_error`，普通 with 体异常也不会写入该运行诊断字段。

这是提交失败及上下文管理器退出路径的异常优先级修正，公开签名、错误码和持久化格式保持不变，无需数据迁移。替换失败与显式 `close()` 的异常优先级保持原约定，显式 `close()` 不更新 `last_error`。回收失败后仍保留资源所有权供显式 `close()` 重试。

替换进程使用当前实例持有的最后已提交快照，不重新读取或重放它前面的历史。该快照已在启动时通过相应存储恢复核验，并在每次提交前后由宿主核对。`FullReplay` 仍要求从存储启动时重放历史，除非使用经过验证的版本检查点；进程内替换不改变这项启动规则。

### 关闭与资源回收

工作进程的服务循环和父进程监视线程共用一次退出权。父进程先退出、工作仍阻塞时，监视线程可终止孤立的工作进程。服务循环先结束时，后到的父进程退出信号不能打断管道关闭和解释器清理。该机制不参与提交或回放。

关闭先将 `stats().closed` 置为 `True`，拒绝新的业务输入，资源回收仍可能失败。Runtime 仅在工作进程关闭成功后清除其引用。关闭失败时保留该引用，`stats().worker_pid` 继续报告待回收 worker 的 PID，成功回收后为 0。非零 PID 是保留的标识，不证明进程此刻仍存活。PID 为 0 时 Store 关闭仍可能失败。

即使工作进程关闭抛出异常，Runtime 仍会尝试关闭 Store。若两者均失败，Store 关闭异常传播给调用方，工作进程关闭异常保留在异常上下文中。调用方可显式再次调用 `close()`，重试尚未成功完成的回收，已成功关闭的 Store 不会重复关闭。重试不会重新开放业务输入，也不保证回收成功或调用在有限时间内返回，终止失败边界见[威胁模型](#威胁模型与非目标)。

上述显式重试适用于已成功构造并由调用方持有的实例。构造失败时会通过资源栈尝试清理已取得的资源；若清理持续失败，构造调用不会返回可供重试的 Runtime 或 Worker 实例。此时需要宿主或外部监督程序处理残留资源，不能依赖实例的 `close()` 重试保证。

### 校验边界

`Codec` 和 `immutable` 会检查记录结构和支持的值类型，但不会根据 Python 类型注解逐个检查字段。例如，声明为 `int` 的字段仍可能接受 `True`。如果某个字段只允许整数，插件应显式检查 `type(value) is int`。重放时，内核会区分 `True`、`1` 和 `Decimal("1")`。

## 文件和插件

文件兼容边界见[持久化记录和模块升级](#持久化记录和模块升级)。插件与应用不得直接改写内核拥有的表或记录。

`Decimal` 使用科学计数法时，编码器固定用大写 `E`，不受调用方 `decimal` 显示设置影响。字符串中的 Unicode 代理码位会被拒绝，正常的中文和表情符号可以照常使用。

SQLite 在同一事务中更新一次快照并逐条写入回执。提交前会核对写入的行数。触发器跳过写入或额外改动数据时，运行层会回滚并抛出 `StorageError`。不要在内核管理的表上添加会写入数据的触发器。

插件必须来自可信来源。只有宿主进程持有运行层的写连接。解码和规则在工作进程内运行。内核不导入 Pluggy、插件加载器、界面、游戏或设备代码。

### 运行模式与调试模式

**ADR 5 · 按流选择日志。** 0.4.5 将开发输出和只用内存的运行方式绑在一起，调试时还会逐条输出完整回执。0.4.6 允许在创建每个 `RecordingRuntime` 时独立选择保存进度日志和开发日志。两种日志默认关闭，不存在全局切换。产品模块自行管理业务日志。

| 模式 | 保存进度日志 | 开发日志 | 应用重启 |
| --- | --- | --- | --- |
| 运行模式（默认） | 关 | 关 | 从零开始 |
| 运行模式 | 开 | 关 | 从可靠存储恢复 |
| 调试模式 | 关 | 开 | 从零开始 |
| 调试模式 | 开 | 开 | 从相同的可靠存储恢复 |

`mode="off"` 为运行模式，`mode="debug"` 为调试模式。已发布的 `mode="errors"` 调用仍可仅订阅故障。这个筛选只影响开发日志。使用 `save_progress=True` 开启保存进度日志。每个实例的选择保持到关闭，工作进程异常后都能尝试从最后确认的内存快照恢复。参见[宿主示例](plugins.md#运行模式与调试模式)。

#### 保存进度日志

宿主传入已存在的产品项目根目录 `root`，省略时采用启动实例时的当前工作目录。自动管理的本地文件位于 `logs/progress/<流标识>.sqlite3`。流标识为 `sha256(Codec(()).encode(source)).hexdigest()`。来源相同而规则身份或预算改变时，仍在原路径拒绝配置不匹配。不同流须有不同的 `Source`，重连时沿用现有代际规则。摘要用于文件命名，不提供加密或来源认证。托管目录应由宿主控制，禁止目录跳转或把进度文件放入开发日志目录。程序不查找、搬迁、清理旧文件。

开启时，自动路径复用 `FastVerifiedJournal`。可信本地存储且规则版本非空、索引匹配时，重开核验最新快照及末条记录。工作进程意外退出时，仍在运行的宿主直接使用内存快照。整个应用意外退出后重开，SQLite 处理未完成的事务，再执行同样的检查点和历史核验。缺少版本或索引时按下节规则核验或重放。当前索引、末条或快照损坏会拒绝恢复。快启不保证发现更早的介质损坏，要审计旧记录时用 `VerifiedJournal` 或完整重放。应用仍可显式调用 `history()`。每批按顺序检查，回执和最新快照同一事务提交成功才交付。

正常追加时不查询历史。普通检查点在恢复时校验前缀，利用重放的剩余行和新提交的字节继续计算摘要。直接使用存储接口且跳过恢复读行的调用者首次追加时需补核对未见过的前缀。失败时还原位置和摘要。快速检查点直接取本批最后一条的字节，只有首次建立或重新核验索引时才需要核对已有末条。SQLite 的 `log.body` 和 `tip.snap` 继续保存规则重放需要的回执与快照，可能含业务值，须按产品数据保护。原始 `Sample.content` 不自动存入库。

关闭时不创建进度库，不计算存储身份、不收集用于存储的一批编码、不调用存储提交。只保留本次运行最后确认的快照。`history()` 抛出 `HostError("history_disabled")`。规则隔离、通信编码、格式校验、位置和批次上限不变。`stats().storage_total_ns` 为零。此时无跨应用重启恢复，外部动作去重须考虑新会话的身份。

#### 开发日志

开发日志仅供 AI 开发和调试。只记录已观察到的装配成功或失败、启动和停止、工作进程通信失败及恢复、契约不匹配和运行层故障。格式使用标准库时间、级别、进程号、处理阶段、标准错误码与已知注册标识。故障位置可用于定位本次尝试，不代表批次已经提交。Bridge 2.1.2 在确认入口唯一且合法后才使用注册名。共同使用同一个 `DevelopmentLog` 时按现有装配版本标识关联 `decoder` 与 `rules`，不从输入推断身份。模块加载失败时只列已经确认的入口。原生规则没有注册标识，只能定位已知的阶段。工作进程断连记录 `worker_disconnected`，无法确定内部原因时不推测。

不逐条记录成功、预览、中断、业务拒绝或摘要。契约装配错误和无效解码结构可诊断。SDK 的 `RejectError` 表示业务拒绝，保持静默。校验器明确返回假时 Bridge 抛出 `InvalidError` 的子类 `ContractError`。两者的回执仍为 `decoder_rejected`，只在后一种情况记录 `contract_rejected`。开发日志不含原始输入、解码值、状态、事件载荷、注记、来源名称、完整回执、异常正文或堆栈。运行层只把固定事件和允许的元数据交给后台线程。关闭时不创建开发记录、目录、队列或写入线程。既有工作进程监控线程保持原样。

自动文件为 `logs/development/blind-fate.log`，按编码字节滚动，每个文件上限 1 MiB，保留两份备份。运行层按需创建目录与文件。每个项目由一个宿主写入开发文件，多条调试流共用一个 `DevelopmentLog`。外部标准库 `Logger` 仍由调用方配置和关闭。多个进程需要由宿主统一收集，内置滚动不协调多进程。每个写入者的标准库队列容量为 256，满时立即放弃本条开发记录。写入故障和过载累计到 `diagnostic_dropped`，最近写入异常类型可查 `diagnostic_error`。自定义处理器自行吞掉的错误无法获知。关闭最多等待后台线程一秒，超时标记 `TimeoutError`，阻塞解除后线程继续排空并退出。进程被强制终止时尚未写出的开发日志可能丢失。开发日志不参与恢复或提交。

0.4.6 的同版本父子进程仅在调试时观察上述异常类型。工作进程在响应的四字节回执长度中使用最高位标记契约拒绝。长度上限仍为 64 MiB，帧大小不变。运行层验证回执和快照，并拒绝运行模式下、与超限信息并存或与回执不符的标记。该位不进入存档。升级或回退须重启父子进程。

同步上报和异步处理器均有独立的异常处理。开发日志的 `handle_error(error)` 只累计丢弃数和异常类型，不把异常正文交给处理器。存储确认失败时仍抛出原异常并关闭实例。工作进程恢复及装配结果不依赖日志成功。

#### 兼容与验证

已有 `Runtime(plugin, path)` 沿用原存储和全量重放默认值。调试已有项目传入原 `path`，使用自定义存储时同时保留 `store_factory`。PostgreSQL 等扩展继续解释自己的路径。旧 `RecordingRuntime` 调用保持只用内存的默认值。开发输出改为异步，旧版逐条 JSON 输出已取消，依赖它的报表改读已提交的保存进度日志。SQLite 格式 2、检查点封印和 SDK v2 保持不变。回退时关闭实例，用旧接口和原存储路径重开副本。回退到 0.4.5 时应关闭旧版开发输出，避免业务值进入日志。

在仓库根目录运行 `python -B -X utf8 development-tools/verify.py . unittest tests.test_review tests.test_modes tests.test_progress tests.test_development tests.test_recording tests.test_plugins tests.test_durable`，再执行完整验证。故障注入针对进程异常退出。物理掉电的恢复能力还依赖设备和文件系统兑现同步写入。

### 插件与已提交的结果

新增的 [Pluggy 插件](plugins.md) 使用独立的注册组 `blind_fate.events.v1`。插件的安装信息不参与 `SessionConfig` 的生成。原有的解码器、规则和校验器仍按各自的注册组解析。查询时逐个读取发行包的元数据，不导入插件。元数据解析失败时会记录警告并跳过该包。同组同名的候选项存在歧义时拒绝加载。

`blind_fate.runtime.reader.Reader(path)` 只读 SQLite 格式 2。`read_many(after, limit)` 在一个只读事务和一个连接内读取一页，默认最多 100 条，硬上限 1000 条，回执总编码大小不超过 64 MiB。返回前关闭连接，再进行解码和回调。单条 `read(after)` 使用相同路径。`Reader` 与 `Runtime.history` 共用回执校验。自定义记录投影为 `Record(name, fields)`，无需导入应用记录类。读取结果不重新执行规则，不核验整段历史，也不验证可选检查点索引。能够读取投影不代表能够恢复原模块状态。需要确认状态能否重建时，仍由原程序打开 `Runtime` 执行恢复。

`Reader` 和独立事件命令的当前宿主是 SQLite 路径。自定义 `Store` 仍可通过 `Runtime.history()` 和公开的 `Store.rows()` 读取其自身数据；它不会被 SQLite `Reader` 自动接管。自定义存储的读取插件负责提供对应的只读适配器，内核不扫描、猜测或导入其实现。

只有显式运行插件才会调用 `after_commit(result)`。回调在独立命令的进程中执行。回调返回值不参与提交，回调失败不会撤销原程序已经提交的结果。新插件不接收原始载荷、数据库连接或运行中的会话。

### 检查点与重放

**重放版本与数据身份分开管理。** Bridge 依次核对宿主、Bridge、SDK、hooks、解码器及规则发行版本，已选契约入口的发行包名和版本、入口组、注册名、目标，以及校验函数的模块、限定名、所属发行包和版本。计算出的 `replay_revision` 用于判断能否跳过规则重放。`SessionConfig.revision` 的算法保持原样。升级后仍按原路径打开旧库。标识不全时放弃快启。更换实现应发布新版本，不能靠识别同名同版本文件的本地编辑保证一致性。

**历史字节先核验。** `VerifiedJournal` 依据存档原版本、历史前缀摘要和快照核对原有封印。`FastVerifiedJournal` 遇到重放版本变化或旧索引时也先核验已覆盖的前缀。缺失可用版本时执行全量重放，有旧封印时仍核对其历史字节。原记录损坏会使启动失败，禁止用新封印覆盖。平台从未保存摘要的记录只能依赖结构与重放检查。字节核验与规则重放只在启动或显式检查时需要，版本变化可能额外读取一次旧前缀。

**先验契约，再执行规则。** 规则可提供同步的 `validate_replay(value)`。重放遇到非空解码值时先调用它，校验不通过时应抛出异常。Bridge 对原来被规则拒绝的值和预览值同样执行检查。失败中止重放，直接恢复报告 `DivergedError`，隔离运行层报告 `incompatible_data`。当前输入仍由解码器校验，正常业务拒绝保留原含义。

**提交边界。** 内置存储的 `commit_many` 在开启事务前以 `InvalidError("invalid_batch")` 拒绝空批次。工作进程回执在序号跳跃且状态为 `accepted` 时必须以 `sequence_gap` 为第一条注记。宿主发现缺失时以 `wrong_tip` 拒绝整个批次并重建工作进程。

自定义存储的 `checkpoint()` 和 `load_checkpoint()` 应返回整数位置与对应快照。位置为 0 时快照必须为 `None`。尚无有效采样时间时，状态必须与初始状态一致。`rows(after, through)` 应按顺序返回从 `after + 1` 到 `through` 的全部记录。缺失、多余、空白或顺序错误的记录都会导致 `FormatError`。分页读取达到大小限制时，调用方可从上次返回的最后一条记录之后继续读取。

- 自定义存储可实现 `blind_fate.runtime.CheckpointStore`。仅当存储已核验历史和检查点时，`load_checkpoint(through)` 才应返回可恢复的位置与快照，否则返回 `(0, None)`。`FullReplay` 规则跳过普通检查点。
- `VerifiedStore` 继承 `CheckpointStore`。配合非空版本的 `VersionedRules` 时，运行层先调用 `bind(revision)`，再加载检查点、重放剩余记录，确认最终快照与持久化位置一致后才调用 `confirm(count, head)`。存储必须按规则版本核验历史，禁止跨版本复用未经核验的检查点。未绑定版本时全量重放。
- [桥接层](../sdk/bridge/blind_fate_bridge/assembly.py)无法唯一确定校验器所属发行包或缺少所需发行包的版本信息时，`_revision()` 返回空字符串。此时即使用 `VerifiedJournal` 也会在每次启动时全量重放，不单独发出警告。
- `Runtime.stats()` 的 `startup_mode` 和 `startup_replay_rows` 报告首次启动路径与实际重放的历史条数。模式包括 `empty`、`full_replay`、`checkpoint`、`verified_checkpoint` 和 `verified_fallback`。最后一种表示版本标识不可用而退回全量重放。重放行数等于历史总条数减去采用的检查点位置，包括无需执行规则的中断和拒绝记录。`VerifiedJournal` 仍逐条读取并哈希锚点之前的历史，这部分读取不计入重放行数。

默认 `Journal` 在 `tip.snap` 保存最终 `Snapshot`，与日志在同一事务提交，但不提供跳过历史规则重放的检查点索引。非空历史每次启动都会从位置 1 全量重放规则，并核对最终快照，受默认 `startup_ms=15000` 限制。长历史应用可显式使用 `CheckpointJournal`，但 `FullReplay` 规则不使用普通检查点加速。规则具有稳定 `replay_revision` 且能提供完整版本身份时，可使用 `VerifiedJournal` 跳过已核验前缀的规则重放。两种策略仍读取历史来核验连续性或摘要，不承诺常数时间启动。未实测前不要提高超时上限来掩盖重放成本。

#### 从已核验的最新提交快启

可信本地 SQLite 存档可选择 `Runtime(plugin, path, store_factory=FastVerifiedJournal)`。规则须提供非空的 `VersionedRules.replay_revision`，由应用在规则语义变化时更新。Bridge 按本节的装配信息计算重放版本。此模式在每次成功提交时，将回执、快照、原有 `verified_tip` 与新增 `fast_tip_v1` 在同一事务写入。后者只有一行，记录位置、重放版本、累积摘要和最后一条回执的摘要。失败的事务不会推进任何一项。

快启检查点必须与最新位置和规则版本匹配。启动使用索引查询头尾位置并核对快照、封印和末条回执，不逐行读前缀，也不对整个日志计数。匹配时 `stats().startup_mode` 为 `verified_checkpoint`，`startup_replay_rows` 为 0。此路径的工作量主要由工作进程冷启动、快照和末条记录的大小决定，一秒是受测环境的性能目标。磁盘锁、设备速度、宿主负载和插件启动时间仍会影响结果。

普通旧库首次建立索引时全量重放一次。已有同版本 `verified_tip` 的旧库先核对实际前缀，再补建快启索引。使用旧写入者追加、重放版本更换或版本身份不可用时，恢复走现有核验流程。当前检查点与快照或末条回执不相符会拒绝启动。快启假定此前确认的旧记录未被事后改写或破坏，不能在启动时检查整段历史。要核验旧记录，可使用 `VerifiedJournal` 打开一致副本，或者显式全量重放。需要具备旧数据逐字节核验保障的部署可继续使用 `VerifiedJournal`。

这是 SQLite 格式 2 的可选索引 `fast_tip_v1(id,n,revision,digest,tail)`。现有 `tip`、`log`、`verified_tip`、回执和 IPC 布局保持不变。0.4.4 的 `Runtime` 和 `VerifiedJournal` 忽略新表，照常核验、恢复和追加。回退继续使用原有存储类，无需迁移。

`python -B -X utf8 development-tools/verify.py . bench --compare-startup` 对同一个已建立匹配检查点的日志交替启动两个存储实现，每种测六次。不计准备数据及关闭的时间。Windows 10、CPython 3.12.0、SQLite 3.42.0 上的合成样本如下。两种模式均重放 0 行，恢复快照相同。

| 记录数 | `VerifiedJournal` 中位数 / 最大 | `FastVerifiedJournal` 中位数 / 最大 |
| ---: | ---: | ---: |
| 2,000 | 0.370 / 0.472 秒 | 0.379 / 0.439 秒 |
| 100,000 | 1.229 / 1.316 秒 | 0.394 / 0.454 秒 |

## 持久化记录和模块升级

### 当前格式清单

| 维度 | 当前约定 | 兼容边界 |
| --- | --- | --- |
| SQLite 布局 | `application_id=0x42464146`，`user_version=2`，基础表为 `tip(id,config,n,snap)` 和 `log(n,body)` | 写入端与 Reader 都要求标识精确匹配。`log.body` 保存编码后的 `Result`，`tip.snap` 保存最终 `Snapshot`。可选检查点表也由格式 2 约束。 |
| 记录编码 | `Codec` 的规范 JSON、类型标识与字段顺序 | 当前随格式 2 冻结，没有独立的编码版本字段。 |
| 存储身份 | `tip.config` 保存默认 `SessionConfig`，或包含自定义 `ValueLimits` 的身份元组 | 重开要求完整身份字节一致。相同文件格式号不保证旧程序支持自定义身份或扩大的预算，详见[预算说明](#limits)。 |
| 检查点索引 | `CheckpointJournal` 可选表 `anchor(id,n,body,checksum)`，`VerifiedJournal` 可选表 `verified_tip(id,n,revision,body,seal)`，`FastVerifiedJournal` 额外使用 `fast_tip_v1(id,n,revision,digest,tail)` | `body` 为编码后的 `Snapshot`。`revision` 保存 `replay_revision` 的 UTF-8 字节，版本改变时全量重放。快启索引的代际在表名中。 |
| 审计元数据 | 可选检查点实现使用 SHA-256 历史链及检查点摘要或封印 | 默认 `Journal` 不保存摘要链，`log` 没有逐行摘要列。当前没有算法协商或独立审计版本字段。摘要不证明写者身份。 |
| 模块数据含义 | 模块声明的 `schema`、记录类及语义 revision | 不由发行包版本隐式迁移，旧历史的写入与恢复需要对应的旧模块定义。Reader 可独立投影记录。 |
| 桥接身份约定 | 桥接层将 schema、提供者身份及模块语义 revision 组合为 `SessionConfig.revision`，形式为 `v1.` 加 60 位十六进制摘要 | `v1` 标识桥接身份组合约定。schema 和模块 revision 没有作为独立版本列写入基础表。 |

SQLite 文件格式号、桥接身份约定、SDK 接口代际、模块语义 revision 和 `VersionedRules.replay_revision` 分别约束不同边界。发行包版本用于依赖解析，桥接层另将相关发行包版本组合为重放优化身份。单纯升级发行包版本保持数据身份不变，但可能使已验证检查点失去复用条件。文件格式号相同仍须满足存储身份、记录定义和模块语义要求，不能据此保证任意旧程序均可读取或恢复。

该清单区分维护责任，没有新增版本字段，也不表示已有迁移工具。未来改变任一持久化维度时，必须明确其版本与其他维度的兼容组合。迁移应离线读取原库、写入独立新库，并在发布目标库前全量重放核对；失败保留原库。当前不支持自动升级旧文件格式。

SQLite 文件格式 2 的记录类型标识与字段名即接口约定：内置类型标识为 `blind_fate.<类名>`（`Source`、`SessionConfig`、`Point`、`Header`、`Gap`、`Observation`、`Decoded`、`Entry`、`EventId`、`Result`、`Snapshot`），自定义记录为 `record.<类名>`；JSON 键名等于 Python 字段名，顺序为 dataclass 声明顺序，没有别名映射层。字段规范的唯一来源是[编码器](../blind_fate/runtime/codec.py)的 `_FIELDS` 表；字段名或顺序变化必须升级文件格式（新 `user_version`）；没有旧格式读取路径。

自定义记录的类名、字段名和字段顺序也是模块持久化接口。已发布 schema 内保持这些名字和字段不变。需要改变结构时发布新 schema 和新的记录类型名，保留旧 schema 的解码器、规则及记录类型供旧流继续读取；新流显式选择新 schema。没有隐式记录别名、旧字段映射或自动迁移。仍需读取旧流的应用须继续安装包含旧入口的模块版本。

## 维护

修改前阅读[维护规则](../AGENTS.md)和[模块注册步骤](../development-tools/docs/module-development.zh-CN.md#注册模块)，按[依赖图](CODEGRAPH.md)核对模块边界。本文命令均从仓库根目录运行。

标识符遵循 [PEP 8](https://github.com/python/peps/blob/main/peps/pep-0008.rst)。模块、包、函数、变量和字段使用小写下划线，类型使用 CapWords，常量使用全大写下划线。选用 Python 和领域中常见的词，并在同一概念中保持一个名称。

Ruff 启用 PEP 8 命名检查。所有自定义异常名均使用 CapWords 并以 `Error` 结尾。`development-tools/tools/codegraph.py` 和 Ruff N818 同时拒绝不符合这一规则的新增异常。源文件禁止行级 lint suppression。

核心函数长度上限 55 行，圈复杂度上限 9。内核、运行层和 SDK 检查函数内的函数或类定义、直接嵌套的条件分支和多层循环。允许循环内的提前返回，以及管理锁和资源的上下文。检查接口变化时逐项审查`development-tools/tools/api/` 中的冻结签名，保留旧数据回归测试。更新依赖图运行 `python -B -X utf8 development-tools/verify.py . codegraph`，提交前运行完整验证。

## 错误码表

应用可分支判断 `Result.status`、`Result.entry.fault`、`Result.notes` 以及 `ModuleError.code`。不要解析第三方异常正文。下表用空格分隔同类代码。模块自定义的注记和 `Gap.reason` 还须满足 Limits 中的代码正则。

| 结果 | 原因及处理 |
| --- | --- |
| `accepted` | 已应用规则。跳号时首先写入 `sequence_gap`。只有这一类结果可以携带事件。 |
| `gap` | 使用显式的中断原因，默认为 `gap`。只占位置，不占新序号。 |
| `preview` | `preview_only`。有效预览不进入规则，也不推进序号和采样时钟。 |
| `rejected` | `foreign_source sequence_required old_sequence clock_required clock_reversed no_observation rule_rejected`。输入不符合当前会话条件、没有观察或被规则明确拒绝。 |
| `rejected` 且有 fault | `invalid_payload invalid_decoding decoder_rejected`。分别表示载荷无效、解码结果不合规或解码器明确拒绝。 |
| `failed` | `decoder_failed` 作为 fault 记录，表示解码器出错。同步会话中的 `rule_failed invalid_transition` 不写入 fault。运行层拒绝提交规则故障。 |

| 接口或阶段 | 异常代码与应对 |
| --- | --- |
| 构造与请求 | `invalid_source unknown_source_kind invalid_configuration invalid_gap invalid_input invalid_runtime invalid_deadline invalid_transport_payload invalid_transport_stamp invalid_page offset_exhausted`。修正参数，位置耗尽时另建会话。 |
| 运行模式与调试模式 | `invalid_recording_mode history_disabled`。检查所选模式。查询历史需要开启保存进度日志或使用持久化 `Runtime`。 |
| 占用与关闭 | `session_busy runtime_busy` 可原序重试。`session_closed runtime_closed latest_closed` 表示实例拒绝相应业务调用。Runtime 的关闭状态与资源回收边界见[关闭与资源回收](#关闭与资源回收)。 |
| 批次 | `invalid_batch batch_input_too_large batch_not_supported batch_result_too_large`。见上方超限处理表。 |
| 最新帧 | `invalid_config foreign_snapshot invalid_sequence invalid_time invalid_snapshot monotonic_clock_failed`。时钟失败后重新建通道。正常返回值为 `ready replaced old expired`。 |
| 会话插件 | `not_callable synchronous_value_required plugin_signature`。核对同步方法的可调用性及参数。 |
| 值和回执校验 | `invalid_notes opaque_value hidden_storage custom_equality non_init_fields invalid_constructor value_limit cyclic_value invalid_value_path invalid_events invalid_header invalid_status unexpected_entry unscoped_event`。核对记录、值和事件身份。循环引用或遍历期间结构变化时无法给出有限树的路径。 |
| 恢复 | `invalid_checkpoint invalid_length invalid_base invalid_watermark invalid_predecessor preview_cannot_advance full_replay_required incomplete_history checkpoint_mismatch`。行内的 `unexpected_read result_changed` 等错误在重放边界合并为 `mismatch_at_<位置>`。拒绝使用未经证实的状态。 |
| 编解码 | `duplicate_record unregistered_record invalid_record invalid_text record_too_large schema_mismatch frozen_record_required`。解码时将 `bad_arity bad_fields bad_record invalid_value noncanonical_record invalid_length` 等原因统一对外报告为 `invalid_record`。 |
| 子进程 | `spawn_failed spawn_required worker_deadline worker_disconnected worker_failed worker_exit_failed worker_unavailable rule_failure_uncommitted`。未提交的工作进程故障由 Runtime 尝试从最近已提交快照替换工作进程，替换或回收失败见[关闭与资源回收](#关闭与资源回收)。若内部状态没有可用工作进程则报告 `worker_unavailable`。SQLite 提交结果不确定时不要替换或重试，关闭 Runtime 后重新打开并核对历史。子进程中的格式错误（例如 `oversized_response`）映射为 `incompatible_data`。 |
| 宿主核对 | `invalid_response invalid_position wrong_tip wrong_checkpoint checkpoint_offset_mismatch wrong_page unexpected_record truncated_journal`。不要交付未经确认的结果。 |
| 文件及事务 | `unsupported_journal config_mismatch inconsistent_tip journal_gap durability_unavailable journal_open journal_read commit_conflict commit_unconfirmed unexpected_journal_changes`。停止写入，重新打开并核对已提交位置。 |
| 检查点 | `invalid_anchor checkpoint_checksum_mismatch checkpoint_read invalid_replay_revision noncontiguous_audit bad_verified_tip verified_history_changed verified_read incomplete_audit changed_during_replay verified_commit fast_checkpoint_mismatch fast_checkpoint_read`。核实存储内容、规则版本与并发写入。 |
| 模块选择 | `missing_module ambiguous_module unsupported_capability unsupported_api invalid_identifier invalid_source`。检查入口名称、组、代际及唯一性。 |
| 工厂和记录 | `not_callable synchronous_required invalid_signature activation_failed expected_decoder expected_ruleset schema_mismatch invalid_records invalid_record record_name_conflict`。先完成装配，再创建 Runtime。 |
| 契约 | `missing_contract_hook unsupported_contract_hook invalid_contract wrong_contract top_level_validator_required invalid_contract_plugin`。检查标记、单一实现、声明与校验器。 |
| 桥接内部 | `expected_sdk_reading expected_sdk_update non_boolean_validation contract_rejected historical_contract_violation`。类型错误按故障处理，契约拒绝按拒绝处理。历史不符将中止核对。 |
| 事件命令 | `missing_plugin ambiguous_plugin invalid_plugin missing_hook invalid_signature synchronous_required missing_position plugin_failed`。检查读取位置和入口。失败时命令在标准错误中报告插件与位置，写者不撤销提交。 |

## 文件约束与限额来源

[limits.py](../blind_fate/limits.py) 定义公共数值上限和默认预算。`Source.run`、`scope`、`name` 各 1–128 个 Unicode 标量，不能全为空白。`kind` 只能取 `capture recording synthetic preview`。代数、序号、毫秒和位置均为 0 至 2^63−1 的整数，拒绝用布尔值代替。版本化检查点的重放标识至多 256 个字符，空串禁用加速。可选索引从上次位置起至少新增 256 条后随提交更新。

格式 2 使用 `application_id=0x42464146` 和 `user_version=2`。每个文件绑定一个配置。仅初始化无标识且无对象的空库。表为 `tip(id, config, n, snap)` 和 `log(n, body)`，按需启用 `anchor` 或 `verified_tip`。默认要求 `journal_mode=delete`、`synchronous=EXTRA`。使用 `BEGIN IMMEDIATE` 后执行 `UPDATE tip SET n=n+?,snap=? WHERE id=1 AND config=? AND n=?`，必须恰好更新一行。随后逐条写 log。任一步失败就回滚未提交事务。存储确认丢失时调用方仍须重开核对。只读查询不建立索引。

## 版本与发布规则

- 内核采用语义化版本。0.4.x 只做兼容新增。可选字段须带默认值。改签名、删字段、改变语义时开新接口代际，保留旧代际至少一个内核主版本并给出适配路径。持久字段增删或重排也须新文件格式，禁止静默迁移。
- 发行版本用于解析依赖，接口代际决定装配方式，schema 表示数据含义，revision 表示语义修订。桥接层以来源、schema、能力、入口名、规范化发行包名和语义修订确定数据身份。单纯升级发行版本不会换库。重放优化另按发行版本核验，无法证明版本时回到全量重放。
- 同名不同代际可以共存。当前 `query(..., api=2)` 和 `connect` 只装配 v2。未来代际仅作发现和拒绝测试，不能隐式降级。每个能力和名称只能有一个本代提供者，每个 schema 只能有一个契约。
- 只有变化的包升版。桥接接口改变才升次版本。下界取兼容测试中实际支持的最低版本，上界见[兼容表](compatibility.md)。只有经记录的紧急安全修复才允许临时精确约束，决定中须写日期和复审期限。新增正式包须在本文说明现有四包为何无法承担，以及删除该包会影响哪些使用者。
- 运行层的兼容新增可只发布 `blind-fate`。保持计算模块使用的 SDK v2、钩子插件使用的 hooks v1 和宿主使用的 Bridge 版本。Bridge 的内核下界取实际用到的接口的最低支持版本。独立存储扩展声明并验证自己使用的 Runtime/Store 范围。
- 发布前更新对应签名、本文和分包变更记录，确认所有者、许可证、干净工作区、CI 矩阵与带注释标签。构建物保存在发行页面，示例不发布。不要把测试库、历史发行物或环境放进仓库。

## 威胁模型与非目标

插件是受信的本地 Python 代码。装配能检查声明、同步签名、可导入名称和唯一性，不能证明任意程序无副作用。宿主隔离超时和崩溃，不隔离操作系统权限。看门狗检测到超时会请求终止工作进程，失效实例必须重建。请求时限针对工作进程交互，不给文件系统提交耗时设上界。检查点摘要用于发现意外损坏，无法抵御同时重写记录和摘要的写者。事件消费者需要按 `EventId` 或配置和位置去重。时钟检查只保证领取瞬间有效，外部设备的实际动作由调用者负责。

当前传输使用阻塞式 `send` 和 `recv`。阻塞调用的期限退出依赖操作系统成功终止工作进程并关闭其管道端点。如果 `kill` 失败且对端保持端点打开，进行中的调用可能在期限之后继续阻塞。因此，操作系统终止失败时，期限机制不能承诺调用在有限时间内返回。需要此类返回保证的部署应使用能够回收整个宿主进程的外部监督程序。

Journal 保留全部已提交记录，不提供前缀压缩、删除或留存策略。完整历史是当前恢复、分页读取和事件位置语义的基础。需要归档时由应用负责独立保存，不能把删过前缀的数据库当作可重放的完整内核日志。

## 贡献说明

使用同一提交的源码和[开发工具](../development-tools/README.md)。激活仓库外的虚拟环境，在仓库根目录执行 `python -m pip install -r development-tools/requirements-dev.txt`。先写失败测试并保存复现结果，设计决定在本文记录问题、选择、版本影响、回退和测试。执行 `python -B -X utf8 development-tools/verify.py .`。常规测试与压力测试依次运行，各有 600 秒超时保护。两组合计须与标准测试发现的用例逐项一致，每个用例只运行一次。测试进程须确认实际执行总数，零用例、跳过和预期失败均不能通过。

Ruff 和独立运行的 mypy 默认面向最低 Python 版本。`tools.verify` 以当前解释器的小版本运行严格类型检查，让每个 CI 任务都检查其实际执行的标准库分支。开发依赖采用 mypy 2.4.1 及以上的 2.x 版本，覆盖新版签名与注解接口。验证子进程启用断言，直接以优化模式启动的测试进程拒绝出具成功结果。

两组都须产生新的覆盖数据，合并后核心的行和分支覆盖率分别至少为 99%，运行层分别至少为 80%。被强制终止的进程可能来不及写覆盖文件。变异注入前先运行原始用例及额外定向用例。注入后须由断言捕获，导入失败或意外异常不计。

离线演练通过 `python -B -X utf8 development-tools/verify.py . compat_check` 使用当前环境的构建依赖和 Pluggy，执行入门代码、四种运行组合、插件手册源码及组合包验证。演练隔离宿主的 Python 和 pip 配置，比较已安装的两个命令行入口与相应模块的输出。临时生成同代补丁包，核对升级、回退和完整结果。该演练不代表未发布版本已经过实际兼容认证。

## 最小示例

在仓库外激活 Python 虚拟环境，从干净的源码副本运行 `python -m pip install .`。把下面的代码保存为仓库外的 `quickstart.py`，运行 `python quickstart.py`。

同一条输入先交给内存中的 `Session`，再交给使用临时 SQLite 存档的 `Runtime`。关闭并重开存档后，示例检查保存的结果是否与第一次计算一致。

### `quickstart.py`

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

预期输出为 `accepted 7 (7,)`。程序退出时会删除临时存档。实际应用请使用稳定路径并保留会话身份，从新的序号继续。工作进程需要可导入的函数与类，请把启动逻辑放在 `if __name__ == "__main__":` 之下。
