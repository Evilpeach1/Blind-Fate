# Blind Fate

Blind Fate 是处理有序输入、状态变化和故障恢复的软件内核。核心和运行层只依赖 Python 标准库。支持 Python 3.12 和 3.13。

| 目录 | 用途 |
| --- | --- |
| [blind_fate](blind_fate/) | 校验输入，调用解码器和规则，返回结果，重放历史 |
| [blind_fate/runtime](blind_fate/runtime/) | 可选的独立工作进程、超时、SQLite 存储和实时快照 |
| [sdk](sdk/) | 独立安装的插件接口、数据校验和插件加载 |
| [tests](tests/) 和 [tools](tools/) | 回归测试、接口检查、依赖检查和压力测试 |

## 安装和检查

在独立 Python 环境中，从项目根目录运行。只使用内核时执行第一行即可。

```powershell
python -m pip install .
python -m pip install ./sdk ./sdk/hooks ./sdk/bridge
```

开发检查在源码目录运行。检查结果输出到控制台，测试数据库和缓存放在临时目录。

```powershell
python -m pip install -r requirements-dev.txt
python -B -X utf8 -m tools.verify
```

## 接口

`Session(config, decode, rules)` 负责同步处理。`Runtime(plugin, path)` 负责规则进程和持久化。Windows 下在 `if __name__ == "__main__"` 中启动运行层。可运行的最小用例见 [tests/sensor.py](tests/sensor.py)。

编写插件前请查看[限额与超限处理](docs/design.md#limits)，了解序号不连续时规则最多能返回多少条原因码、每批能处理多少数据，以及遇到哪些错误后必须重新打开 `Runtime`。

## 插件

给已有应用增加报表、统计或导出功能时，可以在独立 Python 环境里安装 [Pluggy 插件](docs/plugins.md)。每个插件单独启动，只读已提交的结果。安装、升级或卸载这类插件无需更改原程序、规则和存档。仓库提供[可安装的报表示例](examples/report/)。

解码器和规则使用 `blind_fate_sdk.v2`。数据校验使用 `blind_fate_hooks.v1` 的 `get_contract` 钩子。运行 `blind-fate-modules list` 查看解码器和规则，运行 `blind-fate-events list` 查看处理结果的插件。接入方式见[插件集成测试](tests/test_plugins.py)。

内核 0.4.1。SQLite 文件格式 2（`application_id=0x42464146`、`user_version=2`）。只读接口单独从 `blind_fate.runtime.reader` 导入。

[接口约定](docs/design.md) · [依赖图](docs/CODEGRAPH.md)
