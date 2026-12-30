# Blind Fate

*遵从那盲目的命运。*

### 让不懂代码的人，也能长期维护自己用 AI 开发的软件。

[Design](docs/design.en.md) · [Plugins](docs/plugins.en.md) · [Compatibility](docs/compatibility.en.md) · [Changelog](CHANGELOG.md) · [AI rules](AGENTS.md) · [Modules](development-tools/docs/module-development.md) · [Tools](development-tools/README.en.md) · [Code map](docs/CODEGRAPH.en.md) · [Release](development-tools/docs/RELEASING.md) · [Security](SECURITY.md)<br>
[架构设计](docs/design.md) · [插件开发](docs/plugins.md) · [版本兼容](docs/compatibility.md) · [更新记录](CHANGELOG.zh-CN.md) · [AI 规则](AGENTS.zh-CN.md) · [模块规范](development-tools/docs/module-development.zh-CN.md) · [开发工具](development-tools/README.md) · [依赖图](docs/CODEGRAPH.md) · [发布流程](development-tools/docs/RELEASING.zh-CN.md) · [安全策略](SECURITY.zh-CN.md)

## 为什么做 Blind Fate

**我想让一个完全不懂编程的人，在不具备软件工程知识的情况下，也能通过 AI 开发出具有专业工程结构的软件。**

我希望你只需要说清楚想做什么、做成什么样。新功能该放在哪个模块，模块之间怎么配合，改完怎么检查旧功能，这些事都应该有一套现成的工程规范和工具来管。

我不想每换一个 AI，就得重新教它一遍怎么维护这个项目。也不想把代码质量寄托在某个模型的工程经验、一段精心编写的提示词，或一份迟早会丢失的聊天记录上。

所以我把能由程序检查的规矩写进了 Blind Fate 的内核、接口和开发工具里。内核会检查每一步的输入和结果。AI 要是让内核直接依赖某个应用的插件，依赖检查就会指出是哪一行。要是改了公开接口，验证工具也会列出改动前后的差异。

**即使删掉所有聊天记录，这些规矩也还在项目里。**

## 我想搭建的生态

我希望有一天，你告诉 AI 想做一个软件，或者给现有软件加个功能，它会先找找有没有合适的模块。能直接用的，就接进来。还缺哪一块，就按公开接口把那一块写出来。

比如，你为一款游戏做了战绩统计。后来做第二款游戏，只要两款游戏都能提供这个模块需要的对局结果，同一套统计功能就能接着用。复用一个已经验证过的模块，既能缩短开发周期，也能减少 AI 反复阅读和改写代码时消耗的 token。

我希望 Blind Fate 的内核始终专心做好少数基础工作，保持公开接口和行为稳定。插件和应用模块可以由不同的人独立开发、测试和发布。

现在已有两个独立扩展，都采用 MIT 许可。

- [`blind-fate-compat`](https://github.com/Evilpeach1/blind-fate-compat) 把已有的纯 Python 状态逻辑接入 SDK v2，方便老项目逐步接入。
- [`blind-fate-store-postgresql`](https://github.com/Evilpeach1/blind-fate-store-postgresql) 让多个进程或主机共用 PostgreSQL 存储。插件 0.1.1 目前支持内核 0.4.3 和 0.4.4。

[查看扩展兼容范围](docs/compatibility.md#独立插件的已验证组合) · [开发自己的模块](docs/plugins.md)

## 邀请你一起建设 Blind Fate

你花了几天才调好的一个小模块，也许正是另一个人找了很久的东西。哪怕目前只有你一个人在用，我也很想邀请你把它分享出来。

如果你写过插件、适配器或存储后端，欢迎在 [Issues](https://github.com/Evilpeach1/Blind-Fate/issues) 里贴一个例子，讲讲它解决了什么问题、接入时哪一步最费劲。如果已经准备好了示例和测试，也欢迎直接[提交 PR](https://github.com/Evilpeach1/Blind-Fate/pulls)。

如果你不会写代码，我同样想听听你的经历。上一次让 AI 加功能时，它把哪个原本好用的地方改坏了？你是怎么发现的？把当时的操作和你期望的结果写下来，就能帮我们设计一个以后每次改动都能重复检查的例子。

## 内核介绍

Blind Fate 是一个只依赖 Python 标准库的确定性状态内核。程序员可以直接在自己的应用里使用它，无需接入 AI。

在一款回合制游戏里，玩家这一步能不能走、走完轮到谁，由你写的规则决定。内核按顺序处理每一步，给规则传入当前状态和观察值，返回新的状态和事件。

- **测试和实际运行共用一套规则。** 用 `Session` 在内存里跑测试，需要进程隔离和存档时，把同一套规则交给 `Runtime`。
- **结果和进度一起保存。** 内置 SQLite 存储把一批结果和最新快照放在同一个事务里提交。写入中断后，应用可以从最后一次成功提交的位置继续。
- **重放能定位第一次出现差异的地方。** 改过代码后，在相同配置下完整重放旧存档的副本，可以查出从哪一步开始结果变了。历史里没出现过的情况，还需要单独写测试。

### 性能实测

| 场景 | 测试规模 | 平均吞吐量 |
| --- | ---: | ---: |
| 内存计算，状态为单个整数 | 50,000 条 | 36,129 条/秒 |
| 内存计算，状态为 64 个整数的元组 | 50,000 条 | 28,385 条/秒 |
| 独立工作进程计算，SQLite 逐条提交 | 200 条 | 68.8 条/秒 |
| 独立工作进程计算，SQLite 每批提交 32 条 | 1,600 条 | 999.3 条/秒 |

每条结果都要立即落盘时，单次提交平均用时 14.5 毫秒。如果手头已有 32 条输入，整批提交平均用时 32.0 毫秒，吞吐量约为逐条提交的 **14.5 倍**。同一批的结果会在整批提交成功后一起返回。

打开一份含 **10 万条记录** 的 SQLite 存档时，`VerifiedJournal` 启动耗时中位数为 **1.08 秒**，`FastVerifiedJournal` 为 **0.42 秒**。两者都使用与规则版本匹配的检查点，恢复出的状态相同。快速启动省去了对早期记录的逐条核验，适用于可信存档。

以上是 2026-12-30 在 Windows 10、CPython 3.12.0、SQLite 3.42.0 上的单机测试。规则只做整数累加，SQLite 使用 `DELETE` 日志模式和 `EXTRA` 同步级别。启动测试各运行 6 次，未清空文件缓存。实际速度取决于业务规则、数据大小和磁盘。

[运行最小示例](docs/design.md#最小示例) · [查看基准脚本](development-tools/tools/bench.py) · [了解快速启动的条件](docs/design.md#从已核验的最新提交快启)

## 给 AI 的第一条消息

复制这句话发给 AI，把方括号里的内容换成自己的需求。

```text
我不会写代码，想用 Blind Fate 长期维护这个项目，请帮我实现【你需要的功能】。
```

## 给现有应用加模块

在干净的源码副本根目录安装内核、SDK、钩子和桥接层，再查看当前环境能找到哪些模块。

```sh
python -m pip install . ./sdk ./sdk/hooks ./sdk/bridge
python -m pip check
blind-fate-modules list
```

只开发解码器或规则，可以单独安装 SDK。只写契约或事件插件，可以单独安装 hooks。宿主按名称和接口代际选择模块，缺少实现或同名实现有多个时，装配会停止。

[模块开发指南](docs/plugins.md) · [只读报表插件示例](docs/plugins.md#只读事件插件)

## 安全与适用范围

只加载你信任的插件。工作进程可以隔离崩溃，帮助程序从超时中恢复，但插件仍有当前系统账户的权限。报告安全问题时请使用[私下报告渠道](SECURITY.zh-CN.md#报告安全问题)，并用模拟数据复现。

内置 SQLite 每份存档只允许一个写入者。已提交的历史只追加，恢复和查询依赖这些记录，请勿直接删改。存档可能包含业务数据，备份和副本也需要保护。完整性检查能发现意外损坏，但无法防范有权同时改写历史和摘要的人。

游戏画面、界面、网络和设备操作由应用负责。使用外部数据库时，复制、故障切换和高可用由部署方负责。

## 参与维护

修改内核前，请先读 [AI 开发规则](AGENTS.zh-CN.md) 和[模块开发规范](development-tools/docs/module-development.zh-CN.md)。修复问题时，先留下一个能复现它的测试。提交 PR 时，写清楚改动前后的结果，以及哪些旧行为已经核对过。

在仓库外创建并激活 Python 虚拟环境，然后从仓库根目录运行以下命令。

```sh
python -m pip install -r development-tools/requirements-dev.txt
python -B -X utf8 development-tools/verify.py . context --query Session.accept
python -B -X utf8 development-tools/verify.py . quick
python -B -X utf8 development-tools/verify.py .
```

`quick` 只做静态检查，最后一条命令运行完整验证。涉及性能的改动，用 `python -B -X utf8 development-tools/verify.py . bench` 在相同条件下复测。

[开发工具](development-tools/README.md) · [依赖图](docs/CODEGRAPH.md) · [发布流程](development-tools/docs/RELEASING.zh-CN.md) · [MIT 许可](LICENSE)
