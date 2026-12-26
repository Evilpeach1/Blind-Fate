"""Offline installation and replay checks. All builds, environments and databases are temporary."""

import os
import shutil
import subprocess
import sys
import tomllib
import venv
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "examples" / "report"
PYTHON = Path(sys.executable)
PIP = ("-m", "pip", "--isolated", "--disable-pip-version-check", "--no-cache-dir")


def run(folder, python, *args):
    command = [python, "-I", "-B", "-X", "utf8", *args]
    proc = subprocess.run(
        command, cwd=folder, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=180
    )
    if proc.returncode:
        raise RuntimeError(f"{args} returned {proc.returncode}\n{proc.stdout}\n{proc.stderr}")
    if "Ran 0 tests" in proc.stderr or "skipped=" in proc.stderr:
        raise AssertionError(proc.stderr)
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


def build(folder, wheels):
    source = folder / "source"
    source.mkdir()
    for name in ("README.md", "pyproject.toml", "LICENSE"):
        path = ROOT / name
        if not path.is_file():
            raise FileNotFoundError(path)
        shutil.copyfile(path, source / name)
    for name in ("blind_fate", "sdk", "examples"):
        shutil.copytree(
            ROOT / name, source / name, ignore=shutil.ignore_patterns("*.egg-info", "build", "__pycache__")
        )
    sdk = source / "sdk"
    wheel(folder, wheels, source, sdk, sdk / "hooks", sdk / "bridge", source / "examples" / "report")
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
    for name in ("README.md", "README.zh-CN.md"):
        source = (ROOT / name).read_text("utf8").split("```python\n", 1)[1].split("```", 1)[0]
        script.write_text(source, "utf8")
        if core.execute(script) != "accepted 7 (7,)":
            raise AssertionError(name)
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
    result = env.execute("-m", "blind_fate_bridge.events", "run", "report", "app.db", "--after", "0")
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


def main():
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
        f"4 isolated environments, pluggy {pluggy}, plugin install/removal, v2/v3, simulated {version} -> {patch} -> {version}"
    )


if __name__ == "__main__":
    main()
