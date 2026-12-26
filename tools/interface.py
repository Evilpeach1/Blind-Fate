"""导出公共签名并对照已冻结版本。只检查，不改写基线。"""

import re
import sys
from dataclasses import fields, is_dataclass
from difflib import unified_diff
from importlib import import_module
from inspect import formatannotation, isclass, isfunction, signature
from pathlib import Path
from types import ModuleType

PUBLIC = (
    "blind_fate",
    "blind_fate.runtime",
    "blind_fate.runtime.reader",
    "blind_fate_sdk.v2",
    "blind_fate_bridge",
    "blind_fate_bridge.events",
)


def check_hooks():
    contracts = import_module("blind_fate_hooks.v1")
    events = import_module("blind_fate_hooks.events")
    for module, group, key, expected in (
        (
            contracts,
            "blind_fate.contract.v1",
            "get_contract",
            "(self, schema: str) -> blind_fate_hooks.v1.Contract",
        ),
        (events, "blind_fate.events.v1", "after_commit", "(self, result: object) -> None"),
    ):
        project = group.replace(".", "_")
        spec = getattr(module.Specification, key)
        if (
            group != module.GROUP
            or project != module.PROJECT
            or str(signature(spec)) != expected
            or not hasattr(spec, project + "_spec")
            or module.hookimpl.project_name != project
        ):
            raise ValueError(f"hook contract changed: {group}.{key}")
    if (
        str(signature(contracts.Contract))
        != "(*, schema: str, accepts: collections.abc.Callable[[object], bool]) -> None"
    ):
        raise ValueError("contract signature changed")


def describe(package: ModuleType) -> list[str]:
    names = package.__all__
    if len(set(names)) != len(names):
        raise ValueError("duplicate_export")
    rows = []
    for name in sorted(names):
        obj = getattr(package, name)
        if isfunction(obj):
            rows.append(f"{package.__name__}.{name}{signature(obj)}")
            continue
        if not isclass(obj):
            raise ValueError("unsupported_export")
        parents = ",".join(cls.__name__ for cls in obj.__bases__)
        rows.append(f"{package.__name__}.{name}({parents})")
        if is_dataclass(obj):
            rows.append("    fields " + " ".join(f.name for f in fields(obj)))
            rows.append(f"    frozen={obj.__dataclass_params__.frozen} slots={obj.__slots__}")
        else:
            rows.extend(
                f"    {key}: {formatannotation(hint)}"
                for key, hint in vars(obj).get("__annotations__", {}).items()
                if not key.startswith("_")
            )
        rows.extend(methods(obj))
    replacements = {
        "pathlib._local.Path": "pathlib.Path"
        if Path.__module__ == "pathlib._local"
        else "pathlib._local.Path",
        "pluggy._manager.PluginManager": "pluggy.PluginManager",
    }
    for internal, public in replacements.items():
        if internal != public:
            rows = [re.sub(rf"\b{re.escape(internal)}\b", public, row) for row in rows]
    return rows


def methods(obj):
    rows = []
    keys = set(vars(obj))
    for parent in obj.__mro__[1:]:
        if parent.__module__.startswith("blind_fate."):
            keys.update(key for key in vars(parent) if not key.startswith("_"))
    for key in sorted(keys):
        if key.startswith("_") and key not in ("__init__", "__enter__", "__exit__", "__call__"):
            continue
        method = getattr(obj, key)
        if isinstance(method, property):
            rows.append(f"    property {key}{signature(method.fget)}")
        elif callable(method):
            rows.append(f"    {key}{signature(method)}")
    return rows


def check(folder: Path, package: ModuleType) -> list[str]:
    expected = (folder / (package.__name__ + ".api")).read_text("utf8").splitlines()
    return list(unified_diff(expected, describe(package), fromfile="published", tofile=package.__name__))


def main():
    issues = []
    folder = Path(__file__).resolve().parent
    sdk = folder.parent / "sdk"
    sys.path[:0] = [str(sdk), str(sdk / "hooks"), str(sdk / "bridge")]
    if {p.stem for p in (folder / "api").glob("*.api")} != set(PUBLIC):
        raise SystemExit("unexpected public API files")
    check_hooks()
    for name in PUBLIC:
        package = import_module(name)
        issues.extend(check(folder / "api", package))
        print(name, len(package.__all__), "public exports")
    if issues:
        raise SystemExit("\n".join(issues))


if __name__ == "__main__":
    main()
