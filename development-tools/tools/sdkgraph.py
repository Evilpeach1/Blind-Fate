"""校验 SDK、Pluggy 钩子和桥接模块的依赖方向。"""

import ast
import re
import tomllib
from textwrap import dedent

from . import hostgraph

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
        ("blind-fate-sdk>=2,<3", "blind-fate-hooks>=1.1,<2", "blind-fate>=0.4.6,<0.5", "pluggy>=1.6,<2"),
    ),
}
LICENSE_NAME = "MIT"
SETUP_PYTHON = "actions/setup-python@v7"
PYTHON_MINORS = range(11, 16)
PYTHON_VERSIONS = tuple(f"3.{minor}" for minor in PYTHON_MINORS)
PYTHON_REQUIREMENT = f">={PYTHON_VERSIONS[0]},<3.{PYTHON_MINORS.stop}"
PYTHON_CLASSIFIERS = {f"Programming Language :: Python :: {v}" for v in PYTHON_VERSIONS}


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
    classifiers = {
        classifier
        for classifier in project["classifiers"]
        if classifier.startswith("Programming Language :: Python :: 3.")
    }
    if classifiers != PYTHON_CLASSIFIERS:
        raise ValueError(f"{path}: Python classifiers differ from supported versions")


def check_python_support(root, tools, design):
    minimum = PYTHON_VERSIONS[0]
    config = tomllib.loads((tools / "pyproject.toml").read_text("utf8"))["tool"]
    if config["ruff"]["target-version"] != "py" + minimum.replace(".", ""):
        raise ValueError("Ruff must target the minimum Python version")
    mypy = config["mypy"]
    if mypy.get("python_version") != minimum or not (mypy.get("strict") and mypy.get("warn_unreachable")):
        raise ValueError("mypy must check the minimum Python version in strict mode")
    if not {"blind_fate", "sdk", "tests/sensor.py"}.issubset(mypy.get("files", ())):
        raise ValueError("mypy must check all four packages and the recovery example")
    guide = (root / "docs/plugins.md").read_text("utf8")
    if f'requires-python = "{PYTHON_REQUIREMENT}"' not in guide:
        raise ValueError("Python version drift in plugin template")
    if f"CPython {minimum} 至 {PYTHON_VERSIONS[-1]}" not in design:
        raise ValueError("Python version drift in design")
    check_workflow((root / ".github/workflows/verify.yml").read_text("utf8"))


def _ci_script(style, body):
    lines = dedent(body).splitlines()
    if style == "|":
        return "\n".join(lines)
    # Blank or more-indented lines retain a newline in a folded YAML command.
    if style not in {">", ">-"} or any(not line or line.startswith(" ") for line in lines):
        raise ValueError("expected one folded CI command")
    return " ".join(lines)


def _ci_fields(text, *required, optional=()):
    """Read only this workflow's block mappings. Reject duplicate or unsupported directives."""
    fields = {}
    for block in re.split(r"\n(?=\S)", text.strip("\n")):
        heading, _, body = block.rstrip().partition("\n")
        if heading.startswith("#") and not body:
            continue
        match = re.fullmatch(r"([\w-]+):(?: +(.+))?", heading)
        if not match or match[1] in fields:
            raise ValueError(f"invalid or duplicate CI field: {heading}")
        key, value = match.groups()
        if value and body:
            if key != "run":
                raise ValueError(f"unexpected continuation for CI {key}")
            value = _ci_script(value, body)
        if key == "name" and not value:
            raise ValueError("expected inline CI name")
        fields[key] = value or dedent(body)
    if set(required) - fields.keys() or fields.keys() - set(required) - set(optional):
        raise ValueError(f"unexpected CI fields: {sorted(fields)}")
    return fields


def _ci_list(text):
    if not re.fullmatch(r"\[.*\]", text):
        raise ValueError(f"expected inline CI list: {text}")
    values = []
    for item in text[1:-1].split(","):
        match = re.fullmatch(r"(['\"]?)([\w.-]+)\1", item.strip())
        if not match:
            raise ValueError(f"unexpected CI list item: {item}")
        values.append(match[2])
    return sorted(values)


def _ci_step(text):
    step = _ci_fields(dedent("  " + text), optional=("name", "run", "uses", "with", "id", "shell"))
    step.pop("name", None)
    if "with" in step:
        step["with"] = _ci_fields(
            step["with"], optional=("persist-credentials", "python-version", "path", "ref")
        )
    return step


def _ci_steps(jobs, name, minutes, **axes):
    job = _ci_fields(jobs[name], "strategy", "runs-on", "steps", "timeout-minutes", optional=("name",))
    if job["timeout-minutes"] != str(minutes):
        raise ValueError(f"CI {name} needs a {minutes}-minute timeout")
    if job["runs-on"] != "${{ matrix.os }}":
        raise ValueError(f"CI {name} must run on the OS matrix")
    strategy = _ci_fields(job["strategy"], "matrix", "fail-fast")
    if strategy["fail-fast"] != "false":
        raise ValueError(f"CI {name} must run all matrix combinations")
    axes["os"] = ("ubuntu-latest", "windows-latest")
    matrix = _ci_fields(strategy["matrix"], *axes)
    for axis, values in axes.items():
        if _ci_list(matrix[axis]) != sorted(values):
            raise ValueError(f"unexpected CI {name} {axis} matrix")
    prefix, *items = re.split(r"(?m)^- ", job["steps"])
    steps = [_ci_step(item) for item in items]
    checkout = {"uses": "actions/checkout@v7", "with": {"persist-credentials": "false"}}
    if prefix or steps[:1] != [checkout]:
        raise ValueError(f"CI {name} must check out the tested revision with its tools")
    return steps[1:]


def check_workflow(text):
    text = re.sub(r"\$\{\{ *([\w.-]+) *\}\}", r"${{ \1 }}", text)
    workflow = _ci_fields(
        "\n".join(line.rstrip() for line in text.splitlines()),
        "on",
        "permissions",
        "jobs",
        optional=("name",),
    )
    if _ci_fields(workflow["permissions"], "contents")["contents"] != "read":
        raise ValueError("CI needs read-only repository access")
    if _ci_list(workflow["on"]) != sorted(("push", "pull_request", "workflow_dispatch")):
        raise ValueError("CI must run on push, pull requests and manual dispatch")
    jobs = _ci_fields(workflow["jobs"], "verify", "replay")
    verify = _ci_steps(jobs, "verify", 40, python=PYTHON_VERSIONS, pluggy=("1.6", "1.7"))
    if verify != [
        {"uses": SETUP_PYTHON, "with": {"python-version": "${{ matrix.python }}"}},
        {
            "run": 'python -m pip install -r development-tools/requirements-dev.txt "pluggy~=${{ matrix.pluggy }}.0"'
        },
        {"run": "python -m pip check"},
        {"run": "python -B -X utf8 development-tools/verify.py ."},
        {
            "shell": "bash",
            "run": 'git status --short --ignored\ntest -z "$(git status --porcelain --ignored)"',
        },
    ]:
        raise ValueError("CI verify must run the full matrix and check the working tree")
    setup, paths = [], []
    for version in PYTHON_VERSIONS:
        key = "py" + version.replace(".", "")
        setup.append({"uses": SETUP_PYTHON, "id": key, "with": {"python-version": f'"{version}"'}})
        paths.append('"${{ steps.' + key + '.outputs.python-path }}"')
    command = "python -B -S -X utf8 development-tools/verify.py . compat_check --interpreters"
    if _ci_steps(jobs, "replay", 10) != [*setup, {"run": " ".join([command, *paths])}]:
        raise ValueError("CI replay must use the setup paths for all supported Python versions in order")


def check_distribution(path, name, dependencies, compatibility):
    data = tomllib.loads(path.read_text("utf8"))
    project = data["project"]
    if name != "blind-fate-report":
        check_metadata(path, project)
    if project["name"] != name or project["requires-python"] != PYTHON_REQUIREMENT:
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
    cells = [
        row.strip("| ").split(" | ") for row in compatibility.splitlines() if row.startswith(f"| {name} | ")
    ]
    if (
        len(cells) != 1
        or cells[0][1] != project["version"]
        or sorted(cells[0][2].split("、")) != sorted(dependencies or ("无",))
    ):
        raise ValueError(f"{name}: incompatible package table")


def check_license(path, expected):
    project = tomllib.loads(path.read_text("utf8"))["project"]
    if project.get("license-files") != ["LICENSE"]:
        raise ValueError(f"{path}: expected explicit license file")
    license_path = path.parent / "LICENSE"
    if not license_path.is_file() or license_path.read_bytes() != expected:
        raise ValueError(f"{path}: license file differs from project license")


def check_packages(root, tools):
    license_path = root / "LICENSE"
    license_text = license_path.read_text("utf8")
    if not license_text.startswith(f"{LICENSE_NAME} License\n"):
        raise ValueError(f"{license_path}: license text does not match package metadata")
    files = {root / folder / "pyproject.toml": (name, deps) for name, (folder, deps) in PROJECTS.items()}
    files[tools / "fixtures/report/pyproject.toml"] = (
        "blind-fate-report",
        ("blind-fate-hooks>=1.1,<2", "blind-fate-sdk>=2,<3"),
    )
    actual = set(root.rglob("pyproject.toml")) | set((tools / "fixtures").rglob("pyproject.toml"))
    actual.discard(root / "development-tools/pyproject.toml")
    if files.keys() != actual:
        raise ValueError(f"unexpected package manifests: {files.keys() ^ actual}")
    design = (root / "docs/design.md").read_text("utf8")
    compatibility = (root / "docs/compatibility.md").read_text("utf8")
    check_python_support(root, tools, design)
    for path, (name, dependencies) in files.items():
        check_distribution(path, name, dependencies, compatibility)
        if name != "blind-fate-report":
            check_license(path, license_path.read_bytes())
    lines = (tools / "requirements-dev.txt").read_text("utf8").splitlines()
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
        "blind_fate.validation.bind_arguments",
        "blind_fate.validation.is_synchronous",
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
        "importlib.metadata",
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
        "blind_fate.runtime.ContractError",
        ".contracts",
    },
    "blind_fate_bridge.assembly": {
        "collections.abc",
        "contextlib",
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
        "annotationlib",
        "functools",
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
