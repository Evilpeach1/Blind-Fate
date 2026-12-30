"""记录运行层依赖。插件工作进程与数据库没有直接依赖。"""

import ast
import re
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

HOST = {
    "contracts": set(),
    "codec": {"contracts"},
    "deadline": {"contracts"},
    "latest": set(),
    "journal": {"contracts"},
    "fast_journal": {"contracts", "journal"},
    "worker": {"codec", "deadline", "contracts"},
    "history": {"contracts", "codec"},
    "reader": {"contracts", "codec", "history"},
    "engine": {"history", "journal", "worker", "codec", "contracts", "diagnostics"},
    "paths": {"codec", "contracts"},
    "diagnostics": {"contracts", "paths"},
    "recording": {"contracts", "engine", "diagnostics", "paths", "fast_journal", "journal"},
    "__init__": {
        "contracts",
        "engine",
        "journal",
        "latest",
        "codec",
        "recording",
        "fast_journal",
        "diagnostics",
    },
}
BASE = {
    "blind_fate",
    "blind_fate.limits",
    "collections.abc",
    "typing",
    "dataclasses",
    "pathlib",
    "contextlib",
}
EXTRA = {
    "codec": {"json", "decimal", "blind_fate.validation", "types"},
    "worker": {"multiprocessing", "os", "threading", "time"},
    "deadline": {"threading", "time"},
    "latest": {"threading", "time"},
    "journal": {"sqlite3", "hashlib", "blind_fate.values"},
    "fast_journal": {"sqlite3", "hashlib"},
    "reader": {"sqlite3"},
    "history": {"blind_fate.validation"},
    "engine": {"collections", "threading", "time", "types", "blind_fate.validation"},
    "recording": {"logging"},
    "paths": {"hashlib"},
    "diagnostics": {"logging", "logging.handlers", "queue", "threading", "blind_fate.values", "types"},
}

DECORATORS = {
    "dataclass",
    "classmethod",
    "staticmethod",
    "contextmanager",
    "property",
    "runtime_checkable",
    "hookspec",
}
CONSTRUCTORS = {
    "TypeVar",
    "frozenset",
    "MappingProxyType",
    "field",
    "Limits",
    "ValueLimits",
    "HookimplMarker",
    "HookspecMarker",
}
SUPPRESSION = re.compile(
    r"(?i)#\s*(noqa\b|type\s*:\s*ignore\b|pragma\s*:\s*no\s*cover\b)|\b(?:TODO|FIXME)\b"
)
DOMAIN = re.compile(
    r"(?i)poker|holdem|chess|casino|roulette|mahjong|pygame|tkinter|kafka|flink|"
    r"(?<![a-z])(game|render|renderer|card|deck|gpu|rpc|redis|grpc)(?![a-z])|扑克|麻将|棋牌|德州"
)
HOOK = re.compile(r"\b(?:pluggy|hookspec|hookimpl|hook|after_commit|get_contract)\b")


def check_graph(graph):
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError(f"dependency cycle: {exc.args[1]}") from None


def parse_source(path):
    source = path.read_text("utf8")
    if SUPPRESSION.search(source):
        raise ValueError(f"{path}: suppressed check")
    return ast.parse(source, filename=str(path))


def constructor_args(value):
    for arg in value.args:
        if value.func.id == "MappingProxyType" and isinstance(arg, ast.Dict):
            yield from arg.keys
            yield from arg.values
        elif value.func.id == "frozenset" and isinstance(arg, ast.Set):
            yield from arg.elts
        else:
            yield arg
    for keyword in value.keywords:
        yield keyword.value


def check_constant(module, value):
    """Only declarative defaults and immutable module/class bindings are allowed."""
    if value is None:
        return
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in CONSTRUCTORS:
        for arg in constructor_args(value):
            check_constant(module, arg)
        return
    if isinstance(value, ast.Tuple | ast.BinOp | ast.UnaryOp):
        for part in ast.iter_child_nodes(value):
            if isinstance(part, ast.expr):
                check_constant(module, part)
        return
    if not isinstance(value, ast.Constant | ast.Name):
        raise ValueError(f"{module}:{value.lineno} mutable or executable binding")


def check_decorators(module, node):
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == "dataclass":
            if decorator.args or any(not isinstance(k.value, ast.Constant) for k in decorator.keywords):
                raise ValueError(f"{module}:{node.lineno} dynamic dataclass options")
        elif ast.unparse(decorator) not in DECORATORS:
            raise ValueError(f"{module}:{node.lineno} registration at import")


def check_declaration(module, node, generics):
    check_decorators(module, node)
    if isinstance(node, ast.ClassDef):
        if node.keywords:
            raise ValueError(f"{module}:{node.lineno} dynamic base")
        for base in node.bases:
            check_annotation(module, base)
        check_bindings(module, node.body, generics.copy())
    else:
        check_annotation(module, node.returns)
        for argument in ast.iter_child_nodes(node.args):
            if isinstance(argument, ast.arg):
                check_annotation(module, argument.annotation)
        for default in (*node.args.defaults, *node.args.kw_defaults):
            check_constant(module, default)


def check_annotation(module, annotation):
    if annotation is not None and any(
        isinstance(item, ast.Call | ast.NamedExpr) for item in ast.walk(annotation)
    ):
        raise ValueError(f"{module}:{annotation.lineno} executable annotation")


def static_type(value, generics):
    """Allow type names, unions and declarative generic arguments, never arbitrary indexing."""
    match value:
        case ast.Name():
            return True
        case ast.Constant(value=literal):
            return literal is None or literal is Ellipsis
        case ast.BinOp(left=left, op=ast.BitOr(), right=right):
            return static_type(left, generics) and static_type(right, generics)
        case ast.Subscript(value=ast.Name(id=name), slice=items):
            args = items.elts if isinstance(items, ast.Tuple) else [items]
            if name == "Callable" and len(args) == 2 and isinstance(args[0], ast.List):
                args = [*args[0].elts, args[1]]
            return name in generics and all(static_type(arg, generics) for arg in args)
        case _:
            return False


def check_assignment(module, node, generics):
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    if not all(isinstance(t, ast.Name) for t in targets):
        raise ValueError(f"{module}:{node.lineno} mutation on import")
    annotation = node.annotation if isinstance(node, ast.AnnAssign) else None
    check_annotation(module, annotation)
    if annotation is None or ast.unparse(annotation) not in {"TypeAlias", "typing.TypeAlias"}:
        check_constant(module, node.value)
    elif not static_type(node.value, generics):
        raise ValueError(f"{module}:{node.lineno} expected static type alias")
    if node.value is not None:
        generics.difference_update(target.id for target in targets)


def update_generics(node, generics):
    for alias in node.names:
        name = alias.asname or alias.name.partition(".")[0]
        generics.discard(name)
        if (
            isinstance(node, ast.ImportFrom)
            and not node.level
            and node.module in {"collections.abc", "typing"}
            and alias.name == name == "Callable"
        ):
            generics.add(name)


def check_bindings(module, statements, generics):
    """Only trust generic subscripts while their standard bindings are in scope."""
    for node in statements:
        if isinstance(node, ast.Import | ast.ImportFrom):
            update_generics(node, generics)
            continue
        if isinstance(node, ast.Pass):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if (
            isinstance(node, ast.If)
            and not node.orelse
            and ast.unparse(node.test) in ("TYPE_CHECKING", "__name__ == '__main__'")
        ):
            continue
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            check_declaration(module, node, generics)
            generics.discard(node.name)
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            check_assignment(module, node, generics)
        else:
            raise ValueError(f"{module}:{node.lineno} executable statement on import")


def check_private(module, node):
    if isinstance(node, ast.ImportFrom) and any(
        a.name.startswith("_") or a.name == "*" for a in node.names
    ):
        raise ValueError(f"{module}:{node.lineno} private or wildcard import")
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "getattr"
        and len(node.args) > 1
        and isinstance(node.args[1], ast.Constant)
    ):
        check_member(module, node, node.args[0], node.args[1].value)
    if isinstance(node, ast.Attribute):
        check_member(module, node, node.value, node.attr)


def check_member(module, node, owner, name):
    if not isinstance(name, str) or not name.startswith("_") or name.startswith("__"):
        return
    receiver = ast.unparse(owner)
    if receiver in {"self", "cls", "super()"}:
        return
    # Session.resume manipulates its own newly constructed session. Provider owns its metadata.
    if module == "session" and receiver == "session" and name in {"_position", "_snapshot"}:
        return
    if module == "blind_fate_bridge.catalog" and receiver == "provider" and name == "_entry":
        return
    if module == "worker" and receiver == "os" and name == "_exit":
        return
    raise ValueError(f"{module}:{node.lineno} private access {receiver}.{name}")


def check_module(module, tree):
    check_bindings(module, tree.body, {"tuple", "type", "list", "dict", "set", "frozenset"})
    text = ast.unparse(tree)
    if DOMAIN.search(text):
        raise ValueError(f"{module}: domain-specific code")
    if (
        "." not in module or module.startswith("blind_fate_sdk.") or module == "blind_fate_bridge.adapter"
    ) and HOOK.search(text):
        raise ValueError(f"{module}: hook in state path")
    for node in ast.walk(tree):
        if isinstance(node, ast.Global | ast.Nonlocal | ast.AsyncFunctionDef):
            raise ValueError(f"{module}:{node.lineno} hidden state or async")
        if isinstance(node, ast.FunctionDef) and node.end_lineno - node.lineno + 1 > 55:
            raise ValueError(f"oversized {module}.{node.name}")
        if isinstance(node, ast.Name) and node.id in {"__import__", "exec", "eval", "compile"}:
            raise ValueError(f"{module}:{node.lineno} dynamic execution")
        check_private(module, node)


def check_transport(node):
    if (
        isinstance(node, ast.ImportFrom)
        and node.module == "multiprocessing"
        and {item.name for item in node.names} - {"context", "get_context", "parent_process"}
    ):
        raise ValueError("unsupported process interface")
    if isinstance(node, ast.Import) and any(item.name == "multiprocessing" for item in node.names):
        raise ValueError("explicit process imports required")
    if isinstance(node, ast.Attribute) and node.attr in {"Manager", "Listener", "Client", "Queue"}:
        raise ValueError("unsupported process transport")


def host_edges(name, tree):
    check_module(name, tree)
    edges = set()
    allowed = BASE | EXTRA.get(name, set())
    for node in ast.walk(tree):
        check_transport(node)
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
    return edges


def describe(root: Path):
    check_graph(HOST)
    files = list((root / "blind_fate" / "runtime").rglob("*.py"))
    if {f.stem for f in files} != set(HOST) or any(
        f.parent != root / "blind_fate" / "runtime" for f in files
    ):
        raise ValueError("unexpected host layout")
    for f in sorted(files):
        tree = parse_source(f)
        yield f, tree, sorted(host_edges(f.stem, tree))
