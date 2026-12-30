"""Build the runtime plugin and identify its history independently of package versions."""

from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import EntryPoint, PackageNotFoundError, packages_distributions, version
from json import dumps
from typing import Any, Protocol

from blind_fate_sdk import v2 as api

from blind_fate import InvalidError, SessionConfig, Source
from blind_fate.runtime import Plugin
from blind_fate.validation import validate_record

from .adapter import Apply, Read
from .catalog import (
    ModuleError,
    Provider,
    build,
    identifier,
    normalize,
    providers,
    select,
    synchronous,
    top_level,
)
from .contracts import resolve


class AssemblyLog(Protocol):
    """Only metadata known to the host at activation time crosses this boundary."""

    def handle_error(self, error: Exception) -> None: ...
    def loaded(self, revision: str, decoder: str, rules: str) -> None: ...
    def load_failed(self, stage: str, failure: str, decoder: str = "", rules: str = "") -> None: ...


@contextmanager
def _report(logger: AssemblyLog) -> Iterator[None]:
    try:
        yield
    except Exception as error:
        # An observer may fail before it has queued the assembly event.
        logger.handle_error(error)


@contextmanager
def _loading(logger: AssemblyLog | None, stage: str, decoder: str = "", rules: str = "") -> Iterator[None]:
    try:
        yield
    except ModuleError as error:
        if logger is not None:
            with _report(logger):
                logger.load_failed(stage, error.code, decoder, rules)
        raise


def _records(
    decoder: tuple[type[object], ...], rules: tuple[type[object], ...]
) -> tuple[type[object], ...]:
    if type(decoder) is not tuple or type(rules) is not tuple:
        raise ModuleError("invalid_records")
    unique: dict[str, type[object]] = {}
    for cls in decoder + rules:
        try:
            validate_record(cls)
        except InvalidError as exc:
            raise ModuleError("invalid_record") from exc
        if unique.setdefault(cls.__name__, cls) is not cls:
            raise ModuleError("record_name_conflict")
    for cls in unique.values():
        top_level(cls, "invalid_record")
    return tuple(unique.values())


def _key(p: Provider, revision: str) -> tuple[str, str, str, str]:
    return p.capability, p.name, normalize(p.distribution), identifier(revision)


def _decoder(front: Provider) -> api.Decoder[Any]:
    decoder = build(front)
    if type(decoder) is not api.Decoder:
        raise ModuleError("expected_decoder")
    synchronous(decoder.decode, 1)
    top_level(decoder.decode, "activation_failed")
    return decoder


def _ruleset(back: Provider) -> api.Ruleset[Any, Any, Any]:
    ruleset = build(back)
    if type(ruleset) is not api.Ruleset:
        raise ModuleError("expected_ruleset")
    for name, arity in (("initial", 0), ("advance", 3)):
        try:
            method = getattr(ruleset.rules, name, None)
        except Exception as exc:
            raise ModuleError("activation_failed", back.name, type(exc).__name__) from None
        synchronous(method, arity, owner=ruleset.rules, name=name)
    top_level(type(ruleset.rules), "activation_failed")
    return ruleset


def _compose(
    source: Source, front: Provider, back: Provider, logger: AssemblyLog | None
) -> Plugin[Any, Any, Any]:
    with _loading(logger, "decoder", front.name):
        decoder = _decoder(front)
    with _loading(logger, "rules", rules=back.name):
        ruleset = _ruleset(back)
    with _loading(logger, "contract", front.name, back.name):
        if identifier(decoder.schema) != identifier(ruleset.schema):
            raise ModuleError("schema_mismatch")
        classes = _records(decoder.records, ruleset.records)
        identity = ("v1", decoder.schema, _key(front, decoder.revision), _key(back, ruleset.revision))
        policy, entry = resolve(decoder.schema)
    encoded = dumps(identity, separators=(",", ":")).encode("ascii")
    stamp = "v1." + sha256(encoded).hexdigest()[:60]
    revision = _revision(entry, policy.accepts, front.version, back.version)
    return Plugin(
        SessionConfig(source, stamp), Read(decoder, policy), Apply(revision, ruleset, policy), classes
    )


def _revision(entry: EntryPoint, validator: Any, decoder_version: str, rules_version: str) -> str:
    try:
        distributions = packages_distributions().get(validator.__module__.partition(".")[0], [])
        if entry.dist is None or len(distributions) != 1:
            return ""
        components = (
            version("blind-fate"),
            version("blind-fate-bridge"),
            version("blind-fate-hooks"),
            version("blind-fate-sdk"),
            decoder_version,
            rules_version,
            normalize(entry.dist.name),
            entry.dist.version,
            entry.group,
            entry.name,
            entry.value,
            validator.__module__,
            validator.__qualname__,
            normalize(distributions[0]),
            version(distributions[0]),
        )
    except (PackageNotFoundError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return ""
    if not all(components):
        return ""
    return sha256(dumps(components).encode("utf8")).hexdigest()


def connect(
    source: Source, *, decoder: str, rules: str, logger: AssemblyLog | None = None
) -> Plugin[Any, Any, Any]:
    """Resolve both names and API versions before executing either trusted factory."""
    with _loading(logger, "selection"):
        if type(source) is not Source:
            raise ModuleError("invalid_source")
        items = providers()
        front = select(items, "decoder", decoder)
        back = select(items, "rules", rules)
    plugin = _compose(source, front, back, logger)
    if logger is not None:
        with _report(logger):
            logger.loaded(plugin.config.revision, front.name, back.name)
    return plugin
