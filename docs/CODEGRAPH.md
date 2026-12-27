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
- [Session.recover](../blind_fate/session.py#L87) · 87
- [Session.resume](../blind_fate/session.py#L100) · 100
- [Session._exclusive](../blind_fate/session.py#L125) · 125
- [Session.accept](../blind_fate/session.py#L133) · 133
- [Session.limit_violations](../blind_fate/session.py#L151) · 151
- [Session._snapshot](../blind_fate/session.py#L156) · 156
- [Session.snapshot](../blind_fate/session.py#L168) · 168
- [Session.close](../blind_fate/session.py#L172) · 172

## [blind_fate/recovery.py](../blind_fate/recovery.py)

按历史记录重建会话。记录缺失或重放结果不一致时终止恢复。

直接依赖 admission、contracts、transition、validation、values

- [DivergedError](../blind_fate/recovery.py#L31) · 31
- [restore_position](../blind_fate/recovery.py#L35) · 35
- [_validate_previous](../blind_fate/recovery.py#L73) · 73
- [_replay](../blind_fate/recovery.py#L101) · 101
- [rebuild](../blind_fate/recovery.py#L128) · 128

## [blind_fate/transition.py](../blind_fate/transition.py)

解释一次处理结果。在线和恢复共用同一条状态转换。

直接依赖 admission、contracts、limits、validation、values

- [Position](../blind_fate/transition.py#L28) · 28
- [read](../blind_fate/transition.py#L34) · 34
- [_validate](../blind_fate/transition.py#L61) · 61
- [_rule_error](../blind_fate/transition.py#L72) · 72
- [_skip](../blind_fate/transition.py#L78) · 78
- [apply](../blind_fate/transition.py#L84) · 84

## [blind_fate/validation.py](../blind_fate/validation.py)

检查单条回执的结构和结果。跨记录的顺序和业务规则由恢复过程核对。

直接依赖 admission、contracts、values

- [validate_record](../blind_fate/validation.py#L37) · 37
- [validate_decoded](../blind_fate/validation.py#L47) · 47
- [_header](../blind_fate/validation.py#L68) · 68
- [fault_status](../blind_fate/validation.py#L88) · 88
- [_outcome](../blind_fate/validation.py#L92) · 92
- [_denied](../blind_fate/validation.py#L123) · 123
- [validate_result](../blind_fate/validation.py#L134) · 134
- [validate_retained](../blind_fate/validation.py#L157) · 157
- [matches_snapshot](../blind_fate/validation.py#L180) · 180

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

- [InvalidError](../blind_fate/values.py#L23) · 23
- [ValueUsage](../blind_fate/values.py#L28) · 28
- [ValueUsage.remaining_nodes](../blind_fate/values.py#L40) · 40
- [ChangeUsage](../blind_fate/values.py#L45) · 45
- [ValueLimits](../blind_fate/values.py#L52) · 52
- [ValueLimits.__post_init__](../blind_fate/values.py#L62) · 62
- [ValueLimits.measure_decoded](../blind_fate/values.py#L71) · 71
- [ValueLimits.measure_initial](../blind_fate/values.py#L75) · 75
- [ValueLimits.measure_change](../blind_fate/values.py#L78) · 78
- [LimitViolation](../blind_fate/values.py#L88) · 88
- [LimitViolation.__str__](../blind_fate/values.py#L96) · 96
- [ValueLimitError](../blind_fate/values.py#L103) · 103
- [ValueLimitError.__init__](../blind_fate/values.py#L106) · 106
- [natural](../blind_fate/values.py#L114) · 114
- [code](../blind_fate/values.py#L118) · 118
- [valid_text](../blind_fate/values.py#L122) · 122
- [check_notes](../blind_fate/values.py#L131) · 131
- [record_fields](../blind_fate/values.py#L136) · 136
- [_names](../blind_fate/values.py#L160) · 160
- [_scalar](../blind_fate/values.py#L167) · 167
- [_OverflowError](../blind_fate/values.py#L183) · 183
- [_visit](../blind_fate/values.py#L187) · 187
- [_Size](../blind_fate/values.py#L216) · 216
- [_Size.include](../blind_fate/values.py#L221) · 221
- [_children](../blind_fate/values.py#L227) · 227
- [_Measurement](../blind_fate/values.py#L235) · 235
- [_Measurement.__init__](../blind_fate/values.py#L238) · 238
- [_Measurement.measure](../blind_fate/values.py#L243) · 243
- [_Measurement.traverse](../blind_fate/values.py#L255) · 255
- [_Measurement.node_path](../blind_fate/values.py#L279) · 279
- [_Measurement.select](../blind_fate/values.py#L287) · 287
- [_Measurement.depth_path](../blind_fate/values.py#L298) · 298
- [_Measurement.branch](../blind_fate/values.py#L306) · 306
- [_Measurement.usage](../blind_fate/values.py#L312) · 312
- [_Measurement.change](../blind_fate/values.py#L319) · 319
- [_failure](../blind_fate/values.py#L341) · 341
- [_change_failure](../blind_fate/values.py#L358) · 358
- [immutable](../blind_fate/values.py#L370) · 370
- [validate_change](../blind_fate/values.py#L389) · 389
- [identical](../blind_fate/values.py#L411) · 411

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

- [_layout](../blind_fate/runtime/codec.py#L50) · 50
- [_custom_layout](../blind_fate/runtime/codec.py#L68) · 68
- [_decimal](../blind_fate/runtime/codec.py#L76) · 76
- [Codec](../blind_fate/runtime/codec.py#L83) · 83
- [Codec.__init__](../blind_fate/runtime/codec.py#L84) · 84
- [Codec._pack](../blind_fate/runtime/codec.py#L95) · 95
- [Codec._unpack](../blind_fate/runtime/codec.py#L110) · 110
- [Codec.encode](../blind_fate/runtime/codec.py#L129) · 129
- [Codec.decode](../blind_fate/runtime/codec.py#L140) · 140
- [identity](../blind_fate/runtime/codec.py#L152) · 152
- [Record](../blind_fate/runtime/codec.py#L161) · 161
- [_record_name](../blind_fate/runtime/codec.py#L168) · 168
- [ReaderCodec](../blind_fate/runtime/codec.py#L175) · 175
- [ReaderCodec.__init__](../blind_fate/runtime/codec.py#L178) · 178
- [ReaderCodec.configuration](../blind_fate/runtime/codec.py#L181) · 181
- [ReaderCodec._unpack](../blind_fate/runtime/codec.py#L193) · 193
- [ReaderCodec._pack](../blind_fate/runtime/codec.py#L200) · 200

## [blind_fate/runtime/contracts.py](../blind_fate/runtime/contracts.py)

可选运行层的公共契约。注册项和选项都没有全局状态。

直接依赖 无

- [VersionedRules](../blind_fate/runtime/contracts.py#L29) · 29
- [HostError](../blind_fate/runtime/contracts.py#L36) · 36
- [WorkerLostError](../blind_fate/runtime/contracts.py#L40) · 40
- [DeadlineError](../blind_fate/runtime/contracts.py#L44) · 44
- [StorageError](../blind_fate/runtime/contracts.py#L48) · 48
- [StaleWriterError](../blind_fate/runtime/contracts.py#L52) · 52
- [FormatError](../blind_fate/runtime/contracts.py#L56) · 56
- [check_commit](../blind_fate/runtime/contracts.py#L60) · 60
- [Plugin](../blind_fate/runtime/contracts.py#L72) · 72
- [Limits](../blind_fate/runtime/contracts.py#L80) · 80
- [Limits.__post_init__](../blind_fate/runtime/contracts.py#L85) · 85
- [Stats](../blind_fate/runtime/contracts.py#L95) · 95
- [Store](../blind_fate/runtime/contracts.py#L111) · 111
- [Store.checkpoint](../blind_fate/runtime/contracts.py#L112) · 112
- [Store.rows](../blind_fate/runtime/contracts.py#L113) · 113
- [Store.commit](../blind_fate/runtime/contracts.py#L114) · 114
- [Store.close](../blind_fate/runtime/contracts.py#L115) · 115
- [BatchStore](../blind_fate/runtime/contracts.py#L119) · 119
- [BatchStore.commit_many](../blind_fate/runtime/contracts.py#L120) · 120
- [CheckpointStore](../blind_fate/runtime/contracts.py#L124) · 124
- [CheckpointStore.load_checkpoint](../blind_fate/runtime/contracts.py#L125) · 125
- [VerifiedStore](../blind_fate/runtime/contracts.py#L129) · 129
- [VerifiedStore.bind](../blind_fate/runtime/contracts.py#L132) · 132
- [VerifiedStore.confirm](../blind_fate/runtime/contracts.py#L133) · 133
- [Response](../blind_fate/runtime/contracts.py#L137) · 137

## [blind_fate/runtime/deadline.py](../blind_fate/runtime/deadline.py)

分别监控工作进程执行与管道交互。在期限内完成才允许提交。

直接依赖 contracts

- [DeadlinePort](../blind_fate/runtime/deadline.py#L12) · 12
- [DeadlinePort.poll](../blind_fate/runtime/deadline.py#L13) · 13
- [DeadlinePort.recv_bytes](../blind_fate/runtime/deadline.py#L14) · 14
- [DeadlinePort.close](../blind_fate/runtime/deadline.py#L15) · 15
- [ExecutionDeadline](../blind_fate/runtime/deadline.py#L18) · 18
- [ExecutionDeadline.__init__](../blind_fate/runtime/deadline.py#L21) · 21
- [ExecutionDeadline._watch](../blind_fate/runtime/deadline.py#L34) · 34
- [ExecutionDeadline._receive](../blind_fate/runtime/deadline.py#L47) · 47
- [ExecutionDeadline._available](../blind_fate/runtime/deadline.py#L62) · 62
- [ExecutionDeadline._timeout](../blind_fate/runtime/deadline.py#L73) · 73
- [ExecutionDeadline.check](../blind_fate/runtime/deadline.py#L78) · 78
- [ExecutionDeadline.confirm](../blind_fate/runtime/deadline.py#L84) · 84
- [ExecutionDeadline.close](../blind_fate/runtime/deadline.py#L93) · 93
- [Watchdog](../blind_fate/runtime/deadline.py#L99) · 99
- [Watchdog.__init__](../blind_fate/runtime/deadline.py#L102) · 102
- [Watchdog._watch](../blind_fate/runtime/deadline.py#L111) · 111
- [Watchdog.guard](../blind_fate/runtime/deadline.py#L127) · 127
- [Watchdog.close](../blind_fate/runtime/deadline.py#L146) · 146

## [blind_fate/runtime/engine.py](../blind_fate/runtime/engine.py)

运行插件进程，提交成功后返回处理结果。

直接依赖 codec、contracts、history、journal、worker

- [_note_cleanup_error](../blind_fate/runtime/engine.py#L61) · 61
- [_check_item](../blind_fate/runtime/engine.py#L65) · 65
- [Runtime](../blind_fate/runtime/engine.py#L76) · 76
- [Runtime.__init__](../blind_fate/runtime/engine.py#L79) · 79
- [Runtime._boot](../blind_fate/runtime/engine.py#L118) · 118
- [Runtime._replay_mode](../blind_fate/runtime/engine.py#L148) · 148
- [Runtime._active_worker](../blind_fate/runtime/engine.py#L159) · 159
- [Runtime._replace_worker](../blind_fate/runtime/engine.py#L165) · 165
- [Runtime._base_checkpoint](../blind_fate/runtime/engine.py#L175) · 175
- [Runtime._validate_checkpoint](../blind_fate/runtime/engine.py#L180) · 180
- [Runtime._load_checkpoint](../blind_fate/runtime/engine.py#L189) · 189
- [Runtime.__enter__](../blind_fate/runtime/engine.py#L198) · 198
- [Runtime.__exit__](../blind_fate/runtime/engine.py#L201) · 201
- [Runtime._exclusive](../blind_fate/runtime/engine.py#L212) · 212
- [Runtime._stop](../blind_fate/runtime/engine.py#L220) · 220
- [Runtime._close_worker](../blind_fate/runtime/engine.py#L229) · 229
- [Runtime._stop_after_commit_error](../blind_fate/runtime/engine.py#L234) · 234
- [Runtime.close](../blind_fate/runtime/engine.py#L240) · 240
- [Runtime.snapshot](../blind_fate/runtime/engine.py#L244) · 244
- [Runtime.stats](../blind_fate/runtime/engine.py#L249) · 249
- [Runtime.limit_violations](../blind_fate/runtime/engine.py#L267) · 267
- [Runtime._decode_candidate](../blind_fate/runtime/engine.py#L272) · 272
- [Runtime.accept](../blind_fate/runtime/engine.py#L300) · 300
- [Runtime._prepare](../blind_fate/runtime/engine.py#L304) · 304
- [Runtime._check_batch](../blind_fate/runtime/engine.py#L326) · 326
- [Runtime.accept_many](../blind_fate/runtime/engine.py#L338) · 338
- [Runtime._commit](../blind_fate/runtime/engine.py#L382) · 382
- [Runtime.history](../blind_fate/runtime/engine.py#L390) · 390
- [Runtime._page](../blind_fate/runtime/engine.py#L406) · 406

## [blind_fate/runtime/history.py](../blind_fate/runtime/history.py)

读完记录或提前退出时关闭迭代器。

直接依赖 codec、contracts

- [decode_result](../blind_fate/runtime/history.py#L15) · 15
- [_checked_rows](../blind_fate/runtime/history.py#L37) · 37
- [read_rows](../blind_fate/runtime/history.py#L50) · 50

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
- [Journal._insert](../blind_fate/runtime/journal.py#L113) · 113
- [Journal.commit_many](../blind_fate/runtime/journal.py#L118) · 118
- [Journal._after_append](../blind_fate/runtime/journal.py#L136) · 136
- [Journal.close](../blind_fate/runtime/journal.py#L139) · 139
- [CheckpointJournal](../blind_fate/runtime/journal.py#L143) · 143
- [CheckpointJournal.__init__](../blind_fate/runtime/journal.py#L146) · 146
- [CheckpointJournal.commit_many](../blind_fate/runtime/journal.py#L151) · 151
- [CheckpointJournal._fold](../blind_fate/runtime/journal.py#L160) · 160
- [CheckpointJournal.load_checkpoint](../blind_fate/runtime/journal.py#L166) · 166
- [CheckpointJournal._after_append](../blind_fate/runtime/journal.py#L184) · 184
- [VerifiedJournal](../blind_fate/runtime/journal.py#L199) · 199
- [VerifiedJournal.__init__](../blind_fate/runtime/journal.py#L202) · 202
- [VerifiedJournal.bind](../blind_fate/runtime/journal.py#L210) · 210
- [VerifiedJournal._absorb](../blind_fate/runtime/journal.py#L215) · 215
- [VerifiedJournal._seal](../blind_fate/runtime/journal.py#L221) · 221
- [VerifiedJournal.load_checkpoint](../blind_fate/runtime/journal.py#L224) · 224
- [VerifiedJournal.rows](../blind_fate/runtime/journal.py#L249) · 249
- [VerifiedJournal.confirm](../blind_fate/runtime/journal.py#L256) · 256
- [VerifiedJournal._write](../blind_fate/runtime/journal.py#L271) · 271
- [VerifiedJournal.commit_many](../blind_fate/runtime/journal.py#L282) · 282
- [VerifiedJournal._after_append](../blind_fate/runtime/journal.py#L295) · 295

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

- [Port](../blind_fate/runtime/worker.py#L32) · 32
- [Port.fileno](../blind_fate/runtime/worker.py#L33) · 33
- [Port.poll](../blind_fate/runtime/worker.py#L34) · 34
- [Port.recv_bytes](../blind_fate/runtime/worker.py#L35) · 35
- [Port.send_bytes](../blind_fate/runtime/worker.py#L36) · 36
- [Port.recv](../blind_fate/runtime/worker.py#L37) · 37
- [Port.close](../blind_fate/runtime/worker.py#L38) · 38
- [_WindowsPipe](../blind_fate/runtime/worker.py#L41) · 41
- [_WindowsPipe.__init__](../blind_fate/runtime/worker.py#L44) · 44
- [_WindowsPipe.__reduce__](../blind_fate/runtime/worker.py#L47) · 47
- [_wire_rows](../blind_fate/runtime/worker.py#L54) · 54
- [_results](../blind_fate/runtime/worker.py#L59) · 59
- [_ReplayRules](../blind_fate/runtime/worker.py#L66) · 66
- [_ReplayRules.__init__](../blind_fate/runtime/worker.py#L69) · 69
- [_start](../blind_fate/runtime/worker.py#L74) · 74
- [_stop_if_orphaned](../blind_fate/runtime/worker.py#L103) · 103
- [unpack_response](../blind_fate/runtime/worker.py#L110) · 110
- [_run](../blind_fate/runtime/worker.py#L130) · 130
- [_evaluate_request](../blind_fate/runtime/worker.py#L138) · 138
- [_evaluate_item](../blind_fate/runtime/worker.py#L150) · 150
- [serve](../blind_fate/runtime/worker.py#L167) · 167
- [_reply](../blind_fate/runtime/worker.py#L188) · 188
- [Worker](../blind_fate/runtime/worker.py#L201) · 201
- [Worker.__init__](../blind_fate/runtime/worker.py#L202) · 202
- [Worker._guard](../blind_fate/runtime/worker.py#L230) · 230
- [Worker.boot](../blind_fate/runtime/worker.py#L239) · 239
- [Worker.evaluate](../blind_fate/runtime/worker.py#L252) · 252
- [Worker.evaluate_many](../blind_fate/runtime/worker.py#L259) · 259
- [Worker.close](../blind_fate/runtime/worker.py#L269) · 269
- [Worker._stop_process](../blind_fate/runtime/worker.py#L275) · 275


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
