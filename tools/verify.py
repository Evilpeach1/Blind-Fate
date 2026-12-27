"""Run independent checks. Keep caches temporary and print details only on failure."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def commands():
    py = [sys.executable, "-B", "-X", "utf8"]
    ruff = py + ["-m", "ruff"]
    return {
        "Dependencies": py + ["tools/codegraph.py", "--check"],
        "Public API": py + ["-m", "tools.interface"],
        "Lint": [*ruff, "check", "."],
        "Format": [*ruff, "format", "--check", "."],
        "Pyflakes": py + ["-m", "pyflakes", "blind_fate", "sdk", "tools", "tests", "examples"],
        "Types": py + ["-m", "mypy"],
        "Tests": py + ["-m", "coverage", "run", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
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


def has_unittest_summary(text):
    summaries = re.findall(r"Ran ([0-9]+) tests? in [^\r\n]+", text)
    return bool(summaries) and any(int(count) > 0 for count in summaries)


def check(label, cmd, env):
    try:
        timeout = 600 if label in ("Wheel compatibility", "Tests", "Mutation tests") else 240
        run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(label, error, flush=True)
        return False
    text = (run.stdout + run.stderr).decode("utf8", "replace")
    damaged_coverage = label == "Worker coverage" and any(
        marker in text.casefold()
        for marker in (
            "couldn't use data file",
            "couldn't combine data file",
            "file is not a database",
            "database disk image is malformed",
        )
    )
    incomplete_tests = label == "Tests" and not has_unittest_summary(text)
    failure_markers = (
        ()
        if label == "Tests"
        else (
            "Traceback (most recent call last)",
            "skipped=",
        )
    )
    if run.returncode or any(x in text for x in failure_markers) or damaged_coverage or incomplete_tests:
        print(label, "FAILED", run.returncode, text, flush=True)
        return False
    if label == "Coverage":
        return check_coverage(run.stdout)
    if label in ("Wheel compatibility", "Public API"):
        print(text.strip(), flush=True)
    detail = next((s for s in text.splitlines() if s.startswith(("Ran ", "detected "))), "")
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
            COVERAGE_RCFILE=str(ROOT / "pyproject.toml"),
            RUFF_CACHE_DIR=folder + "/ruff",
            HYPOTHESIS_STORAGE_DIRECTORY=folder + "/hypothesis",
            TMP=folder,
            TEMP=folder,
            TMPDIR=folder,
        )
        results = [check(name, cmd, env) for name, cmd in commands().items()]
    return int(not all(results))


if __name__ == "__main__":
    sys.exit(main())
