# 发布流程

[首页](../../README.md) · [English](RELEASING.md) · [版本与兼容](../../docs/compatibility.md) · [更新记录](../../CHANGELOG.zh-CN.md) · [发布规则](../../docs/design.md#版本与发布规则) · [开发验证](../README.md)

在干净的工作树根目录执行命令。记录包含四个发行包、development-tools 目录、测试和 API 快照的提交。验证和构建必须使用同一次提交。

## 发布范围与版本

内核工作树包含四个独立编号的正式发行包。准备发布前，对照内核的 `docs/compatibility.md` 核对各包的 `pyproject.toml`。

发布名称为 **Blind Fate 0.4.6 · V2 · P1**，安装版本为 `blind-fate==0.4.6`，Git 标签为 `v0.4.6`。V2 表示当前模块 SDK 代际，P1 概括插件接口。发布说明应逐项列出受影响的能力、各自的当前代际以及实际支持的代际。

只给发生变化的发行包升版。本次发布把 `blind-fate` 升至 0.4.6，把 `blind-fate-bridge` 升至 2.1.2。Bridge 在装配时可选接收日志对象。为了通过异常类型区分契约拒绝，要求 `blind-fate>=0.4.6,<0.5`。使用较旧的兼容运行层时继续用 Bridge 2.1.1。切换版本时，工作进程应随宿主一起重启。打标签前，检查 `tests.test_modes` 覆盖的全部四种组合，确认正常流量不会增加开发日志记录，并用旧版 SQLite 存档副本验证升级和回退两个方向都能重开。

计算插件和模块声明所用 SDK 代际的版本范围，例如 `blind-fate-sdk>=2,<3`。契约和事件插件声明所用 hooks 代际的版本范围，例如 `blind-fate-hooks>=1.1,<2`。同时提供两种能力的包要声明两个范围。使用 Runtime 和 Store 公开 API 的存储扩展，应声明兼容这些 API 的 `blind-fate` 版本范围。各提供者保留独立的发行包版本。

一起构建并验证四个发行包，以核对它们之间的兼容性。只上传本次选定且版本尚未发布的发行包。

`development-tools/fixtures/report`（`blind-fate-report`）仅供本地安装测试，严禁发布。所有兼容性测试材料和模拟升级包均应排除在发布产物之外。

## 准备并验证候选版本

1. 对每个有变化的包，同步更新 `pyproject.toml` 和对应包的 `__init__.py` 中的版本号（`__version__`）。更新变更记录、内核的 `docs/compatibility.md` 及受影响的依赖约束。分别确认展示名称、安装版本、Git 标签和各接口代际。独立验证 SQLite 格式、可选索引和外部 PostgreSQL 格式。明确要调整依赖范围时，按审阅过的声明同步更新 `development-tools/tools/sdkgraph.py` 中的 `PROJECTS` 基线。审查公开 API 快照。只有明确要变更契约，且已经编写文档并补齐兼容性测试，才可修改快照。核对各包归属及内核 `docs/design.md` 中的规则。
2. 确认四个项目均声明 `license = "MIT"` 和 `license-files = ["LICENSE"]`。每个项目的 `LICENSE` 必须包含根目录许可证全文，并且字节完全相同。
3. 使用 CPython 3.11 至 3.15，在工作树以外的开发环境中安装验证和发布工具。`build` 和 `twine` 只供开发与发布使用，禁止放入任何包的运行时依赖。

   ```powershell
   python -m pip install -r development-tools/requirements-dev.txt
   python -m pip install build twine
   ```

4. 在版本控制中确定最终候选提交，用 `git status --short` 确认工作树干净。从仓库根目录运行完整验证，并要求该提交通过全部受支持的 CI 组合。

   ```powershell
   python -B -X utf8 development-tools/verify.py .
   ```

任何命令失败都要停止。在 PowerShell 中，每次运行原生命令后都应先用 `$LASTEXITCODE` 检查退出码，再继续下一步。验证后只要改动了源码或元数据，就必须重新验证。

### 兼容性验证已经执行的检查

`tools.verify` 包含 `tools.compat_check`。兼容性验证使用临时目录和已经安装的构建依赖，离线完成。它为每个正式发行包构建 sdist，分别从源码副本和 sdist 构建 wheel，再比较两份 wheel 解压后所有成员的完整内容。ZIP 时间戳、压缩细节和 RECORD 行顺序不影响比较。

验证器还会对照源码声明核对以下产物属性。

- 每个声明的许可证文件都存在且非空，在 sdist 和两份 wheel 中的字节均与源码相同。sdist 顶层的 `PKG-INFO` 和每份 wheel 的 `METADATA` 必须与声明的包名、版本、许可表达式、许可证文件、Python 版本要求和依赖一致。
- wheel 内的 Python 文件和 `py.typed` 必须与每个明确声明的包目录下直属的源码文件一致。预期文件清单不会自动包含未声明的子包。即使两份 wheel 恰好遗漏相同文件，对照源码也能发现。
- `WHEEL` 元数据版本为 1.0，声明 purelib，且仅有一个与文件名匹配的 `py3-none-any` 标签，不带构建标签。wheel 成员限于已声明的 Python 模块、类型标记文件、许可证文件和可识别的发行元数据。以后新增包资源时，必须明确列出源文件并增加字节比对测试。
- wheel 中各入口的分组、名称和目标映射必须与声明的脚本、图形界面脚本和入口一致。
- wheel 内 RECORD 对每个必需文件只记录一次，哈希值和大小准确。RECORD 自身的哈希值和大小留空。支持签名文件的标准例外规则。

元数据规范化只处理本仓库采用的声明。检查器接受 Core Metadata 2.4，不具备通用的依赖要求解析能力。兼容性验证还会检查隔离安装、插件安装与卸载、重放、同代模拟升级和回退。模拟升级不能证明与某个实际尚未发布的版本兼容。

这些检查只覆盖临时生成的兼容性验证产物，不检查之后任意创建的输出目录。仍需对最终上传文件执行 `twine check` 和下文的产物验证。

## 分别构建四套产物

验证通过后，使用外部发布环境，从刚刚检出的干净工作树构建，检出的必须是验证通过的那次提交。这样可以避免重复使用构建目录、egg-info 或其他验证残留。在根目录只运行一次 `python -m build` 仅会构建 `blind-fate`。

从新检出的仓库根目录运行下面的 PowerShell 命令。每次尝试都选择工作树之外的新产物目录。命令会拒绝复用已有目录。

```powershell
$ReleaseArtifacts = Join-Path (Split-Path (Get-Location).Path -Parent) 'blind-fate-release-candidate'
if (Test-Path -LiteralPath $ReleaseArtifacts) {
    throw 'Choose a new, empty release artifact directory.'
}
New-Item -ItemType Directory -Path $ReleaseArtifacts | Out-Null

python -m build --outdir "$ReleaseArtifacts/blind-fate" .
python -m build --outdir "$ReleaseArtifacts/blind-fate-sdk" ./sdk
python -m build --outdir "$ReleaseArtifacts/blind-fate-hooks" ./sdk/hooks
python -m build --outdir "$ReleaseArtifacts/blind-fate-bridge" ./sdk/bridge
```

默认的 `build` 命令先生成 sdist，再从该 sdist 构建 wheel。每个目录必须且只能包含该发行包相应版本的预期 wheel 和 sdist 各一份。直接从源码构建的对照 wheel 和所有测试材料都要放在待上传目录以外。记录构建结果时同时记录 Python 和构建工具的版本。默认隔离构建可能会安装构建依赖，网络受限时请使用获准的软件包源或预先准备好的本地 wheel 仓库。

## 验证最终文件

分别对四个独立的产物目录执行 Twine 检查，每条命令都要核对退出码。

```powershell
python -m twine check --strict "$ReleaseArtifacts/blind-fate/*"
python -m twine check --strict "$ReleaseArtifacts/blind-fate-sdk/*"
python -m twine check --strict "$ReleaseArtifacts/blind-fate-hooks/*"
python -m twine check --strict "$ReleaseArtifacts/blind-fate-bridge/*"
```

批准上传这些确切的文件之前，请完成以下检查并保留结果。

1. 检查两种归档格式。sdist 必须包含项目完整的 `LICENSE`，wheel 必须在 `.dist-info/licenses/` 目录下包含该文件，均与源码逐字节一致。检查 `PKG-INFO` 和 `METADATA` 中的名称、独立版本、`License-Expression`、`License-File`、`Requires-Python`、`Requires-Dist` 是否符合预期。对最终 wheel 再执行上文的源码文件、入口和 RECORD 检查。单靠 Twine 检查通过无法确认这些属性。
2. 在每个支持的 Python 版本下，在工作树外创建干净环境，分别安装最终 wheel 和最终 sdist。显式指定产物的确切路径。安装 sdist 时用 `--no-cache-dir` 禁用 pip 的 wheel 缓存，防止缓存中的 wheel 取代现场构建。明确指定配套产物和经批准的依赖版本，避免软件包索引悄悄替换成另一个 Blind Fate 版本。

   如果只发布部分包，还要搭配此前已经发布的其他包版本重复上述安装。能取得已发布的原始安装文件时，使用这些确切文件。如果配套包在 GitHub 上只发布了源码，则从已发布的标签构建，记录源码修订号，并注明这些检查以源码构建为依据。配套文件都应放在上传目录之外。记录每次测试用到的文件名和 SHA-256 校验值。

3. 运行 `python -m pip check`，分别进行内核、SDK 和 hooks 的隔离导入检查，再检查完整的桥接组合。使用临时生成的模拟数据，逐组记录安装版本，以及启动、重放、追加和回退的结果。检查 `FastVerifiedJournal` 的首次核验和检查点匹配时的启动路径。确认诊断模式启动时无需读取自己的输出。需要用报表示例测试插件时，保留在本地。只有外部插件自身的安装和恢复检查通过，才能将相应组合列为已验证。
4. 确认产物目录中仅保留指定包版本已获批准的文件。记录准确的文件名和 SHA-256 校验值。再次核对受版本控制的源码相对于已验证提交没有变化。任何重建都会产生一套新产物，必须重新审批。

## 打标签并发布获批的包

创建附注标签，明确标识通过验证的提交、待发布的包和版本。内核可使用 `v0.4.6`。独立发布 SDK、hooks 或桥接层时，使用包含包名且无歧义的标签，并在发布说明中记录对应关系。

标签、源码元数据、最终产物元数据和发布说明一致后才能发布。优先使用可信发布机制，减少对长期令牌的依赖。逐包指定已经获批的 wheel 和 sdist 的确切路径上传。需要配套发布时，先发布依赖包，再发布桥接层。把获批的产物和校验值附在发布页面上。

严禁在未先限定获批且尚未发布的包版本时，用覆盖全部四个目录的通配符上传。禁止在工作树有未提交改动时发布。即使已从软件包索引删除文件，也不得重复使用已发布的版本号。禁止用 `--skip-existing` 掩盖版本冲突。若上传只完成了一部分，重试前先检查索引，绝不覆盖已有文件。如果上传内容需要更正，提升相关包的版本，重新执行验证和产物审批。

最后，从发布渠道下载已发布文件，核验校验值，重新执行隔离安装和最小化的 Runtime、重放、恢复检查。对未改动且存在已发布文件的配套包，使用先前记录的发布产物校验值。仅通过 GitHub 发布时，核对附件，并记录哪些配套包从源码安装。记录发布结果以及是否已在软件包索引发布。
