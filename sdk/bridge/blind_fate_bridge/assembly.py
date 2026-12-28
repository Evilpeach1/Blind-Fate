"""Build the runtime plugin and identify its history independently of package versions."""

from hashlib import sha256
from importlib.metadata import PackageNotFoundError, packages_distributions, version
from json import dumps
from typing import Any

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


def _compose(source: Source, front: Provider, back: Provider) -> Plugin[Any, Any, Any]:
    decoder = build(front)
    if type(decoder) is not api.Decoder:
        raise ModuleError("expected_decoder")
    synchronous(decoder.decode, 1)
    top_level(decoder.decode, "activation_failed")
    ruleset = build(back)
    if type(ruleset) is not api.Ruleset:
        raise ModuleError("expected_ruleset")
    if identifier(decoder.schema) != identifier(ruleset.schema):
        raise ModuleError("schema_mismatch")
    for name, arity in (("initial", 0), ("advance", 3)):
        try:
            method = getattr(ruleset.rules, name, None)
        except Exception as exc:
            raise ModuleError("activation_failed", back.name, type(exc).__name__) from None
        synchronous(method, arity, owner=ruleset.rules, name=name)
    top_level(type(ruleset.rules), "activation_failed")
    classes = _records(decoder.records, ruleset.records)
    identity = ("v1", decoder.schema, _key(front, decoder.revision), _key(back, ruleset.revision))
    encoded = dumps(identity, separators=(",", ":")).encode("ascii")
    stamp = "v1." + sha256(encoded).hexdigest()[:60]
    policy = resolve(decoder.schema)
    revision = _revision(policy.accepts, front.version, back.version)
    return Plugin(
        SessionConfig(source, stamp), Read(decoder, policy), Apply(revision, ruleset, policy), classes
    )


def _revision(validator: Any, decoder_version: str, rules_version: str) -> str:
    name = validator.__module__.split(".")[0]
    try:
        distributions = packages_distributions().get(name, [])
        if len(distributions) != 1:
            return ""
        components = (
            version("blind-fate"),
            version("blind-fate-bridge"),
            version("blind-fate-hooks"),
            version("blind-fate-sdk"),
            decoder_version,
            rules_version,
            distributions[0],
            version(distributions[0]),
        )
    except (PackageNotFoundError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return ""
    if not all(components):
        return ""
    return sha256(dumps(components).encode("utf8")).hexdigest()


def connect(source: Source, *, decoder: str, rules: str) -> Plugin[Any, Any, Any]:
    """Resolve both names and API versions before executing either trusted factory."""
    if type(source) is not Source:
        raise ModuleError("invalid_source")
    items = providers()
    front = select(items, "decoder", decoder)
    back = select(items, "rules", rules)
    return _compose(source, front, back)
