"""One contract provider per schema. Validators must be pure, deterministic and spawnable."""

from collections.abc import Callable
from dataclasses import dataclass

from pluggy import HookimplMarker, HookspecMarker

PROJECT = "blind_fate_contract_v1"
GROUP = "blind_fate.contract.v1"
hookimpl = HookimplMarker(PROJECT)
hookspec = HookspecMarker(PROJECT)


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    schema: str
    accepts: Callable[[object], bool]


class Specification:
    @hookspec
    def get_contract(self, schema: str) -> Contract:
        """Provide a contract for the exact schema requested by the host."""
        raise NotImplementedError
