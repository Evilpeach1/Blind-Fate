# Blind Fate 依赖图

由 `python -B -X utf8 development-tools/verify.py . codegraph` 生成。[首页](../README.md) · [English](CODEGRAPH.en.md)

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
- [Session.__init__](../blind_fate/session.py#L63) · 63
- [Session.recover](../blind_fate/session.py#L91) · 91
- [Session.resume](../blind_fate/session.py#L104) · 104
- [Session._exclusive](../blind_fate/session.py#L129) · 129
- [Session.accept](../blind_fate/session.py#L137) · 137
- [Session.limit_violations](../blind_fate/session.py#L155) · 155
- [Session._snapshot](../blind_fate/session.py#L160) · 160
- [Session.snapshot](../blind_fate/session.py#L172) · 172
- [Session.close](../blind_fate/session.py#L176) · 176

## [blind_fate/recovery.py](../blind_fate/recovery.py)

按历史记录重建会话。记录缺失或重放结果不一致时终止恢复。

直接依赖 admission、contracts、transition、validation、values

- [DivergedError](../blind_fate/recovery.py#L31) · 31
- [restore_position](../blind_fate/recovery.py#L35) · 35
- [_validate_previous](../blind_fate/recovery.py#L73) · 73
- [_replay](../blind_fate/recovery.py#L101) · 101
- [rebuild](../blind_fate/recovery.py#L133) · 133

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

本代接口的值、传输、分页与超时限制，均包含边界值。

直接依赖 无


# 可选运行层

## [blind_fate/runtime/__init__.py](../blind_fate/runtime/__init__.py)

可选运行层负责隔离插件进程和持久化处理结果。

直接依赖 codec、contracts、diagnostics、engine、fast_journal、journal、latest、recording

- [__getattr__](../blind_fate/runtime/__init__.py#L60) · 60
- [__dir__](../blind_fate/runtime/__init__.py#L89) · 89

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
- [ContractError](../blind_fate/runtime/contracts.py#L40) · 40
- [WorkerLostError](../blind_fate/runtime/contracts.py#L44) · 44
- [DeadlineError](../blind_fate/runtime/contracts.py#L48) · 48
- [StorageError](../blind_fate/runtime/contracts.py#L52) · 52
- [StaleWriterError](../blind_fate/runtime/contracts.py#L56) · 56
- [FormatError](../blind_fate/runtime/contracts.py#L60) · 60
- [check_commit](../blind_fate/runtime/contracts.py#L64) · 64
- [Plugin](../blind_fate/runtime/contracts.py#L76) · 76
- [Limits](../blind_fate/runtime/contracts.py#L84) · 84
- [Limits.__post_init__](../blind_fate/runtime/contracts.py#L89) · 89
- [Stats](../blind_fate/runtime/contracts.py#L99) · 99
- [Store](../blind_fate/runtime/contracts.py#L115) · 115
- [Store.checkpoint](../blind_fate/runtime/contracts.py#L116) · 116
- [Store.rows](../blind_fate/runtime/contracts.py#L117) · 117
- [Store.commit](../blind_fate/runtime/contracts.py#L118) · 118
- [Store.close](../blind_fate/runtime/contracts.py#L119) · 119
- [BatchStore](../blind_fate/runtime/contracts.py#L123) · 123
- [BatchStore.commit_many](../blind_fate/runtime/contracts.py#L124) · 124
- [CheckpointStore](../blind_fate/runtime/contracts.py#L128) · 128
- [CheckpointStore.load_checkpoint](../blind_fate/runtime/contracts.py#L129) · 129
- [VerifiedStore](../blind_fate/runtime/contracts.py#L133) · 133
- [VerifiedStore.bind](../blind_fate/runtime/contracts.py#L136) · 136
- [VerifiedStore.confirm](../blind_fate/runtime/contracts.py#L137) · 137
- [Response](../blind_fate/runtime/contracts.py#L141) · 141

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

## [blind_fate/runtime/diagnostics.py](../blind_fate/runtime/diagnostics.py)

容量有限、只写的开发日志。应用记录不会进入队列。

直接依赖 contracts、paths

- [error_code](../blind_fate/runtime/diagnostics.py#L121) · 121
- [_FileHandler](../blind_fate/runtime/diagnostics.py#L141) · 141
- [_FileHandler.emit](../blind_fate/runtime/diagnostics.py#L142) · 142
- [_file_handler](../blind_fate/runtime/diagnostics.py#L152) · 152
- [DevelopmentLog](../blind_fate/runtime/diagnostics.py#L160) · 160
- [DevelopmentLog.__init__](../blind_fate/runtime/diagnostics.py#L163) · 163
- [DevelopmentLog.__enter__](../blind_fate/runtime/diagnostics.py#L182) · 182
- [DevelopmentLog.__exit__](../blind_fate/runtime/diagnostics.py#L185) · 185
- [DevelopmentLog.diagnostic_error](../blind_fate/runtime/diagnostics.py#L191) · 191
- [DevelopmentLog.diagnostic_dropped](../blind_fate/runtime/diagnostics.py#L196) · 196
- [DevelopmentLog._failed](../blind_fate/runtime/diagnostics.py#L200) · 200
- [DevelopmentLog._write](../blind_fate/runtime/diagnostics.py#L204) · 204
- [DevelopmentLog._run](../blind_fate/runtime/diagnostics.py#L213) · 213
- [DevelopmentLog._deliver](../blind_fate/runtime/diagnostics.py#L223) · 223
- [DevelopmentLog.handle_error](../blind_fate/runtime/diagnostics.py#L230) · 230
- [DevelopmentLog._release](../blind_fate/runtime/diagnostics.py#L236) · 236
- [DevelopmentLog._send](../blind_fate/runtime/diagnostics.py#L244) · 244
- [DevelopmentLog.close](../blind_fate/runtime/diagnostics.py#L255) · 255
- [DevelopmentLog.loaded](../blind_fate/runtime/diagnostics.py#L267) · 267
- [DevelopmentLog.load_failed](../blind_fate/runtime/diagnostics.py#L274) · 274
- [DevelopmentLog.report](../blind_fate/runtime/diagnostics.py#L285) · 285
- [Diagnostics](../blind_fate/runtime/diagnostics.py#L317) · 317
- [Diagnostics.__init__](../blind_fate/runtime/diagnostics.py#L320) · 320
- [Diagnostics.close](../blind_fate/runtime/diagnostics.py#L332) · 332
- [Diagnostics.lifecycle](../blind_fate/runtime/diagnostics.py#L336) · 336
- [Diagnostics._report](../blind_fate/runtime/diagnostics.py#L340) · 340
- [Diagnostics.failure](../blind_fate/runtime/diagnostics.py#L347) · 347
- [Diagnostics.fault](../blind_fate/runtime/diagnostics.py#L357) · 357

## [blind_fate/runtime/engine.py](../blind_fate/runtime/engine.py)

运行插件进程，提交成功后返回处理结果。

直接依赖 codec、contracts、diagnostics、history、journal、worker

- [_note_cleanup_error](../blind_fate/runtime/engine.py#L65) · 65
- [_check_item](../blind_fate/runtime/engine.py#L69) · 69
- [Runtime](../blind_fate/runtime/engine.py#L80) · 80
- [Runtime.__init__](../blind_fate/runtime/engine.py#L83) · 83
- [Runtime._start](../blind_fate/runtime/engine.py#L95) · 95
- [Runtime._boot](../blind_fate/runtime/engine.py#L138) · 138
- [Runtime._initial_snapshot](../blind_fate/runtime/engine.py#L163) · 163
- [Runtime._replay_mode](../blind_fate/runtime/engine.py#L177) · 177
- [Runtime._new_worker](../blind_fate/runtime/engine.py#L188) · 188
- [Runtime._active_worker](../blind_fate/runtime/engine.py#L191) · 191
- [Runtime._replace_worker](../blind_fate/runtime/engine.py#L197) · 197
- [Runtime._base_checkpoint](../blind_fate/runtime/engine.py#L207) · 207
- [Runtime._validate_checkpoint](../blind_fate/runtime/engine.py#L212) · 212
- [Runtime._load_checkpoint](../blind_fate/runtime/engine.py#L221) · 221
- [Runtime.__enter__](../blind_fate/runtime/engine.py#L230) · 230
- [Runtime.__exit__](../blind_fate/runtime/engine.py#L233) · 233
- [Runtime._exclusive](../blind_fate/runtime/engine.py#L244) · 244
- [Runtime._stop](../blind_fate/runtime/engine.py#L252) · 252
- [Runtime._close_worker](../blind_fate/runtime/engine.py#L261) · 261
- [Runtime._stop_after_commit_error](../blind_fate/runtime/engine.py#L266) · 266
- [Runtime.close](../blind_fate/runtime/engine.py#L272) · 272
- [Runtime.snapshot](../blind_fate/runtime/engine.py#L276) · 276
- [Runtime.stats](../blind_fate/runtime/engine.py#L281) · 281
- [Runtime.limit_violations](../blind_fate/runtime/engine.py#L299) · 299
- [Runtime._decode_candidate](../blind_fate/runtime/engine.py#L304) · 304
- [Runtime._contract_rejected](../blind_fate/runtime/engine.py#L337) · 337
- [Runtime.accept](../blind_fate/runtime/engine.py#L342) · 342
- [Runtime._prepare](../blind_fate/runtime/engine.py#L346) · 346
- [Runtime._check_batch](../blind_fate/runtime/engine.py#L369) · 369
- [Runtime._recover_worker](../blind_fate/runtime/engine.py#L381) · 381
- [Runtime._stop_after_replacement_error](../blind_fate/runtime/engine.py#L397) · 397
- [Runtime.accept_many](../blind_fate/runtime/engine.py#L404) · 404
- [Runtime._commit](../blind_fate/runtime/engine.py#L444) · 444
- [Runtime.history](../blind_fate/runtime/engine.py#L452) · 452
- [Runtime._page](../blind_fate/runtime/engine.py#L470) · 470

## [blind_fate/runtime/fast_journal.py](../blind_fate/runtime/fast_journal.py)

启动时从已核验的 SQLite 存档恢复，无需读取检查点覆盖的历史前缀。

直接依赖 contracts、journal

- [FastVerifiedJournal](../blind_fate/runtime/fast_journal.py#L10) · 10
- [FastVerifiedJournal.checkpoint](../blind_fate/runtime/fast_journal.py#L13) · 13
- [FastVerifiedJournal.load_checkpoint](../blind_fate/runtime/fast_journal.py#L29) · 29
- [FastVerifiedJournal._load_legacy](../blind_fate/runtime/fast_journal.py#L48) · 48
- [FastVerifiedJournal._match](../blind_fate/runtime/fast_journal.py#L54) · 54
- [FastVerifiedJournal._read_tail](../blind_fate/runtime/fast_journal.py#L86) · 86
- [FastVerifiedJournal._write](../blind_fate/runtime/fast_journal.py#L93) · 93
- [FastVerifiedJournal._after_append](../blind_fate/runtime/fast_journal.py#L107) · 107

## [blind_fate/runtime/history.py](../blind_fate/runtime/history.py)

读完记录或提前退出时关闭迭代器。

直接依赖 codec、contracts

- [decode_result](../blind_fate/runtime/history.py#L15) · 15
- [_checked_rows](../blind_fate/runtime/history.py#L37) · 37
- [read_rows](../blind_fate/runtime/history.py#L50) · 50

## [blind_fate/runtime/journal.py](../blind_fate/runtime/journal.py)

每个文件对应一份会话配置。记录位置、快照和处理结果在同一个事务内提交。

直接依赖 contracts

- [_transaction](../blind_fate/runtime/journal.py#L17) · 17
- [write_journal_index](../blind_fate/runtime/journal.py#L27) · 27
- [checkpoint_seal](../blind_fate/runtime/journal.py#L35) · 35
- [_prepare](../blind_fate/runtime/journal.py#L39) · 39
- [Journal](../blind_fate/runtime/journal.py#L64) · 64
- [Journal.__init__](../blind_fate/runtime/journal.py#L65) · 65
- [Journal.checkpoint](../blind_fate/runtime/journal.py#L77) · 77
- [Journal.rows](../blind_fate/runtime/journal.py#L96) · 96
- [Journal._iter_rows](../blind_fate/runtime/journal.py#L99) · 99
- [Journal._fold](../blind_fate/runtime/journal.py#L117) · 117
- [Journal.commit](../blind_fate/runtime/journal.py#L123) · 123
- [Journal._insert](../blind_fate/runtime/journal.py#L126) · 126
- [Journal.commit_many](../blind_fate/runtime/journal.py#L131) · 131
- [Journal._after_append](../blind_fate/runtime/journal.py#L151) · 151
- [Journal.close](../blind_fate/runtime/journal.py#L154) · 154
- [CheckpointJournal](../blind_fate/runtime/journal.py#L158) · 158
- [CheckpointJournal.__init__](../blind_fate/runtime/journal.py#L161) · 161
- [CheckpointJournal.commit_many](../blind_fate/runtime/journal.py#L167) · 167
- [CheckpointJournal.rows](../blind_fate/runtime/journal.py#L176) · 176
- [CheckpointJournal.load_checkpoint](../blind_fate/runtime/journal.py#L185) · 185
- [CheckpointJournal._after_append](../blind_fate/runtime/journal.py#L204) · 204
- [VerifiedJournal](../blind_fate/runtime/journal.py#L225) · 225
- [VerifiedJournal.__init__](../blind_fate/runtime/journal.py#L228) · 228
- [VerifiedJournal.bind](../blind_fate/runtime/journal.py#L236) · 236
- [VerifiedJournal._absorb](../blind_fate/runtime/journal.py#L241) · 241
- [VerifiedJournal._seal](../blind_fate/runtime/journal.py#L247) · 247
- [VerifiedJournal._verify_prefix](../blind_fate/runtime/journal.py#L250) · 250
- [VerifiedJournal.load_checkpoint](../blind_fate/runtime/journal.py#L270) · 270
- [VerifiedJournal.rows](../blind_fate/runtime/journal.py#L278) · 278
- [VerifiedJournal.confirm](../blind_fate/runtime/journal.py#L290) · 290
- [VerifiedJournal._write](../blind_fate/runtime/journal.py#L305) · 305
- [VerifiedJournal.commit_many](../blind_fate/runtime/journal.py#L316) · 316
- [VerifiedJournal._after_append](../blind_fate/runtime/journal.py#L329) · 329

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

## [blind_fate/runtime/paths.py](../blind_fate/runtime/paths.py)

根据宿主根目录和 Source 的规范编码确定本地日志路径。

直接依赖 codec、contracts

- [_directory](../blind_fate/runtime/paths.py#L12) · 12
- [_file](../blind_fate/runtime/paths.py#L20) · 20
- [development_path](../blind_fate/runtime/paths.py#L30) · 30
- [progress_path](../blind_fate/runtime/paths.py#L34) · 34
- [check_path](../blind_fate/runtime/paths.py#L43) · 43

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

每个运行实例可独立选择是否保存进度和写开发日志。

直接依赖 contracts、diagnostics、engine、fast_journal、journal、paths

- [_check_options](../blind_fate/runtime/recording.py#L19) · 19
- [_storage](../blind_fate/runtime/recording.py#L38) · 38
- [RecordingRuntime](../blind_fate/runtime/recording.py#L54) · 54
- [RecordingRuntime.__init__](../blind_fate/runtime/recording.py#L57) · 57
- [RecordingRuntime.diagnostic_error](../blind_fate/runtime/recording.py#L91) · 91
- [RecordingRuntime.diagnostic_dropped](../blind_fate/runtime/recording.py#L96) · 96
- [RecordingRuntime.history](../blind_fate/runtime/recording.py#L100) · 100
- [RecordingRuntime._finish](../blind_fate/runtime/recording.py#L108) · 108
- [RecordingRuntime._stop](../blind_fate/runtime/recording.py#L117) · 117

## [blind_fate/runtime/worker.py](../blind_fate/runtime/worker.py)

一次启动对应唯一子进程和管道。仅父进程读写数据库。

直接依赖 codec、contracts、deadline

- [_Decoder](../blind_fate/runtime/worker.py#L37) · 37
- [_Decoder.__init__](../blind_fate/runtime/worker.py#L40) · 40
- [_Decoder.__call__](../blind_fate/runtime/worker.py#L44) · 44
- [Port](../blind_fate/runtime/worker.py#L52) · 52
- [Port.fileno](../blind_fate/runtime/worker.py#L53) · 53
- [Port.poll](../blind_fate/runtime/worker.py#L54) · 54
- [Port.recv_bytes](../blind_fate/runtime/worker.py#L55) · 55
- [Port.send_bytes](../blind_fate/runtime/worker.py#L56) · 56
- [Port.recv](../blind_fate/runtime/worker.py#L57) · 57
- [Port.close](../blind_fate/runtime/worker.py#L58) · 58
- [_WindowsPipe](../blind_fate/runtime/worker.py#L61) · 61
- [_WindowsPipe.__init__](../blind_fate/runtime/worker.py#L64) · 64
- [_WindowsPipe.__reduce__](../blind_fate/runtime/worker.py#L67) · 67
- [_wire_rows](../blind_fate/runtime/worker.py#L74) · 74
- [_results](../blind_fate/runtime/worker.py#L79) · 79
- [_ReplayRules](../blind_fate/runtime/worker.py#L86) · 86
- [_ReplayRules.__init__](../blind_fate/runtime/worker.py#L89) · 89
- [_start](../blind_fate/runtime/worker.py#L95) · 95
- [_stop_if_orphaned](../blind_fate/runtime/worker.py#L124) · 124
- [unpack_response](../blind_fate/runtime/worker.py#L133) · 133
- [_run](../blind_fate/runtime/worker.py#L153) · 153
- [_evaluate_request](../blind_fate/runtime/worker.py#L167) · 167
- [_evaluate_item](../blind_fate/runtime/worker.py#L184) · 184
- [serve](../blind_fate/runtime/worker.py#L207) · 207
- [_reply](../blind_fate/runtime/worker.py#L234) · 234
- [Worker](../blind_fate/runtime/worker.py#L247) · 247
- [Worker.__init__](../blind_fate/runtime/worker.py#L248) · 248
- [Worker._guard](../blind_fate/runtime/worker.py#L278) · 278
- [Worker.boot](../blind_fate/runtime/worker.py#L287) · 287
- [Worker.evaluate](../blind_fate/runtime/worker.py#L300) · 300
- [Worker.evaluate_many](../blind_fate/runtime/worker.py#L307) · 307
- [Worker.close](../blind_fate/runtime/worker.py#L317) · 317
- [Worker._stop_process](../blind_fate/runtime/worker.py#L323) · 323

# SDK 和插件

## [sdk/bridge/blind_fate_bridge/__init__.py](../sdk/bridge/blind_fate_bridge/__init__.py)

宿主侧接口。计算模块只依赖 blind_fate_sdk.v2。

直接依赖 .assembly、.catalog、typing

- [__getattr__](../sdk/bridge/blind_fate_bridge/__init__.py#L13) · 13
- [__dir__](../sdk/bridge/blind_fate_bridge/__init__.py#L22) · 22

## [sdk/bridge/blind_fate_bridge/adapter.py](../sdk/bridge/blind_fate_bridge/adapter.py)

只做接口转换。会话配置、时间、持久化与输入检查由宿主管理。

直接依赖 .contracts、blind_fate、blind_fate.runtime.ContractError、blind_fate.runtime.VersionedRules、blind_fate_hooks.v1、blind_fate_sdk.v2、dataclasses、typing

- [to_sdk](../sdk/bridge/blind_fate_bridge/adapter.py#L15) · 15
- [observe](../sdk/bridge/blind_fate_bridge/adapter.py#L19) · 19
- [Read](../sdk/bridge/blind_fate_bridge/adapter.py#L25) · 25
- [Read.__call__](../sdk/bridge/blind_fate_bridge/adapter.py#L29) · 29
- [Apply](../sdk/bridge/blind_fate_bridge/adapter.py#L43) · 43
- [Apply.initial](../sdk/bridge/blind_fate_bridge/adapter.py#L48) · 48
- [Apply.validate_replay](../sdk/bridge/blind_fate_bridge/adapter.py#L51) · 51
- [Apply.advance](../sdk/bridge/blind_fate_bridge/adapter.py#L55) · 55

## [sdk/bridge/blind_fate_bridge/assembly.py](../sdk/bridge/blind_fate_bridge/assembly.py)

装配运行层插件，使用独立于发行包版本的历史标识。

直接依赖 .adapter、.catalog、.contracts、blind_fate、blind_fate.runtime.Plugin、blind_fate.validation.validate_record、blind_fate_sdk.v2、collections.abc、contextlib、hashlib、importlib.metadata、json、typing

- [AssemblyLog](../sdk/bridge/blind_fate_bridge/assembly.py#L31) · 31
- [AssemblyLog.handle_error](../sdk/bridge/blind_fate_bridge/assembly.py#L34) · 34
- [AssemblyLog.loaded](../sdk/bridge/blind_fate_bridge/assembly.py#L35) · 35
- [AssemblyLog.load_failed](../sdk/bridge/blind_fate_bridge/assembly.py#L36) · 36
- [_report](../sdk/bridge/blind_fate_bridge/assembly.py#L40) · 40
- [_loading](../sdk/bridge/blind_fate_bridge/assembly.py#L49) · 49
- [_records](../sdk/bridge/blind_fate_bridge/assembly.py#L59) · 59
- [_key](../sdk/bridge/blind_fate_bridge/assembly.py#L77) · 77
- [_decoder](../sdk/bridge/blind_fate_bridge/assembly.py#L81) · 81
- [_ruleset](../sdk/bridge/blind_fate_bridge/assembly.py#L90) · 90
- [_compose](../sdk/bridge/blind_fate_bridge/assembly.py#L104) · 104
- [_revision](../sdk/bridge/blind_fate_bridge/assembly.py#L125) · 125
- [connect](../sdk/bridge/blind_fate_bridge/assembly.py#L154) · 154

## [sdk/bridge/blind_fate_bridge/catalog.py](../sdk/bridge/blind_fate_bridge/catalog.py)

读取发行包元数据时不导入模块。只激活明确选定的提供者。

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

列出已安装的模块或核对指定的模块组合，期间不访问存储。

直接依赖 .assembly、.catalog、argparse、blind_fate

- [_list](../sdk/bridge/blind_fate_bridge/cli.py#L10) · 10
- [main](../sdk/bridge/blind_fate_bridge/cli.py#L16) · 16

## [sdk/bridge/blind_fate_bridge/contracts.py](../sdk/bridge/blind_fate_bridge/contracts.py)

显式进行局部 Pluggy 注册，不全局扫描插件，也不逐帧调用钩子。

直接依赖 .catalog、.registration、blind_fate_hooks.v1、importlib.metadata、inspect、pluggy、typing

- [_resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L14) · 14
- [resolve](../sdk/bridge/blind_fate_bridge/contracts.py#L38) · 38
- [valid](../sdk/bridge/blind_fate_bridge/contracts.py#L49) · 49

## [sdk/bridge/blind_fate_bridge/events.py](../sdk/bridge/blind_fate_bridge/events.py)

每个独立进程只运行一个选定的 Pluggy 插件，与写入者分开。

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

每个选中的入口都有自己的 Pluggy 管理器。

直接依赖 .catalog、importlib.metadata、pluggy

- [select](../sdk/bridge/blind_fate_bridge/registration.py#L10) · 10
- [load](../sdk/bridge/blind_fate_bridge/registration.py#L20) · 20

## [sdk/hooks/blind_fate_hooks/__init__.py](../sdk/hooks/blind_fate_hooks/__init__.py)

契约提供者使用 blind_fate_hooks.v1。此包不依赖宿主。

直接依赖 无


## [sdk/hooks/blind_fate_hooks/events.py](../sdk/hooks/blind_fate_hooks/events.py)

用于在应用外读取已提交结果的 Pluggy 钩子。

直接依赖 pluggy

- [Specification](../sdk/hooks/blind_fate_hooks/events.py#L11) · 11
- [Specification.after_commit](../sdk/hooks/blind_fate_hooks/events.py#L13) · 13

## [sdk/hooks/blind_fate_hooks/v1.py](../sdk/hooks/blind_fate_hooks/v1.py)

每个 schema 只能有一个契约提供者。校验器须为纯函数、结果确定，并能在新进程中使用。

直接依赖 collections.abc、dataclasses、pluggy

- [Contract](../sdk/hooks/blind_fate_hooks/v1.py#L15) · 15
- [Specification](../sdk/hooks/blind_fate_hooks/v1.py#L20) · 20
- [Specification.get_contract](../sdk/hooks/blind_fate_hooks/v1.py#L22) · 22

## [sdk/blind_fate_sdk/__init__.py](../sdk/blind_fate_sdk/__init__.py)

显式导入支持的接口代际，例如从 blind_fate_sdk.v2 导入。

直接依赖 无


## [sdk/blind_fate_sdk/v2.py](../sdk/blind_fate_sdk/v2.py)

为独立发行的同步解码器和规则提供稳定契约。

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
