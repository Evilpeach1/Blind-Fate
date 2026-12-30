"""Paired module summaries for the generated dependency graphs.

One side of each pair must match the source docstring. A changed description
requires review of the translation before either graph can be published.
"""

_SUMMARIES = (
    (
        "通用、同步、无外部依赖的软件内核。",
        "General-purpose synchronous kernel with no external dependencies.",
    ),
    (
        "同一时刻只处理一次调用。忙时立即返回错误，处理完成后更新会话状态。",
        "Handles one call at a time. Concurrent calls fail immediately. The session updates its state on completion.",
    ),
    (
        "按历史记录重建会话。记录缺失或重放结果不一致时终止恢复。",
        "Rebuilds a session from its history. Missing records or a mismatch during replay stop recovery.",
    ),
    (
        "解释一次处理结果。在线和恢复共用同一条状态转换。",
        "Interprets a single result. Live execution and replay share the same state transition.",
    ),
    (
        "检查单条回执的结构和结果。跨记录的顺序和业务规则由恢复过程核对。",
        "Checks the structure and outcome of one result. Recovery checks ordering and rules across records.",
    ),
    (
        "只检查输入头中的来源、时间和顺序，不调用插件。",
        "Checks the input header for source, time and ordering without calling plugins.",
    ),
    ("只定义跨模块传输的值与接口。", "Defines only the values and interfaces exchanged between modules."),
    (
        "限量且不可变的进程内传输值。拒绝携带句柄或原始图像。",
        "Immutable in-process values with size limits. Handles and raw images are rejected.",
    ),
    (
        "本代接口的值、传输、分页与超时限制，均包含边界值。",
        "Inclusive value, transport, paging and timeout limits for this API generation.",
    ),
    (
        "可选运行层负责隔离插件进程和持久化处理结果。",
        "The optional runtime isolates plugins in worker processes and persists results.",
    ),
    (
        "显式类型表。只解析 JSON，禁止从日志导入模块或构造未注册的类。",
        "Uses an explicit type registry and parses JSON only. Journal data cannot import modules or construct unregistered classes.",
    ),
    (
        "可选运行层的公共契约。注册项和选项都没有全局状态。",
        "Public contracts for the optional runtime. Registrations and options have no global state.",
    ),
    (
        "分别监控工作进程执行与管道交互。在期限内完成才允许提交。",
        "Monitors worker execution and pipe communication separately. Only work completed by its deadline can commit.",
    ),
    (
        "容量有限、只写的开发日志。应用记录不会进入队列。",
        "Bounded, write-only development logging. No application records enter the queue.",
    ),
    (
        "运行插件进程，提交成功后返回处理结果。",
        "Runs plugins in worker processes and returns results after a successful commit.",
    ),
    (
        "启动时从已核验的 SQLite 存档恢复，无需读取检查点覆盖的历史前缀。",
        "Resume verified SQLite streams without reading the covered prefix on startup.",
    ),
    ("读完记录或提前退出时关闭迭代器。", "Closes iterators on exhaustion or early exit."),
    (
        "每个文件对应一份会话配置。记录位置、快照和处理结果在同一个事务内提交。",
        "One session configuration per file. Position, snapshot and results commit in the same transaction.",
    ),
    (
        "每个会话只保留最新的实时快照。需要逐条处理的事件请使用 Session。",
        "Keeps only the latest live snapshot for each session. Use Session when every event matters.",
    ),
    (
        "根据宿主根目录和 Source 的规范编码确定本地日志路径。",
        "Local log locations are derived from the host root and the canonical Source.",
    ),
    (
        "独立进程只读查询 SQLite 中已提交的结果。返回前释放所有数据库资源。",
        "Reads committed SQLite results in a separate process and releases all database resources before returning.",
    ),
    (
        "每个运行实例可独立选择是否保存进度和写开发日志。",
        "Choose progress storage and development logging independently for each runtime.",
    ),
    (
        "一次启动对应唯一子进程和管道。仅父进程读写数据库。",
        "Each start creates a dedicated worker and pipe. Only the parent process accesses the database.",
    ),
    (
        "宿主侧接口。计算模块只依赖 blind_fate_sdk.v2。",
        "Host-side API. Modules depend only on blind_fate_sdk.v2.",
    ),
    (
        "只做接口转换。会话配置、时间、持久化与输入检查由宿主管理。",
        "Translation only. SessionConfig ownership, time, persistence and admission stay in the host.",
    ),
    (
        "装配运行层插件，使用独立于发行包版本的历史标识。",
        "Build the runtime plugin and identify its history independently of package versions.",
    ),
    (
        "读取发行包元数据时不导入模块。只激活明确选定的提供者。",
        "Inspect package metadata without importing modules. Activate only a named provider.",
    ),
    (
        "列出已安装的模块或核对指定的模块组合，期间不访问存储。",
        "List installed modules or check an explicitly chosen pair without touching storage.",
    ),
    (
        "显式进行局部 Pluggy 注册，不全局扫描插件，也不逐帧调用钩子。",
        "Explicit, local Pluggy registration. No global plugin scanning or hook invocation per frame.",
    ),
    (
        "每个独立进程只运行一个选定的 Pluggy 插件，与写入者分开。",
        "Run one explicitly selected Pluggy plugin per process, outside the writer.",
    ),
    ("每个选中的入口都有自己的 Pluggy 管理器。", "Each selected entry point has its own Pluggy manager."),
    (
        "契约提供者使用 blind_fate_hooks.v1。此包不依赖宿主。",
        "Contract providers use blind_fate_hooks.v1. This package has no host dependencies.",
    ),
    (
        "用于在应用外读取已提交结果的 Pluggy 钩子。",
        "Pluggy hooks for reading committed results outside the application.",
    ),
    (
        "每个 schema 只能有一个契约提供者。校验器须为纯函数、结果确定，并能在新进程中使用。",
        "One contract provider per schema. Validators must be pure, deterministic and spawnable.",
    ),
    (
        "显式导入支持的接口代际，例如从 blind_fate_sdk.v2 导入。",
        "Explicitly import the supported interface generation, e.g. from blind_fate_sdk.v2.",
    ),
    (
        "为独立发行的同步解码器和规则提供稳定契约。",
        "Stable contracts for independent synchronous decoder and rule distributions.",
    ),
)

_BY_SOURCE = {text: pair for pair in _SUMMARIES for text in pair}


def summary(source, *, english):
    if source not in _BY_SOURCE:
        raise ValueError(f"add both graph summaries in tools/graph_text.py for {source!r}")
    zh, en = _BY_SOURCE[source]
    return en if english else zh
