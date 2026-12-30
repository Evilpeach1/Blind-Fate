# AI 开发规则

[首页](README.md) · [English](AGENTS.md) · [开发工具](development-tools/README.md) · [模块开发规范](development-tools/docs/module-development.zh-CN.md)

本文是中文译本。实际维护入口仍是仓库根目录的 [AGENTS.md](AGENTS.md)。任何准备修改本仓库的 AI 智能体都必须先阅读该文件。

## 开发工具

使用本次检出中与源码配套的 `development-tools/`。在仓库外的 Python 环境中安装 `development-tools/requirements-dev.txt` 所列依赖。临时产物一律放在工作树外。生产包必须独立于开发工具。

从仓库根目录运行 `python -B -X utf8 development-tools/verify.py .` 执行完整验证。只需执行某项检查时，在命令末尾追加对应参数。

| 追加参数 | 用途 |
| --- | --- |
| `context --query Session.accept` | 定位符号 |
| `quick` | 运行静态检查 |
| `unittest tests.test_review` | 运行审查回归用例 |
| `interface` | 核对接口快照 |
| `codegraph --check` | 检查依赖 |
| `codegraph` | 重新生成源码索引 |
| `negative` | 运行变异测试 |
| `bench` | 测量性能 |
| `compat_check` | 隔离构建 |

从其他目录运行时，验证脚本和目标目录均使用绝对路径。下游应用、模块和插件的接入方法见[开发工具指南](development-tools/README.md)。执行项目命令前先查看其内容。

## 修改前

1. 阅读 [`README.md`](README.md)、[`docs/design.md`](docs/design.md)、[`docs/plugins.md`](docs/plugins.md) 和 [`docs/CODEGRAPH.md`](docs/CODEGRAPH.md)。
2. 运行与改动直接相关的最小测试命令，记录基线结果。
3. 说明准备改变的行为、必须保持的不变量和涉及的文件。
4. 引入新的导入项前，先查看依赖图。

## 模块边界

- `blind_fate` 是确定性内核，禁止导入可选运行层、SDK、桥接层或应用。
- `session.py` 协调输入准入、解码与规则转换。不要在这里添加存储、进程间通信、模块发现或报告功能。
- `validation.py`、`values.py`、`admission.py` 和 `transition.py` 负责纯领域校验与状态转换。
- `blind_fate.runtime` 负责进程隔离、持久化、恢复、消息分帧和运行时诊断。
- `sdk`、`hooks` 和 `bridge` 是扩展包。不要把它们的契约移入内核。
- `tools` 可以检查或验证仓库。生产代码禁止从 `tools` 导入任何内容。

SDK 和 hooks 是独立的契约包，都不得导入内核或运行层。Bridge 可以依赖 SDK、hooks、运行层和内核。运行层可以依赖内核。内核不得反向导入上述上层模块。

应用宿主可以使用桥接层、运行层和内核的公开 API。外部计算模块和钩子提供者遵循[插件指南](docs/plugins.md)中的依赖规则。除上述包边界外，还要遵守各模块的导入允许清单。

## 变更规则

- 保持重放结果确定、记录字节编码规范唯一、偏移量单调递增、结果和检查点原子提交。
- 公开签名、记录字段顺序、SQLite 表结构、进程间通信帧布局和错误码都属于契约。
- 契约变更必须明确版本或迁移方案，补齐文档和兼容性测试。只有明确要改变公开 API 且已评估兼容性时，才能更新 API 快照。
- 优先新增职责单一的模块或接口，避免不断扩大协调模块。新增模块时遵循[注册步骤](development-tools/docs/module-development.zh-CN.md#注册模块)。
- 不得用宽泛的异常处理掩盖失败，也不得悄悄修改旧数据。
- 新增依赖前，必须在文档中说明标准库和现有包为何无法满足需求。

## 验证矩阵

| 变更类型 | 必须执行的验证 |
| --- | --- |
| 领域逻辑或校验 | 定向测试、边界测试、属性测试、变异测试、完整验证 |
| 运行层或进程间通信 | 进程退出与恢复测试、畸形帧测试、超时测试、完整验证 |
| 日志存储或编解码 | 规范编码、损坏、回滚、重放和兼容性测试、完整验证 |
| 公开 API | API 快照、类型检查、公开导入项检查、文档核对、完整验证 |
| 性能 | 改动前后各运行一次基准测试，检查正确性，确认持久性和重放能力未退化 |
| 发布 | 构建 wheel 和 sdist，执行 `twine check`，在干净环境中安装，逐项核对 `development-tools/docs/RELEASING.md` 中的[发布清单](development-tools/docs/RELEASING.zh-CN.md) |

## 最终报告要求

列出已修改的文件、保持的不变量、执行过的命令和结果、已知限制，以及是否已提交或推送工作树中的改动。明确说明哪些事项尚未验证，不得声称一切完美。
