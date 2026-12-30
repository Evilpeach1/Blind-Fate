# Blind Fate 0.4.6 · V2 · P1

[首页](../README.md) · [English](compatibility.en.md) · [接口代际](#接口代际与能力) · [数据格式](#数据格式) · [独立插件实测](#独立插件的已验证组合) · [更新记录](../CHANGELOG.zh-CN.md)

本版安装包为 `blind-fate==0.4.6`，Git 标签为 [`v0.4.6`](https://github.com/Evilpeach1/Blind-Fate/releases/tag/v0.4.6)。`V2` 和 `P1` 用于说明接口代际，发布包名、依赖约束和标签中不追加这些标记。

## 发行包

| 发行包 | 源码版本 | 直接依赖 |
| --- | --- | --- |
| blind-fate | 0.4.6 | 无 |
| blind-fate-sdk | 2.0.1 | 无 |
| blind-fate-hooks | 1.1.1 | pluggy>=1.6,<2 |
| blind-fate-bridge | 2.1.2 | blind-fate-sdk>=2,<3、blind-fate-hooks>=1.1,<2、blind-fate>=0.4.6,<0.5、pluggy>=1.6,<2 |

这四个包声明 CPython 3.11 至 3.15。内置 SQLite 日志和 Reader 要求 SQLite 3.37.0 或以上。发布支持范围与实际验收结果分别记录，发布前按同一提交的[发布清单](../development-tools/docs/RELEASING.zh-CN.md)核对产物。

0.4.6 新增每条流独立选择保存进度日志和开发日志的能力。已有 `Runtime(plugin, path)` 和存储接口保持原样。`RecordingRuntime` 旧调用仍默认只保留内存进度。开发日志改用异步生命周期和故障记录，停止输出完整回执。旧诊断文件无需也不能用于恢复。依赖逐条结果的报表应显式读取保存进度日志。Bridge 2.1.2 的 `connect` 可选接收装配日志。此版使用运行层 0.4.6 新增的 `ContractError` 区分契约拒绝与业务拒绝。仍用 0.4.4 或 0.4.5 的应用可保留 Bridge 2.1.1。内部调试通信限同版本父子进程，存档格式保持不变。详见[运行模式与调试模式](design.md#运行模式与调试模式)。

内核 0.4.6 和 Bridge 2.1.2 的恢复修正保留了存储身份、SQLite 格式 2、SDK v2 和钩子接口。重放版本纳入契约提供者及具体校验器身份。已有库首次使用新 Bridge 时可能需要完整重放。旧版本和新版本均应先在一致副本上验证。拒绝恢复时保留原库，不删除索引重试。已在旧版错误确认的损坏无法仅靠新版本还原，须与可信备份核对。

## 接口代际与能力

| 标记 | 接口 | 约定 |
| --- | --- | --- |
| V2 | 模块 SDK v2 | `blind_fate_sdk.v2`、`blind_fate.decoder.v2`、`blind_fate.rules.v2` |
| P1 | Runtime/Store v1 | `Runtime`、`Store`、`BatchStore`、`CheckpointStore`、`VerifiedStore`。0.4.5 新增可选的 `RecordingRuntime` 与 `FastVerifiedJournal`，既有签名与存储协议继续使用 v1。 |
| P1 | 契约钩子 v1 | `blind_fate.contract.v1` |
| P1 | 事件钩子 v1 | `blind_fate.events.v1` |

P1 是对外介绍插件接口时使用的总览。插件按实际使用的能力及代际判断兼容。计算模块依赖 SDK，钩子插件依赖 hooks，直接调用运行时或实现存储的扩展声明宿主包范围。兼容修复和可选新增只提升改动包的安装版本。需要破坏既有调用约定时，为受影响的接口开新代际，记录兼容路径和测试。其他接口保持自己的代际。

### 当前代际与实际支持

0.4.6 的计算模块当前代际为 V2，实际也只装配 V2。已核对本仓 `v0.4.1` 至 `v0.4.4` 的 SDK 和计算入口，未发现已发行的 V1 计算模块契约。钩子名称中的 v1 属于 P1 插件接口。

未来若引入 V3 且已有 V2 用户，优先评估由 Bridge 保留独立的 V2 和 V3 入口。先用已发行的 V2 模块验证装配、历史重放和回退，再声明支持两个代际。包版本与展示名不能自行证明向下兼容。为计算模块增加适配入口时，沿用未改变的 P1 存储与钩子契约。

## 数据格式

| 数据 | 当前格式或身份 |
| --- | --- |
| SQLite 存档 | 格式 2。0.4.5 可另建 `fast_tip_v1` 快启索引，旧表、日志字节和读取接口保持不变。 |
| PostgreSQL 插件存档 | 格式 6。由该插件管理。 |
| 应用数据 | 模块作者负责 `schema` 和语义 `revision`。改变包版本不会自动迁移旧数据。 |

## 独立插件的已验证组合

以下为插件仓库交付并在 Windows 实测的组合。使用其他版本或操作系统时，按插件自己的安装声明和测试记录判断。

| 插件的对外版本名 | 安装版本 | 已验证的上游 | 环境与范围 |
| --- | --- | --- | --- |
| blind-fate-compat 0.1.1 · P1 | 0.1.1 | SDK 2.0.0、2.0.1 | Windows CPython 3.12、3.13。只接入 V2 SDK，SDK 2.0.1 不变时无需随内核升版。 |
| blind-fate-store-postgresql 0.1.1 · P1 | 0.1.1 | 内核 0.4.3、0.4.4 | Windows CPython 3.12、3.13，PostgreSQL 17。接入 Runtime/Store v1，已验证格式 6 的重开、追加和回退。包依赖为 `blind-fate>=0.4.3,<=0.4.4`。 |

PostgreSQL 插件还未声明支持 0.4.5 或 0.4.6。应在最终内核源码上做安装、恢复、追加和回退验证，再发布插件的依赖更新。
