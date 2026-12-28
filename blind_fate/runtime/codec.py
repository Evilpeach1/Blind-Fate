"""显式类型表。只解析 JSON，禁止从日志导入模块或构造未注册的类。"""

import json
from dataclasses import dataclass, fields, is_dataclass
from decimal import Context, Decimal
from types import MappingProxyType
from typing import Any, TypeAlias, TypeVar

from blind_fate import (
    Decoded,
    Entry,
    EventId,
    Gap,
    Header,
    InvalidError,
    Observation,
    Point,
    Result,
    SessionConfig,
    Snapshot,
    Source,
    ValueLimits,
)
from blind_fate.limits import MAX_RECORD_BYTES
from blind_fate.validation import validate_record

from .contracts import DEFAULT_VALUES, FormatError

Layout: TypeAlias = tuple[str, tuple[str, ...]]
T = TypeVar("T")

# 存储格式 2 的字段规范：类型标识 = "blind_fate.<类名>"，键名 = Python 字段名，顺序 = 本表（即声明顺序）。
# 修改此表、字段名或顺序都必须升级 SQLite 文件格式；没有历史别名映射。
_FIELDS: MappingProxyType[type[object], tuple[str, ...]] = MappingProxyType(
    {
        Source: ("run", "scope", "generation", "name", "kind"),
        SessionConfig: ("source", "revision"),
        Point: ("sequence", "sampled_ms"),
        Header: ("source", "sequence", "sampled_ms"),
        Gap: ("reason",),
        Observation: ("config", "point", "value"),
        Decoded: ("value", "notes"),
        Entry: ("config", "offset", "header", "decoded", "fault"),
        EventId: ("config", "sequence", "index"),
        Result: ("entry", "status", "notes", "state", "events"),
        Snapshot: ("config", "offset", "highest_sequence", "highest_ms", "state", "stopped", "previous"),
    }
)


def _layout(cls: type[object]) -> Layout:
    if cls not in _FIELDS:
        return _custom_layout(cls)
    if (
        not is_dataclass(cls)
        or "__slots__" not in vars(cls)
        or not vars(cls)["__dataclass_params__"].frozen
    ):
        raise FormatError("frozen_record_required")
    attributes = fields(cls)
    if any(not field.init for field in attributes):
        raise FormatError("non_init_fields")
    names = tuple(field.name for field in attributes)
    if names != _FIELDS[cls]:
        raise FormatError("schema_mismatch")
    return "blind_fate." + cls.__name__, names


def _custom_layout(cls: type[object]) -> Layout:
    try:
        names = validate_record(cls)
    except InvalidError as exc:
        raise FormatError("invalid_record") from exc
    return "record." + cls.__name__, names


def _decimal(value: str) -> Decimal:
    number = Decimal(value)
    if not number.is_finite():
        raise FormatError("bad_record")
    return number


class Codec:
    def __init__(self, records: tuple[type[object], ...]):
        self._numbers = Context(capitals=1)
        self._layouts: dict[type[object], Layout] = {}
        self._classes: dict[str, type[Any]] = {}
        for cls in (*_FIELDS, *records):
            tag, fields_ = _layout(cls)
            if tag in self._classes:
                raise FormatError("duplicate_record")
            self._classes[tag] = cls
            self._layouts[cls] = tag, fields_

    def _pack(self, x: object) -> object:
        if type(x) is str and not x.isascii():
            x.encode("utf8")
        if x is None or type(x) in (str, int, bool):
            return x
        if type(x) is Decimal and x.is_finite():
            return ["decimal", self._numbers.to_sci_string(x)]
        if type(x) is tuple:
            return ["tuple", *[self._pack(v) for v in x]]
        info = self._layouts.get(type(x))
        if info is None:
            raise FormatError("unregistered_record")
        tag, names = info
        return [tag, {name: self._pack(getattr(x, name)) for name in names}]

    def _unpack(self, x: object) -> object:
        if x is None or type(x) in (str, int, bool):
            return x
        if type(x) is not list or not x or type(x[0]) is not str:
            raise FormatError("invalid_value")
        if x[0] == "tuple":
            return tuple(self._unpack(v) for v in x[1:])
        if len(x) != 2:
            raise FormatError("bad_arity")
        if x[0] == "decimal" and type(x[1]) is str:
            return _decimal(x[1])
        cls = self._classes.get(x[0])
        if cls is None or type(x[1]) is not dict:
            raise FormatError("bad_record")
        _, names = self._layouts[cls]
        if tuple(x[1]) != names:
            raise FormatError("bad_fields")
        return cls(**{name: self._unpack(x[1][name]) for name in names})

    def encode(self, value: object) -> bytes:
        try:
            data = json.dumps(
                self._pack(value), ensure_ascii=True, allow_nan=False, separators=(",", ":")
            ).encode("ascii")
        except UnicodeEncodeError:
            raise FormatError("invalid_text") from None
        if len(data) > MAX_RECORD_BYTES:
            raise FormatError("record_too_large")
        return data

    def decode(self, data: bytes, expected: type[T]) -> T:
        try:
            if type(data) is not bytes or len(data) > MAX_RECORD_BYTES:
                raise FormatError("invalid_length")
            value = self._unpack(json.loads(data))
            if type(value) is not expected or self.encode(value) != data:
                raise FormatError("noncanonical_record")
            return value
        except Exception:
            raise FormatError("invalid_record") from None


def identity(codec: Codec, config: SessionConfig, limits: ValueLimits) -> bytes:
    """Keep default identities byte-stable. Custom budgets bind the Store and its checkpoints."""
    if limits == DEFAULT_VALUES:
        return codec.encode(config)
    settings = tuple((f.name, getattr(limits, f.name)) for f in fields(ValueLimits))
    return codec.encode((config, settings))


@dataclass(frozen=True, slots=True)
class Record:
    """只读查询中自定义记录的类名和有序字段。"""

    name: str
    fields: tuple[tuple[str, object], ...]


def _record_name(tag: str, values: dict[str, object]) -> str:
    name = tag.removeprefix("record.")
    if not name or not all(key.isidentifier() for key in values):
        raise FormatError("bad_record")
    return name


class ReaderCodec(Codec):
    """只读查询不导入应用类型。写入和恢复仍要求显式注册所有类型。"""

    def __init__(self) -> None:
        super().__init__(())

    def configuration(self, data: bytes) -> tuple[SessionConfig, ValueLimits]:
        if not data.startswith(b'["tuple",'):
            return self.decode(data, SessionConfig), DEFAULT_VALUES
        try:
            config, settings = self.decode(data, tuple)
            limits = ValueLimits(**dict(settings))
            if type(config) is not SessionConfig or identity(self, config, limits) != data:
                raise FormatError("config_mismatch")
            return config, limits
        except (ValueError, TypeError):
            raise FormatError("config_mismatch") from None

    def _unpack(self, x: object) -> object:
        match x:
            case [str(tag), dict(values)] if tag.startswith("record."):
                name = _record_name(tag, values)
                return Record(name, tuple((key, self._unpack(value)) for key, value in values.items()))
        return super()._unpack(x)

    def _pack(self, x: object) -> object:
        if type(x) is Record:
            return ["record." + x.name, {key: self._pack(value) for key, value in x.fields}]
        return super()._pack(x)
