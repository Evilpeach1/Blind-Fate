"""记录运行层依赖。插件工作进程与数据库没有直接依赖。"""

import ast
from pathlib import Path

HOST = {
    "contracts": set(),
    "codec": {"contracts"},
    "deadline": {"contracts"},
    "latest": set(),
    "journal": {"contracts"},
    "worker": {"codec", "deadline", "contracts"},
    "history": {"contracts", "codec"},
    "reader": {"contracts", "codec", "history"},
    "engine": {"history", "journal", "worker", "codec", "contracts"},
    "__init__": {"contracts", "engine", "journal", "latest", "codec"},
}
BASE = {"blind_fate", "collections.abc", "typing", "dataclasses", "pathlib", "contextlib"}
EXTRA = {
    "codec": {"json", "decimal", "blind_fate.validation"},
    "worker": {"multiprocessing", "multiprocessing.connection", "os", "threading"},
    "deadline": {"threading", "time"},
    "latest": {"threading", "time"},
    "journal": {"sqlite3", "hashlib"},
    "reader": {"sqlite3"},
    "history": {"blind_fate.validation"},
    "engine": {"collections", "threading", "time", "types"},
}


def host_edges(name, tree):
    edges = set()
    allowed = BASE | EXTRA.get(name, set())
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            if node.level != 1 or node.module not in HOST[name]:
                raise ValueError(f"forbidden host edge {name} -> {node.module}")
            edges.add(node.module)
        elif isinstance(node, ast.ImportFrom) and node.module == "blind_fate":
            if any(not alias.name[0].isupper() for alias in node.names):
                raise ValueError("reverse import")
        elif isinstance(node, ast.ImportFrom) and node.module not in allowed:
            raise ValueError(f"unsupported host library {node.module}")
        elif isinstance(node, ast.Import) and any(a.name not in allowed for a in node.names):
            raise ValueError(f"unsupported host import {name}")
        if isinstance(node, ast.FunctionDef) and node.end_lineno - node.lineno + 1 > 55:
            raise ValueError(f"oversized {name}.{node.name}")
    return edges


def describe(root: Path):
    files = list((root / "blind_fate" / "runtime").rglob("*.py"))
    if {f.stem for f in files} != set(HOST) or any(
        f.parent != root / "blind_fate" / "runtime" for f in files
    ):
        raise ValueError("unexpected host layout")
    for f in sorted(files):
        tree = ast.parse(f.read_text("utf8"))
        yield f, tree, sorted(host_edges(f.stem, tree))
