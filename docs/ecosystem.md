# Blind Fate ecosystem

The kernel is meant to stay conservative and dependable. Versioned SDKs define how extensions connect to it. Plugins and application modules add capabilities around that stable base, so a new feature does not have to become a kernel change.

You can describe an idea to an AI in ordinary language. It can look for a suitable module or build one against a supported SDK contract. The goal is a growing ecosystem where people can add features in small, reviewable pieces and keep each project's rules understandable.

## Current layers

| Layer | Package or example | Role |
| --- | --- | --- |
| Kernel | [`blind-fate`](https://github.com/Evilpeach1/Blind-Fate) | Deterministic state transitions, recovery, and the built-in SQLite journal |
| SDK and bridge | `blind-fate-sdk`, `blind-fate-hooks`, `blind-fate-bridge` | Versioned interfaces for rules, hooks, and assembling selected modules |
| Plugin | [`blind-fate-compat`](https://github.com/Evilpeach1/blind-fate-compat) | Adapts existing pure Python state functions to SDK v2 |
| Plugin | [`blind-fate-store-postgresql`](https://github.com/Evilpeach1/blind-fate-store-postgresql) | Shared PostgreSQL storage and a multi-writer client |
| Teaching example | [`blind-fate-report`](../examples/report/) | Reads committed results in a separate process |

Select package versions using the [compatibility table](compatibility.md).

The kernel's built-in SQLite journal has one writer per journal. The PostgreSQL plugin supports multiple processes or hosts writing to the same database and schema. It does not provide database replication, high availability, failover, or exactly-once external side effects.

## How components belong together

The plugin repositories are independent, versioned projects. They are part of the Blind Fate ecosystem through their explicit SDK or kernel dependency, upstream links, and compatibility documentation. They are not Git branches or GitHub forks of the kernel repository.

Computational plugins and application modules declare their compatible SDK generation. Contract and event plugins do the same for hooks. Storage extensions declare the host versions they support through the Runtime and Store APIs. The kernel, the SDK packages, and each extension have independent release versions. A compatible change to recording in the kernel leaves the SDK generations and provider dependency ranges unchanged.

When selecting a compatible combination, check the artifact's dependency metadata along with its Python and service requirements.

The example report module is available in the main source tree and is not a separately published package. Other application modules can be developed against the matching SDK contracts and released on their own.

## Add a component

An extension should say which contract it uses, which upstream versions it supports, and what Python or service versions it requires. It should include a focused example and tests for the behavior it adds. Keep its package and license information in that repository, then link it here and back to the relevant Blind Fate documentation.

The current plugins are MIT licensed. See the [`blind-fate-compat` license](https://github.com/Evilpeach1/blind-fate-compat/blob/main/LICENSE) and [`blind-fate-store-postgresql` license](https://github.com/Evilpeach1/blind-fate-store-postgresql/blob/main/LICENSE).

## Blind Fate 生态

内核会保持保守、稳定，专心把基础能力做好。配套的版本化 SDK 规定插件和应用模块如何接入。插件与模块在稳定的底座上继续扩展能力，新功能可以独立开发，不必都变成内核改动。

你可以用日常语言告诉 AI 想做什么。它可以先找适合的已有模块，也可以按受支持的 SDK 契约开发新模块。我们希望逐步形成一个能持续扩展的生态，让功能由一个个清楚、可测试、容易接手的组件组成。

## 目前的组成

| 层次 | 包或示例 | 用途 |
| --- | --- | --- |
| 内核 | [`blind-fate`](https://github.com/Evilpeach1/Blind-Fate) | 确定性状态转移、恢复和内置 SQLite 日志 |
| SDK 与桥接 | `blind-fate-sdk`、`blind-fate-hooks`、`blind-fate-bridge` | 为规则、钩子和模块装配提供版本化接口 |
| 插件 | [`blind-fate-compat`](https://github.com/Evilpeach1/blind-fate-compat) | 把已有的纯 Python 状态函数接入 SDK v2 |
| 插件 | [`blind-fate-store-postgresql`](https://github.com/Evilpeach1/blind-fate-store-postgresql) | 共享 PostgreSQL 存储和多写者客户端 |
| 教学示例 | [`blind-fate-report`](../examples/report/) | 在独立进程中读取已提交结果 |

发行版本与实测范围集中列在[兼容表](compatibility.md)。

内置 SQLite 日志在每份日志上只允许一个写入者。PostgreSQL 插件允许多个进程或主机写入同一个数据库和 schema。插件不提供数据库复制、高可用、故障切换，也不保证外部副作用恰好执行一次。

## 组件如何关联

插件仓库是独立维护、独立版本的项目。它们通过明确声明的 SDK 或内核依赖、上游链接和兼容说明，成为 Blind Fate 生态的一部分。它们不是内核仓库里的 Git 分支，也不是 GitHub fork。

计算插件和应用模块声明兼容的 SDK 代际，契约和事件插件声明兼容的 hooks 代际。调用 Runtime 和 Store 接口的存储扩展声明兼容的宿主范围。内核、SDK 各包及各扩展独立编号。像这次只给内核增加记录模式，SDK 代际和模块依赖范围继续保持不变。

选组合时请核对安装包的依赖声明，以及 Python 和服务端要求。

报表模块示例在主项目源码中，目前不是单独发布的发行包。其他应用模块可以按匹配的 SDK 契约开发，并独立发布。

## 一起增加生态组件

新扩展应写清使用的接口契约、支持的上游版本，以及 Python 或服务端要求。最好附上聚焦的示例和覆盖新增行为的测试。包和许可证信息放在自己的仓库里，再从这里和 Blind Fate 文档中互相链接。

目前两个插件都采用 MIT 许可，详见 [`blind-fate-compat` 许可证](https://github.com/Evilpeach1/blind-fate-compat/blob/main/LICENSE)和 [`blind-fate-store-postgresql` 许可证](https://github.com/Evilpeach1/blind-fate-store-postgresql/blob/main/LICENSE)。
