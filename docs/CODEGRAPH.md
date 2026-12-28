# Blind Fate 依赖图

由 tools/codegraph.py 生成。先读会话入口，再按职责定位。

## [blind_fate/__init__.py](../blind_fate/__init__.py)

通用、同步、无外部依赖的软件内核。

直接依赖 contracts、recovery、session、values


## [blind_fate/session.py](../blind_fate/session.py)

同一时刻只处理一次调用。忙时立即返回错误，处理完成后更新会话状态。

直接依赖 admission、contracts、recovery、transition、validation、values

- [BusyError](../blind_fate/session.py#L29) · 29
- [ClosedError](../blind_fate/session.py#L33) · 33
- [_accepts](../blind_fate/session.py#L37) · 37
- [Session](../blind_fate/session.py#L48) · 48
- [Session.validate_plugins](../blind_fate/session.py#L50) · 50
- [Session.__init__](../blind_fate/session.py#L60) · 60
- [Session.recover](../blind_fate/session.py#L88) · 88
- [Session.resume](../blind_fate/session.py#L101) · 101
- [Session._exclusive](../blind_fate/session.py#L126) · 126
- [Session.accept](../blind_fate/session.py#L134) · 134
- [Session.limit_violations](../blind_fate/session.py#L152) · 152
- [Session._snapshot](../blind_fate/session.py#L157) · 157
- [Session.snapshot](../blind_fate/session.py#L169) · 169
- [Session.close](../blind_fate/session.py#L173) · 173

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

- [_bound_partial](../blind_fate/validation.py#L48) · 48
- [_targets](../blind_fate/validation.py#L55) · 55
- [is_synchronous](../blind_fate/validation.py#L79) · 79
- [bind_arguments](../blind_fate/validation.py#L90) · 90
- [validate_record](../blind_fate/validation.py#L102) · 102
- [validate_decoded](../blind_fate/validation.py#L121) · 121
- [_header](../blind_fate/validation.py#L142) · 142
- [fault_status](../blind_fate/validation.py#L162) · 162
- [_outcome](../blind_fate/validation.py#L166) · 166
- [_denied](../blind_fate/validation.py#L197) · 197
- [validate_result](../blind_fate/validation.py#L208) · 208
- [validate_retained](../blind_fate/validation.py#L231) · 231
- [matches_snapshot](../blind_fate/validation.py#L254) · 254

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

- [InvalidError](../blind_fate/values.py#L25) · 25
- [ValueUsage](../blind_fate/values.py#L30) · 30
- [ValueUsage.remaining_nodes](../blind_fate/values.py#L42) · 42
- [ChangeUsage](../blind_fate/values.py#L47) · 47
- [ValueLimits](../blind_fate/values.py#L54) · 54
- [ValueLimits.__post_init__](../blind_fate/values.py#L64) · 64
- [ValueLimits.measure_decoded](../blind_fate/values.py#L73) · 73
- [ValueLimits.measure_initial](../blind_fate/values.py#L77) · 77
- [ValueLimits.measure_change](../blind_fate/values.py#L80) · 80
- [LimitViolation](../blind_fate/values.py#L90) · 90
- [LimitViolation.__str__](../blind_fate/values.py#L98) · 98
- [ValueLimitError](../blind_fate/values.py#L105) · 105
- [ValueLimitError.__init__](../blind_fate/values.py#L108) · 108
- [natural](../blind_fate/values.py#L116) · 116
- [code](../blind_fate/values.py#L120) · 120
- [valid_text](../blind_fate/values.py#L124) · 124
- [check_notes](../blind_fate/values.py#L133) · 133
- [_check_slots](../blind_fate/values.py#L138) · 138
- [record_fields](../blind_fate/values.py#L160) · 160
- [_names](../blind_fate/values.py#L186) · 186
- [_scalar](../blind_fate/values.py#L193) · 193
- [_OverflowError](../blind_fate/values.py#L209) · 209
- [_visit](../blind_fate/values.py#L213) · 213
- [_Size](../blind_fate/values.py#L242) · 242
- [_Size.include](../blind_fate/values.py#L247) · 247
- [_children](../blind_fate/values.py#L253) · 253
- [_Measurement](../blind_fate/values.py#L261) · 261
- [_Measurement.__init__](../blind_fate/values.py#L264) · 264
- [_Measurement.measure](../blind_fate/values.py#L269) · 269
- [_Measurement.traverse](../blind_fate/values.py#L281) · 281
- [_Measurement.node_path](../blind_fate/values.py#L305) · 305
- [_Measurement.select](../blind_fate/values.py#L313) · 313
- [_Measurement.depth_path](../blind_fate/values.py#L324) · 324
- [_Measurement.branch](../blind_fate/values.py#L332) · 332
- [_Measurement.usage](../blind_fate/values.py#L338) · 338
- [_Measurement.change](../blind_fate/values.py#L345) · 345
- [_failure](../blind_fate/values.py#L367) · 367
- [_change_failure](../blind_fate/values.py#L384) · 384
- [immutable](../blind_fate/values.py#L396) · 396
- [validate_change](../blind_fate/values.py#L415) · 415
- [identical](../blind_fate/values.py#L437) · 437

## [blind_fate/limits.py](../blind_fate/limits.py)

Inclusive value, transport, paging and timeout limits for this API generation.

直接依赖 无


# 可选运行层

## [blind_fate/runtime/__init__.py](../blind_fate/runtime/__init__.py)

可选运行层负责隔离插件进程和持久化处理结果。

直接依赖 codec、contracts、engine、fast_journal、journal、latest、recording

- [__getattr__](../blind_fate/runtime/__init__.py#L56) · 56
- [__dir__](../blind_fate/runtime/__init__.py#L81) · 81

## [blind_fate/runtime/codec.py](../blind_fate/runtime/codec.py)

显式类型表。只解析 JSON，禁止从日志导入模块或构造未注册的类。

直接依赖 contracts

- [_layout](../blind_fate/runtime/codec.py#L51) · 51
- [_custom_layout](../blind_fate/runtime/codec.py#L69) · 69
- [_decimal](../blind_fate/runtime/codec.py#L77) · 77
- [Codec](../blind_fate/runtime/codec.py#L84) · 84
- [Codec.__init__](../blind_fate/runtime/codec.py#L85) · 85
- [Codec._pack](../blind_fate/runtime/codec.py#L96) · 96
- [Codec._unpack](../blind_fate/runtime/codec.py#L111) · 111
- [Codec.encode](../blind_fate/runtime/codec.py#L130) · 130
- [Codec.decode](../blind_fate/runtime/codec.py#L141) · 141
- [identity](../blind_fate/runtime/codec.py#L153) · 153
- [Record](../blind_fate/runtime/codec.py#L162) · 162
- [_record_name](../blind_fate/runtime/codec.py#L169) · 169
- [ReaderCodec](../blind_fate/runtime/codec.py#L176) · 176
- [ReaderCodec.__init__](../blind_fate/runtime/codec.py#L179) · 179
- [ReaderCodec.configuration](../blind_fate/runtime/codec.py#L182) · 182
- [ReaderCodec._unpack](../blind_fate/runtime/codec.py#L194) · 194
- [ReaderCodec._pack](../blind_fate/runtime/codec.py#L201) · 201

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

## [blind_fate/runtime/fast_journal.py](../blind_fate/runtime/fast_journal.py)

Resume verified SQLite streams without reading the covered prefix on startup.

直接依赖 contracts、journal

- [FastVerifiedJournal](../blind_fate/runtime/fast_journal.py#L10) · 10
- [FastVerifiedJournal.checkpoint](../blind_fate/runtime/fast_journal.py#L13) · 13
- [FastVerifiedJournal.load_checkpoint](../blind_fate/runtime/fast_journal.py#L29) · 29
- [FastVerifiedJournal._load_legacy](../blind_fate/runtime/fast_journal.py#L47) · 47
- [FastVerifiedJournal._match](../blind_fate/runtime/fast_journal.py#L53) · 53
- [FastVerifiedJournal._write](../blind_fate/runtime/fast_journal.py#L80) · 80
- [FastVerifiedJournal._after_append](../blind_fate/runtime/fast_journal.py#L96) · 96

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
- [write_journal_index](../blind_fate/runtime/journal.py#L26) · 26
- [checkpoint_seal](../blind_fate/runtime/journal.py#L34) · 34
- [_prepare](../blind_fate/runtime/journal.py#L38) · 38
- [Journal](../blind_fate/runtime/journal.py#L63) · 63
- [Journal.__init__](../blind_fate/runtime/journal.py#L64) · 64
- [Journal.checkpoint](../blind_fate/runtime/journal.py#L76) · 76
- [Journal.rows](../blind_fate/runtime/journal.py#L95) · 95
- [Journal._iter_rows](../blind_fate/runtime/journal.py#L98) · 98
- [Journal.commit](../blind_fate/runtime/journal.py#L114) · 114
- [Journal._insert](../blind_fate/runtime/journal.py#L117) · 117
- [Journal.commit_many](../blind_fate/runtime/journal.py#L122) · 122
- [Journal._after_append](../blind_fate/runtime/journal.py#L140) · 140
- [Journal.close](../blind_fate/runtime/journal.py#L143) · 143
- [CheckpointJournal](../blind_fate/runtime/journal.py#L147) · 147
- [CheckpointJournal.__init__](../blind_fate/runtime/journal.py#L150) · 150
- [CheckpointJournal.commit_many](../blind_fate/runtime/journal.py#L155) · 155
- [CheckpointJournal._fold](../blind_fate/runtime/journal.py#L164) · 164
- [CheckpointJournal.load_checkpoint](../blind_fate/runtime/journal.py#L170) · 170
- [CheckpointJournal._after_append](../blind_fate/runtime/journal.py#L188) · 188
- [VerifiedJournal](../blind_fate/runtime/journal.py#L203) · 203
- [VerifiedJournal.__init__](../blind_fate/runtime/journal.py#L206) · 206
- [VerifiedJournal.bind](../blind_fate/runtime/journal.py#L214) · 214
- [VerifiedJournal._absorb](../blind_fate/runtime/journal.py#L219) · 219
- [VerifiedJournal._seal](../blind_fate/runtime/journal.py#L225) · 225
- [VerifiedJournal.load_checkpoint](../blind_fate/runtime/journal.py#L228) · 228
- [VerifiedJournal.rows](../blind_fate/runtime/journal.py#L253) · 253
- [VerifiedJournal.confirm](../blind_fate/runtime/journal.py#L260) · 260
- [VerifiedJournal._write](../blind_fate/runtime/journal.py#L275) · 275
- [VerifiedJournal.commit_many](../blind_fate/runtime/journal.py#L286) · 286
- [VerifiedJournal._after_append](../blind_fate/runtime/journal.py#L299) · 299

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

## [blind_fate/runtime/recording.py](../blind_fate/runtime/recording.py)

Write optional diagnostics without using them to recover application state.

直接依赖 contracts、engine

- [_check_mode](../blind_fate/runtime/recording.py#L15) · 15
- [_VolatileStore](../blind_fate/runtime/recording.py#L20) · 20
- [_VolatileStore.__init__](../blind_fate/runtime/recording.py#L23) · 23
- [_VolatileStore.checkpoint](../blind_fate/runtime/recording.py#L26) · 26
- [_VolatileStore.rows](../blind_fate/runtime/recording.py#L29) · 29
- [_VolatileStore.commit](../blind_fate/runtime/recording.py#L34) · 34
- [_VolatileStore.commit_many](../blind_fate/runtime/recording.py#L37) · 37
- [_VolatileStore.close](../blind_fate/runtime/recording.py#L42) · 42
- [RecordingRuntime](../blind_fate/runtime/recording.py#L46) · 46
- [RecordingRuntime.__init__](../blind_fate/runtime/recording.py#L49) · 49
- [RecordingRuntime.diagnostic_error](../blind_fate/runtime/recording.py#L72) · 72
- [RecordingRuntime._emit](../blind_fate/runtime/recording.py#L76) · 76
- [RecordingRuntime._report_exception](../blind_fate/runtime/recording.py#L86) · 86
- [RecordingRuntime._emit_result](../blind_fate/runtime/recording.py#L91) · 91
- [RecordingRuntime.accept_many](../blind_fate/runtime/recording.py#L98) · 98
- [RecordingRuntime.history](../blind_fate/runtime/recording.py#L116) · 116
- [RecordingRuntime.close](../blind_fate/runtime/recording.py#L119) · 119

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
- [unpack_response](../blind_fate/runtime/worker.py#L112) · 112
- [_run](../blind_fate/runtime/worker.py#L132) · 132
- [_evaluate_request](../blind_fate/runtime/worker.py#L140) · 140
- [_evaluate_item](../blind_fate/runtime/worker.py#L152) · 152
- [serve](../blind_fate/runtime/worker.py#L169) · 169
- [_reply](../blind_fate/runtime/worker.py#L194) · 194
- [Worker](../blind_fate/runtime/worker.py#L207) · 207
- [Worker.__init__](../blind_fate/runtime/worker.py#L208) · 208
- [Worker._guard](../blind_fate/runtime/worker.py#L236) · 236
- [Worker.boot](../blind_fate/runtime/worker.py#L245) · 245
- [Worker.evaluate](../blind_fate/runtime/worker.py#L258) · 258
- [Worker.evaluate_many](../blind_fate/runtime/worker.py#L265) · 265
- [Worker.close](../blind_fate/runtime/worker.py#L275) · 275
- [Worker._stop_process](../blind_fate/runtime/worker.py#L281) · 281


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
- [_revision](../sdk/bridge/blind_fate_bridge/assembly.py#L80) · 80
- [connect](../sdk/bridge/blind_fate_bridge/assembly.py#L103) · 103

## [sdk/bridge/blind_fate_bridge/catalog.py](../sdk/bridge/blind_fate_bridge/catalog.py)

Inspect package metadata without importing modules. Activate only a named provider.

直接依赖 blind_fate.validation.bind_arguments、blind_fate.validation.is_synchronous、dataclasses、importlib.metadata、inspect、logging、operator、os.path、re、sys

- [ModuleError](../sdk/bridge/blind_fate_bridge/catalog.py#L15) · 15
- [ModuleError.__init__](../sdk/bridge/blind_fate_bridge/catalog.py#L18) · 18
- [identifier](../sdk/bridge/blind_fate_bridge/catalog.py#L23) · 23
- [synchronous](../sdk/bridge/blind_fate_bridge/catalog.py#L29) · 29
- [top_level](../sdk/bridge/blind_fate_bridge/catalog.py#L44) · 44
- [Provider](../sdk/bridge/blind_fate_bridge/catalog.py#L59) · 59
- [build](../sdk/bridge/blind_fate_bridge/catalog.py#L68) · 68
- [normalize](../sdk/bridge/blind_fate_bridge/catalog.py#L80) · 80
- [_entries](../sdk/bridge/blind_fate_bridge/catalog.py#L84) · 84
- [entries](../sdk/bridge/blind_fate_bridge/catalog.py#L97) · 97
- [providers](../sdk/bridge/blind_fate_bridge/catalog.py#L106) · 106
- [query](../sdk/bridge/blind_fate_bridge/catalog.py#L115) · 115
- [select](../sdk/bridge/blind_fate_bridge/catalog.py#L120) · 120

## [sdk/bridge/blind_fate_bridge/cli.py](../sdk/bridge/blind_fate_bridge/cli.py)

List installed modules or check an explicitly chosen pair without touching storage.

直接依赖 .assembly、.catalog、argparse、blind_fate

- [_list](../sdk/bridge/blind_fate_bridge/cli.py#L10) · 10
- [main](../sdk/bridge/blind_fate_bridge/cli.py#L16) · 16

## [sdk/bridge/blind_fate_bridge/contracts.py](../sdk/bridge/blind_fate_bridge/contracts.py)

Explicit, local Pluggy registration. No global plugin scanning or hook invocation per frame.

直接依赖 .catalog、.registration、blind_fate_hooks.v1、inspect、pluggy、typing

- [_resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L13) · 13
- [resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L37) · 37
- [valid](../sdk/bridge/blind_fate_bridge/contracts.py#L48) · 48

## [sdk/bridge/blind_fate_bridge/events.py](../sdk/bridge/blind_fate_bridge/events.py)

Run one explicitly selected Pluggy plugin per process, outside the writer.

直接依赖 .catalog、.registration、argparse、blind_fate、blind_fate.runtime.HostError、blind_fate.runtime.reader.Reader、blind_fate_hooks.events、inspect、operator、pathlib、pluggy、sys、time

- [_validate](../sdk/bridge/blind_fate_bridge/events.py#L23) · 23
- [load](../sdk/bridge/blind_fate_bridge/events.py#L31) · 31
- [_check_return](../sdk/bridge/blind_fate_bridge/events.py#L46) · 46
- [_notify](../sdk/bridge/blind_fate_bridge/events.py#L54) · 54
- [_deliver](../sdk/bridge/blind_fate_bridge/events.py#L63) · 63
- [run](../sdk/bridge/blind_fate_bridge/events.py#L75) · 75
- [_list](../sdk/bridge/blind_fate_bridge/events.py#L103) · 103
- [main](../sdk/bridge/blind_fate_bridge/events.py#L110) · 110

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
