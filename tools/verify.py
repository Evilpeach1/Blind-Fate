"""Run independent checks. Keep caches temporary and print details only on failure."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def commands():
    py = [sys.executable, "-B", "-X", "utf8"]
    ruff = shutil.which("ruff") or "ruff"
    core = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "blind_fate").glob("*.py"))
    report = py + ["-m", "coverage", "report", "--precision=2"]
    return {
        "Dependencies": py + ["tools/codegraph.py", "--check"],
        "Public API": py + ["-S", "-m", "tools.interface"],
        "Lint": [ruff, "check", "."],
        "Format": [ruff, "format", "--check", "."],
        "Pyflakes": py + ["-m", "pyflakes", "blind_fate", "sdk", "tools", "tests"],
        "Types": py + ["-m", "mypy"],
        "Tests": py + ["-m", "coverage", "run", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        "Coverage with runtime": report,
        "Core coverage": [*report, "--fail-under=99", *core],
        "Process recovery": py + ["-S", "-m", "tests.sensor"],
        "Mutation tests": py + ["-S", "-m", "tools.negative"],
    }


def check(label, cmd, env):
    try:
        run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, timeout=240, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        print(label, error, flush=True)
        return False
    text = (run.stdout + run.stderr).decode("utf8", "replace")
    if run.returncode or any(
        x in text for x in ("Traceback (most recent call last)", "skipped=", "Ran 0 tests")
    ):
        print(label, "FAILED", run.returncode, text, flush=True)
        return False
    detail = next((s for s in text.splitlines() if s.startswith(("Ran ", "TOTAL ", "detected "))), "")
    print(label, "OK", detail, flush=True)
    return True


def main():
    with TemporaryDirectory() as folder:
        env = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            MYPY_CACHE_DIR=folder + "/mypy",
            COVERAGE_FILE=folder + "/coverage",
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
