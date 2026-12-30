"""Blind Fate development tools. Pass a kernel checkout or a trusted downstream project."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from tools import project


def show_context(arguments):
    print("Blind Fate | kernel blind_fate/ | runtime blind_fate/runtime/ | extensions sdk/", flush=True)
    print(
        "docs/design.md | docs/plugins.md | docs/compatibility.md | development-tools/README.md",
        flush=True,
    )
    print("quick: static checks | unittest tests.test_review | verify: full suite", flush=True)
    if not arguments:
        return False
    if len(arguments) != 2 or arguments[0] != "--query" or not arguments[1].strip():
        raise ValueError("context [--query SYMBOL]")
    return True


def kernel(root, command, arguments):
    directory = Path(__file__).resolve().parent
    python = [sys.executable, "-B", "-X", "utf8"]
    if sys.flags.no_site:
        python.append("-S")
    env = dict(os.environ, PYTHONPATH=str(directory), PYTHONDONTWRITEBYTECODE="1")
    if command == "context":
        if not show_context(arguments):
            return 0
        command = "codegraph"
        arguments = [*arguments, "--limit", "12"]
    if command == "quick":
        if arguments:
            raise ValueError("quick takes no arguments")
        command, arguments = "verify", ["--quick"]
    if command == "verify" and arguments not in ([], ["--quick"]):
        raise ValueError("verify takes no arguments")
    if command == "unittest" and not arguments:
        arguments = ["discover", "-s", str(directory / "tests"), "-t", str(directory)]
    if command == "init":
        raise ValueError("init is for downstream projects only")
    module = "unittest" if command == "unittest" else "tools." + command
    return subprocess.run([*python, "-m", module, *arguments], cwd=root, env=env, check=False).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="project directory, e.g. .")
    parser.add_argument("command", nargs="?", default="verify", choices=project.COMMANDS)
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f"missing project: {root}")
    try:
        if (root / "blind_fate/session.py").is_file() and (root / "sdk/bridge/pyproject.toml").is_file():
            return kernel(root, args.command, args.arguments)
        return project.run(root, args.command, args.arguments)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
