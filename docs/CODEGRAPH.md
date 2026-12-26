# Blind Fate 依赖图

由 tools/codegraph.py 生成。先读会话入口，再按职责定位。

## [blind_fate/__init__.py](../blind_fate/__init__.py)

通用、同步、无外部依赖的软件内核。

直接依赖 contracts、recovery、session、values


## [blind_fate/session.py](../blind_fate/session.py)

同一时刻只处理一次调用。忙时立即返回错误，处理完成后更新会话状态。

直接依赖 admission、contracts、recovery、transition、values

- [Busy](../blind_fate/session.py#L29) · 29
- [Closed](../blind_fate/session.py#L33) · 33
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

- [Diverged](../blind_fate/recovery.py#L23) · 23
- [restore_position](../blind_fate/recovery.py#L27) · 27
- [_validate_previous](../blind_fate/recovery.py#L54) · 54
- [_replay](../blind_fate/recovery.py#L70) · 70
- [rebuild](../blind_fate/recovery.py#L93) · 93

## [blind_fate/transition.py](../blind_fate/transition.py)

解释一次处理结果。在线和恢复共用同一条状态转换。

直接依赖 admission、contracts、validation、values

- [Position](../blind_fate/transition.py#L29) · 29
- [read](../blind_fate/transition.py#L35) · 35
- [_validate](../blind_fate/transition.py#L55) · 55
- [_rule_error](../blind_fate/transition.py#L67) · 67
- [_skip](../blind_fate/transition.py#L73) · 73
- [apply](../blind_fate/transition.py#L79) · 79

## [blind_fate/validation.py](../blind_fate/validation.py)

检查单条回执的结构和结果。跨记录的顺序和业务规则由恢复过程核对。

直接依赖 admission、contracts、values

- [validate_record](../blind_fate/validation.py#L13) · 13
- [validate_decoded](../blind_fate/validation.py#L23) · 23
- [_header](../blind_fate/validation.py#L30) · 30
- [fault_status](../blind_fate/validation.py#L50) · 50
- [_outcome](../blind_fate/validation.py#L54) · 54
- [_denied](../blind_fate/validation.py#L85) · 85
- [validate_result](../blind_fate/validation.py#L96) · 96

## [blind_fate/admission.py](../blind_fate/admission.py)

只检查输入头中的来源、时间和顺序，不调用插件。

直接依赖 contracts、values

- [Cursor](../blind_fate/admission.py#L10) · 10
- [Admission](../blind_fate/admission.py#L17) · 17
- [header](../blind_fate/admission.py#L24) · 24
- [admit](../blind_fate/admission.py#L34) · 34

## [blind_fate/contracts.py](../blind_fate/contracts.py)

只定义跨模块传输的值与接口。

直接依赖 values

- [Source](../blind_fate/contracts.py#L14) · 14
- [Source.__post_init__](../blind_fate/contracts.py#L21) · 21
- [SessionConfig](../blind_fate/contracts.py#L31) · 31
- [SessionConfig.__post_init__](../blind_fate/contracts.py#L35) · 35
- [Sample](../blind_fate/contracts.py#L41) · 41
- [Gap](../blind_fate/contracts.py#L49) · 49
- [Gap.__post_init__](../blind_fate/contracts.py#L52) · 52
- [Header](../blind_fate/contracts.py#L58) · 58
- [Point](../blind_fate/contracts.py#L65) · 65
- [Observation](../blind_fate/contracts.py#L71) · 71
- [Decoded](../blind_fate/contracts.py#L78) · 78
- [Change](../blind_fate/contracts.py#L84) · 84
- [Unavailable](../blind_fate/contracts.py#L90) · 90
- [FullReplay](../blind_fate/contracts.py#L94) · 94
- [Rules](../blind_fate/contracts.py#L100) · 100
- [Rules.initial](../blind_fate/contracts.py#L101) · 101
- [Rules.advance](../blind_fate/contracts.py#L102) · 102
- [Entry](../blind_fate/contracts.py#L108) · 108
- [EventId](../blind_fate/contracts.py#L117) · 117
- [Result](../blind_fate/contracts.py#L124) · 124
- [Result.messages](../blind_fate/contracts.py#L131) · 131
- [Snapshot](../blind_fate/contracts.py#L142) · 142

## [blind_fate/values.py](../blind_fate/values.py)

限量且不可变的进程内传输值。拒绝携带句柄或原始图像。

直接依赖 无

- [Invalid](../blind_fate/values.py#L9) · 9
- [natural](../blind_fate/values.py#L13) · 13
- [code](../blind_fate/values.py#L17) · 17
- [valid_text](../blind_fate/values.py#L21) · 21
- [check_notes](../blind_fate/values.py#L30) · 30
- [record_fields](../blind_fate/values.py#L35) · 35
- [_names](../blind_fate/values.py#L52) · 52
- [_scalar](../blind_fate/values.py#L59) · 59
- [_reserve](../blind_fate/values.py#L71) · 71
- [_visit](../blind_fate/values.py#L77) · 77
- [immutable](../blind_fate/values.py#L101) · 101
- [identical](../blind_fate/values.py#L107) · 107

# 可选运行层

## [blind_fate/runtime/__init__.py](../blind_fate/runtime/__init__.py)

可选运行层负责隔离插件进程和持久化处理结果。

直接依赖 codec、contracts、engine、journal、latest

- [__getattr__](../blind_fate/runtime/__init__.py#L52) · 52
- [__dir__](../blind_fate/runtime/__init__.py#L69) · 69

## [blind_fate/runtime/codec.py](../blind_fate/runtime/codec.py)

显式类型表。只解析 JSON，禁止从日志导入模块或构造未注册的类。

直接依赖 contracts

- [_layout](../blind_fate/runtime/codec.py#L45) · 45
- [_custom_layout](../blind_fate/runtime/codec.py#L63) · 63
- [_decimal](../blind_fate/runtime/codec.py#L71) · 71
- [Codec](../blind_fate/runtime/codec.py#L78) · 78
- [Codec.__init__](../blind_fate/runtime/codec.py#L79) · 79
- [Codec._pack](../blind_fate/runtime/codec.py#L90) · 90
- [Codec._unpack](../blind_fate/runtime/codec.py#L105) · 105
- [Codec.encode](../blind_fate/runtime/codec.py#L124) · 124
- [Codec.decode](../blind_fate/runtime/codec.py#L135) · 135
- [Record](../blind_fate/runtime/codec.py#L148) · 148
- [_record_name](../blind_fate/runtime/codec.py#L155) · 155
- [ReaderCodec](../blind_fate/runtime/codec.py#L162) · 162
- [ReaderCodec.__init__](../blind_fate/runtime/codec.py#L165) · 165
- [ReaderCodec._unpack](../blind_fate/runtime/codec.py#L168) · 168
- [ReaderCodec._pack](../blind_fate/runtime/codec.py#L175) · 175

## [blind_fate/runtime/contracts.py](../blind_fate/runtime/contracts.py)

可选运行层的公共契约。注册项和选项都没有全局状态。

直接依赖 无

- [VersionedRules](../blind_fate/runtime/contracts.py#L17) · 17
- [HostError](../blind_fate/runtime/contracts.py#L24) · 24
- [WorkerLost](../blind_fate/runtime/contracts.py#L28) · 28
- [Deadline](../blind_fate/runtime/contracts.py#L32) · 32
- [StorageError](../blind_fate/runtime/contracts.py#L36) · 36
- [StaleWriter](../blind_fate/runtime/contracts.py#L40) · 40
- [FormatError](../blind_fate/runtime/contracts.py#L44) · 44
- [check_commit](../blind_fate/runtime/contracts.py#L48) · 48
- [Plugin](../blind_fate/runtime/contracts.py#L60) · 60
- [Limits](../blind_fate/runtime/contracts.py#L68) · 68
- [Limits.__post_init__](../blind_fate/runtime/contracts.py#L72) · 72
- [Stats](../blind_fate/runtime/contracts.py#L78) · 78
- [Store](../blind_fate/runtime/contracts.py#L90) · 90
- [Store.checkpoint](../blind_fate/runtime/contracts.py#L91) · 91
- [Store.rows](../blind_fate/runtime/contracts.py#L92) · 92
- [Store.commit](../blind_fate/runtime/contracts.py#L93) · 93
- [Store.close](../blind_fate/runtime/contracts.py#L94) · 94
- [BatchStore](../blind_fate/runtime/contracts.py#L98) · 98
- [BatchStore.commit_many](../blind_fate/runtime/contracts.py#L99) · 99
- [CheckpointStore](../blind_fate/runtime/contracts.py#L103) · 103
- [CheckpointStore.load_checkpoint](../blind_fate/runtime/contracts.py#L104) · 104
- [VerifiedStore](../blind_fate/runtime/contracts.py#L108) · 108
- [VerifiedStore.bind](../blind_fate/runtime/contracts.py#L111) · 111
- [VerifiedStore.confirm](../blind_fate/runtime/contracts.py#L112) · 112
- [Response](../blind_fate/runtime/contracts.py#L116) · 116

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

- [_check_item](../blind_fate/runtime/engine.py#L51) · 51
- [Runtime](../blind_fate/runtime/engine.py#L62) · 62
- [Runtime.__init__](../blind_fate/runtime/engine.py#L65) · 65
- [Runtime._boot](../blind_fate/runtime/engine.py#L95) · 95
- [Runtime._validate_checkpoint](../blind_fate/runtime/engine.py#L123) · 123
- [Runtime._load_checkpoint](../blind_fate/runtime/engine.py#L132) · 132
- [Runtime.__enter__](../blind_fate/runtime/engine.py#L141) · 141
- [Runtime.__exit__](../blind_fate/runtime/engine.py#L144) · 144
- [Runtime._exclusive](../blind_fate/runtime/engine.py#L150) · 150
- [Runtime._stop](../blind_fate/runtime/engine.py#L158) · 158
- [Runtime.close](../blind_fate/runtime/engine.py#L167) · 167
- [Runtime.snapshot](../blind_fate/runtime/engine.py#L171) · 171
- [Runtime.stats](../blind_fate/runtime/engine.py#L176) · 176
- [Runtime._candidate](../blind_fate/runtime/engine.py#L190) · 190
- [Runtime.accept](../blind_fate/runtime/engine.py#L207) · 207
- [Runtime._prepare](../blind_fate/runtime/engine.py#L211) · 211
- [Runtime._check_batch](../blind_fate/runtime/engine.py#L229) · 229
- [Runtime.accept_many](../blind_fate/runtime/engine.py#L239) · 239
- [Runtime._commit](../blind_fate/runtime/engine.py#L262) · 262
- [Runtime.history](../blind_fate/runtime/engine.py#L270) · 270
- [Runtime._page](../blind_fate/runtime/engine.py#L286) · 286

## [blind_fate/runtime/history.py](../blind_fate/runtime/history.py)

读完记录或提前退出时关闭迭代器。

直接依赖 codec、contracts

- [decode_result](../blind_fate/runtime/history.py#L14) · 14
- [_checked_rows](../blind_fate/runtime/history.py#L32) · 32
- [read_rows](../blind_fate/runtime/history.py#L45) · 45

## [blind_fate/runtime/journal.py](../blind_fate/runtime/journal.py)

每个文件对应一份会话配置。记录位置、快照和处理结果在同一个事务内提交。

直接依赖 contracts

- [_transaction](../blind_fate/runtime/journal.py#L13) · 13
- [_write_index](../blind_fate/runtime/journal.py#L23) · 23
- [_prepare](../blind_fate/runtime/journal.py#L31) · 31
- [Journal](../blind_fate/runtime/journal.py#L56) · 56
- [Journal.__init__](../blind_fate/runtime/journal.py#L57) · 57
- [Journal.checkpoint](../blind_fate/runtime/journal.py#L69) · 69
- [Journal.rows](../blind_fate/runtime/journal.py#L88) · 88
- [Journal._iter_rows](../blind_fate/runtime/journal.py#L91) · 91
- [Journal.commit](../blind_fate/runtime/journal.py#L107) · 107
- [Journal.commit_many](../blind_fate/runtime/journal.py#L110) · 110
- [Journal._after_append](../blind_fate/runtime/journal.py#L130) · 130
- [Journal.close](../blind_fate/runtime/journal.py#L133) · 133
- [CheckpointJournal](../blind_fate/runtime/journal.py#L137) · 137
- [CheckpointJournal.__init__](../blind_fate/runtime/journal.py#L140) · 140
- [CheckpointJournal._fold](../blind_fate/runtime/journal.py#L145) · 145
- [CheckpointJournal.load_checkpoint](../blind_fate/runtime/journal.py#L151) · 151
- [CheckpointJournal._after_append](../blind_fate/runtime/journal.py#L169) · 169
- [VerifiedJournal](../blind_fate/runtime/journal.py#L184) · 184
- [VerifiedJournal.__init__](../blind_fate/runtime/journal.py#L187) · 187
- [VerifiedJournal.bind](../blind_fate/runtime/journal.py#L195) · 195
- [VerifiedJournal._absorb](../blind_fate/runtime/journal.py#L200) · 200
- [VerifiedJournal._seal](../blind_fate/runtime/journal.py#L206) · 206
- [VerifiedJournal.load_checkpoint](../blind_fate/runtime/journal.py#L209) · 209
- [VerifiedJournal.rows](../blind_fate/runtime/journal.py#L234) · 234
- [VerifiedJournal.confirm](../blind_fate/runtime/journal.py#L241) · 241
- [VerifiedJournal._write](../blind_fate/runtime/journal.py#L256) · 256
- [VerifiedJournal.commit_many](../blind_fate/runtime/journal.py#L267) · 267
- [VerifiedJournal._after_append](../blind_fate/runtime/journal.py#L280) · 280

## [blind_fate/runtime/latest.py](../blind_fate/runtime/latest.py)

每个会话只保留最新的实时快照。需要逐条处理的事件请使用 Session。

直接依赖 无

- [Token](../blind_fate/runtime/latest.py#L12) · 12
- [Latest](../blind_fate/runtime/latest.py#L20) · 20
- [Latest.__init__](../blind_fate/runtime/latest.py#L21) · 21
- [Latest._time](../blind_fate/runtime/latest.py#L34) · 34
- [Latest._clear](../blind_fate/runtime/latest.py#L48) · 48
- [Latest.offer](../blind_fate/runtime/latest.py#L52) · 52
- [Latest._validate](../blind_fate/runtime/latest.py#L78) · 78
- [Latest.take](../blind_fate/runtime/latest.py#L90) · 90
- [Latest.claim](../blind_fate/runtime/latest.py#L100) · 100
- [Latest.invalidate](../blind_fate/runtime/latest.py#L108) · 108
- [Latest.close](../blind_fate/runtime/latest.py#L112) · 112

## [blind_fate/runtime/reader.py](../blind_fate/runtime/reader.py)

独立进程只读查询 SQLite 中已提交的结果。返回前释放所有数据库资源。

直接依赖 codec、contracts、history

- [_fields](../blind_fate/runtime/reader.py#L16) · 16
- [_query](../blind_fate/runtime/reader.py#L23) · 23
- [_read](../blind_fate/runtime/reader.py#L42) · 42
- [Reader](../blind_fate/runtime/reader.py#L51) · 51
- [Reader.__init__](../blind_fate/runtime/reader.py#L54) · 54
- [Reader.config](../blind_fate/runtime/reader.py#L61) · 61
- [Reader.offset](../blind_fate/runtime/reader.py#L65) · 65
- [Reader._get](../blind_fate/runtime/reader.py#L69) · 69
- [Reader.read](../blind_fate/runtime/reader.py#L78) · 78

## [blind_fate/runtime/worker.py](../blind_fate/runtime/worker.py)

一次启动对应唯一子进程和管道。仅父进程读写数据库。

直接依赖 codec、contracts、deadline

- [Port](../blind_fate/runtime/worker.py#L17) · 17
- [Port.fileno](../blind_fate/runtime/worker.py#L18) · 18
- [Port.recv_bytes](../blind_fate/runtime/worker.py#L19) · 19
- [Port.send_bytes](../blind_fate/runtime/worker.py#L20) · 20
- [Port.recv](../blind_fate/runtime/worker.py#L21) · 21
- [Port.close](../blind_fate/runtime/worker.py#L22) · 22
- [_WindowsPipe](../blind_fate/runtime/worker.py#L25) · 25
- [_WindowsPipe.__init__](../blind_fate/runtime/worker.py#L28) · 28
- [_WindowsPipe.__reduce__](../blind_fate/runtime/worker.py#L31) · 31
- [_wire_rows](../blind_fate/runtime/worker.py#L38) · 38
- [_results](../blind_fate/runtime/worker.py#L43) · 43
- [_ReplayRules](../blind_fate/runtime/worker.py#L50) · 50
- [_ReplayRules.__init__](../blind_fate/runtime/worker.py#L53) · 53
- [_start](../blind_fate/runtime/worker.py#L58) · 58
- [_stop_if_orphaned](../blind_fate/runtime/worker.py#L84) · 84
- [_evaluate](../blind_fate/runtime/worker.py#L91) · 91
- [_run](../blind_fate/runtime/worker.py#L100) · 100
- [serve](../blind_fate/runtime/worker.py#L108) · 108
- [_reply](../blind_fate/runtime/worker.py#L121) · 121
- [Worker](../blind_fate/runtime/worker.py#L130) · 130
- [Worker.__init__](../blind_fate/runtime/worker.py#L131) · 131
- [Worker.boot](../blind_fate/runtime/worker.py#L147) · 147
- [Worker.evaluate](../blind_fate/runtime/worker.py#L160) · 160
- [Worker.close](../blind_fate/runtime/worker.py#L165) · 165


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

- [_records](../sdk/bridge/blind_fate_bridge/assembly.py#L19) · 19
- [_key](../sdk/bridge/blind_fate_bridge/assembly.py#L35) · 35
- [_compose](../sdk/bridge/blind_fate_bridge/assembly.py#L39) · 39
- [_revision](../sdk/bridge/blind_fate_bridge/assembly.py#L62) · 62
- [connect](../sdk/bridge/blind_fate_bridge/assembly.py#L85) · 85

## [sdk/bridge/blind_fate_bridge/catalog.py](../sdk/bridge/blind_fate_bridge/catalog.py)

Inspect package metadata without importing modules. Activate only a named provider.

直接依赖 dataclasses、importlib.metadata、inspect、logging、operator、os.path、re、sys

- [ModuleError](../sdk/bridge/blind_fate_bridge/catalog.py#L15) · 15
- [ModuleError.__init__](../sdk/bridge/blind_fate_bridge/catalog.py#L18) · 18
- [identifier](../sdk/bridge/blind_fate_bridge/catalog.py#L23) · 23
- [synchronous](../sdk/bridge/blind_fate_bridge/catalog.py#L29) · 29
- [Provider](../sdk/bridge/blind_fate_bridge/catalog.py#L44) · 44
- [build](../sdk/bridge/blind_fate_bridge/catalog.py#L53) · 53
- [normalize](../sdk/bridge/blind_fate_bridge/catalog.py#L64) · 64
- [_entries](../sdk/bridge/blind_fate_bridge/catalog.py#L68) · 68
- [entries](../sdk/bridge/blind_fate_bridge/catalog.py#L81) · 81
- [providers](../sdk/bridge/blind_fate_bridge/catalog.py#L90) · 90
- [query](../sdk/bridge/blind_fate_bridge/catalog.py#L99) · 99
- [select](../sdk/bridge/blind_fate_bridge/catalog.py#L104) · 104

## [sdk/bridge/blind_fate_bridge/cli.py](../sdk/bridge/blind_fate_bridge/cli.py)

List installed modules or check an explicitly chosen pair without touching storage.

直接依赖 .assembly、.catalog、argparse、blind_fate

- [_list](../sdk/bridge/blind_fate_bridge/cli.py#L10) · 10
- [main](../sdk/bridge/blind_fate_bridge/cli.py#L16) · 16

## [sdk/bridge/blind_fate_bridge/contracts.py](../sdk/bridge/blind_fate_bridge/contracts.py)

Explicit, local Pluggy registration. No global plugin scanning or hook invocation per frame.

直接依赖 .catalog、.registration、blind_fate_hooks.v1、inspect、pluggy、typing

- [_resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L13) · 13
- [resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L34) · 34
- [valid](../sdk/bridge/blind_fate_bridge/contracts.py#L45) · 45

## [sdk/bridge/blind_fate_bridge/events.py](../sdk/bridge/blind_fate_bridge/events.py)

Run one explicitly selected Pluggy plugin per process, outside the writer.

直接依赖 .catalog、.registration、argparse、blind_fate、blind_fate.runtime.HostError、blind_fate.runtime.reader.Reader、blind_fate_hooks.events、inspect、operator、pathlib、pluggy、sys、time

- [_validate](../sdk/bridge/blind_fate_bridge/events.py#L23) · 23
- [load](../sdk/bridge/blind_fate_bridge/events.py#L31) · 31
- [_check_return](../sdk/bridge/blind_fate_bridge/events.py#L46) · 46
- [_notify](../sdk/bridge/blind_fate_bridge/events.py#L54) · 54
- [run](../sdk/bridge/blind_fate_bridge/events.py#L63) · 63
- [_list](../sdk/bridge/blind_fate_bridge/events.py#L91) · 91
- [main](../sdk/bridge/blind_fate_bridge/events.py#L98) · 98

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

- [Reject](../sdk/blind_fate_sdk/v2.py#L24) · 24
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
