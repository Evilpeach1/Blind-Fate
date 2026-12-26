"""Run one explicitly selected Pluggy plugin per process, outside the writer."""

import argparse
import sys
from inspect import isasyncgen, isawaitable, iscoroutine, isgenerator
from operator import attrgetter
from pathlib import Path
from time import sleep

import pluggy
from blind_fate_hooks.events import GROUP, PROJECT, Specification

from blind_fate import InvalidError, Result
from blind_fate.runtime import HostError
from blind_fate.runtime.reader import Reader

from . import registration
from .catalog import ModuleError, entries, synchronous

__all__ = ("load", "run")


def _validate(hook: pluggy.HookImpl) -> None:
    if "result" not in hook.argnames:
        raise ModuleError("invalid_signature", hook.plugin_name, "result")
    if hook.opts["specname"] is not None:
        raise ModuleError("invalid_signature", hook.plugin_name, "specname")
    if not hook.wrapper and not hook.hookwrapper:
        synchronous(hook.function, len(hook.argnames))


def load(name: str, *, distribution: str | None = None) -> pluggy.PluginManager:
    """Return a native Pluggy manager with one validated plugin."""
    entry = registration.select(GROUP, name, "plugin", distribution)
    try:
        manager = registration.load(entry, PROJECT, Specification)
    except Exception as exc:
        raise ModuleError("invalid_plugin", name, type(exc).__name__) from exc
    implementations = manager.hook.after_commit.get_hookimpls()
    if not implementations:
        raise ModuleError("missing_hook", name)
    for hook in implementations:
        _validate(hook)
    return manager


def _check_return(value: object) -> None:
    if iscoroutine(value) or isgenerator(value):
        value.close()
        raise ModuleError("synchronous_required")
    if isawaitable(value) or isasyncgen(value):
        raise ModuleError("synchronous_required")


def _notify(manager: pluggy.PluginManager, name: str, result: object, offset: int) -> None:
    try:
        returned = manager.hook.after_commit(result=result)
        for value in returned if isinstance(returned, list) else (returned,):
            _check_return(value)
    except Exception as exc:
        raise ModuleError("plugin_failed", name, str(offset), type(exc).__name__) from exc


def _deliver(
    manager: pluggy.PluginManager,
    name: str,
    results: tuple[Result[object, object, object], ...],
    after: int,
) -> int:
    for result in results:
        after = result.entry.offset
        _notify(manager, name, result, after)
    return after


def run(
    name: str,
    path: Path,
    *,
    distribution: str | None = None,
    after: int | None = None,
    follow: bool = False,
) -> int:
    """Start at the current end unless an explicit position was supplied."""
    reader = Reader(path)
    end = reader.offset
    if after is None and not follow:
        raise InvalidError("missing_position")
    if after is None:
        after = end
    if type(after) is not int or not 0 <= after <= end:
        raise InvalidError("invalid_page")
    manager = load(name, distribution=distribution)
    while follow or after < end:
        limit = 100 if follow else min(100, end - after)
        results = reader.read_many(after, limit)
        if not results:
            sleep(0.1)
            continue
        after = _deliver(manager, name, results, after)
    return after


def _list() -> int:
    for entry in sorted(entries(GROUP), key=attrgetter("name")):
        if entry.dist is not None:
            print(entry.name, entry.dist.name, entry.dist.version)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="blind-fate-events")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    command = commands.add_parser("run")
    command.add_argument("name")
    command.add_argument("path", type=Path)
    command.add_argument("--distribution")
    command.add_argument("--after", type=int)
    command.add_argument("--follow", action="store_true")
    args = parser.parse_args()
    if args.command == "list":
        return _list()
    if args.after is None and not args.follow:
        parser.error("run requires --after or --follow")
    try:
        run(args.name, args.path, distribution=args.distribution, after=args.after, follow=args.follow)
    except (ModuleError, InvalidError, HostError) as exc:
        print(exc, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
