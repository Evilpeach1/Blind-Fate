"""内核目录、静态边界和向下依赖。只允许白名单中的模块。"""

import argparse
import ast
from pathlib import Path

if __package__:
    from . import hostgraph, sdkgraph
else:
    import hostgraph
    import sdkgraph

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "docs" / "CODEGRAPH.md"
EDGES = {
    "values": set(),
    "contracts": {"values"},
    "admission": {"values", "contracts"},
    "validation": {"values", "contracts", "admission"},
    "transition": {"values", "contracts", "admission", "validation"},
    "recovery": {"values", "contracts", "admission", "validation", "transition"},
    "session": {"values", "contracts", "admission", "transition", "recovery"},
    "__init__": {"contracts", "session", "values", "recovery"},
}
LIB = {"typing", "collections.abc", "dataclasses", "decimal", "re", "threading", "contextlib"}
FORBID = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "input",
    "print",
    "breakpoint",
    "globals",
    "setattr",
    "delattr",
}


def dependencies(module, tree):
    local = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level != 1 or node.module not in EDGES[module]:
                    raise ValueError(f"{module}:{node.lineno} forbidden layer {node.module}")
                local.add(node.module)
            elif node.module not in LIB and not (
                module in ("session", "validation") and node.module == "inspect"
            ):
                raise ValueError(f"{module}:{node.lineno} library {node.module}")
        if isinstance(node, ast.Import) and any(alias.name not in LIB for alias in node.names):
            raise ValueError(f"{module}:{node.lineno} import")
    return sorted(local)


def inspect_source(module, text):
    if module not in EDGES or any(x in text for x in ("# noqa", "# type: ignore", "# pragma: no cover")):
        raise ValueError("unregistered_module_or_suppression")
    tree = ast.parse(text)
    check_structure(module, tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Global | ast.Nonlocal | ast.AsyncFunctionDef):
            raise ValueError("hidden_state_or_async")
        if isinstance(node, ast.Name) and node.id in FORBID:
            raise ValueError("side_effect")
        if isinstance(node, ast.Attribute) and node.attr in FORBID:
            raise ValueError("indirect_side_effect")
        if isinstance(node, ast.FunctionDef) and node.end_lineno - node.lineno + 1 > 55:
            raise ValueError(f"oversized {module}.{node.name}")
    return tree, dependencies(module, tree)


FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
LOOPS = (ast.For, ast.While, ast.AsyncFor)
BRANCHES = (ast.If, ast.Match)


def _nested(node, kinds):
    return any(child is not node and isinstance(child, kinds) for child in ast.walk(node))


def _nested_branch(node):
    for child in ast.walk(node):
        if child is node or not isinstance(child, (*BRANCHES, *LOOPS, ast.IfExp)):
            continue
        # An elif shares the original if's indentation, unlike an if in an else suite.
        if isinstance(child, ast.If) and child.col_offset == node.col_offset:
            continue
        return True
    return False


def check_structure(module, tree):
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS) and _nested(node, (*FUNCTIONS, ast.ClassDef)):
            raise ValueError(f"{module}:{node.lineno} nested definition")
        if isinstance(node, ast.ClassDef) and _nested(node, ast.ClassDef):
            raise ValueError(f"{module}:{node.lineno} nested class")
        if isinstance(node, BRANCHES) and _nested_branch(node):
            raise ValueError(f"{module}:{node.lineno} nested branch")
        if isinstance(node, ast.IfExp) and _nested(node, ast.IfExp):
            raise ValueError(f"{module}:{node.lineno} nested expression")
        if isinstance(node, LOOPS) and _nested(node, (*LOOPS, ast.comprehension)):
            raise ValueError(f"{module}:{node.lineno} nested loop")
        if (
            isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp)
            and sum(isinstance(child, ast.comprehension) for child in ast.walk(node)) > 1
        ):
            raise ValueError(f"{module}:{node.lineno} nested comprehension")


def symbols(tree):
    for node in tree.body:
        if isinstance(node, ast.ClassDef | ast.FunctionDef):
            yield node.lineno, node.name
        if isinstance(node, ast.ClassDef):
            for m in node.body:
                if isinstance(m, ast.FunctionDef):
                    yield m.lineno, node.name + "." + m.name


def build(query=""):
    root = ROOT / "blind_fate"
    files = {name: root / f"{name}.py" for name in EDGES}
    expected = {f"{name}.py" for name in EDGES} | {f"runtime/{name}.py" for name in hostgraph.HOST}
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*.py")}
    if actual != expected:
        raise ValueError(f"unexpected_kernel_layout: {sorted(actual ^ expected)}")
    lines = ["# Blind Fate 依赖图", "", "由 tools/codegraph.py 生成。先读会话入口，再按职责定位。"]
    matches = []
    for name in reversed(EDGES):
        path = files[name]
        tree, edges = inspect_source(name, path.read_text("utf8"))
        rel = path.relative_to(ROOT).as_posix()
        lines.extend(
            [
                "",
                f"## [{rel}](../{rel})",
                "",
                ast.get_docstring(tree),
                "",
                "直接依赖 " + "、".join(edges or ["无"]),
                "",
            ]
        )
        for n, symbol in symbols(tree):
            lines.append(f"- [{symbol}](../{rel}#L{n}) · {n}")
            if query.casefold() in symbol.casefold():
                matches.append(f"{rel}:{n}  {symbol}")
    _section("可选运行层", hostgraph.describe(ROOT), query, lines, matches)
    _section("SDK 和插件", sdkgraph.describe(ROOT), query, lines, matches)
    return "\n".join(lines).rstrip() + "\n", matches


def _section(title, files, query, lines, matches):
    lines.extend(["", f"# {title}", ""])
    for path, tree, edges in files:
        rel = path.relative_to(ROOT).as_posix()
        check_structure(rel, tree)
        lines.extend(
            [
                f"## [{rel}](../{rel})",
                "",
                ast.get_docstring(tree),
                "",
                "直接依赖 " + "、".join(edges or ["无"]),
                "",
            ]
        )
        for n, symbol in symbols(tree):
            lines.append(f"- [{symbol}](../{rel}#L{n}) · {n}")
            if query.casefold() in symbol.casefold():
                matches.append(f"{rel}:{n}  {symbol}")
        lines.append("")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--query")
    args = parser.parse_args()
    text, rows = build(args.query or "")
    if args.query:
        print("\n".join(rows))
    elif args.check:
        if not DEST.exists() or DEST.read_text("utf8") != text:
            raise SystemExit("CODEGRAPH.md stale")
        print(
            "graph ok",
            len(EDGES) + len(hostgraph.HOST) + len(sdkgraph.SDK),
            "modules",
            len(rows),
            "symbols",
        )
    else:
        DEST.write_text(text, "utf8", newline="\n")


if __name__ == "__main__":
    main()
