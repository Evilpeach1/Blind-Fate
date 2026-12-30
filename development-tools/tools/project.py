"""Downstream Blind Fate project checks. Configuration belongs to the consuming project."""

import argparse
import hashlib
import json
import os
from graphlib import TopologicalSorter
from pathlib import Path

from . import probe

FILE = "blind-fate.tools.json"
SNAPSHOT = "blind-fate.api.json"
KINDS = ("app", "plugin", "module")
STAGES = ("codegraph", "interface", "unittest", "negative", "compat_check", "bench")
COMMANDS = ("verify", "quick", "context", "init", *STAGES)
SKIP = {"node_modules", "target", "out", "build", "dist", "bin", "obj", "__pycache__", "vendor", "logs"}


def create(path, data):
    with path.open("x", encoding="utf8", newline="\n") as file:
        print(json.dumps(data, ensure_ascii=False, indent=2), file=file)
    print("created", path.name)


def init(root, args):
    parser = argparse.ArgumentParser(description="Create a project configuration without replacing files.")
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--language", required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--test", nargs=argparse.REMAINDER)
    group.add_argument("--adapter", nargs=argparse.REMAINDER)
    options = parser.parse_args(args)
    config = {
        "version": 1,
        "kind": options.kind,
        "language": options.language,
        "components": {"src" if (root / "src").is_dir() else ".": []},
        "contracts": [],
        "commands": {},
        "timeout": 120,
    }
    if options.test is not None:
        config["commands"]["unittest"] = options.test
    if options.adapter is not None:
        config["adapter"] = options.adapter
        config["cases"] = [
            {"name": "accept", "input": {"value": 1}, "expect": {"status": "accepted", "value": 1}},
            {
                "name": "reject",
                "input": {"value": None},
                "expect": {"status": "rejected"},
                "negative": True,
            },
        ]
    validate(config)
    create(root / FILE, config)
    return 0


def strings(items):
    return isinstance(items, list) and all(
        isinstance(s, str) and s.strip() and "\0" not in s for s in items
    )


def validate_cases(cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError("adapter needs at least one case")
    names = set()
    for case in cases:
        if not isinstance(case, dict) or set(case) - {"name", "input", "expect", "negative"}:
            raise ValueError("invalid case fields")
        if not {"input", "expect"} <= case.keys() or not strings([case.get("name")]):
            raise ValueError("case needs name, input and expect")
        if case["name"] in names or type(case.get("negative", False)) is not bool:
            raise ValueError("duplicate case or invalid negative flag")
        names.add(case["name"])


def validate_commands(config):
    commands = config["commands"]
    if not isinstance(commands, dict) or set(commands) - set(STAGES):
        raise ValueError(f"commands must map stages to argument arrays: {STAGES}")
    for argv in commands.values():
        if not argv or not strings(argv):
            raise ValueError("each command needs a nonempty argument array")
    if "reference" in config and (
        not config["reference"] or not strings(config["reference"]) or "adapter" not in config
    ):
        raise ValueError("reference requires an adapter and nonempty argument array")
    if "adapter" in config or "cases" in config:
        if not config.get("adapter") or not strings(config["adapter"]):
            raise ValueError("adapter needs a nonempty argument array")
        validate_cases(config.get("cases"))


def validate(config):
    fields = {
        "version",
        "kind",
        "language",
        "components",
        "contracts",
        "commands",
        "timeout",
        "adapter",
        "reference",
        "cases",
    }
    if (
        not isinstance(config, dict)
        or set(config) - fields
        or type(config.get("version")) is not int
        or config["version"] != 1
    ):
        raise ValueError("expected project format version 1 and known fields")
    if config.get("kind") not in KINDS or not strings([config.get("language")]):
        raise ValueError("expected kind app/plugin/module and language")
    for key, default in (("timeout", 120), ("components", {".": []}), ("commands", {}), ("contracts", [])):
        config.setdefault(key, default)
    if type(config["timeout"]) is not int or not 1 <= config["timeout"] <= 3600:
        raise ValueError("timeout must be 1..3600 seconds")
    if not strings(config["contracts"]) or len(set(config["contracts"])) != len(config["contracts"]):
        raise ValueError("contracts must list distinct file paths")
    validate_commands(config)
    graph = config["components"]
    if not isinstance(graph, dict) or not graph or not strings(list(graph)):
        raise ValueError("components must map source paths to dependencies")
    for path, deps in graph.items():
        if not strings(deps) or set(deps) - graph.keys():
            raise ValueError(f"unknown dependency in {path}")
    tuple(TopologicalSorter(graph).static_order())


def inside(root, name):
    path = Path(name)
    if path.anchor or ".." in path.parts or not (root / path).resolve(strict=True).is_relative_to(root):
        raise ValueError(f"expected a path within project: {name}")
    return root / path


def paths(root, components):
    for name in components:
        path = inside(root, name)
        if path.is_file():
            yield path
        elif path.is_dir():
            for folder, dirs, files in os.walk(path):
                dirs[:] = sorted(
                    d
                    for d in dirs
                    if d not in SKIP
                    and not d.startswith(".")
                    and (Path(folder) / d).resolve() == Path(folder) / d
                )
                for filename in sorted(files):
                    item = Path(folder) / filename
                    if filename.startswith(".") or filename in (FILE, SNAPSHOT) or item.is_symlink():
                        continue
                    if item.is_file() and item.resolve().is_relative_to(root):
                        yield item


def text_lines(path):
    if path.stat().st_size > 1024 * 1024:
        return ()
    try:
        return path.read_text("utf8").splitlines()
    except UnicodeDecodeError:
        return ()


def query(root, graph, term):
    if not term.strip():
        raise ValueError("expected nonempty query")
    hits = 0
    seen = set()
    for path in paths(root, graph):
        if path in seen:
            continue
        seen.add(path)
        lines = text_lines(path)
        for number, line in enumerate(lines, 1):
            if term.casefold() in line.casefold():
                print(f"{path.relative_to(root).as_posix()}:{number} {line.strip()[:140]}")
                hits += 1
                if hits == 12:
                    print("limit 12")
                    return
    if not hits:
        print("no matches")


def signatures(root, config):
    if not config["contracts"]:
        raise ValueError("declare contract files first")
    return {
        name: hashlib.sha256(inside(root, name).read_bytes()).hexdigest()
        for name in sorted(config["contracts"])
    }


def interface(root, config):
    actual = signatures(root, config)
    expected = probe.load(inside(root, SNAPSHOT).read_text("utf8"))
    if not isinstance(expected, dict):
        raise ValueError("invalid API snapshot")
    changed = sorted(
        name
        for name in expected.keys() | actual.keys()
        if name not in actual or actual[name] != expected.get(name)
    )
    if changed:
        raise ValueError(f"contract drift: {changed[:10]}")
    return f"{len(actual)} files"


def probes(config):
    if "adapter" not in config:
        return set()
    stages = {"bench", "compat_check"}
    stages.update("negative" if case.get("negative") else "unittest" for case in config["cases"])
    return stages


def available(config):
    enabled = {"codegraph", *config["commands"], *probes(config)}
    if config["contracts"]:
        enabled.add("interface")
    return [name for name in STAGES if name in enabled]


def summary(config):
    print(config["kind"], config["language"], "| checks:", ", ".join(available(config)))
    graph = config["components"]
    for name in sorted(graph)[:12]:
        print(name, "->", ", ".join(graph[name])[:160] or "-")
    print(
        f"{len(graph)} components | {len(config['contracts'])} contracts | {len(config.get('cases', []))} cases"
    )
    print("Blind Fate: docs/plugins.md | docs/compatibility.md | development-tools/README.md")


def check(root, config, stage, verbose):
    info = []
    if stage == "codegraph":
        for name in config["components"]:
            inside(root, name)
        info.append(f"{len(config['components'])} declared components")
    if stage == "interface" and config["contracts"]:
        info.append(interface(root, config))
    if stage in config["commands"]:
        elapsed, _ = probe.execute(root, config["commands"][stage], config["timeout"], verbose=verbose)
        info.append(f"native {elapsed:.3f}s")
    if stage in probes(config):
        info.append(probe.measure(root, config, stage, verbose))
    print(stage, "OK", ", ".join(info), flush=True)


def plan(config, command):
    enabled = available(config)
    if command in ("quick", "verify"):
        if "unittest" not in enabled:
            raise ValueError("configure commands.unittest or positive adapter cases before verification")
        selected = enabled if command == "verify" else [s for s in enabled if s in STAGES[:3]]
        print("not configured:", ", ".join(s for s in STAGES if s not in enabled) or "-")
        return selected
    if command not in enabled:
        raise ValueError(f"{command} not configured in {FILE}")
    return [command]


def run(root, command, args):
    # Direct callers can pass an alias such as a Windows short temporary path.
    root = root.resolve(strict=True)
    if command == "init":
        return init(root, args)
    if not (root / FILE).is_file():
        raise ValueError(f"missing {FILE}. Use init --kind app|module|plugin --language NAME")
    config = probe.load(inside(root, FILE).read_text("utf8"))
    validate(config)
    if command in ("context", "codegraph") and args[:1] == ["--query"] and len(args) == 2:
        query(root, config["components"], args[1])
        return 0
    if command == "context" and not args:
        summary(config)
        return 0
    if command == "interface" and args == ["--snapshot"]:
        create(root / SNAPSHOT, signatures(root, config))
        return 0
    if args not in ([], ["--verbose"]) and not (command == "codegraph" and args == ["--check"]):
        raise ValueError(f"unexpected arguments for {command}")
    for stage in plan(config, command):
        try:
            check(root, config, stage, args == ["--verbose"])
        except (OSError, ValueError) as error:
            raise ValueError(f"{stage} FAILED: {error}") from error
    return 0
