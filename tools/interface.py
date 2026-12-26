"""导出公共签名并对照已冻结版本。只检查，不改写基线。"""

import re
import sys
from dataclasses import fields, is_dataclass
from difflib import unified_diff
from importlib import import_module
from inspect import isclass, isfunction, signature
from pathlib import Path
from types import ModuleType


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
        if issubclass(obj, BaseException):
            continue
        if is_dataclass(obj):
            rows.append("    fields " + " ".join(f.name for f in fields(obj)))
            rows.append(f"    frozen={obj.__dataclass_params__.frozen} slots={obj.__slots__}")
        rows.extend(methods(obj))
    # Python 3.13 exposes Path's private implementation module in signatures, including Callables.
    if Path.__module__ == "pathlib._local":
        return [re.sub(r"\bpathlib\._local\.Path\b", "pathlib.Path", row) for row in rows]
    return rows


def methods(obj):
    rows = []
    for key in sorted(vars(obj)):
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
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sdk"))
    for name in ("blind_fate", "blind_fate.runtime", "blind_fate.runtime.reader", "blind_fate_sdk.v2"):
        package = import_module(name)
        issues.extend(check(Path(__file__).parent / "api", package))
        print(name, len(package.__all__), "public exports")
    if issues:
        raise SystemExit("\n".join(issues))


if __name__ == "__main__":
    main()
