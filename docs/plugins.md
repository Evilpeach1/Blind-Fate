# 给已有应用安装 Pluggy 插件

使用 SQLite 保存结果的应用可以单独增加报表、统计和导出功能。原应用照常运行。每个插件用自己的 Python 环境和进程，按提交顺序读取结果。安装包本身不会启用插件。

## 试运行报表

在项目根目录打开 PowerShell。以下命令新建一个独立的 Python 环境，将[报表插件](../examples/report/)和读取结果所需的包安装到该环境。无需在原应用中安装它们。

```powershell
$folder = Join-Path $env:TEMP ([guid]::NewGuid().ToString("N"))
python -m venv $folder
$python = Join-Path $folder "Scripts/python.exe"
$events = Join-Path $folder "Scripts/blind-fate-events.exe"
& $python -m pip install . ./sdk ./sdk/hooks ./sdk/bridge ./examples/report
& $events list
```

用项目自带的传感器示例在临时目录生成两条记录。已有存档时也可以直接把 `$db` 设为它的路径，跳过生成步骤。

```powershell
$db = Join-Path $folder "sensor.db"
& $python -c "from pathlib import Path; from tests.sensor import demo; import sys; demo(Path(sys.argv[1]))" $db
& $events run report $db --after 0
```

报表每条记录输出一行 JSON。第二条读数触发一个事件。

```json
{"offset": 2, "status": "accepted", "notes": [], "events": 1}
```

| 目的 | 命令 |
| --- | --- |
| 从启动时的末尾开始，等待新记录 | `& $events run report $db --follow` |
| 读取位置 25 之后的记录，到启动时的末尾为止 | `& $events run report $db --after 25` |
| 接着上次完成的位置继续，并等待新记录 | `& $events run report $db --after 25 --follow` |
| 同名时指定发行包 | `& $events run report $db --distribution blind-fate-report --follow` |

按 Ctrl+C 停止该插件。升级时，在这个环境安装新版本，再单独启动它。卸载示例插件使用 `& $python -m pip uninstall blind-fate-report`。其他插件可以继续运行。

## 编写插件

在 Python 包的 `pyproject.toml` 中声明入口。完整示例见 [pyproject.toml](../examples/report/pyproject.toml)。

```toml
[project.entry-points."blind_fate.events.v1"]
report = "blind_fate_report"
```

在 `blind_fate_report.py` 中编写同步函数。

```python
from blind_fate_hooks.events import hookimpl

@hookimpl
def after_commit(result):
    print(result.entry.offset, result.status, len(result.events))
```

[Pluggy](https://pluggy.readthedocs.io/en/stable/) 提供插件管理、注册和调用接口。钩子名称与参数由宿主声明。这里的 `after_commit(result)` 定义在 [blind_fate_hooks.events](../sdk/hooks/blind_fate_hooks/events.py)。`hookimpl` 和 `hookspec` 直接使用 Pluggy 的标记。支持 `specname`、`wrapper` 和省略不需要的参数。

每个独立命令只加载一个指定的入口。需要自己管理插件时，`blind_fate_bridge.events.load(name, distribution=...)` 返回原生 [PluginManager](https://pluggy.readthedocs.io/en/stable/api_reference.html)。直接在原应用中调用 `load` 或 `manager.hook` 会在当前进程执行插件代码。需要进程隔离时使用上面的命令。

## 数据和失败处理

- 每条已提交的 `Result` 都会送给插件，包括拒绝和中断。只需要业务事件时，使用 `result.messages()` 取得 `(EventId, event)`。回滚的批次没有记录。恢复或查询原应用不会触发任何插件。
- 读取端无需导入应用里的自定义数据类。这些值会转成 `blind_fate.runtime.reader.Record`，`name` 为原类名，`dict(value.fields)` 可按字段名取值。数字、元组和内置类型保持原有表示。写入和恢复时仍须注册自定义类型。
- `--follow` 在末尾每 0.1 秒检查一次。每次查询结束即关闭连接，随后才调用插件。多个进程仍共享磁盘和系统资源。插件抛异常时命令报告插件名和失败位置并退出。插件卡住时可以单独终止它。
- 插件自行保存最后成功处理的 `result.entry.offset` 和 `result.entry.config`。重启时使用对应存档和 `--after`。未指定 `--after` 的 `--follow` 会跳过停机期间的记录。重试可能重复处理，写入外部系统时应使用会话和位置，或使用 `EventId` 去重。
- 只安装可信插件。运行命令以只读方式打开存档，进程仍有当前系统账户的权限。需要限制文件访问时使用单独的系统账户和文件权限。

## 会改变计算结果的插件

解码器和规则分别使用 `blind_fate.decoder.v2` 与 `blind_fate.rules.v2`。校验器使用 `blind_fate.contract.v1` 和 `get_contract(schema)`。这些接口继续通过 `connect(source, decoder=..., rules=...)` 明确选择。同组同名的实现会被拒绝，避免悄悄替换原模块。变更规则语义时应使用新版本标识并验证历史数据。仅使用内存中的 `Session` 或自定义存储时，以上 SQLite 命令无法直接读取数据。
