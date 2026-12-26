# Blind Fate 依赖图

由 tools/codegraph.py 生成。先读会话入口，再按职责定位。

## [blind_fate/__init__.py](../blind_fate/__init__.py)

通用、同步、无外部依赖的软件内核。

直接依赖 contracts、recovery、session、values


## [blind_fate/session.py](../blind_fate/session.py)

同一时刻只处理一次调用。忙时立即返回错误，处理完成后更新会话状态。

直接依赖 admission、contracts、recovery、transition、values

- [BusyError](../blind_fate/session.py#L29) · 29
- [ClosedError](../blind_fate/session.py#L33) · 33
- [_accepts](../blind_fate/session.py#L37) · 37
- [Session](../blind_fate/session.py#L51) · 51
- [Session.validate_plugins](../blind_fate/session.py#L53) · 53
- [Session.__init__](../blind_fate/session.py#L59) · 59
- [Session.recover](../blind_fate/session.py#L76) · 76
- [Session.resume](../blind_fate/session.py#L88) · 88
- [Session._exclusive](../blind_fate/session.py#L112) · 112
- [Session.accept](../blind_fate/session.py#L120) · 120
- [Session._snapshot](../blind_fate/session.py#L135) · 135
- [Session.snapshot](../blind_fate/session.py#L147) · 147
- [Session.close](../blind_fate/session.py#L151) · 151

## [blind_fate/recovery.py](../blind_fate/recovery.py)

按历史记录重建会话。记录缺失或重放结果不一致时终止恢复。

直接依赖 admission、contracts、transition、validation、values

- [DivergedError](../blind_fate/recovery.py#L23) · 23
- [restore_position](../blind_fate/recovery.py#L27) · 27
- [_validate_previous](../blind_fate/recovery.py#L54) · 54
- [_replay](../blind_fate/recovery.py#L70) · 70
- [rebuild](../blind_fate/recovery.py#L93) · 93

## [blind_fate/transition.py](../blind_fate/transition.py)

解释一次处理结果。在线和恢复共用同一条状态转换。

直接依赖 admission、contracts、limits、validation、values

- [Position](../blind_fate/transition.py#L28) · 28
- [read](../blind_fate/transition.py#L34) · 34
- [_validate](../blind_fate/transition.py#L54) · 54
- [_rule_error](../blind_fate/transition.py#L65) · 65
- [_skip](../blind_fate/transition.py#L71) · 71
- [apply](../blind_fate/transition.py#L77) · 77

## [blind_fate/validation.py](../blind_fate/validation.py)

检查单条回执的结构和结果。跨记录的顺序和业务规则由恢复过程核对。

直接依赖 admission、contracts、values

- [validate_record](../blind_fate/validation.py#L27) · 27
- [validate_decoded](../blind_fate/validation.py#L37) · 37
- [_header](../blind_fate/validation.py#L44) · 44
- [fault_status](../blind_fate/validation.py#L64) · 64
- [_outcome](../blind_fate/validation.py#L68) · 68
- [_denied](../blind_fate/validation.py#L99) · 99
- [validate_result](../blind_fate/validation.py#L110) · 110
- [matches_snapshot](../blind_fate/validation.py#L132) · 132

## [blind_fate/admission.py](../blind_fate/admission.py)

只检查输入头中的来源、时间和顺序，不调用插件。

直接依赖 contracts、values

- [Cursor](../blind_fate/admission.py#L10) · 10
- [Admission](../blind_fate/admission.py#L17) · 17
- [header](../blind_fate/admission.py#L24) · 24
- [admit](../blind_fate/admission.py#L34) · 34

## [blind_fate/contracts.py](../blind_fate/contracts.py)

只定义跨模块传输的值与接口。

直接依赖 limits、values

- [Source](../blind_fate/contracts.py#L15) · 15
- [Source.__post_init__](../blind_fate/contracts.py#L22) · 22
- [SessionConfig](../blind_fate/contracts.py#L32) · 32
- [SessionConfig.__post_init__](../blind_fate/contracts.py#L36) · 36
- [Sample](../blind_fate/contracts.py#L42) · 42
- [Gap](../blind_fate/contracts.py#L50) · 50
- [Gap.__post_init__](../blind_fate/contracts.py#L53) · 53
- [Header](../blind_fate/contracts.py#L59) · 59
- [Point](../blind_fate/contracts.py#L66) · 66
- [Observation](../blind_fate/contracts.py#L72) · 72
- [Decoded](../blind_fate/contracts.py#L79) · 79
- [Change](../blind_fate/contracts.py#L85) · 85
- [UnavailableError](../blind_fate/contracts.py#L91) · 91
- [FullReplay](../blind_fate/contracts.py#L95) · 95
- [Rules](../blind_fate/contracts.py#L101) · 101
- [Rules.initial](../blind_fate/contracts.py#L102) · 102
- [Rules.advance](../blind_fate/contracts.py#L103) · 103
- [Entry](../blind_fate/contracts.py#L109) · 109
- [EventId](../blind_fate/contracts.py#L118) · 118
- [Result](../blind_fate/contracts.py#L125) · 125
- [Result.messages](../blind_fate/contracts.py#L132) · 132
- [Snapshot](../blind_fate/contracts.py#L143) · 143

## [blind_fate/values.py](../blind_fate/values.py)

限量且不可变的进程内传输值。拒绝携带句柄或原始图像。

直接依赖 limits

- [InvalidError](../blind_fate/values.py#L21) · 21
- [natural](../blind_fate/values.py#L25) · 25
- [code](../blind_fate/values.py#L29) · 29
- [valid_text](../blind_fate/values.py#L33) · 33
- [check_notes](../blind_fate/values.py#L42) · 42
- [record_fields](../blind_fate/values.py#L47) · 47
- [_names](../blind_fate/values.py#L71) · 71
- [_scalar](../blind_fate/values.py#L78) · 78
- [_reserve](../blind_fate/values.py#L94) · 94
- [_visit](../blind_fate/values.py#L100) · 100
- [immutable](../blind_fate/values.py#L124) · 124
- [validate_change](../blind_fate/values.py#L130) · 130
- [identical](../blind_fate/values.py#L141) · 141

## [blind_fate/limits.py](../blind_fate/limits.py)

Inclusive value, transport, paging and timeout limits for this API generation.

直接依赖 无


# 可选运行层

## [blind_fate/runtime/__init__.py](../blind_fate/runtime/__init__.py)

可选运行层负责隔离插件进程和持久化处理结果。

直接依赖 codec、contracts、engine、journal、latest

- [__getattr__](../blind_fate/runtime/__init__.py#L52) · 52
- [__dir__](../blind_fate/runtime/__init__.py#L69) · 69

## [blind_fate/runtime/codec.py](../blind_fate/runtime/codec.py)

显式类型表。只解析 JSON，禁止从日志导入模块或构造未注册的类。

直接依赖 contracts

- [_layout](../blind_fate/runtime/codec.py#L49) · 49
- [_custom_layout](../blind_fate/runtime/codec.py#L67) · 67
- [_decimal](../blind_fate/runtime/codec.py#L75) · 75
- [Codec](../blind_fate/runtime/codec.py#L82) · 82
- [Codec.__init__](../blind_fate/runtime/codec.py#L83) · 83
- [Codec._pack](../blind_fate/runtime/codec.py#L94) · 94
- [Codec._unpack](../blind_fate/runtime/codec.py#L109) · 109
- [Codec.encode](../blind_fate/runtime/codec.py#L128) · 128
- [Codec.decode](../blind_fate/runtime/codec.py#L139) · 139
- [Record](../blind_fate/runtime/codec.py#L152) · 152
- [_record_name](../blind_fate/runtime/codec.py#L159) · 159
- [ReaderCodec](../blind_fate/runtime/codec.py#L166) · 166
- [ReaderCodec.__init__](../blind_fate/runtime/codec.py#L169) · 169
- [ReaderCodec._unpack](../blind_fate/runtime/codec.py#L172) · 172
- [ReaderCodec._pack](../blind_fate/runtime/codec.py#L179) · 179

## [blind_fate/runtime/contracts.py](../blind_fate/runtime/contracts.py)

可选运行层的公共契约。注册项和选项都没有全局状态。

直接依赖 无

- [VersionedRules](../blind_fate/runtime/contracts.py#L27) · 27
- [HostError](../blind_fate/runtime/contracts.py#L34) · 34
- [WorkerLostError](../blind_fate/runtime/contracts.py#L38) · 38
- [DeadlineError](../blind_fate/runtime/contracts.py#L42) · 42
- [StorageError](../blind_fate/runtime/contracts.py#L46) · 46
- [StaleWriterError](../blind_fate/runtime/contracts.py#L50) · 50
- [FormatError](../blind_fate/runtime/contracts.py#L54) · 54
- [check_commit](../blind_fate/runtime/contracts.py#L58) · 58
- [Plugin](../blind_fate/runtime/contracts.py#L70) · 70
- [Limits](../blind_fate/runtime/contracts.py#L78) · 78
- [Limits.__post_init__](../blind_fate/runtime/contracts.py#L82) · 82
- [Stats](../blind_fate/runtime/contracts.py#L90) · 90
- [Store](../blind_fate/runtime/contracts.py#L104) · 104
- [Store.checkpoint](../blind_fate/runtime/contracts.py#L105) · 105
- [Store.rows](../blind_fate/runtime/contracts.py#L106) · 106
- [Store.commit](../blind_fate/runtime/contracts.py#L107) · 107
- [Store.close](../blind_fate/runtime/contracts.py#L108) · 108
- [BatchStore](../blind_fate/runtime/contracts.py#L112) · 112
- [BatchStore.commit_many](../blind_fate/runtime/contracts.py#L113) · 113
- [CheckpointStore](../blind_fate/runtime/contracts.py#L117) · 117
- [CheckpointStore.load_checkpoint](../blind_fate/runtime/contracts.py#L118) · 118
- [VerifiedStore](../blind_fate/runtime/contracts.py#L122) · 122
- [VerifiedStore.bind](../blind_fate/runtime/contracts.py#L125) · 125
- [VerifiedStore.confirm](../blind_fate/runtime/contracts.py#L126) · 126
- [Response](../blind_fate/runtime/contracts.py#L130) · 130

## [blind_fate/runtime/deadline.py](../blind_fate/runtime/deadline.py)

一个工作进程配一个监视线程，所有请求共用。在期限内完成才允许提交。

直接依赖 contracts

- [Watchdog](../blind_fate/runtime/deadline.py#L11) · 11
- [Watchdog.__init__](../blind_fate/runtime/deadline.py#L14) · 14
- [Watchdog._watch](../blind_fate/runtime/deadline.py#L23) · 23
- [Watchdog.guard](../blind_fate/runtime/deadline.py#L39) · 39
- [Watchdog.close](../blind_fate/runtime/deadline.py#L58) · 58

## [blind_fate/runtime/engine.py](../blind_fate/runtime/engine.py)

运行插件进程，提交成功后返回处理结果。

直接依赖 codec、contracts、history、journal、worker

- [_check_item](../blind_fate/runtime/engine.py#L60) · 60
- [Runtime](../blind_fate/runtime/engine.py#L71) · 71
- [Runtime.__init__](../blind_fate/runtime/engine.py#L74) · 74
- [Runtime._boot](../blind_fate/runtime/engine.py#L109) · 109
- [Runtime._replay_mode](../blind_fate/runtime/engine.py#L139) · 139
- [Runtime._active_worker](../blind_fate/runtime/engine.py#L150) · 150
- [Runtime._replace_worker](../blind_fate/runtime/engine.py#L156) · 156
- [Runtime._base_checkpoint](../blind_fate/runtime/engine.py#L168) · 168
- [Runtime._validate_checkpoint](../blind_fate/runtime/engine.py#L173) · 173
- [Runtime._load_checkpoint](../blind_fate/runtime/engine.py#L182) · 182
- [Runtime.__enter__](../blind_fate/runtime/engine.py#L191) · 191
- [Runtime.__exit__](../blind_fate/runtime/engine.py#L194) · 194
- [Runtime._exclusive](../blind_fate/runtime/engine.py#L200) · 200
- [Runtime._stop](../blind_fate/runtime/engine.py#L208) · 208
- [Runtime.close](../blind_fate/runtime/engine.py#L219) · 219
- [Runtime.snapshot](../blind_fate/runtime/engine.py#L223) · 223
- [Runtime.stats](../blind_fate/runtime/engine.py#L228) · 228
- [Runtime._candidate](../blind_fate/runtime/engine.py#L244) · 244
- [Runtime.accept](../blind_fate/runtime/engine.py#L256) · 256
- [Runtime._prepare](../blind_fate/runtime/engine.py#L260) · 260
- [Runtime._check_batch](../blind_fate/runtime/engine.py#L278) · 278
- [Runtime.accept_many](../blind_fate/runtime/engine.py#L290) · 290
- [Runtime._commit](../blind_fate/runtime/engine.py#L331) · 331
- [Runtime.history](../blind_fate/runtime/engine.py#L339) · 339
- [Runtime._page](../blind_fate/runtime/engine.py#L355) · 355

## [blind_fate/runtime/history.py](../blind_fate/runtime/history.py)

读完记录或提前退出时关闭迭代器。

直接依赖 codec、contracts

- [decode_result](../blind_fate/runtime/history.py#L15) · 15
- [_checked_rows](../blind_fate/runtime/history.py#L33) · 33
- [read_rows](../blind_fate/runtime/history.py#L46) · 46

## [blind_fate/runtime/journal.py](../blind_fate/runtime/journal.py)

每个文件对应一份会话配置。记录位置、快照和处理结果在同一个事务内提交。

直接依赖 contracts

- [_transaction](../blind_fate/runtime/journal.py#L16) · 16
- [_write_index](../blind_fate/runtime/journal.py#L26) · 26
- [_prepare](../blind_fate/runtime/journal.py#L34) · 34
- [Journal](../blind_fate/runtime/journal.py#L59) · 59
- [Journal.__init__](../blind_fate/runtime/journal.py#L60) · 60
- [Journal.checkpoint](../blind_fate/runtime/journal.py#L72) · 72
- [Journal.rows](../blind_fate/runtime/journal.py#L91) · 91
- [Journal._iter_rows](../blind_fate/runtime/journal.py#L94) · 94
- [Journal.commit](../blind_fate/runtime/journal.py#L110) · 110
- [Journal.commit_many](../blind_fate/runtime/journal.py#L113) · 113
- [Journal._after_append](../blind_fate/runtime/journal.py#L133) · 133
- [Journal.close](../blind_fate/runtime/journal.py#L136) · 136
- [CheckpointJournal](../blind_fate/runtime/journal.py#L140) · 140
- [CheckpointJournal.__init__](../blind_fate/runtime/journal.py#L143) · 143
- [CheckpointJournal._fold](../blind_fate/runtime/journal.py#L148) · 148
- [CheckpointJournal.load_checkpoint](../blind_fate/runtime/journal.py#L154) · 154
- [CheckpointJournal._after_append](../blind_fate/runtime/journal.py#L172) · 172
- [VerifiedJournal](../blind_fate/runtime/journal.py#L187) · 187
- [VerifiedJournal.__init__](../blind_fate/runtime/journal.py#L190) · 190
- [VerifiedJournal.bind](../blind_fate/runtime/journal.py#L198) · 198
- [VerifiedJournal._absorb](../blind_fate/runtime/journal.py#L203) · 203
- [VerifiedJournal._seal](../blind_fate/runtime/journal.py#L209) · 209
- [VerifiedJournal.load_checkpoint](../blind_fate/runtime/journal.py#L212) · 212
- [VerifiedJournal.rows](../blind_fate/runtime/journal.py#L237) · 237
- [VerifiedJournal.confirm](../blind_fate/runtime/journal.py#L244) · 244
- [VerifiedJournal._write](../blind_fate/runtime/journal.py#L259) · 259
- [VerifiedJournal.commit_many](../blind_fate/runtime/journal.py#L270) · 270
- [VerifiedJournal._after_append](../blind_fate/runtime/journal.py#L283) · 283

## [blind_fate/runtime/latest.py](../blind_fate/runtime/latest.py)

每个会话只保留最新的实时快照。需要逐条处理的事件请使用 Session。

直接依赖 无

- [Token](../blind_fate/runtime/latest.py#L13) · 13
- [Latest](../blind_fate/runtime/latest.py#L21) · 21
- [Latest.__init__](../blind_fate/runtime/latest.py#L22) · 22
- [Latest._time](../blind_fate/runtime/latest.py#L35) · 35
- [Latest._clear](../blind_fate/runtime/latest.py#L49) · 49
- [Latest.offer](../blind_fate/runtime/latest.py#L53) · 53
- [Latest._validate](../blind_fate/runtime/latest.py#L79) · 79
- [Latest.take](../blind_fate/runtime/latest.py#L91) · 91
- [Latest.claim](../blind_fate/runtime/latest.py#L101) · 101
- [Latest.invalidate](../blind_fate/runtime/latest.py#L109) · 109
- [Latest.close](../blind_fate/runtime/latest.py#L113) · 113

## [blind_fate/runtime/reader.py](../blind_fate/runtime/reader.py)

独立进程只读查询 SQLite 中已提交的结果。返回前释放所有数据库资源。

直接依赖 codec、contracts、history

- [_fields](../blind_fate/runtime/reader.py#L17) · 17
- [_query](../blind_fate/runtime/reader.py#L24) · 24
- [_read](../blind_fate/runtime/reader.py#L43) · 43
- [_read_page](../blind_fate/runtime/reader.py#L52) · 52
- [Reader](../blind_fate/runtime/reader.py#L95) · 95
- [Reader.__init__](../blind_fate/runtime/reader.py#L98) · 98
- [Reader.config](../blind_fate/runtime/reader.py#L105) · 105
- [Reader.offset](../blind_fate/runtime/reader.py#L109) · 109
- [Reader._get](../blind_fate/runtime/reader.py#L113) · 113
- [Reader.read](../blind_fate/runtime/reader.py#L122) · 122
- [Reader.read_many](../blind_fate/runtime/reader.py#L127) · 127

## [blind_fate/runtime/worker.py](../blind_fate/runtime/worker.py)

一次启动对应唯一子进程和管道。仅父进程读写数据库。

直接依赖 codec、contracts、deadline

- [Port](../blind_fate/runtime/worker.py#L18) · 18
- [Port.fileno](../blind_fate/runtime/worker.py#L19) · 19
- [Port.recv_bytes](../blind_fate/runtime/worker.py#L20) · 20
- [Port.send_bytes](../blind_fate/runtime/worker.py#L21) · 21
- [Port.recv](../blind_fate/runtime/worker.py#L22) · 22
- [Port.close](../blind_fate/runtime/worker.py#L23) · 23
- [_WindowsPipe](../blind_fate/runtime/worker.py#L26) · 26
- [_WindowsPipe.__init__](../blind_fate/runtime/worker.py#L29) · 29
- [_WindowsPipe.__reduce__](../blind_fate/runtime/worker.py#L32) · 32
- [_wire_rows](../blind_fate/runtime/worker.py#L39) · 39
- [_results](../blind_fate/runtime/worker.py#L44) · 44
- [_ReplayRules](../blind_fate/runtime/worker.py#L51) · 51
- [_ReplayRules.__init__](../blind_fate/runtime/worker.py#L54) · 54
- [_start](../blind_fate/runtime/worker.py#L59) · 59
- [_stop_if_orphaned](../blind_fate/runtime/worker.py#L85) · 85
- [_evaluate](../blind_fate/runtime/worker.py#L92) · 92
- [_run](../blind_fate/runtime/worker.py#L101) · 101
- [serve](../blind_fate/runtime/worker.py#L109) · 109
- [_reply](../blind_fate/runtime/worker.py#L122) · 122
- [Worker](../blind_fate/runtime/worker.py#L131) · 131
- [Worker.__init__](../blind_fate/runtime/worker.py#L132) · 132
- [Worker.boot](../blind_fate/runtime/worker.py#L148) · 148
- [Worker.evaluate](../blind_fate/runtime/worker.py#L161) · 161
- [Worker.close](../blind_fate/runtime/worker.py#L166) · 166


# SDK 和插件

## [sdk/bridge/blind_fate_bridge/__init__.py](../sdk/bridge/blind_fate_bridge/__init__.py)

Host-side API. Modules depend only on blind_fate_sdk.v2.

直接依赖 .assembly、.catalog、typing

- [__getattr__](../sdk/bridge/blind_fate_bridge/__init__.py#L13) · 13
- [__dir__](../sdk/bridge/blind_fate_bridge/__init__.py#L22) · 22

## [sdk/bridge/blind_fate_bridge/adapter.py](../sdk/bridge/blind_fate_bridge/adapter.py)

Translation only. SessionConfig ownership, time, persistence and admission stay in the host.

直接依赖 .contracts、blind_fate、blind_fate.runtime.VersionedRules、blind_fate_hooks.v1、blind_fate_sdk.v2、dataclasses、typing

- [to_sdk](../sdk/bridge/blind_fate_bridge/adapter.py#L15) · 15
- [observe](../sdk/bridge/blind_fate_bridge/adapter.py#L19) · 19
- [Read](../sdk/bridge/blind_fate_bridge/adapter.py#L25) · 25
- [Read.__call__](../sdk/bridge/blind_fate_bridge/adapter.py#L29) · 29
- [Apply](../sdk/bridge/blind_fate_bridge/adapter.py#L43) · 43
- [Apply.initial](../sdk/bridge/blind_fate_bridge/adapter.py#L48) · 48
- [Apply.advance](../sdk/bridge/blind_fate_bridge/adapter.py#L51) · 51

## [sdk/bridge/blind_fate_bridge/assembly.py](../sdk/bridge/blind_fate_bridge/assembly.py)

Build the runtime plugin and identify its history independently of package versions.

直接依赖 .adapter、.catalog、.contracts、blind_fate、blind_fate.runtime.Plugin、blind_fate.validation.validate_record、blind_fate_sdk.v2、hashlib、importlib.metadata、json、typing

- [_records](../sdk/bridge/blind_fate_bridge/assembly.py#L29) · 29
- [_key](../sdk/bridge/blind_fate_bridge/assembly.py#L47) · 47
- [_compose](../sdk/bridge/blind_fate_bridge/assembly.py#L51) · 51
- [_revision](../sdk/bridge/blind_fate_bridge/assembly.py#L76) · 76
- [connect](../sdk/bridge/blind_fate_bridge/assembly.py#L99) · 99

## [sdk/bridge/blind_fate_bridge/catalog.py](../sdk/bridge/blind_fate_bridge/catalog.py)

Inspect package metadata without importing modules. Activate only a named provider.

直接依赖 dataclasses、importlib.metadata、inspect、logging、operator、os.path、re、sys

- [ModuleError](../sdk/bridge/blind_fate_bridge/catalog.py#L15) · 15
- [ModuleError.__init__](../sdk/bridge/blind_fate_bridge/catalog.py#L18) · 18
- [identifier](../sdk/bridge/blind_fate_bridge/catalog.py#L23) · 23
- [synchronous](../sdk/bridge/blind_fate_bridge/catalog.py#L29) · 29
- [top_level](../sdk/bridge/blind_fate_bridge/catalog.py#L43) · 43
- [Provider](../sdk/bridge/blind_fate_bridge/catalog.py#L58) · 58
- [build](../sdk/bridge/blind_fate_bridge/catalog.py#L67) · 67
- [normalize](../sdk/bridge/blind_fate_bridge/catalog.py#L79) · 79
- [_entries](../sdk/bridge/blind_fate_bridge/catalog.py#L83) · 83
- [entries](../sdk/bridge/blind_fate_bridge/catalog.py#L96) · 96
- [providers](../sdk/bridge/blind_fate_bridge/catalog.py#L105) · 105
- [query](../sdk/bridge/blind_fate_bridge/catalog.py#L114) · 114
- [select](../sdk/bridge/blind_fate_bridge/catalog.py#L119) · 119

## [sdk/bridge/blind_fate_bridge/cli.py](../sdk/bridge/blind_fate_bridge/cli.py)

List installed modules or check an explicitly chosen pair without touching storage.

直接依赖 .assembly、.catalog、argparse、blind_fate

- [_list](../sdk/bridge/blind_fate_bridge/cli.py#L10) · 10
- [main](../sdk/bridge/blind_fate_bridge/cli.py#L16) · 16

## [sdk/bridge/blind_fate_bridge/contracts.py](../sdk/bridge/blind_fate_bridge/contracts.py)

Explicit, local Pluggy registration. No global plugin scanning or hook invocation per frame.

直接依赖 .catalog、.registration、blind_fate_hooks.v1、inspect、pluggy、typing

- [_resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L13) · 13
- [resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L35) · 35
- [valid](../sdk/bridge/blind_fate_bridge/contracts.py#L46) · 46

## [sdk/bridge/blind_fate_bridge/events.py](../sdk/bridge/blind_fate_bridge/events.py)

Run one explicitly selected Pluggy plugin per process, outside the writer.

直接依赖 .catalog、.registration、argparse、blind_fate、blind_fate.runtime.HostError、blind_fate.runtime.reader.Reader、blind_fate_hooks.events、inspect、operator、pathlib、pluggy、sys、time

- [_validate](../sdk/bridge/blind_fate_bridge/events.py#L23) · 23
- [load](../sdk/bridge/blind_fate_bridge/events.py#L32) · 32
- [_check_return](../sdk/bridge/blind_fate_bridge/events.py#L47) · 47
- [_notify](../sdk/bridge/blind_fate_bridge/events.py#L55) · 55
- [_deliver](../sdk/bridge/blind_fate_bridge/events.py#L64) · 64
- [run](../sdk/bridge/blind_fate_bridge/events.py#L76) · 76
- [_list](../sdk/bridge/blind_fate_bridge/events.py#L104) · 104
- [main](../sdk/bridge/blind_fate_bridge/events.py#L111) · 111

## [sdk/bridge/blind_fate_bridge/registration.py](../sdk/bridge/blind_fate_bridge/registration.py)

Each selected entry point has its own Pluggy manager.

直接依赖 .catalog、importlib.metadata、pluggy

- [select](../sdk/bridge/blind_fate_bridge/registration.py#L10) · 10
- [load](../sdk/bridge/blind_fate_bridge/registration.py#L20) · 20

## [sdk/hooks/blind_fate_hooks/__init__.py](../sdk/hooks/blind_fate_hooks/__init__.py)

Contract providers use blind_fate_hooks.v1. This package has no host dependencies.

直接依赖 无


## [sdk/hooks/blind_fate_hooks/events.py](../sdk/hooks/blind_fate_hooks/events.py)

Pluggy hooks for reading committed results outside the application.

直接依赖 pluggy

- [Specification](../sdk/hooks/blind_fate_hooks/events.py#L11) · 11
- [Specification.after_commit](../sdk/hooks/blind_fate_hooks/events.py#L13) · 13

## [sdk/hooks/blind_fate_hooks/v1.py](../sdk/hooks/blind_fate_hooks/v1.py)

One contract provider per schema. Validators must be pure, deterministic and spawnable.

直接依赖 collections.abc、dataclasses、pluggy

- [Contract](../sdk/hooks/blind_fate_hooks/v1.py#L15) · 15
- [Specification](../sdk/hooks/blind_fate_hooks/v1.py#L20) · 20
- [Specification.get_contract](../sdk/hooks/blind_fate_hooks/v1.py#L22) · 22

## [sdk/blind_fate_sdk/__init__.py](../sdk/blind_fate_sdk/__init__.py)

Explicitly import the supported interface generation, e.g. from blind_fate_sdk.v2.

直接依赖 无


## [sdk/blind_fate_sdk/v2.py](../sdk/blind_fate_sdk/v2.py)

Stable contracts for independent synchronous decoder and rule distributions.

直接依赖 collections.abc、dataclasses、typing

- [RejectError](../sdk/blind_fate_sdk/v2.py#L24) · 24
- [Source](../sdk/blind_fate_sdk/v2.py#L29) · 29
- [Frame](../sdk/blind_fate_sdk/v2.py#L38) · 38
- [Reading](../sdk/blind_fate_sdk/v2.py#L46) · 46
- [Observation](../sdk/blind_fate_sdk/v2.py#L52) · 52
- [Update](../sdk/blind_fate_sdk/v2.py#L60) · 60
- [Rules](../sdk/blind_fate_sdk/v2.py#L66) · 66
- [Rules.initial](../sdk/blind_fate_sdk/v2.py#L67) · 67
- [Rules.advance](../sdk/blind_fate_sdk/v2.py#L68) · 68
- [Decoder](../sdk/blind_fate_sdk/v2.py#L74) · 74
- [Ruleset](../sdk/blind_fate_sdk/v2.py#L82) · 82
