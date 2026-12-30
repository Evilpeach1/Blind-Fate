"""Run independent checks. Keep caches temporary and print details only on failure."""

import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

# The isolated installed-package test runner does not import the development package.
ROOT = Path.cwd().resolve()
TOOL_ROOT = Path(__file__).resolve().parents[1]
SUITES = ("Tests", "Stress tests")


def commands():
    py = [sys.executable, "-B", "-X", "utf8"]
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    config = str(TOOL_ROOT / "pyproject.toml")
    ruff = py + ["-m", "ruff", "--config", config]
    mypy = [*py, "-m", "mypy", "--config-file", config, "--python-version", version]
    runner = [*py, "-m", "coverage", "run", "-m", "tools.verify", "--tests"]
    modules = {"tests." + path.stem for path in (TOOL_ROOT / "tests").glob("test*.py")}
    stress = {"tests.test_random", "tests.test_batch_model", "tests.test_worker_lifecycle"}
    paths = ["."] if TOOL_ROOT.is_relative_to(ROOT) else [".", str(TOOL_ROOT)]
    return {
        "Dependencies": py + ["-m", "tools.codegraph", "--check"],
        "Public API": py + ["-m", "tools.interface"],
        "Lint": [*ruff, "check", *paths],
        "Format": [*ruff, "format", "--check", *paths],
        "Pyflakes": py + ["-m", "pyflakes", "blind_fate", "sdk", str(TOOL_ROOT)],
        "Types": [*mypy, "blind_fate", "sdk", str(TOOL_ROOT / "tests/sensor.py")],
        "Tests": [*runner, *sorted(modules - stress)],
        "Stress tests": [*runner, *sorted(stress)],
        "Worker coverage": py + ["-m", "coverage", "combine"],
        "Coverage": py + ["-m", "coverage", "json", "-o", "-"],
        "Process recovery": py + ["-S", "-m", "tests.sensor"],
        "Mutation tests": py + ["-m", "tools.negative"],
        "Benchmark smoke": py + ["-S", "-m", "tools.bench", "--smoke"],
        "Wheel compatibility": py + ["-m", "tools.compat_check"],
    }


def coverage(files, folder, minimum):
    summaries = [
        files[str(path.relative_to(ROOT)).replace("\\", "/")]["summary"] for path in folder.glob("*.py")
    ]
    passed = True
    for label, covered, total in (
        ("lines", "covered_lines", "num_statements"),
        ("branches", "covered_branches", "num_branches"),
    ):
        hits = sum(row[covered] for row in summaries)
        count = sum(row[total] for row in summaries)
        ok = count > 0 and 100 * hits >= minimum * count
        passed &= ok
        print(
            folder.name,
            label,
            "OK" if ok else "FAILED",
            f"{hits}/{count} = {hits / max(count, 1):.2%} (min {minimum}%)",
        )
    return passed


def check_coverage(output):
    files = {Path(name).as_posix(): data for name, data in json.loads(output)["files"].items()}
    package = ROOT / "blind_fate"
    core = coverage(files, package, 99)
    runtime = coverage(files, package / "runtime", 80)
    return core and runtime


def run_tests(names):
    """Confirm completion in the runner itself, after all tests and teardown."""
    if not __debug__:
        raise SystemExit("Test assertions require an unoptimized Python interpreter")
    program = unittest.main(module=None, argv=["unittest", *names], exit=False)
    result = program.result
    if not result.wasSuccessful() or result.skipped or result.expectedFailures:
        return 1
    if not result.testsRun or result.testsRun != program.test.countTestCases():
        return 1
    print("Completed", result.testsRun, file=sys.stderr, flush=True)
    return 0


def unittest_summary(stderr):
    """A nested unittest process can also print a successful summary."""
    match = re.search(
        r"(?m)^(Ran ([1-9][0-9]*) tests? in [0-9]+(?:\.[0-9]+)?s)[\r\n]+OK\r?\nCompleted \2[\r\n]*\Z",
        stderr,
    )
    return match[1] if match else ""


def stage_passed(label, text):
    if "Traceback (most recent call last)" in text or "skipped=" in text:
        return False
    if label == "Worker coverage":
        return bool(text.strip()) and not re.search(
            r"coveragewarning|couldn't (?:use|combine) data file|file is not a database"
            r"|database disk image is malformed|\b[1-9]\d* files? errored\b",
            text,
            re.IGNORECASE,
        )
    if label == "Mutation tests":
        return bool(re.search(r"(?m)^detected ([1-9]\d*) of \1\s*\Z", text))
    if label == "Wheel compatibility":
        route = re.fullmatch(
            r"4 sdist/wheel content comparisons, 4 isolated environments, "
            r"pluggy [^,\s]+, plugin install/removal, v2/v3, simulated "
            r"(\d+\.\d+)\.(\d+) -> \1\.(\d+) -> \1\.\2",
            text.strip(),
        )
        return route is not None and int(route[3]) == int(route[2]) + 1
    return True


def fragments(data):
    return set(data.parent.glob(data.name + ".*"))


def check_files(label, data, before):
    if data is None:
        return True
    after = fragments(data)
    if label in SUITES:
        # Both suites start real workers. Each needs new parent and child data.
        return before <= after and len(after - before) >= 2
    return not after and data.is_file() and data.stat().st_size > 0


def check(label, cmd, env):
    env = dict(env, PYTHON_COLORS="0", PYTHONOPTIMIZE="0")
    store = env.get("COVERAGE_FILE") if label in (*SUITES, "Worker coverage") else None
    data = Path(store) if store else None
    before = fragments(data) if data else set()
    try:
        timeout = 600 if label in (*SUITES, "Wheel compatibility", "Mutation tests") else 240
        run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(label, error, flush=True)
        return False
    text = (run.stdout + run.stderr).decode("utf8", "replace")
    if label in SUITES:
        detail = unittest_summary(run.stderr.decode("utf8", "replace"))
        failed = not detail
    else:
        detail = next((s for s in text.splitlines() if s.startswith(("Ran ", "detected "))), "")
        failed = not stage_passed(label, text)
    if not check_files(label, data, before):
        print(label, "incomplete coverage files", flush=True)
        failed = True
    if run.returncode or failed:
        print(label, "FAILED", run.returncode, text, flush=True)
        return False
    if label == "Coverage":
        return check_coverage(run.stdout)
    if label in ("Wheel compatibility", "Public API"):
        print(text.strip(), flush=True)
    print(label, "OK", detail, flush=True)
    return True


def main():
    with TemporaryDirectory() as folder:
        env = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONUTF8="1",
            MYPY_CACHE_DIR=folder + "/mypy",
            COVERAGE_FILE=folder + "/coverage",
            COVERAGE_RCFILE=str(TOOL_ROOT / "pyproject.toml"),
            RUFF_CACHE_DIR=folder + "/ruff",
            HYPOTHESIS_STORAGE_DIRECTORY=folder + "/hypothesis",
            TMP=folder,
            TEMP=folder,
            TMPDIR=folder,
        )
        stages = commands()
        if sys.argv[1:] == ["--quick"]:
            names = ("Dependencies", "Public API", "Lint", "Format", "Pyflakes", "Types")
            stages = {name: stages[name] for name in names}
        results = [check(name, cmd, env) for name, cmd in stages.items()]
    return int(not all(results))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--tests"]:
        # Isolated Python ignores PYTHON_COLORS but still honors FORCE_COLOR.
        os.environ.update(PYTHON_COLORS="0", NO_COLOR="1")
        sys.exit(run_tests(sys.argv[2:]))
    sys.exit(main())
