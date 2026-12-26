# 推广 Blind Fate

## 先把 GitHub 页面补齐

仓库目前没有 About 描述、Topics 或 Release。先在仓库主页右侧的 About 设置这些内容：

- 描述：`A replayable Python state and event kernel for AI-built projects.`
- Topics：`python`、`ai-coding`、`agentic-coding`、`event-sourcing`、`sqlite`、`replay`、`developer-tools`
- Website：暂时留空。项目还没有独立文档站，README 和 docs 已经够用。

README 顶部已经有项目横幅和快速说明。等准备好第一版发布时，再创建一个 GitHub Release，写清楚版本、Python 支持范围、安装命令和已知限制。当前包版本是 0.4.2，发布标签前先确认代码、版本号和 CHANGELOG 对得上。

## 介绍时先讲遇到的问题

“AI 编程内核”对没看过项目的人不够具体。可以从这个场景开始：一个项目改了很多轮，也换过模型。几个月后回来，连自己都难判断新功能有没有破坏旧规则。Blind Fate 把输入顺序、状态变化和已提交事件放进可重放的边界里，方便人和 AI 接着维护。

别承诺“项目永远能维护”或“AI 不会改坏”。内核能把一部分行为固定下来并核对历史，业务规则仍然要由应用作者定义，插件也必须可信。

## 可以直接改用的介绍

### 中文短版

我做了 Blind Fate，因为 AI 帮项目加功能很快，过一阵子再回来维护却容易看不清状态和规则是怎么变的。它是一个 Python 状态与事件内核，把输入顺序、状态变化和已提交结果放进可重放的日志里。项目还早，当前支持 Python 3.12/3.13，使用 SQLite，每份历史只允许一个写入者。欢迎看看示例，告诉我哪些地方难懂或不适合你的项目。

项目：https://github.com/Evilpeach1/Blind-Fate

### 英文短版

I built Blind Fate for a problem I kept seeing in AI-assisted projects. Features pile up, models change, and a few weeks later it's hard to tell how the app got into its current state. Blind Fate is a small Python state and event kernel with an SQLite journal you can check by replaying it. It's early, supports Python 3.12 and 3.13, and uses one writer per history. The README has a runnable example. I'd appreciate feedback from anyone maintaining a project this way.

https://github.com/Evilpeach1/Blind-Fate

## 去哪里找第一批读者

先找正在用 AI coding agent 做长期项目的人，而不是泛泛地发“求 Star”。适合尝试的地方包括 GitHub Discussions、Reddit 的相关开发社区、Hacker News 的 Show HN、V2EX、掘金，以及你本来就在参与的 Discord 或论坛。每个平台先读规则，再用当地读者习惯的语言写一版。

发帖内容最好包含一个真实的维护痛点、一个能在几分钟内跑的例子、项目明确不负责的事情，以及一个具体问题。比如“你会把哪些状态变化放进可重放日志？”比“欢迎支持项目”更容易得到有用回复。

不要批量复制同一段文案，也别在无关讨论里贴链接。去回答确实相关的问题，先把问题说清楚，再在有帮助时补上项目链接。反馈如果暴露了 README、API 或安装流程的问题，先修复再继续推广。

## 两周试跑

1. 发布前先跑 `python -B -X utf8 -m tools.verify`，检查安装步骤和快速示例。
2. 写一篇短的项目介绍，配上 README 示例的终端输出或一张流程图。说明目前版本和单写者限制。
3. 选两个最相关、且允许项目展示的社区。分别按社区语境改写，不要机械转贴。
4. 一周后看访问来源、Stars、Issues 和提问。记录读者卡住的地方，优先修文档或示例。
5. 只有当版本边界清楚、变更记录完整时再发布 Release。不要为了看起来成熟而跳过限制说明。

## 每次发布后记下这些

记发布日期、分享位置、仓库访问量、Star 变化、安装或示例问题，以及收到的具体意见。Star 数受曝光和时间影响，短期涨跌不能单独说明项目是否有用。更值得跟踪的是有没有陌生人成功跑通示例、提出可复现问题，或愿意在自己的项目里试用。
