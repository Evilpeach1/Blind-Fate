"""导出公共签名并对照已冻结版本。只检查，不改写基线。"""

import sys
from dataclasses import dataclass, fields, is_dataclass
from difflib import unified_diff
from importlib import import_module
from inspect import (
    Signature,
    formatannotation,
    get_annotations,
    getattr_static,
    isclass,
    isfunction,
    signature,
)
from pathlib import Path
from types import ModuleType, UnionType
from typing import Self, TypeVar, get_args

PUBLIC = (
    "blind_fate",
    "blind_fate.runtime",
    "blind_fate.runtime.reader",
    "blind_fate_sdk.v2",
    "blind_fate_bridge",
    "blind_fate_bridge.events",
)
# On 3.11–3.13 a union containing a typing parameter has a separate runtime type.
UNION_TYPES = (UnionType, type(Self | None))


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
            rows.append(f"{package.__name__}.{name}{format_signature(obj)}")
            continue
        if not isclass(obj):
            raise ValueError("unsupported_export")
        parents = ",".join(cls.__name__ for cls in obj.__bases__)
        rows.append(f"{package.__name__}.{name}{_type_parameters(obj)}({parents})")
        if is_dataclass(obj):
            rows.append("    fields " + " ".join(f.name for f in fields(obj)))
            rows.append(f"    frozen={obj.__dataclass_params__.frozen} slots={obj.__slots__}")
        else:
            rows.extend(
                f"    {key}: {_format_hint(hint, obj)}"
                for key, hint in get_annotations(obj).items()
                if not key.startswith("_")
            )
        rows.extend(methods(obj))
    return rows


@dataclass(frozen=True, slots=True)
class _Annotation:
    """Keep inspect responsible for parameter order, separators and default values."""

    text: str

    def __repr__(self):
        return self.text


def _declaration(variable):
    text = repr(variable)
    if variable.__bound__ is not None:
        text += ": " + _format_hint(variable.__bound__, None)
    if variable.__constraints__:
        text += ": (" + ", ".join(_format_hint(t, None) for t in variable.__constraints__) + ")"
    if getattr(variable, "__infer_variance__", False):
        text += " inferred"
    if sys.version_info >= (3, 13) and variable.has_default():
        text += " = " + _format_hint(variable.__default__, None)
    return text


def _type_parameters(obj):
    parameters = getattr(obj, "__parameters__", ())
    if not parameters:
        return ""
    return "[" + ", ".join(_declaration(variable) for variable in parameters) + "]"


def _union(args, owner):
    if len(args) == 2 and type(None) in args:
        value = args[1] if args[0] is type(None) else args[0]
        name = _format_hint(value, owner)
        if type(value).__module__ == "typing":
            return f"Optional[{name}]"
        return f"{name} | None"
    return " | ".join("None" if arg is type(None) else _format_hint(arg, owner) for arg in args)


def _generic_alias(hint, args, owner, nested):
    if isinstance(hint, UNION_TYPES):
        return _union(args, owner)
    # Only the type constructor's spelling comes from repr. Literal values are opaque.
    name = repr(hint).partition("[")[0]
    if name == "typing.Literal":
        values = [repr(arg) for arg in args]
    elif len(args) == 2 and isinstance(args[0], list):
        inputs = ", ".join(_format_hint(arg, owner, True) for arg in args[0])
        values = [f"[{inputs}]", _format_hint(args[1], owner, True)]
    else:
        values = [_format_hint(arg, owner, True) for arg in args]
    if not nested:
        name = name.removeprefix("typing.")
    return f"{name}[{', '.join(values)}]"


def _format_hint(hint, owner, nested=False):
    if hint is Ellipsis:
        return "..."
    if hint is Path:
        return "pathlib.Path"
    if isclass(hint) and hint is getattr(sys.modules.get("pluggy"), "PluginManager", None):
        return "pluggy.PluginManager"
    if isinstance(hint, TypeVar):
        if hint in getattr(owner, "__parameters__", ()):
            return repr(hint)
        return _declaration(hint).removeprefix("~")
    args = get_args(hint)
    if args:
        return _generic_alias(hint, args, owner, nested)
    if nested and getattr(hint, "__module__", None) == "typing":
        return repr(hint)
    return formatannotation(hint)


def _annotation(hint, owner):
    return hint if hint is Signature.empty else _Annotation(_format_hint(hint, owner))


def format_signature(function, owner=None):
    sig = signature(function)
    parameters = [
        param.replace(annotation=_annotation(param.annotation, owner)) for param in sig.parameters.values()
    ]
    return str(
        sig.replace(parameters=parameters, return_annotation=_annotation(sig.return_annotation, owner))
    )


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
            rows.append(f"    property {key}{format_signature(method.fget, obj)}")
        elif callable(method):
            descriptor = getattr_static(obj, key)
            binding = (
                type(descriptor).__name__ + " "
                if isinstance(descriptor, classmethod | staticmethod)
                else ""
            )
            rows.append(f"    {binding}{key}{format_signature(method, obj)}")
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
