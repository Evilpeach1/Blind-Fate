"""内核目录、静态边界和向下依赖。只允许白名单中的模块。"""

import argparse
import ast
import builtins
import os
import re
from pathlib import Path

from . import ROOT, TOOL_ROOT, graph_text, hostgraph, sdkgraph

DEST = ROOT / "docs" / "CODEGRAPH.md"
EN_DEST = DEST.with_name("CODEGRAPH.en.md")
EDGES = {
    "limits": set(),
    "values": {"limits"},
    "contracts": {"values", "limits"},
    "admission": {"values", "contracts"},
    "validation": {"values", "contracts", "admission"},
    "transition": {"values", "contracts", "admission", "validation", "limits"},
    "recovery": {"values", "contracts", "admission", "validation", "transition"},
    "session": {"values", "contracts", "admission", "transition", "recovery", "validation"},
    "__init__": {"contracts", "session", "values", "recovery"},
}
LIB = {"typing", "collections.abc", "dataclasses", "decimal", "re", "threading", "contextlib"}
IMPORTS = {
    "values": {"types.MemberDescriptorType"},
    "validation": {
        "annotationlib.Format",
        "functools.partial",
        "functools.partialmethod",
        "inspect.getattr_static",
        "inspect.isasyncgenfunction",
        "inspect.iscoroutinefunction",
        "inspect.isfunction",
        "inspect.isgeneratorfunction",
        "inspect.ismethod",
        "inspect.signature",
    },
}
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

ROOT_FILES = {
    "AGENTS.md",
    "AGENTS.zh-CN.md",
    "SECURITY.md",
    "SECURITY.zh-CN.md",
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "CHANGELOG.zh-CN.md",
    "pyproject.toml",
}
DOCS = {
    "docs/design.md",
    "docs/design.en.md",
    "docs/plugins.md",
    "docs/plugins.en.md",
    "docs/CODEGRAPH.md",
    "docs/CODEGRAPH.en.md",
    "docs/compatibility.md",
    "docs/compatibility.en.md",
}
DIRECTORIES = {
    ".github",
    ".github/workflows",
    "blind_fate",
    "blind_fate/runtime",
    "docs",
    "logs",
    "logs/development",
    "logs/progress",
    "sdk",
    "sdk/bridge",
    "sdk/hooks",
    *("sdk/" + folder for folder in sdkgraph.PACKAGES.values()),
}
TOOL_DIRECTORIES = {
    "docs",
    "fixtures",
    "fixtures/report",
    "fixtures/report/tests",
    "tests",
    "tools",
    "tools/api",
}
TOOLS = {
    "verify.py",
    "README.md",
    "README.en.md",
    "LICENSE",
    "requirements-dev.txt",
    "pyproject.toml",
    "docs/module-development.md",
    "docs/module-development.zh-CN.md",
    "docs/RELEASING.md",
    "docs/RELEASING.zh-CN.md",
    "fixtures/modes.py",
    "fixtures/report/pyproject.toml",
    "fixtures/report/blind_fate_report.py",
    "fixtures/report/tests/test_report.py",
    "tools/__init__.py",
    "tools/codegraph.py",
    "tools/graph_text.py",
    "tools/hostgraph.py",
    "tools/sdkgraph.py",
    "tools/interface.py",
    "tools/negative.py",
    "tools/verify.py",
    "tools/compat_check.py",
    "tools/bench.py",
    "tools/project.py",
    "tools/probe.py",
}
DIRECTORIES.update({"development-tools", *("development-tools/" + d for d in TOOL_DIRECTORIES)})
RETIRED_NAMES = (
    "".join(("o", "r", "i", "g", "i", "n")),
    "".join(("s", "t", "r", "e", "a", "m")),
    "".join(("r", "e", "c", "e", "i", "p", "t")),
    "".join(("e", "p", "o", "c", "h")),
    "foreign_" + "ori" + "gin",
    "no_" + "votes",
)
RETIRED_TOKENS = ("p" + "f" + ".", "cus" + "tom" + ".")
BUILTIN_EXCEPTION_NAMES = {
    name
    for name in dir(builtins)
    if isinstance(getattr(builtins, name), type) and issubclass(getattr(builtins, name), BaseException)
}
RETIRED_WORD_PATTERN = r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, RETIRED_NAMES)) + r")(?![a-z0-9])"
RETIRED_TOKEN_PATTERN = "|".join(map(re.escape, RETIRED_TOKENS))
RETIRED = re.compile(
    RETIRED_WORD_PATTERN + "|" + RETIRED_TOKEN_PATTERN,
    re.IGNORECASE,
)
ERROR_CONSTRUCTORS = frozenset(
    {
        "BusyError",
        "ClosedError",
        "ContractError",
        "DeadlineError",
        "DivergedError",
        "FormatError",
        "HostError",
        "InvalidError",
        "ModuleError",
        "StaleWriterError",
        "StorageError",
        "WorkerLostError",
    }
)
ERROR_CLASSIFICATION = {
    "BusyError": ("RuntimeError",),
    "ClosedError": ("RuntimeError",),
    "ContractError": ("InvalidError",),
    "DeadlineError": ("WorkerLostError",),
    "DivergedError": ("InvalidError",),
    "FormatError": ("HostError",),
    "HostError": ("RuntimeError",),
    "InvalidError": ("ValueError",),
    "ModuleError": ("ValueError",),
    "RejectError": ("ValueError",),
    "StaleWriterError": ("StorageError",),
    "StorageError": ("HostError",),
    "UnavailableError": ("RuntimeError",),
    "ValueLimitError": ("InvalidError",),
    "WorkerLostError": ("HostError",),
}
OVERCLAIMS = re.compile(
    r"(?i)\b(?:distribut[e]d|cluste[r]s?)\b|高吞吐[流]处理|替代\s*(?:kafka|flink)|百万级[吞]吐"
)


def tool_path(name):
    return name in TOOLS | {".gitignore"} or bool(
        re.fullmatch(r"tools/api/[^/]+\.api|tests/[^/]+\.py", name)
    )


def allowed_path(name):
    if name.startswith("development-tools/"):
        return tool_path(name.removeprefix("development-tools/"))
    if name in ROOT_FILES | DOCS | {".gitignore"}:
        return True
    if re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", name):
        return True
    if re.fullmatch(r"sdk/(?:hooks/|bridge/)?(?:pyproject\.toml|LICENSE)", name):
        return True
    if re.fullmatch(r"blind_fate/(?:runtime/)?(?:[^/]+\.py|py\.typed)", name):
        return True
    return any(
        re.fullmatch(f"sdk/{folder}/" + r"(?:[^/]+\.py|py\.typed)", name)
        for folder in sdkgraph.PACKAGES.values()
    )


def check_file(path, text, allowed=allowed_path):
    name = path.as_posix()
    if not allowed(name):
        raise ValueError(f"unexpected project file: {name}")
    if RETIRED.search(name) or RETIRED.search(text):
        raise ValueError(f"{name}: retired name")
    if path.suffix == ".md" and OVERCLAIMS.search(text):
        raise ValueError(f"{name}: unsupported scope")


def error_codes(root):
    folders = (root / "blind_fate", root / "sdk/bridge/blind_fate_bridge")
    paths = [path for folder in folders for path in folder.rglob("*.py")]
    return {code for path in paths for code in _error_codes_in_tree(ast.parse(path.read_text("utf8")))}


def _error_codes_in_tree(tree):
    codes = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        name = (
            node.func.id
            if isinstance(node.func, ast.Name)
            else node.func.attr
            if isinstance(node.func, ast.Attribute)
            else ""
        )
        if name in ERROR_CONSTRUCTORS:
            code = _literal_error_code(node.args[0])
            if code:
                codes.add(code)
    return codes


def _literal_error_code(value):
    text, _ = _error_code_prefix(value)
    tokens = text.split(maxsplit=1)
    return tokens[0] if tokens else None


def _error_code_prefix(value):
    """Return a static string prefix and whether it covers the whole expression."""
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value, True
    if isinstance(value, ast.JoinedStr):
        parts = []
        for part in value.values:
            if not isinstance(part, ast.Constant) or not isinstance(part.value, str):
                return "".join(parts), False
            parts.append(part.value)
        return "".join(parts), True
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        left, complete = _error_code_prefix(value.left)
        if not complete:
            return left, False
        right, complete = _error_code_prefix(value.right)
        return left + right, complete
    if (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Attribute)
        and value.func.attr == "rstrip"
        and not value.args
        and not value.keywords
    ):
        text, complete = _error_code_prefix(value.func.value)
        return (text.rstrip() if complete else text), complete
    return "", False


def check_error_docs(root, document=None):
    path = document or root / "docs/design.md"
    text = path.read_text("utf8")
    missing = sorted(code for code in error_codes(root) if not _documented_error_code(code, text))
    if missing:
        raise ValueError(f"undocumented error codes: {missing}")


def _documented_error_code(code, text):
    suffix = r"(?:[a-z0-9][a-z0-9._-]*|<[^>]+>)" if code.endswith("_") else ""
    return (
        re.search(
            rf"(?<![a-z0-9._-]){re.escape(code)}{suffix}(?![a-z0-9._-])",
            text,
        )
        is not None
    )


def error_classification(root):
    classes = {}
    for folder in (root / "blind_fate", root / "sdk"):
        for path in sorted(folder.rglob("*.py")):
            tree = ast.parse(path.read_text("utf8"))
            for node in tree.body:
                if not isinstance(node, ast.ClassDef) or not node.name.endswith("Error"):
                    continue
                if node.name.startswith("_"):
                    continue
                if node.name in classes:
                    raise ValueError(f"{path}:{node.lineno}: duplicate error class {node.name}")
                classes[node.name] = tuple(ast.unparse(base) for base in node.bases)
    return classes


def check_error_classification(root):
    actual = error_classification(root)
    if actual != ERROR_CLASSIFICATION:
        raise ValueError(f"error classification drift: expected {ERROR_CLASSIFICATION}, got {actual}")


def check_error_catalog(root, document=None):
    check_error_docs(root, document)
    check_error_classification(root)


def exception_names(root):
    classes = {}
    for folder in (root / "blind_fate", root / "sdk"):
        for path in folder.rglob("*.py"):
            tree = ast.parse(path.read_text("utf8"))
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    bases = {
                        base.id if isinstance(base, ast.Name) else base.attr
                        for base in node.bases
                        if isinstance(base, ast.Name | ast.Attribute)
                    }
                    classes.setdefault(node.name, set()).update(bases)
    known = set(BUILTIN_EXCEPTION_NAMES)
    while True:
        added = {name for name, bases in classes.items() if bases & known} - known
        if not added:
            return known & classes.keys()
        known.update(added)


def check_exception_names(root):
    invalid = sorted(name for name in exception_names(root) if not name.endswith("Error"))
    if invalid:
        raise ValueError(f"nonstandard exception names: {invalid}")


def local_log(name):
    return (
        re.fullmatch(
            r"logs/(?:development/blind-fate\.log(?:\.[12])?|progress/[a-f0-9]{64}\.sqlite3(?:-journal)?)",
            name,
        )
        is not None
    )


def project_files(root, directories=DIRECTORIES, allowed=allowed_path):
    ignored = {".git", ".hypothesis", ".pytest_cache", ".ruff_cache", ".mypy_cache", "__pycache__"}
    for current, folders, names in os.walk(root):
        directory = Path(current)
        for folder in folders:
            if (directory / folder).is_symlink():
                raise ValueError(f"unexpected project file: {(directory / folder).relative_to(root)}")
        folders[:] = sorted(set(folders) - ignored)
        if directory != root and directory.relative_to(root).as_posix() not in directories:
            raise ValueError(f"unexpected directory: {directory.relative_to(root)}")
        for name in names:
            path = directory / name
            relative = path.relative_to(root)
            if relative.as_posix() == ".git":
                continue
            if local_log(relative.as_posix()) and path.is_file() and not path.is_symlink():
                continue
            if path.is_symlink() or not allowed(relative.as_posix()):
                raise ValueError(f"unexpected project file: {relative}")
            yield relative


def check_repository(root):
    files = set()
    for relative in project_files(root):
        check_file(relative, (root / relative).read_text("utf8"))
        files.add(relative.as_posix())
    missing = (ROOT_FILES | DOCS) - files
    if missing or not any(name.startswith(".github/workflows/") for name in files):
        raise ValueError(f"missing project files or workflow: {sorted(missing)}")
    check_exception_names(root)
    check_error_catalog(root)


def check_tools(root):
    files = set()
    for relative in project_files(root, TOOL_DIRECTORIES, tool_path):
        check_file(relative, (root / relative).read_text("utf8"), tool_path)
        files.add(relative.as_posix())
    missing = TOOLS - files
    if missing:
        raise ValueError(f"missing tool files: {sorted(missing)}")


def check_version_access(tree):
    """Only the version tuple is needed to select the standard signature API."""
    versions = {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == "version_info"
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "sys" and node not in versions:
            raise ValueError("only sys.version_info is allowed")


def dependencies(module, tree):
    local = set()
    if module == "validation":
        check_version_access(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level != 1 or node.module not in EDGES[module]:
                    raise ValueError(f"{module}:{node.lineno} forbidden layer {node.module}")
                local.add(node.module)
            elif node.module not in LIB and any(
                f"{node.module}.{item.name}" not in IMPORTS.get(module, ()) for item in node.names
            ):
                raise ValueError(f"{module}:{node.lineno} library {node.module}")
        if isinstance(node, ast.Import) and module == "validation" and ast.unparse(node) == "import sys":
            continue
        if isinstance(node, ast.Import) and any(alias.name not in LIB for alias in node.names):
            raise ValueError(f"{module}:{node.lineno} import")
    return sorted(local)


def inspect_source(module, text):
    if module not in EDGES or hostgraph.SUPPRESSION.search(text):
        raise ValueError("unregistered_module_or_suppression")
    tree = ast.parse(text)
    hostgraph.check_module(module, tree)
    check_structure(module, tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in FORBID:
            raise ValueError("side_effect")
        if isinstance(node, ast.Attribute) and node.attr in FORBID:
            raise ValueError("indirect_side_effect")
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


def _sections():
    hostgraph.check_graph(EDGES)
    root = ROOT / "blind_fate"
    files = {name: root / f"{name}.py" for name in EDGES}
    expected = {f"{name}.py" for name in EDGES} | {f"runtime/{name}.py" for name in hostgraph.HOST}
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*.py")}
    if actual != expected:
        raise ValueError(f"unexpected_kernel_layout: {sorted(actual ^ expected)}")
    kernel = []
    for name in reversed(EDGES):
        path = files[name]
        tree, edges = inspect_source(name, path.read_text("utf8"))
        kernel.append((path, tree, edges))
    yield ("Blind Fate 依赖图", "Blind Fate dependency graph"), kernel
    yield ("可选运行层", "Optional runtime"), hostgraph.describe(ROOT)
    yield ("SDK 和插件", "SDK and plugins"), sdkgraph.describe(ROOT)


def _graphs(query):
    zh, en, matches = [], [], []
    command = "`python -B -X utf8 development-tools/verify.py . codegraph`"
    for index, ((title, title_en), files) in enumerate(_sections()):
        zh.extend([f"# {title}", ""])
        en.extend([f"# {title_en}", ""])
        if index == 0:
            zh.extend([f"由 {command} 生成。[首页](../README.md) · [English](CODEGRAPH.en.md)", ""])
            en.extend([f"Generated by {command}. [Home](../README.md) · [中文](CODEGRAPH.md)", ""])
        for path, tree, edges in files:
            rel = path.relative_to(ROOT).as_posix()
            if index != 0:
                check_structure(rel, tree)
            doc = ast.get_docstring(tree)
            heading = f"## [{rel}](../{rel})"
            zh.extend(
                [
                    heading,
                    "",
                    graph_text.summary(doc, english=False),
                    "",
                    "直接依赖 " + "、".join(edges or ["无"]),
                    "",
                ]
            )
            en.extend(
                [
                    heading,
                    "",
                    graph_text.summary(doc, english=True),
                    "",
                    "Direct dependencies: " + ", ".join(edges or ["none"]),
                    "",
                ]
            )
            for n, symbol in symbols(tree):
                line = f"- [{symbol}](../{rel}#L{n}) · {n}"
                zh.append(line)
                en.append(line)
                if query.casefold() in symbol.casefold():
                    matches.append(f"{rel}:{n}  {symbol}")
            zh.append("")
            en.append("")
    return {path: "\n".join(lines).rstrip() + "\n" for path, lines in ((DEST, zh), (EN_DEST, en))}, matches


def build(query=""):
    graphs, matches = _graphs(query)
    return graphs[DEST], matches


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--query")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    graphs, rows = _graphs(args.query or "")
    if args.query:
        print("\n".join(rows[: args.limit]))
        if args.limit and len(rows) > args.limit:
            print(f"{len(rows)} matches, showing {args.limit}")
    elif args.check:
        check_repository(ROOT)
        check_tools(TOOL_ROOT)
        sdkgraph.check_packages(ROOT, TOOL_ROOT)
        for path, text in graphs.items():
            if not path.exists() or path.read_text("utf8") != text:
                raise SystemExit(f"{path.name} stale")
        print(
            "graph ok",
            len(EDGES) + len(hostgraph.HOST) + len(sdkgraph.SDK),
            "modules",
            len(rows),
            "symbols",
        )
    else:
        for path, text in graphs.items():
            path.write_text(text, "utf8", newline="\n")


if __name__ == "__main__":
    main()
