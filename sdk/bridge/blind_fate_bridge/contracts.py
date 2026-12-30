"""Explicit, local Pluggy registration. No global plugin scanning or hook invocation per frame."""

from importlib.metadata import EntryPoint
from inspect import isfunction
from typing import Any

import pluggy
from blind_fate_hooks.v1 import GROUP, PROJECT, Contract, Specification

from . import registration
from .catalog import ModuleError, identifier, synchronous, top_level


def _resolve(schema: str, manager: pluggy.PluginManager) -> Contract:
    calls = manager.hook.get_contract
    implementations = calls.get_hookimpls()
    if len(implementations) != 1:
        raise ModuleError("missing_contract_hook")
    hook = implementations[0]
    wrapped = hook.wrapper or hook.hookwrapper
    ordered = hook.tryfirst or hook.trylast
    if wrapped or ordered or hook.opts["specname"] is not None or hook.argnames != ("schema",):
        raise ModuleError("unsupported_contract_hook")
    synchronous(hook.function, 1)
    result: list[Any] = calls(schema=schema)
    if len(result) != 1 or type(result[0]) is not Contract:
        raise ModuleError("invalid_contract")
    contract: Contract = result[0]
    if identifier(contract.schema) != schema:
        raise ModuleError("wrong_contract")
    synchronous(contract.accepts, 1)
    if not isfunction(contract.accepts):
        raise ModuleError("top_level_validator_required")
    top_level(contract.accepts, "top_level_validator_required")
    return contract


def resolve(schema: str) -> tuple[Contract, EntryPoint]:
    entry = registration.select(GROUP, schema, "module")
    try:
        manager = registration.load(entry, PROJECT, Specification)
        return _resolve(schema, manager), entry
    except ModuleError:
        raise
    except Exception as exc:
        raise ModuleError("invalid_contract_plugin", schema, type(exc).__name__) from None


def valid(contract: Contract, value: object) -> bool:
    result = contract.accepts(value)
    if type(result) is not bool:
        raise TypeError("non_boolean_validation")
    return result
