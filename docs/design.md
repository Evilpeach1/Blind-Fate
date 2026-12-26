# Blind Fate 接口约定

## 输入和结果

- `Source` 区分运行实例、作用范围、来源版本、名称和类型。来源重连并重置序号时更换 `generation`。`SessionConfig` 确定来源和业务规则版本。
- `Session.accept` 和 `Runtime.accept` 只接收类型为 `Sample` 或 `Gap` 的对象。传入其他对象或 `Sample.source` 类型错误时抛出 `Invalid("invalid_input")`。此时序号和 `offset` 保持不变，前后两次有效观察仍可视为连续。只有显式提交 `Gap` 才会返回 `gap`。已有的 `Gap("invalid_input")` 记录仍可重放。
- `Sample.sequence` 和 `Sample.sampled_ms` 是非负 63 位整数。序号严格递增，采样时间以毫秒为单位，允许相等。合法新序号会在检查时间之前被占用。`Gap` 表示中断。
- 应用持有原始输入，直到处理完成。内核不自动保存截图。解码器只读当前输入，返回 `Decoded`，未知值使用 `None`。规则只接收不可变数据，不能读取时钟、调用设备或写入外部系统。
- `Result` 包含状态、原因、更新后的数据和事件。中断、拒绝、失败、预览和跳号都会打断连续观察。相邻观察是否可用由内核决定。
- `Busy` 表示本次调用未处理输入。调用方负责保持顺序。存储失败时先重新打开数据库核对已提交位置，避免重复执行外部操作。历史重放不会再次解码原始输入或再次发布事件。
- `Latest` 只适用于允许覆盖的实时快照。`until_ns` 表示截止时间，单位为纳秒，必须使用同一个单调时钟。来源匹配时，`offer` 先占用新序号，再校验时间、内容和期限。校验失败时保留上一帧及其令牌，再次使用该序号会返回 `old`。如果新帧通过校验但已过期，`offer` 会清除上一帧、撤销旧令牌并返回 `expired`。单调时钟异常会清空并关闭通道。取出帧后，用 `claim` 确认结果仍有效。每个令牌只能成功使用一次。

## Limits

以下上限均包含边界值。1 MiB = 1,048,576 字节。

| 项目 | 限额与计数方式 |
| --- | --- |
| [解码结果、状态和事件](../blind_fate/values.py) | 分别计算 `Decoded.value`、`Change.state` 和整个 `Change.events` 元组的节点数和深度。每项最多 4096 个节点，最大深度为 16。根节点计入总数，深度为 0。同一对象出现多次时，每次都计数。 |
| 标量 | 允许 `None`、`bool`、长度最多 1024 个字符的 `str`、绝对值最多 128 位二进制的 `int`。字符串和来源名称须能按 UTF-8 严格编码。仅允许有限 `Decimal`，系数最多 64 位十进制数字，`adjusted()` 在 −128 到 128 之间。 |
| 容器与记录 | 仅支持元组和直接继承 `object` 的冻结数据类，后者的 `slots` 必须与字段一致。持久化时还须注册自定义记录类型。 |
| 原因码 | `Decoded.notes` 和 `Result.notes` 都必须是元组，各自最多 64 条。每条须完整匹配 `[a-z][a-z0-9._-]{0,63}`。序号不连续时，内核会在结果中加入 `sequence_gap`，因此规则最多可以返回 63 条原因码。 |
| [单条输入](../blind_fate/transition.py) | `Sample.content` 为 1 字节至 64 MiB 的 `bytes`。进入解码前的载荷检查失败产生 `rejected / invalid_payload`。运行层对非 `bytes` 或超过 64 MiB 的输入提前抛出 `Invalid("invalid_transport_payload")`。 |
| [批次](../blind_fate/runtime/engine.py) | `accept_many` 接收含 1–32 条输入的元组。原始载荷合计最多 64 MiB，编码后的 `Result` 合计另限 64 MiB。多条提交需要 `BatchStore`。 |
| [进程间通信](../blind_fate/runtime/worker.py) | 工作进程每次返回的回执、快照和表示回执长度的 4 个字节，合计最多 64 MiB。计算整批回执的总大小时，只统计编码后的回执。 |
| [超时时间](../blind_fate/runtime/contracts.py) | 工作进程处理每条输入的时限由 `Limits.request_ms` 指定，默认 2000 ms（2 秒）。启动和重放的时限由 `startup_ms` 指定，默认 15000 ms（15 秒）。两者均须为 1–600000 的整数。 |
| 历史记录分页 | `history(after=0, limit=100)` 从 `after` 的下一条开始，`limit` 范围为 1–1000。每页回执编码后合计最多 64 MiB。实际返回的条数可能少于请求条数。读取下一页时，将最后一条记录的 `entry.offset` 作为 `after` 传入。 |

### 超限与失败处理

| 情况 | 调用结果 | 后续处理 |
| --- | --- | --- |
| 批次长度或输入总量超限 | `Invalid("invalid_batch")` 或 `Invalid("batch_input_too_large")` | 尚未交给工作进程，原实例可继续使用。 |
| 整批回执编码后超过 64 MiB | `Invalid("batch_receipt_too_large")` | 工作进程已处理部分或全部输入，但数据库没有提交这一批记录。当前实例已关闭。必须重新打开 `Runtime`，核对上次提交位置，再减少每批的输入条数并重试。 |
| 规则的 `advance` 抛出普通异常，或返回非法变更（包括跳号时给出 64 条原因码） | `Session` 返回 `failed`，原因分别为 `rule_failed` 或 `invalid_transition`，保留旧状态且无事件。 | `Session` 消耗本次输入并打断连续观察。`Runtime` 则抛出 `WorkerLost("rule_failure_uncommitted")`，整批未提交，实例关闭。修复规则后重新打开。 |
| 工作进程超时 | `Deadline` | 工作进程失效，重新打开 `Runtime`。 |

规则主动抛出 `Invalid` 表示拒绝，产生 `rejected / rule_rejected`。解码器的普通异常产生 `failed / decoder_failed`，运行层可提交该回执。规则暂时无法执行时可抛出 `Unavailable`。同步会话会传递异常，不消耗输入。重放过程中也会传递该异常。使用 `Runtime` 时，工作进程会退出，调用方收到 `WorkerLost`。可在依赖恢复后重新打开数据库。

### 校验边界

`Codec` 和 `immutable` 会检查记录结构和支持的值类型，但不会根据 Python 类型注解逐个检查字段。例如，声明为 `int` 的字段仍可能接受 `True`。如果某个字段只允许整数，插件应显式检查 `type(value) is int`。重放时，内核会区分 `True`、`1` 和 `Decimal("1")`。

## 文件和插件

SQLite 文件格式 2 的记录类型标识与字段名即接口约定：内置类型标识为 `blind_fate.<类名>`（`Source`、`SessionConfig`、`Point`、`Header`、`Gap`、`Observation`、`Decoded`、`Entry`、`EventId`、`Result`、`Snapshot`），自定义记录为 `record.<类名>`；JSON 键名等于 Python 字段名，顺序为 dataclass 声明顺序，没有别名映射层。字段规范的唯一来源是 [编码器](../blind_fate/runtime/codec.py) 的 `_FIELDS` 表；字段名或顺序变化必须升级文件格式（新 `user_version`）；没有旧格式读取路径。

`Decimal` 使用科学计数法时，编码器固定用大写 `E`，不受调用方 `decimal` 显示设置影响。字符串中的 Unicode 代理码位会被拒绝，正常的中文和表情符号可以照常使用。

SQLite 在同一事务中更新一次快照并逐条写入回执。提交前会核对写入的行数。触发器跳过写入或额外改动数据时，运行层会回滚并抛出 `StorageError`。不要在内核管理的表上添加会写入数据的触发器。

插件必须来自可信来源。只有宿主进程持有运行层的写连接。解码和规则在工作进程内运行。内核不导入 Pluggy、插件加载器、界面、游戏或设备代码。

### 插件与已提交的结果

新增的 [Pluggy 插件](plugins.md) 使用独立的注册组 `blind_fate.events.v1`。插件的安装信息不参与 `SessionConfig` 的生成。原有的解码器、规则和校验器仍按各自的注册组解析。查询时逐个读取发行包的元数据，不导入插件。元数据解析失败时会记录警告并跳过该包。同组同名的候选项存在歧义时拒绝加载。

`blind_fate.runtime.reader.Reader(path)` 只读 SQLite 格式 2。每次读取都核对文件格式、会话标识和记录位置。在同一个只读事务中读取已提交的位置与对应记录，关闭连接后才进行解码和回调。`Reader` 与 `Runtime.history` 共用回执校验。读取结果不重新执行规则，也不核验整段历史。需要确认状态能否重建时，仍由原程序打开 `Runtime` 执行恢复。

只有显式运行插件才会调用 `after_commit(result)`。回调在独立命令的进程中执行。回调返回值不参与提交，回调失败不会撤销原程序已经提交的结果。新插件不接收原始载荷、数据库连接或运行中的会话。

### 检查点与重放

自定义存储的 `checkpoint()` 和 `load_checkpoint()` 应返回整数位置与对应快照。位置为 0 时快照必须为 `None`。尚无有效采样时间时，状态必须与初始状态一致。`rows(after, through)` 应按顺序返回从 `after + 1` 到 `through` 的全部记录。缺失、多余、空白或顺序错误的记录都会导致 `FormatError`。分页读取达到大小限制时，调用方可从上次返回的最后一条记录之后继续读取。

- 自定义存储可实现 `blind_fate.runtime.CheckpointStore`。仅当存储已核验历史和检查点时，`load_checkpoint(through)` 才应返回可恢复的位置与快照，否则返回 `(0, None)`。`FullReplay` 规则跳过普通检查点。
- `VerifiedStore` 继承 `CheckpointStore`。配合非空版本的 `VersionedRules` 时，运行层先调用 `bind(revision)`，再加载检查点、重放剩余记录，确认最终快照与持久化位置一致后才调用 `confirm(count, head)`。存储必须按规则版本核验历史，禁止跨版本复用未经核验的检查点。未绑定版本时全量重放。
- [桥接层](../sdk/bridge/blind_fate_bridge/assembly.py)无法唯一确定校验器所属发行包或缺少所需发行包的版本信息时，`_revision()` 返回空字符串。此时即使用 `VerifiedJournal` 也会在每次启动时全量重放，不单独发出警告。

## 维护

采用 Python 通行命名和明确的单位。核心函数长度上限 55 行，圈复杂度上限 9。内核、运行层和 SDK 检查函数内的函数或类定义、直接嵌套的条件分支和多层循环。允许循环内的提前返回，以及管理锁和资源的上下文。检查接口变化时逐项审查[签名](../tools/api/)，保留旧数据回归测试。更新依赖图运行 `python -B tools/codegraph.py`，提交前运行 `python -B -m tools.verify`。
