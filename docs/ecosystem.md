# Blind Fate ecosystem

The kernel is meant to stay conservative and dependable. Versioned SDKs define how extensions connect to it. Plugins and application modules add capabilities around that stable base, so a new feature does not have to become a kernel change.

You can describe an idea to an AI in ordinary language. It can look for a suitable module or build one against a supported SDK contract. The goal is a growing ecosystem where people can add features in small, reviewable pieces and keep each project's rules understandable.

## Current layers

| Layer | Package or example | Role | Current version and support |
| --- | --- | --- | --- |
| Kernel | [`blind-fate`](https://github.com/Evilpeach1/Blind-Fate) | Deterministic state transitions, recovery, and the built-in SQLite journal | 0.4.4, CPython 3.11–3.15 |
| SDK contract | `blind-fate-sdk`, `blind-fate-hooks`, `blind-fate-bridge` | Versioned interfaces for rules, hooks, and assembling selected modules | 2.0.1, 1.1.1, and 2.1.1 in the 0.4.4 source tree |
| Plugin | [`blind-fate-compat`](https://github.com/Evilpeach1/blind-fate-compat) | Adapts existing pure Python state functions to SDK v2 | 0.1.0, CPython 3.12–3.13, MIT |
| Plugin | [`blind-fate-store-postgresql`](https://github.com/Evilpeach1/blind-fate-store-postgresql) | Shared PostgreSQL storage and a multi-writer client | 0.1.0, CPython 3.12–3.13, PostgreSQL 17+, MIT |
| Example module | [`blind-fate-report`](../examples/report/) | Reads committed results in a separate process | 1.0.0 example, installed from the source tree |

The kernel's built-in SQLite journal has one writer per journal. The PostgreSQL plugin supports multiple processes or hosts writing to the same database and schema. It does not provide database replication, high availability, failover, or exactly-once external side effects.

## How components belong together

The plugin repositories are independent, versioned projects. They are part of the Blind Fate ecosystem through their explicit SDK or kernel dependency, upstream links, and compatibility documentation. They are not Git branches or GitHub forks of the kernel repository.

Each plugin pins the upstream source revision it was tested against in `pyproject.toml`. `blind-fate-compat` depends on the SDK contract and can remain independent of kernel runtime and storage. `blind-fate-store-postgresql` currently pins Blind Fate 0.4.3. The kernel's wider Python support does not automatically extend to either plugin. Check each package's declared Python and service requirements before installing it.

The example report module is available in the main source tree and is not a separately published package. Other application modules can be developed against the matching SDK contracts and released on their own.

## Add a component

An extension should say which contract it uses, which upstream versions it supports, and what Python or service versions it requires. It should include a focused example and tests for the behavior it adds. Keep its package and license information in that repository, then link it here and back to the relevant Blind Fate documentation.

The current plugins are MIT licensed. See the [`blind-fate-compat` license](https://github.com/Evilpeach1/blind-fate-compat/blob/main/LICENSE) and [`blind-fate-store-postgresql` license](https://github.com/Evilpeach1/blind-fate-store-postgresql/blob/main/LICENSE).

## Blind Fate 生态

内核会保持保守、稳定，专心把基础能力做好。配套的版本化 SDK 规定插件和应用模块如何接入。插件与模块在稳定的底座上继续扩展能力，新功能可以独立开发，不必都变成内核改动。

你可以用日常语言告诉 AI 想做什么。它可以先找适合的已有模块，也可以按受支持的 SDK 契约开发新模块。我们希望逐步形成一个能持续扩展的生态，让功能由一个个清楚、可测试、容易接手的组件组成。

## 目前的组成

| 层次 | 包或示例 | 用途 | 当前版本与支持范围 |
| --- | --- | --- | --- |
| 内核 | [`blind-fate`](https://github.com/Evilpeach1/Blind-Fate) | 确定性状态转移、恢复和内置 SQLite 日志 | 0.4.4，CPython 3.11–3.15 |
| SDK 契约 | `blind-fate-sdk`、`blind-fate-hooks`、`blind-fate-bridge` | 为规则、钩子和模块装配提供版本化接口 | 0.4.4 源码中的版本分别为 2.0.1、1.1.1 和 2.1.1 |
| 插件 | [`blind-fate-compat`](https://github.com/Evilpeach1/blind-fate-compat) | 把已有的纯 Python 状态函数接入 SDK v2 | 0.1.0，CPython 3.12–3.13，MIT |
| 插件 | [`blind-fate-store-postgresql`](https://github.com/Evilpeach1/blind-fate-store-postgresql) | 共享 PostgreSQL 存储和多写者客户端 | 0.1.0，CPython 3.12–3.13，PostgreSQL 17+，MIT |
| 示例模块 | [`blind-fate-report`](../examples/report/) | 在独立进程中读取已提交结果 | 1.0.0 示例，从主项目源码安装 |

内置 SQLite 日志在每份日志上只允许一个写入者。PostgreSQL 插件允许多个进程或主机写入同一个数据库和 schema。插件不提供数据库复制、高可用、故障切换，也不保证外部副作用恰好执行一次。

## 组件如何关联

插件仓库是独立维护、独立版本的项目。它们通过明确声明的 SDK 或内核依赖、上游链接和兼容说明，成为 Blind Fate 生态的一部分。它们不是内核仓库里的 Git 分支，也不是 GitHub fork。

每个插件都在 `pyproject.toml` 中固定经过验证的上游源码版本。`blind-fate-compat` 依赖 SDK 契约，因此可以独立于内核运行时和存储层。`blind-fate-store-postgresql` 当前固定依赖 Blind Fate 0.4.3。内核支持更多 Python 版本，不代表插件自动支持相同范围。安装前请核对每个包声明的 Python 和服务端要求。

报表模块示例在主项目源码中，目前不是单独发布的发行包。其他应用模块可以按匹配的 SDK 契约开发，并独立发布。

## 一起增加生态组件

新扩展应写清使用的接口契约、支持的上游版本，以及 Python 或服务端要求。最好附上聚焦的示例和覆盖新增行为的测试。包和许可证信息放在自己的仓库里，再从这里和 Blind Fate 文档中互相链接。

目前两个插件都采用 MIT 许可，详见 [`blind-fate-compat` 许可证](https://github.com/Evilpeach1/blind-fate-compat/blob/main/LICENSE)和 [`blind-fate-store-postgresql` 许可证](https://github.com/Evilpeach1/blind-fate-store-postgresql/blob/main/LICENSE)。
