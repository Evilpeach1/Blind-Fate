"""Offline release checks with temporary builds, environments and databases.

Metadata checks cover this repository's frozen version-range declarations.
Normalization covers names/extras, specifier order/spacing and marker quoting.
General PEP 508/440 parsing and semantic equivalence are outside this scope.
Artifact checks target the four formal pure-Python distributions with Metadata
2.4, Wheel 1.0 and a single py3-none-any tag, without wheel build tags.
"""

import argparse
import ast
import base64
import configparser
import csv
import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tokenize
import tomllib
import venv
from contextlib import closing
from email.parser import BytesParser
from importlib.metadata import distribution
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import ROOT, TOOL_ROOT, verify

REPORT = TOOL_ROOT / "fixtures" / "report"
PYTHON = Path(sys.executable)
PIP = ("-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir")


def invoke(folder, command):
    # Launchers and pip's build and --python children do not inherit interpreter flags.
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith(("PYTHON", "PIP_", "_PIP_"))
    }
    env.update(
        PIP_CONFIG_FILE=os.devnull,
        PYTHONNOUSERSITE="1",
        PYTHONSAFEPATH="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
    )
    proc = subprocess.run(
        command,
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf8",
        errors="replace",
        timeout=180,
    )
    if proc.returncode:
        raise RuntimeError(f"{command} returned {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    return proc


def run(folder, python, *args):
    tests = args[:2] == ("-m", "unittest")
    if tests:
        args = (TOOL_ROOT / "tools/verify.py", "--tests", *args[2:])
    proc = invoke(folder, [python, "-I", "-B", "-X", "utf8", *args])
    if tests and not verify.unittest_summary(proc.stderr):
        raise AssertionError(f"incomplete example tests\n{proc.stderr}")
    return proc.stdout.strip()


def pluggy_wheel(folder, wheels):
    """Repack just the active pure-Python distribution, including its license and metadata."""
    package = distribution("pluggy")
    target = folder / "unpacked"
    for path in package.files:
        if path.parts[0] not in ("pluggy", f"pluggy-{package.version}.dist-info"):
            continue
        if (
            path.name in ("RECORD", "REQUESTED", "INSTALLER", "direct_url.json")
            or "__pycache__" in path.parts
        ):
            continue
        dest = target / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path.locate(), dest)
    run(folder, PYTHON, "-m", "wheel", "pack", target, "-d", wheels)
    return package.version


def wheel(folder, wheels, *sources):
    run(
        folder,
        PYTHON,
        *PIP,
        "wheel",
        "--no-index",
        "--no-deps",
        "--no-build-isolation",
        "-w",
        wheels,
        *sources,
    )


def license_files(source, project):
    """Resolve each declared pattern within the package's own source tree."""
    patterns = project.get("license-files", [])
    if not patterns:
        raise AssertionError(f"no license-files declared for {project['name']}")
    licenses = {}
    for pattern in patterns:
        matches = [path for path in source.glob(pattern) if path.is_file()]
        if not matches:
            raise AssertionError(f"unmatched license pattern for {project['name']}: {pattern}")
        for path in matches:
            path.resolve().relative_to(source.resolve())
            content = path.read_bytes()
            if not content.strip():
                raise AssertionError(f"empty license file: {path}")
            licenses[path.relative_to(source).as_posix()] = content
    return licenses


def single_metadata_field(metadata, field, artifact):
    values = metadata.get_all(field, [])
    if len(values) != 1 or not values[0].strip():
        raise AssertionError(f"expected one nonempty {field} in {artifact}")
    return values[0].strip()


def license_metadata(content, project, licenses, artifact):
    metadata = BytesParser().parsebytes(content)
    if metadata.get_all("Metadata-Version", []) != ["2.4"]:
        raise AssertionError(f"unsupported or duplicate Metadata-Version in {artifact}")
    for field in (
        "Summary",
        "Description",
        "Description-Content-Type",
        "Keywords",
        "Home-page",
        "Download-URL",
        "Author",
        "Author-email",
        "Maintainer",
        "Maintainer-email",
        "License",
    ):
        if len(metadata.get_all(field, [])) > 1:
            raise AssertionError(f"duplicate {field} in {artifact}")
    if (
        normalized_name(single_metadata_field(metadata, "Name", artifact)),
        single_metadata_field(metadata, "Version", artifact),
    ) != (
        normalized_name(project["name"]),
        project["version"],
    ):
        raise AssertionError(f"incorrect package identity in {artifact}")
    if metadata.get_all("License-Expression", []) != [project["license"]]:
        raise AssertionError(f"incorrect license expression in {artifact}")
    if sorted(metadata.get_all("License-File", [])) != sorted(licenses):
        raise AssertionError(f"incorrect license file metadata in {artifact}")
    python = metadata.get_all("Requires-Python", [])
    if len(python) != 1 or specifiers(python[0]) != specifiers(project["requires-python"]):
        raise AssertionError(f"incorrect Requires-Python in {artifact}")
    declared = sorted(requirement(value) for value in project.get("dependencies", []))
    actual = sorted(requirement(value) for value in metadata.get_all("Requires-Dist", []))
    if actual != declared:
        raise AssertionError(f"incorrect Requires-Dist in {artifact}")


def normalized_name(value):
    return re.sub(r"[-_.]+", "-", value).lower()


def specifiers(value):
    value = value.strip()
    if value.startswith("(") and value.endswith(")"):
        value = value[1:-1].strip()
    result = set()
    for clause in value.split(",") if value else ():
        match = re.fullmatch(r"\s*(===|~=|==|!=|<=|>=|<|>)\s*([^\s,()]+)\s*", clause)
        if match is None:
            raise AssertionError(f"invalid version specifier: {clause}")
        result.add((match[1], match[2].lower()))
    return tuple(sorted(result))


def requirement(value):
    """Normalize names, specifier order and marker quotes without evaluating markers."""
    dependency, _, marker = value.partition(";")
    match = re.fullmatch(r"\s*([\w.-]+)\s*(?:\[([\w.,\s-]+)\])?\s*(.*?)\s*", dependency)
    if match is None:
        raise AssertionError(f"invalid Requires-Dist: {value}")
    extras = tuple(
        sorted({normalized_name(extra.strip()) for extra in (match[2] or "").split(",") if extra.strip()})
    )
    tokens = tokenize.generate_tokens(StringIO(marker.strip()).readline)
    ignored = (tokenize.ENDMARKER, tokenize.NEWLINE, tokenize.NL, tokenize.INDENT, tokenize.DEDENT)
    normalized_marker = tuple(
        (token.type, ast.literal_eval(token.string) if token.type == tokenize.STRING else token.string)
        for token in tokens
        if token.type not in ignored
    )
    return normalized_name(match[1]), extras, specifiers(match[3]), normalized_marker


def package_contents(source, config):
    """Capture direct modules and type markers from each explicitly declared package."""
    contents = {}
    for package in config["tool"]["setuptools"]["packages"]:
        folder = source / package.replace(".", "/")
        if not folder.is_dir():
            raise AssertionError(f"missing source package: {package}")
        for path in folder.iterdir():
            if path.is_file() and (path.suffix == ".py" or path.name == "py.typed"):
                contents[path.relative_to(source).as_posix()] = path.read_bytes()
    return contents


def check_package_contents(contents, expected, artifact):
    actual = {name: content for name, content in contents.items() if name.endswith((".py", "/py.typed"))}
    if actual != expected:
        raise AssertionError(f"wheel Python members differ from source in {artifact}")


def check_wheel_metadata(content, project, artifact):
    """Check the current pure-Python releases with a single tag and no build tag."""
    metadata = BytesParser().parsebytes(content)
    expected = {"Wheel-Version": "1.0", "Root-Is-Purelib": "true", "Tag": "py3-none-any"}
    for field, value in expected.items():
        actual = single_metadata_field(metadata, field, artifact)
        if (actual.lower() if field == "Root-Is-Purelib" else actual) != value:
            raise AssertionError(f"incorrect {field} in {artifact}")
    if metadata.get_all("Build", []) or len(metadata.get_all("Generator", [])) > 1:
        raise AssertionError(f"unsupported Build or duplicate Generator in {artifact}")
    name = project["name"].replace("-", "_")
    if artifact != f"{name}-{project['version']}-py3-none-any.whl":
        raise AssertionError(f"wheel filename differs from identity or Tag in {artifact}")


def check_wheel_members(contents, packages, licenses, info, artifact):
    """Limit members to source modules, typing markers and known release metadata.

    Future resources must extend the source inventory using explicit package-data
    declarations, compare source bytes on both build paths, and add focused tests
    before extending this allowed set. Do not allow arbitrary suffixes or folders.
    """
    allowed = set(packages) | {f"{info}/licenses/{name}" for name in licenses}
    allowed.update(
        f"{info}/{name}"
        for name in (
            "METADATA",
            "WHEEL",
            "RECORD",
            "top_level.txt",
            "entry_points.txt",
            "RECORD.jws",
            "RECORD.p7s",
        )
    )
    unexpected = contents.keys() - allowed
    if unexpected:
        raise AssertionError(f"unexpected wheel members in {artifact}: {sorted(unexpected)}")


def entry_point(value):
    match = re.fullmatch(r"\s*([\w.]+)\s*(?::\s*([\w.]+))?\s*(?:\[\s*([\w.,\s-]+)\s*\])?\s*", value)
    if match is None:
        raise AssertionError(f"invalid entry point: {value}")
    extras = tuple(
        sorted({normalized_name(extra.strip()) for extra in (match[3] or "").split(",") if extra.strip()})
    )
    return match[1], match[2], extras


def check_entry_points(content, project, artifact):
    groups = dict(project.get("entry-points", {}))
    for key, group in (("scripts", "console_scripts"), ("gui-scripts", "gui_scripts")):
        if project.get(key):
            groups[group] = project[key]
    expected = {
        group: {name: entry_point(value) for name, value in entries.items()}
        for group, entries in groups.items()
    }
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.optionxform = str
    try:
        parser.read_string(content.decode("utf8"))
    except (configparser.Error, UnicodeError) as error:
        raise AssertionError(f"invalid entry point metadata in {artifact}") from error
    actual = {
        group: {name: entry_point(value) for name, value in parser[group].items()}
        for group in parser.sections()
    }
    if parser.defaults() or actual != expected:
        raise AssertionError(f"incorrect entry point mapping in {artifact}")


def check_record_hash(content, digest, size, name):
    algorithm, separator, encoded = digest.partition("=")
    try:
        calculated = hashlib.new(algorithm, content)
    except ValueError as error:
        raise AssertionError(f"unsupported RECORD hash for {name}") from error
    if not separator or calculated.digest_size < 32:
        raise AssertionError(f"invalid RECORD hash algorithm for {name}")
    expected = base64.urlsafe_b64encode(calculated.digest()).rstrip(b"=").decode("ascii")
    if encoded != expected:
        raise AssertionError(f"incorrect RECORD hash for {name}")
    if not re.fullmatch(r"[0-9]+", size) or int(size) != len(content):
        raise AssertionError(f"incorrect RECORD size for {name}")


def check_record(contents, info):
    record = f"{info}/RECORD"
    signatures = {f"{record}.jws", f"{record}.p7s"}
    rows = list(csv.reader(StringIO(contents[record].decode("utf8")), strict=True))
    if any(len(row) != 3 for row in rows):
        raise AssertionError("RECORD rows must contain three fields")
    names = [row[0] for row in rows]
    if len(names) != len(set(names)) or set(names) != contents.keys() - signatures:
        raise AssertionError("RECORD must list each wheel file exactly once, excluding signatures")
    for name, digest, size in rows:
        if name == record:
            if digest or size:
                raise AssertionError("RECORD must leave its own hash and size empty")
        else:
            check_record_hash(contents[name], digest, size, name)
    return sorted(rows)


def sdist_licenses(path, project, licenses):
    """Read required members without extracting the archive to the filesystem."""
    prefix = path.name.removesuffix(".tar.gz")
    required = {f"{prefix}/{name}": content for name, content in licenses.items()}
    metadata_path = f"{prefix}/PKG-INFO"
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        names = [member.name for member in members]
        if len(names) != len(set(names)):
            raise AssertionError(f"duplicate sdist members in {path.name}")
        contents = {}
        for name in (*required, metadata_path):
            member = archive.getmember(name)
            if not member.isfile():
                raise AssertionError(f"non-file sdist member in {path.name}: {name}")
            with archive.extractfile(member) as archive_file:
                contents[name] = archive_file.read()
    license_metadata(contents[metadata_path], project, licenses, path.name)
    if any(contents[name] != content for name, content in required.items()):
        raise AssertionError(f"sdist license content differs from source in {path.name}")


def sdist(folder, source, project):
    name = project["name"].replace("-", "_")
    output = folder / "sdists" / name
    output.mkdir(parents=True)
    run(
        source,
        PYTHON,
        "-c",
        "import sys\nfrom setuptools.build_meta import build_sdist\nbuild_sdist(sys.argv[1])",
        output,
    )
    expected = output / f"{name}-{project['version']}.tar.gz"
    if list(output.iterdir()) != [expected]:
        raise AssertionError(f"unexpected sdist artifacts for {project['name']}")
    return expected


def wheel_contents(path, config, licenses, packages):
    project = config["project"]
    name = project["name"].replace("-", "_")
    info = f"{name}-{project['version']}.dist-info"
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise AssertionError(f"duplicate wheel members in {path.name}")
        contents = {
            member.filename: archive.read(member) for member in archive.infolist() if not member.is_dir()
        }
    required = {f"{info}/{name}" for name in ("METADATA", "WHEEL", "RECORD")}
    for package in config["tool"]["setuptools"]["packages"]:
        required.update(f"{package.replace('.', '/')}/{name}" for name in ("__init__.py", "py.typed"))
    if project.get("scripts") or project.get("gui-scripts") or project.get("entry-points"):
        required.add(f"{info}/entry_points.txt")
    if not required <= contents.keys():
        raise AssertionError(f"missing wheel members in {path.name}: {sorted(required - contents.keys())}")
    license_metadata(contents[f"{info}/METADATA"], project, licenses, path.name)
    check_wheel_metadata(contents[f"{info}/WHEEL"], project, path.name)
    for name, content in licenses.items():
        if contents.get(f"{info}/licenses/{name}") != content:
            raise AssertionError(f"wheel license content differs from source in {path.name}: {name}")
    check_package_contents(contents, packages, path.name)
    check_entry_points(contents.get(f"{info}/entry_points.txt", b""), project, path.name)
    check_wheel_members(contents, packages, licenses, info, path.name)
    records = check_record(contents, info)
    contents.pop(f"{info}/RECORD")
    return contents, records


def release_wheels(folder, wheels, sources):
    """Install only sdist-built release wheels after comparing both build paths."""
    configs = [tomllib.loads((source / "pyproject.toml").read_text("utf8")) for source in sources]
    licenses = [
        license_files(source, config["project"]) for source, config in zip(sources, configs, strict=True)
    ]
    packages = [package_contents(source, config) for source, config in zip(sources, configs, strict=True)]
    # Generate every sdist before wheel builds can leave build/ or egg-info state.
    archives = [
        sdist(folder, source, config["project"]) for source, config in zip(sources, configs, strict=True)
    ]
    for archive, config, files in zip(archives, configs, licenses, strict=True):
        sdist_licenses(archive, config["project"], files)
    direct = folder / "source-wheels"
    direct.mkdir()
    wheel(folder, direct, *sources)
    wheel(folder, wheels, *archives)
    for config, files, expected in zip(configs, licenses, packages, strict=True):
        project = config["project"]
        name = project["name"].replace("-", "_")
        originals = list(direct.glob(f"{name}-*.whl"))
        rebuilt = list(wheels.glob(f"{name}-*.whl"))
        if len(originals) != 1 or len(rebuilt) != 1:
            raise AssertionError(f"expected one wheel per build path for {project['name']}")
        original, candidate = originals[0], rebuilt[0]
        if original.name != candidate.name or not candidate.name.startswith(
            f"{name}-{project['version']}-"
        ):
            raise AssertionError(f"incorrect wheel filename for {project['name']}")
        if wheel_contents(original, config, files, expected) != wheel_contents(
            candidate, config, files, expected
        ):
            raise AssertionError(f"sdist wheel content differs for {project['name']}")


def build(folder, wheels):
    source = folder / "source"
    source.mkdir()
    for name in ("README.md", "pyproject.toml", "LICENSE"):
        path = ROOT / name
        if not path.is_file():
            raise FileNotFoundError(path)
        shutil.copyfile(path, source / name)
    for name in ("blind_fate", "sdk"):
        shutil.copytree(
            ROOT / name, source / name, ignore=shutil.ignore_patterns("*.egg-info", "build", "__pycache__")
        )
    sdk = source / "sdk"
    release_wheels(folder, wheels, (source, sdk, sdk / "hooks", sdk / "bridge"))
    # The example remains an installation fixture, outside release artifact checks.
    wheel(folder, wheels, shutil.copytree(REPORT, folder / "report"))
    # A simulated patch, never released. Keep it outside the normal resolver's search directory.
    version = tomllib.loads((source / "pyproject.toml").read_text("utf8"))["project"]["version"]
    prefix, number = version.rsplit(".", 1)
    patch = f"{prefix}.{int(number) + 1}"
    for path in (source / "pyproject.toml", source / "blind_fate" / "__init__.py"):
        content = path.read_text("utf8").replace(f'"{version}"', f'"{patch}"')
        path.write_text(content, "utf8")
    wheel(folder, folder / "upgrade", source)
    return version, patch


def fixture(folder, wheels, name, entries, code):
    """Build independent test providers without adding packages to the repository."""
    source = folder / name
    source.mkdir()
    (source / f"{name}.py").write_text(code, "utf8")
    project = f'''
[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"
[project]
name = "{name}"
version = "1.0.0"
{entries}
[tool.setuptools]
py-modules = ["{name}"]
'''
    (source / "pyproject.toml").write_text(project, "utf8")
    wheel(folder, wheels, source)


def existing_provider(folder, wheels):
    fixture(
        folder,
        wheels,
        "existing",
        """
dependencies = ["blind-fate-sdk>=2,<3", "blind-fate-hooks>=1.1,<2"]
[project.entry-points."blind_fate.decoder.v2"]
"meter.total" = "existing:decoder"
"bad.duplicate" = "existing:decoder"
[project.entry-points."blind_fate.rules.v2"]
"meter.total" = "existing:ruleset"
[project.entry-points."blind_fate.contract.v1"]
"meter.total.v1" = "existing"
""",
        """
from blind_fate_sdk.v2 import Decoder, Reading, Ruleset, Update
from blind_fate_hooks.v1 import Contract, hookimpl
from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class Measurement:
    number: int

def accepts(value):
    return type(value) is int

@hookimpl
def get_contract(schema):
    return Contract(schema=schema, accepts=accepts)

def decode(frame):
    return Reading(int(frame.content))

class Sum:
    def initial(self):
        return 0
    def advance(self, state, previous, current):
        return Update(state + current.value, (state + current.value, previous is not None))

def decoder():
    return Decoder(schema='meter.total.v1', revision='v1', decode=decode)

def ruleset():
    return Ruleset(schema='meter.total.v1', revision='v1', rules=Sum(), records=(Measurement,))
""",
    )


def future_provider(folder, wheels):
    fixture(
        folder,
        wheels,
        "future_provider",
        """
[project.entry-points."blind_fate.decoder.v3"]
"meter.total" = "future_provider:decoder"
"future.only" = "future_provider:decoder"
[project.entry-points."blind_fate.rules.v3"]
"meter.total" = "future_provider:ruleset"
""",
        "raise RuntimeError('unsupported provider was imported')",
    )


def malformed(folder, wheels):
    fixture(
        folder,
        wheels,
        "invalid_provider",
        """
dependencies = ["blind-fate-sdk>=2,<3"]
[project.entry-points."blind_fate.decoder.v2"]
"bad.signature" = "invalid_provider:signature"
"bad.async" = "invalid_provider:asynchronous"
"bad.conflict" = "invalid_provider:conflict"
"bad.missing" = "invalid_provider:missing"
"bad.duplicate" = "invalid_provider:missing"
[project.entry-points."blind_fate.rules.v2"]
"bad.missing" = "invalid_provider:ruleset"
""",
        """
from dataclasses import dataclass
from blind_fate_sdk.v2 import Decoder, Reading, Ruleset, Update

@dataclass(frozen=True, slots=True)
class Measurement:
    text: str

def decode(frame):
    return Reading(1)

def signature(arg):
    raise AssertionError()

async def asynchronous():
    raise AssertionError()

def conflict():
    return Decoder(schema='meter.total.v1', revision='v1', decode=decode, records=(Measurement,))

def missing():
    return Decoder(schema='absent.v1', revision='v1', decode=decode)

class Rules:
    def initial(self):
        return 0
    def advance(self, state, previous, current):
        return Update(state)

def ruleset():
    return Ruleset(schema='absent.v1', revision='v1', rules=Rules())
""",
    )


class Environment:
    def __init__(self, folder, name):
        # Windows runners can pass a short TEMP path to venv's launcher.
        folder = folder.resolve(strict=True)
        self.path = folder / name
        self.wheels = folder / "wheels"
        venv.EnvBuilder(with_pip=False).create(self.path)
        self.python = self.path / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def pip(self, *args):
        return run(self.path, PYTHON, *PIP, "--python", self.python, *args)

    def install(self, *names):
        self.pip("install", "--no-index", "--find-links", self.wheels, "--no-compile", *names)
        self.pip("check")

    def remove(self, name):
        self.pip("uninstall", "-y", name)
        self.pip("check")

    def execute(self, *args):
        return run(self.path, self.python, *args)

    def check(self, code):
        return self.execute("-c", code)

    def command(self, name, module, *args):
        """Exercise pip's launcher and the module with the same arguments in this environment."""
        launcher = self.python.with_name(name + self.python.suffix)
        if not launcher.is_file():
            raise AssertionError(f"missing installed command: {launcher}")
        expected = self.execute("-m", module, *args)
        actual = invoke(self.path, [launcher, *args]).stdout.strip()
        if not expected or actual != expected:
            raise AssertionError(f"{name} printed {actual!r}, expected {expected!r} from {module}")
        return actual


def guide_example(guide, heading, language):
    """Run the published example only after both editions agree on its source."""
    marker = f"{heading}\n\n```{language}\n"
    samples = []
    for suffix in (".md", ".en.md"):
        path = ROOT / "docs" / (guide + suffix)
        text = path.read_text("utf8")
        if text.count(marker) != 1:
            raise AssertionError(f"{path.name}: expected one {heading} example")
        sample, end, _ = text.split(marker)[1].partition("\n```")
        if not end or not sample.strip():
            raise AssertionError(f"{path.name}: incomplete {heading} example")
        samples.append(sample + "\n")
    if samples[0] != samples[1]:
        raise AssertionError(f"{guide}: translations differ for {heading}")
    return samples[0]


def build_template(folder, sdk, hooks):
    """Use the guide verbatim so a broken copy-and-paste example fails verification."""
    source = folder / "template"
    package = source / "blind_fate_sensor"
    package.mkdir(parents=True)
    (package / "py.typed").touch()
    for name in (
        "pyproject.toml",
        "blind_fate_sensor/__init__.py",
        "blind_fate_sensor/compute.py",
        "blind_fate_sensor/contract.py",
    ):
        language = "toml" if name.endswith(".toml") else "python"
        example_source = guide_example("plugins", f"#### `{name}`", language)
        (source / name).write_text(example_source, "utf8")
    template = tomllib.loads((source / "pyproject.toml").read_text("utf8"))["project"]
    example = tomllib.loads((REPORT / "pyproject.toml").read_text("utf8"))["project"]
    if sorted(template["dependencies"]) != sorted(example["dependencies"]):
        raise AssertionError("combined plugin dependencies differ from the example")
    setup = f"import sys\nsys.path.insert(0, {str(source)!r})\n"
    sdk.check(
        setup
        + """
from blind_fate_sdk.v2 import Frame, Reading, RejectError, Source
from blind_fate_sensor.compute import decoder, ruleset
assert decoder().schema == ruleset().schema == 'sensor.percent.v1'
source = Source('check', 'test', 0, 'sensor', 'synthetic')
decode = decoder().decode
assert decode(Frame(source, 1, 1, b'100')) == Reading(100)
assert decode(Frame(source, 2, 2, b'?')) == Reading(None, ('missing',))
for content in (b'101', b'-1', b'9' * 5000):
    try:
        decode(Frame(source, 3, 3, content))
    except RejectError:
        continue
    raise AssertionError('invalid percentage accepted')
"""
    )
    hooks.check(
        setup
        + """
from blind_fate_sensor.contract import get_contract
contract = get_contract('sensor.percent.v1')
assert contract.schema == 'sensor.percent.v1'
assert contract.accepts(0) is True and contract.accepts(100) is True
assert contract.accepts(True) is False and contract.accepts(101) is False
"""
    )
    wheel(folder, sdk.wheels, source)


def isolates(folder, version):
    core = Environment(folder, "core")
    core.install("blind-fate")
    core.check("""
import sys
from importlib.util import find_spec
from blind_fate.runtime import Runtime
for name in ('blind_fate_sdk', 'blind_fate_bridge', 'blind_fate_hooks', 'pluggy'):
    assert name not in sys.modules and find_spec(name) is None
""")
    script = core.path / "quickstart.py"
    source = guide_example("design", "### `quickstart.py`", "python")
    script.write_text(source, "utf8")
    if core.execute(script) != "accepted 7 (7,)":
        raise AssertionError("unexpected quickstart.py output in the design guide")
    core.execute(TOOL_ROOT / "fixtures" / "modes.py")
    sdk = Environment(folder, "sdk")
    sdk.install("blind-fate-sdk")
    sdk.check("""
import sys
from importlib.util import find_spec
from blind_fate_sdk.v2 import Decoder, Ruleset
for name in ('blind_fate', 'blind_fate_bridge', 'blind_fate_hooks', 'pluggy'):
    assert name not in sys.modules and find_spec(name) is None
""")
    hooks = Environment(folder, "hooks")
    hooks.install("blind-fate-hooks")
    hooks.check(f"""
from importlib.metadata import version
from importlib.util import find_spec
from blind_fate_hooks import v1, events
assert version('pluggy') == {version!r}
assert v1.Specification.get_contract and events.Specification.after_commit
for name in ('blind_fate', 'blind_fate_bridge', 'blind_fate_sdk'):
    assert find_spec(name) is None
""")
    # Load the same example source in each minimal environment, with no checkout on sys.path.
    snippet = (REPORT / "blind_fate_report.py").read_text("utf8")
    sdk.check(snippet + "\nassert decoder().schema == ruleset().schema == SCHEMA")
    hooks.check(
        snippet
        + """
assert __getattr__('contract_plugin').get_contract(SCHEMA).accepts(1)
assert callable(__getattr__('report').after_commit)
"""
    )
    build_template(folder, sdk, hooks)


APP = """
import sys
from pathlib import Path
from blind_fate import Sample, Session, Source, __version__
from blind_fate.runtime import Codec, Runtime
from blind_fate_bridge import connect, providers, query

if __name__ == '__main__':
    source = Source('app', 'local', 1, 'meter', 'synthetic')
    providers()
    assert query('decoder', 'meter.total', api=2).api == 2
    assert query('rules', 'meter.total', api=2).api == 2
    assert {'existing', 'blind_fate_report', 'future_provider', 'invalid_provider'}.isdisjoint(sys.modules)
    plugin = connect(source, decoder='meter.total', rules='meter.total')
    assert {'blind_fate_report', 'future_provider', 'invalid_provider'}.isdisjoint(sys.modules)
    assert __version__ == sys.argv[1]
    expected = int(sys.argv[2])
    db = Path('app.db')
    codec = Codec(())
    live = Session(plugin.config, plugin.decode, plugin.rules)
    inputs = tuple(Sample(source, i, i, b'2') for i in range(1, 5))
    rows = tuple(live.accept(item) for item in inputs)
    with Runtime(plugin, db) as app:
        assert app.history() == rows[:expected]
        assert app.stats().committed == 0
        if sys.argv[3] == 'append':
            assert app.accept(inputs[expected]) == rows[expected]
            expected += 1
            assert app.stats().counts == (('accepted', 1),)
        history = app.history()
        assert history == rows[:expected]
        assert app.snapshot().state == 2 * expected
        print(codec.encode((history, tuple(r.messages() for r in history), app.snapshot(), app.stats().counts)).hex())
    print(codec.encode((rows, live.snapshot())).hex())
"""


def capture(env, version, count):
    output = env.execute("app.py", version, str(count), "reopen")
    return output, (env.path / "app.db").read_bytes(), (env.path / "app.py").read_bytes()


def unchanged(env, version, count, expected):
    if capture(env, version, count) != expected:
        raise AssertionError("existing database, results, counts, events or snapshot changed")


def install_report(env, version, original):
    env.install("blind-fate-report")
    unchanged(env, version, 1, original)
    result = env.command(
        "blind-fate-events", "blind_fate_bridge.events", "run", "report", "app.db", "--after", "0"
    )
    if result != '{"offset": 1, "status": "accepted", "notes": [], "events": 2}':
        raise AssertionError(result)
    env.execute("-m", "unittest", "discover", "-s", REPORT / "tests")
    unchanged(env, version, 1, original)
    env.remove("blind-fate-report")
    env.check("from importlib.util import find_spec; assert find_spec('blind_fate_report') is None")
    unchanged(env, version, 1, original)


def generations(env, version, original):
    env.install("future-provider")
    env.check("""
import sys
from pathlib import Path
from blind_fate import Source
from blind_fate.runtime import Runtime
from blind_fate_bridge import ModuleError, connect, providers, query
assert {p.api for p in providers() if p.name == 'meter.total'} == {2, 3}
source = Source('app', 'local', 1, 'meter', 'synthetic')
for operation in (lambda: query('decoder','meter.total',api=3),
                  lambda: Runtime(connect(source, decoder='future.only', rules='meter.total'), Path('bad.db'))):
    try:
        operation()
    except ModuleError as exc:
        assert exc.code == 'unsupported_api'
    else:
        raise AssertionError('unsupported API selected')
assert 'future_provider' not in sys.modules and not Path('bad.db').exists()
""")
    unchanged(env, version, 1, original)
    env.remove("future-provider")
    unchanged(env, version, 1, original)


def invalid_install(env, version, original):
    env.install("invalid-provider")
    unchanged(env, version, 1, original)
    env.check("""
import sys
from pathlib import Path
from blind_fate import Source
from blind_fate.runtime import Runtime
from blind_fate_bridge import ModuleError, connect, query
source = Source('app', 'local', 1, 'meter', 'synthetic')
assert query('decoder', 'bad.signature').name == 'bad.signature'
assert 'invalid_provider' not in sys.modules
for decoder, rules, code in (
    ('bad.signature', 'meter.total', 'invalid_signature'),
    ('bad.async', 'meter.total', 'synchronous_required'),
    ('bad.conflict', 'meter.total', 'record_name_conflict'),
    ('bad.missing', 'bad.missing', 'missing_module'),
    ('bad.duplicate', 'meter.total', 'ambiguous_module'),
):
    try:
        Runtime(connect(source, decoder=decoder, rules=rules), Path('bad.db'))
    except ModuleError as exc:
        assert exc.code == code, (exc.code, code)
    else:
        raise AssertionError(decoder)
    assert not Path('bad.db').exists()
    connect(source, decoder='meter.total', rules='meter.total')
""")
    env.remove("invalid-provider")
    unchanged(env, version, 1, original)


def check_template(env):
    env.install("blind-fate-sensor")
    result = env.command(
        "blind-fate-modules", "blind_fate_bridge.cli", "check", "sensor.percent", "sensor.percent"
    )
    if not result.startswith("compatible "):
        raise AssertionError(result)
    env.check("""
from pathlib import Path
from blind_fate import Sample, Source
from blind_fate.runtime import Runtime
from blind_fate_bridge import connect
source = Source('check', 'test', 0, 'sensor', 'synthetic')
plugin = connect(source, decoder='sensor.percent', rules='sensor.percent')
items = tuple(Sample(source, n, n, value) for n, value in enumerate((b'7', b'12', b'?', b'101'), 1))
path = Path('percent.db')
with Runtime(plugin, path) as app:
    rows = app.accept_many(items)
    assert rows[0].events == () and rows[1].events == (5,)
    assert rows[2].notes == ('no_observation',) and rows[3].entry.fault == 'decoder_rejected'
    assert app.snapshot().state == 12
with Runtime(plugin, path) as app:
    assert app.stats().startup_replay_rows == len(rows)
    assert app.history() == rows
""")


def full_install(folder, version, patch):
    env = Environment(folder, "full")
    env.install("blind-fate-bridge", "existing")
    script = env.path / "app.py"
    script.write_text(APP, "utf8")
    env.execute(script, version, "0", "append")
    original = capture(env, version, 1)
    install_report(env, version, original)
    generations(env, version, original)
    invalid_install(env, version, original)
    (candidate,) = (folder / "upgrade").glob("blind_fate-*.whl")
    env.install(candidate)
    unchanged(env, patch, 1, original)
    env.execute(script, patch, "1", "append")
    updated = capture(env, patch, 2)
    (previous,) = env.wheels.glob("blind_fate-*.whl")
    env.install(previous)
    unchanged(env, version, 2, updated)
    env.execute(script, version, "2", "append")
    env.execute(script, version, "3", "reopen")
    check_template(env)


def check_journal(path, codec, rows, snapshot):
    """Compare the stored format, including distinctions such as False versus 0."""
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        log = db.execute("SELECT n, body FROM log ORDER BY n").fetchall()
        tip = db.execute("SELECT id, config, n, snap FROM tip").fetchall()
    if log != list(enumerate(map(codec.encode, rows), 1)):
        raise AssertionError("log bytes differ from uninterrupted session")
    if tip != [(1, codec.encode(snapshot.config), len(rows), codec.encode(snapshot))]:
        raise AssertionError("tip bytes differ from uninterrupted session")


def replay_journal(path, batches, append):
    """Recompute the reference history in this interpreter, then replay the other writer's file."""
    from blind_fate import Gap, Sample, Session
    from blind_fate.runtime import Codec, Runtime
    from tests.sensor import build

    plugin = build()
    codec = Codec(plugin.records)
    # The last reading and the first of the next batch must raise a single alarm across restart.
    cycle = (b"102", b"?", None, b"100", b"99", b"101")
    offset = batches * len(cycle)
    inputs = tuple(
        Gap() if body is None else Sample(plugin.config.source, i, i, body)
        for i, body in enumerate(cycle * (batches + 1), 1)
    )
    with closing(Session(plugin.config, plugin.decode, plugin.rules)) as session:
        rows = tuple(session.accept(item) for item in inputs[:offset])
        if rows:
            check_journal(path, codec, rows, session.snapshot())
        with Runtime(plugin, path) as app:
            if app.stats().startup_replay_rows != len(rows):
                raise AssertionError("incomplete startup replay")
            if codec.encode(app.snapshot()) != codec.encode(session.snapshot()):
                raise AssertionError("recovered snapshot changed")
            if append:
                batch = inputs[offset:]
                expected = tuple(session.accept(item) for item in batch)
                if codec.encode(app.accept_many(batch)) != codec.encode(expected):
                    raise AssertionError("batch results changed")
                rows += expected
            if codec.encode(app.history(limit=len(rows))) != codec.encode(rows):
                raise AssertionError("recovered history changed")
        check_journal(path, codec, rows, session.snapshot())
    check_projection(path, codec, rows, len(rows) // len(cycle))


def check_projection(path, codec, rows, batches):
    from blind_fate.runtime.reader import Reader, Record

    projected = Reader(path).read_many(limit=len(rows))
    messages = tuple(r.messages() for r in rows)
    if codec.encode(tuple(r.messages() for r in projected)) != codec.encode(messages):
        raise AssertionError("event projection changed")
    events = tuple(event for row in projected for event in row.events)
    if events != ("raised", "cleared") * (batches - 1):
        raise AssertionError("event continuity changed across restart")
    reading = projected[-1].entry.decoded.value
    expected_reading = rows[-1].entry.decoded.value
    expected_fields = (("number", expected_reading.number), ("unit", expected_reading.unit))
    if (
        type(reading) is not Record
        or reading.name != "Reading"
        or codec.encode(reading.fields) != codec.encode(expected_fields)
    ):
        raise AssertionError("custom record projection changed")


def check_interpreters(interpreters):
    """Use only the checkout and standard library, without installing build dependencies."""
    probe = "import sys\nprint('.'.join(map(str, sys.version_info[:3])))"
    versions = [run(ROOT, python, "-S", "-c", probe) for python in interpreters]
    if len(versions) < 2 or len({v.rsplit(".", 1)[0] for v in versions}) != len(versions):
        raise ValueError("provide at least two distinct Python minor versions")
    script = """
import sys
from pathlib import Path
sys.path[:0] = [sys.argv[1], sys.argv[5]]
from tools.compat_check import replay_journal
replay_journal(Path(sys.argv[2]), int(sys.argv[3]), sys.argv[4] == "append")
print("ok")
"""
    route = [*interpreters, *interpreters[-2::-1]]
    with TemporaryDirectory() as folder:
        path = Path(folder) / "sensor.db"
        for index, python in enumerate([*route, interpreters[-1]]):
            action = "append" if index < len(route) else "reopen"
            if run(ROOT, python, "-S", "-c", script, ROOT, path, str(index), action, TOOL_ROOT) != "ok":
                raise AssertionError(f"incomplete replay on {python}")
    print("Journal replay, append and rollback:", " -> ".join([*versions, *versions[-2::-1]]))
    print("Final replay on", versions[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interpreters", nargs="+", metavar="PYTHON", help="run only cross-version replay")
    args = parser.parse_args()
    if args.interpreters:
        check_interpreters(args.interpreters)
        return
    with TemporaryDirectory() as folder:
        root = Path(folder)
        wheels = root / "wheels"
        wheels.mkdir()
        pluggy = pluggy_wheel(root, wheels)
        version, patch = build(root, wheels)
        existing_provider(root, wheels)
        future_provider(root, wheels)
        malformed(root, wheels)
        isolates(root, pluggy)
        full_install(root, version, patch)
    print(
        f"4 sdist/wheel content comparisons, 4 isolated environments, pluggy {pluggy}, "
        f"plugin install/removal, v2/v3, simulated {version} -> {patch} -> {version}"
    )


if __name__ == "__main__":
    main()
