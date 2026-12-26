"""Each selected entry point has its own Pluggy manager."""

from importlib.metadata import EntryPoint

import pluggy

from .catalog import ModuleError, entries, identifier


def select(group: str, name: str, kind: str, distribution: str | None = None) -> EntryPoint:
    identifier(name)
    matches = [ep for ep in entries(group, distribution) if ep.name == name]
    if not matches:
        raise ModuleError("missing_" + kind, name)
    if len(matches) != 1:
        raise ModuleError("ambiguous_" + kind, name)
    return matches[0]


def load(entry: EntryPoint, project_name: str, module_or_class: type) -> pluggy.PluginManager:
    manager = pluggy.PluginManager(project_name)
    manager.add_hookspecs(module_or_class)
    manager.register(entry.load(), name=entry.name)
    manager.check_pending()
    return manager
