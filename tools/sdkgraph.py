"""校验 SDK、Pluggy 钩子和桥接模块的依赖方向。"""

import ast
import tomllib

if __package__:
    from . import hostgraph
else:
    import hostgraph

PACKAGES = {
    "blind_fate_sdk": "blind_fate_sdk",
    "blind_fate_hooks": "hooks/blind_fate_hooks",
    "blind_fate_bridge": "bridge/blind_fate_bridge",
}

PROJECTS = {
    "blind-fate": ("", ()),
    "blind-fate-sdk": ("sdk", ()),
    "blind-fate-hooks": ("sdk/hooks", ("pluggy>=1.6,<2",)),
    "blind-fate-bridge": (
        "sdk/bridge",
        ("blind-fate-sdk>=2,<3", "blind-fate-hooks>=1.1,<2", "blind-fate>=0.4.3,<0.5", "pluggy>=1.6,<2"),
    ),
}
LICENSE_NAME = "MIT"


def check_ranges(dependencies):
    for dependency in dependencies:
        if "==" in dependency or "@" in dependency or not (">" in dependency or "<" in dependency):
            raise ValueError(f"expected dependency range: {dependency}")


def check_contents(path, name, config):
    package = name.replace("-", "_")
    if name == "blind-fate-report":
        if config.get("py-modules") != [package] or "packages" in config:
            raise ValueError(f"{path}: expected one example module")
        return
    expected = [package, "blind_fate.runtime"] if name == "blind-fate" else [package]
    if config.get("packages") != expected or "py-modules" in config:
        raise ValueError(f"{path}: unexpected wheel packages")
    if config.get("package-data") != {key: ["py.typed"] for key in expected}:
        raise ValueError(f"{path}: package data must contain only type markers")


def check_metadata(path, project):
    fields = ("readme", "license", "authors", "urls", "classifiers")
    if any(not project.get(field) for field in fields):
        raise ValueError(f"{path}: incomplete distribution metadata")
    if not isinstance(project["readme"], str | dict):
        raise ValueError(f"{path}: invalid readme metadata")
    if not isinstance(project["license"], str):
        raise ValueError(f"{path}: invalid license metadata")
    if project["license"] != LICENSE_NAME:
        raise ValueError(f"{path}: license does not match the project license")
    if not isinstance(project["authors"], list) or not all(
        isinstance(author, dict) and author.get("name") for author in project["authors"]
    ):
        raise ValueError(f"{path}: invalid author metadata")
    if not isinstance(project["urls"], dict) or not all(
        isinstance(url, str) and url for url in project["urls"].values()
    ):
        raise ValueError(f"{path}: invalid project URLs")
    if not isinstance(project["classifiers"], list) or not all(
        isinstance(classifier, str) and classifier for classifier in project["classifiers"]
    ):
        raise ValueError(f"{path}: invalid classifiers")


def check_distribution(path, name, dependencies, design):
    data = tomllib.loads(path.read_text("utf8"))
    project = data["project"]
    if name != "blind-fate-report":
        check_metadata(path, project)
    if project["name"] != name or project["requires-python"] != ">=3.12,<3.14":
        raise ValueError(f"{path}: unexpected package or Python support")
    check_ranges(data["build-system"]["requires"])
    check_ranges(project["dependencies"])
    check_contents(path, name, data["tool"]["setuptools"])
    if "optional-dependencies" in project or "dynamic" in project:
        raise ValueError(f"{path}: undeclared extras or dynamic metadata")
    if sorted(project["dependencies"]) != sorted(dependencies):
        raise ValueError(f"{path}: dependency drift")
    if name == "blind-fate-report":
        if project["version"] != "1.0.0":
            raise ValueError(f"{path}: unexpected example version")
        return
    package = name.replace("-", "_")
    entry = path.parent / package / "__init__.py"
    versions = [
        node
        for node in ast.parse(entry.read_text("utf8")).body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets)
    ]
    if len(versions) != 1 or ast.literal_eval(versions[0].value) != project["version"]:
        raise ValueError(f"{entry}: version mismatch")
    cells = [row.strip("| ").split(" | ") for row in design.splitlines() if row.startswith(f"| {name} | ")]
    if (
        len(cells) != 1
        or cells[0][1] != project["version"]
        or sorted(cells[0][2].split("、")) != sorted(dependencies or ("无",))
    ):
        raise ValueError(f"{name}: incompatible design table")


def check_license(path, expected):
    project = tomllib.loads(path.read_text("utf8"))["project"]
    if project.get("license-files") != ["LICENSE"]:
        raise ValueError(f"{path}: expected explicit license file")
    license_path = path.parent / "LICENSE"
    if not license_path.is_file() or license_path.read_bytes() != expected:
        raise ValueError(f"{path}: license file differs from project license")


def check_packages(root):
    license_path = root / "LICENSE"
    license_text = license_path.read_text("utf8")
    if not license_text.startswith(f"{LICENSE_NAME} License\n"):
        raise ValueError(f"{license_path}: license text does not match package metadata")
    files = {root / folder / "pyproject.toml": (name, deps) for name, (folder, deps) in PROJECTS.items()}
    files[root / "examples/report/pyproject.toml"] = (
        "blind-fate-report",
        ("blind-fate-hooks>=1.1,<2", "blind-fate-sdk>=2,<3"),
    )
    actual = set(root.rglob("pyproject.toml"))
    if files.keys() != actual:
        raise ValueError(f"unexpected package manifests: {files.keys() ^ actual}")
    design = (root / "docs/design.md").read_text("utf8")
    for path, (name, dependencies) in files.items():
        check_distribution(path, name, dependencies, design)
        if name != "blind-fate-report":
            check_license(path, license_path.read_bytes())
    lines = (root / "requirements-dev.txt").read_text("utf8").splitlines()
    requirements = [line.split("#")[0].strip() for line in lines if line.split("#")[0].strip()]
    check_ranges(requirements)
    if [line for line in requirements if line.lower().startswith("pluggy")] != ["pluggy>=1.6,<2"]:
        raise ValueError("development Pluggy range must match hooks")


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
    hostgraph.check_module(module, tree)
    edges = set()
    for node in ast.walk(tree):
        names = _imports(node)
        if names - SDK[module]:
            raise ValueError(f"{module}:{node.lineno} forbidden dependency {sorted(names - SDK[module])}")
        edges.update(names)
    return sorted(edges)


def describe(root):
    hostgraph.check_graph(
        {
            module: {module.rpartition(".")[0] + edge for edge in edges if edge.startswith(".")}
            for module, edges in SDK.items()
        }
    )
    files = {}
    for package, folder in PACKAGES.items():
        base = root / "sdk" / folder
        for path in base.rglob("*.py"):
            name = path.relative_to(base).with_suffix("").as_posix()
            files[package + "." + name] = path
    if files.keys() != SDK.keys():
        raise ValueError(f"unexpected_sdk_layout: {sorted(files.keys() ^ SDK.keys())}")
    for module, path in sorted(files.items()):
        tree = hostgraph.parse_source(path)
        yield path, tree, dependencies(module, tree)
