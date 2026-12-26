"""校验 SDK、Pluggy 钩子和桥接模块的依赖方向。"""

import ast

PACKAGES = {
    "blind_fate_sdk": "blind_fate_sdk",
    "blind_fate_hooks": "hooks/blind_fate_hooks",
    "blind_fate_bridge": "bridge/blind_fate_bridge",
}
SDK = {
    "blind_fate_sdk.__init__": set(),
    "blind_fate_sdk.v2": {"collections.abc", "dataclasses", "typing"},
    "blind_fate_hooks.__init__": set(),
    "blind_fate_hooks.v1": {"collections.abc", "dataclasses", "pluggy"},
    "blind_fate_hooks.events": {"pluggy"},
    "blind_fate_bridge.__init__": {".assembly", ".catalog", "typing"},
    "blind_fate_bridge.catalog": {
        "sys",
        "dataclasses",
        "importlib.metadata",
        "inspect",
        "logging",
        "operator",
        "os.path",
        "re",
    },
    "blind_fate_bridge.registration": {"importlib.metadata", "pluggy", ".catalog"},
    "blind_fate_bridge.contracts": {
        "inspect",
        "typing",
        "pluggy",
        "blind_fate_hooks.v1",
        ".registration",
        ".catalog",
    },
    "blind_fate_bridge.adapter": {
        "dataclasses",
        "typing",
        "blind_fate_hooks.v1",
        "blind_fate_sdk.v2",
        "blind_fate",
        "blind_fate.runtime.VersionedRules",
        ".contracts",
    },
    "blind_fate_bridge.assembly": {
        "blind_fate.validation.validate_record",
        "hashlib",
        "importlib.metadata",
        "json",
        "typing",
        "blind_fate_sdk.v2",
        "blind_fate",
        "blind_fate.runtime.Plugin",
        ".adapter",
        ".catalog",
        ".contracts",
    },
    "blind_fate_bridge.cli": {"argparse", "blind_fate", ".catalog", ".assembly"},
    "blind_fate_bridge.events": {
        "argparse",
        "inspect",
        "operator",
        "pathlib",
        "sys",
        "time",
        "pluggy",
        "blind_fate_hooks.events",
        "blind_fate",
        "blind_fate.runtime.HostError",
        "blind_fate.runtime.reader.Reader",
        ".registration",
        ".catalog",
    },
}


def _imports(node):
    if isinstance(node, ast.Import):
        return {item.name for item in node.names}
    if not isinstance(node, ast.ImportFrom):
        return set()
    prefix = "." * node.level
    if node.module is None:
        return {prefix + item.name for item in node.names}
    if node.module in (
        "blind_fate_sdk",
        "blind_fate.runtime",
        "blind_fate.runtime.reader",
        "blind_fate.validation",
    ):
        return {prefix + node.module + "." + item.name for item in node.names}
    if node.module == "blind_fate" and any(not item.name[0].isupper() for item in node.names):
        raise ValueError("unsupported kernel import")
    return {prefix + node.module}


def dependencies(module, tree):
    edges = set()
    for node in ast.walk(tree):
        names = _imports(node)
        if names - SDK[module]:
            raise ValueError(f"{module}:{node.lineno} forbidden dependency {sorted(names - SDK[module])}")
        edges.update(names)
    return sorted(edges)


def describe(root):
    files = {}
    for package, folder in PACKAGES.items():
        base = root / "sdk" / folder
        for path in base.rglob("*.py"):
            name = path.relative_to(base).with_suffix("").as_posix()
            files[package + "." + name] = path
    if files.keys() != SDK.keys():
        raise ValueError(f"unexpected_sdk_layout: {sorted(files.keys() ^ SDK.keys())}")
    for module, path in sorted(files.items()):
        tree = ast.parse(path.read_text("utf8"))
        yield path, tree, dependencies(module, tree)
