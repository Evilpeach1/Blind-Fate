"""Inspect package metadata without importing modules. Activate only a named provider."""

import sys
from dataclasses import dataclass, field
from importlib.metadata import Distribution, EntryPoint, distributions
from inspect import isasyncgenfunction, iscoroutinefunction, isfunction, isgeneratorfunction, signature
from logging import getLogger
from operator import attrgetter
from os.path import abspath, normcase
from re import fullmatch, sub

API_VERSION = 2


class ModuleError(ValueError):
    """The selected module cannot be composed safely."""

    def __init__(self, code: str, *details: str):
        self.code = code
        super().__init__(" ".join((code, *details)))


def identifier(value: str) -> str:
    if type(value) is not str or not fullmatch(r"[a-z][a-z0-9._-]{0,63}", value):
        raise ModuleError("invalid_identifier")
    return value


def synchronous(fn: object, arity: int) -> None:
    if not callable(fn):
        raise ModuleError("not_callable")
    if any(
        iscoroutinefunction(obj) or isgeneratorfunction(obj) or isasyncgenfunction(obj)
        for obj in (fn, type(fn).__call__)
    ):
        raise ModuleError("synchronous_required")
    try:
        signature(fn).bind(*([None] * arity))
    except (TypeError, ValueError):
        raise ModuleError("invalid_signature") from None


def top_level(item: object, error: str) -> None:
    """The worker must resolve the same object by its module and declared name."""
    module = getattr(item, "__module__", "")
    name = getattr(item, "__name__", "")
    if (
        not (isfunction(item) or isinstance(item, type))
        or module in ("__main__", "__mp_main__")
        or module not in sys.modules
        or name != getattr(item, "__qualname__", None)
        or vars(sys.modules[module]).get(name) is not item
    ):
        raise ModuleError(error)


@dataclass(frozen=True, slots=True)
class Provider:
    capability: str
    name: str
    api: int
    distribution: str
    version: str
    entry: EntryPoint = field(repr=False, compare=False)


def build(provider: Provider) -> object:
    try:
        factory = provider.entry.load()
        synchronous(factory, 0)
        top_level(factory, "activation_failed")
        return factory()
    except ModuleError:
        raise
    except Exception as exc:
        raise ModuleError("activation_failed", provider.name, type(exc).__name__) from None


def normalize(name: str) -> str:
    return sub(r"[-_.]+", "-", name).lower()


def _entries(dist: Distribution, group: str | None, distribution: str | None) -> tuple[EntryPoint, ...]:
    try:
        if distribution is not None and normalize(dist.name) != normalize(distribution):
            return ()
        selected = tuple(ep for ep in dist.entry_points if ep.group == group or group is None)
        if not selected or not dist.name or not dist.version:
            return ()
        return selected
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        getLogger(__name__).warning("Skipping invalid package metadata: %s", exc)
        return ()


def entries(group: str | None = None, distribution: str | None = None) -> tuple[EntryPoint, ...]:
    """Read each distribution separately, without importing its plugins."""
    found: list[EntryPoint] = []
    paths = {normcase(abspath(p)): p for p in sys.path if isinstance(p, str)}
    for dist in distributions(path=list(paths.values())):
        found.extend(_entries(dist, group, distribution))
    return tuple(found)


def providers() -> tuple[Provider, ...]:
    found = []
    for ep in entries():
        match = fullmatch(r"blind_fate\.(decoder|rules)\.v([1-9][0-9]{0,3})", ep.group)
        if match and ep.dist is not None:
            found.append(Provider(match[1], ep.name, int(match[2]), ep.dist.name, ep.dist.version, ep))
    return tuple(sorted(found, key=attrgetter("capability", "name", "api", "distribution")))


def query(capability: str, name: str, *, api: int = API_VERSION) -> Provider:
    """Check availability by metadata only. No module activation or database access."""
    return select(providers(), capability, name, api)


def select(items: tuple[Provider, ...], capability: str, name: str, api: int = API_VERSION) -> Provider:
    if capability not in ("decoder", "rules"):
        raise ModuleError("unsupported_capability")
    if type(api) is not int or api != API_VERSION:
        raise ModuleError("unsupported_api")
    identifier(name)
    matches = [p for p in items if p.capability == capability and p.name == name]
    if not matches:
        raise ModuleError("missing_module", capability, name)
    current = [p for p in matches if p.api == api]
    if not current:
        raise ModuleError("unsupported_api", capability, name)
    if len(current) != 1:
        raise ModuleError("ambiguous_module", capability, name)
    return current[0]
