# Blind Fate 开发工具

[首页](../README.md) · [English](README.en.md) · [在内核中使用](#在内核中使用) · [接入下游项目](#接入下游项目)

在同一次检出中使用 `verify.py`、测试、六份 API 快照和安装测试材料。它们不参与四个发行包的运行。修改内核请读 [AGENTS.md](../AGENTS.md)、[模块规范](docs/module-development.zh-CN.md)和[发布检查](docs/RELEASING.zh-CN.md)。开发独立应用、插件或模块可直接看[接入下游项目](#接入下游项目)。

## 在内核中使用

在仓库外创建 Python 3.11 至 3.15 环境并激活。以下命令从仓库根目录执行。也可以把脚本路径和目标目录 `.` 都换成绝对路径，从任意目录调用。

```powershell
python -m pip install -r development-tools/requirements-dev.txt
python -m pip check
python -B -X utf8 development-tools/verify.py . context --query Session.accept
python -B -X utf8 development-tools/verify.py . quick
python -B -X utf8 development-tools/verify.py . unittest tests.test_review
python -B -X utf8 development-tools/verify.py .
```

查一个符号时用 `context --query`，最多显示 12 条定位结果。根据文件和行号读相关代码，避免把整个依赖图贴进对话。修改后先跑对应测试，再按 [验证矩阵](../AGENTS.md#verification-matrix)执行完整检查。只需静态反馈时用 `quick`。

| 追加到目标目录后的参数 | 内核中的行为 |
| --- | --- |
| `context` | 显示入口、分层、常用命令和文档位置 |
| `quick` | 依赖、公开接口、Ruff 检查与格式、Pyflakes 和 mypy，未运行测试 |
| `codegraph --check` | 核对内核、运行层、SDK、hooks、桥接层依赖以及目录、错误码、CI 和源码索引 |
| `codegraph --query Session.accept` | 按符号名定位，支持 `--limit 5` |
| `codegraph` | 重新生成[中文依赖图](../docs/CODEGRAPH.md)和[英文依赖图](../docs/CODEGRAPH.en.md)。模块说明有变化时，同步更新 `development-tools/tools/graph_text.py` 的两种语言，提交前审阅差异。 |
| `interface` | 对比 `tools/api/` 中的公开签名，禁止自动改写 |
| `unittest tests.test_project` | 只测下游工具。可换成模块、类或单个测试方法。省略名称时发现全部测试 |
| `negative` | 在临时副本注入缺陷，仅断言失败算检出 |
| `bench` | 测量会话和单条、批量提交。可用 `--smoke` 缩短运行，或选择 `--compare-ipc`、`--compare-startup` |
| `compat_check` | 构建并核对四个包、隔离安装、插件装卸、升级和回退。跨解释器演练追加 `--interpreters python3.11 python3.12` 等不同小版本的路径 |
| `verify` 或省略 | 完整验证，含常规、压力、覆盖率、进程恢复、故障注入、基准冒烟和安装兼容性 |

## 接入下游项目

工具入口使用 Python 3.11+ 标准库，项目可以用任意语言。保留项目自己的编译、测试和发布流程，选一个已有目录作为目标。**先审查可信项目的命令再运行**，这些命令有当前用户的权限。`context` 和 `context --query` 仅读取文件。

例如，在内核仓库根目录为一个已有的 Rust 模块接入原生测试。只需安装项目自己的工具链，无需为下游模式安装内核的开发依赖。

```powershell
python -B -X utf8 development-tools/verify.py ../meter init --kind module --language Rust --test cargo test --locked
python -B -X utf8 development-tools/verify.py ../meter context
python -B -X utf8 development-tools/verify.py ../meter context --query decode
python -B -X utf8 development-tools/verify.py ../meter quick
python -B -X utf8 development-tools/verify.py ../meter verify
```

`init` 只在目标目录新建 `blind-fate.tools.json`，已有文件会拒绝覆盖。`--kind` 可选 `app`、`plugin`、`module`。`--language` 是说明文字。把 `--test` 或 `--adapter` 放在最后，后续参数原样作为命令数组。例如 Go 应用可用 `--kind app --language Go --test go test ./...`。路径含空格时把每个参数分别加引号。

### 项目配置

最小配置示例适用于已使用 Node.js 测试的应用。

```json
{
  "version": 1,
  "kind": "app",
  "language": "JavaScript",
  "commands": {"unittest": ["node", "--test"]}
}
```

- `components` 把项目相对路径映射到直接依赖的路径列表。例如 `{"src/app":["src/core"],"src/core":[]}`。默认检查当前目录，初始化时优先选已有的 `src`。工具核对路径、缺失依赖和环。语言专属的实际导入检查应配置 `commands.codegraph`。
- `context --query 词语` 和 `codegraph --query 词语` 在声明的路径中查找文本，最多 12 行，每行摘要最多 140 字符。目录搜索跳过隐藏项、常见构建和依赖目录、超过 1 MiB 的文件和非 UTF-8 文本。可缩小 `components` 减少扫描。
- `contracts` 列出应冻结的文件，例如 `["api/event.proto","api/schema.json"]`。首次使用 `interface --snapshot` 创建 `blind-fate.api.json`，审阅后一并纳入版本控制。后续 `interface` 检查文件集合及 SHA-256，换行变化也会被检测。作有意变更时先评审兼容性并保留旧基线，新快照不会覆盖已有文件。
- `commands` 下可配置 `codegraph`、`interface`、`unittest`、`negative`、`compat_check`、`bench` 六种原生检查。每个值是一个参数数组，工作目录为目标项目根目录。`"{python}"` 表示运行工具的解释器。工具不拼接 shell 命令。退出码 0 表示原生命令成功，由项目保证实际覆盖范围。
- `timeout` 是每次启动的超时秒数，默认 120，可设 1 至 3600。默认只报状态、耗时或失败输出末尾 1500 字节，追加 `--verbose` 查看原生命令输出或适配器的标准错误。
- 下游 `quick` 运行已配置的依赖、接口和单元测试，`verify` 运行所有已配置阶段，遇错停止并返回非零状态。两者都要求原生单元测试或正向用例。未配置的阶段会列出，单独调用未配置的检查会失败。只做了下游验证时，不能据此声明内核验证通过。

### 用同一批输入检查不同语言

已有可执行程序时，可用 `init --kind plugin --language JavaScript --adapter node src/adapter.cjs` 生成两条起步用例。适配器从标准输入逐行读 UTF-8 JSON，每行在标准输出写一个 JSON 值，诊断写到标准错误。下例可保存到目标项目的 `src/adapter.cjs` 试跑，接入时把判断替换为真实模块调用。

```javascript
const readline = require("node:readline");
readline.createInterface({input: process.stdin}).on("line", line => {
    const {value} = JSON.parse(line);
    const out = Number.isInteger(value) ? {value, status: "accepted"} : {status: "rejected"};
    console.log(JSON.stringify(out));
});
```

`adapter` 是命令数组，`cases` 是按输入顺序排列的用例，每项包含唯一 `name`、`input`、`expect` 和可选的 `"negative": true`。将生成的示例换成自己的验收条件。原生命令与适配器可以同时配置，两者都必须通过。

| 命令 | 对适配器的检查 |
| --- | --- |
| `unittest` | 按顺序发送正向用例并核对预期值 |
| `negative` | 单独发送负向用例并核对预期拒绝结果。程序崩溃、非零退出或缺行都算失败 |
| `compat_check` | 在两个新进程分别运行全部用例，逐行核对冻结预期。可加 `"reference": ["./previous-adapter"]` 让旧版或另一语言的实现也核对同一批预期 |
| `bench` | 新进程运行五次并核对输出，报告含启动开销的整批耗时中位数 |

每次适配器运行的标准输出最多 8 MiB。对象键顺序不影响比对，重复键、非有限数、行数变化和类型变化会失败。需要精确表达大整数或小数时约定使用字符串。各阶段独立启动，应让用例可独立运行。带状态的流程可以把完整输入序列作为单个用例提交。

这是开发期黑盒验证。它不改变 [Blind Fate 插件接口](../docs/plugins.md)、存档编码或进程通信协议。非 Python 组件要接入现有宿主仍需适配层。验证真实插件装卸、跨版本存档或本地变异测试时，请分别提供项目的原生命令。
