"""Translation only. SessionConfig ownership, time, persistence and admission stay in the host."""

from dataclasses import dataclass
from typing import Any

from blind_fate_hooks.v1 import Contract
from blind_fate_sdk import v2 as api

import blind_fate as core
from blind_fate.runtime import VersionedRules

from .contracts import valid


def to_sdk(source: core.Source) -> api.Source:
    return api.Source(source.run, source.scope, source.generation, source.name, source.kind)


def observe(item: core.Observation[Any]) -> api.Observation[Any]:
    point = item.point
    return api.Observation(to_sdk(item.config.source), point.sequence, point.sampled_ms, item.value)


@dataclass(frozen=True, slots=True)
class Read:
    plugin: api.Decoder[Any]
    policy: Contract

    def __call__(self, sample: core.Sample) -> core.Decoded[Any]:
        frame = api.Frame(to_sdk(sample.source), sample.sequence, sample.sampled_ms, sample.content)
        try:
            result = self.plugin.decode(frame)
        except api.RejectError:
            raise core.InvalidError("decoder_rejected") from None
        if type(result) is not api.Reading:
            raise TypeError("expected_sdk_reading")
        if result.value is not None and not valid(self.policy, result.value):
            raise core.InvalidError("contract_rejected")
        return core.Decoded(result.value, result.notes)


@dataclass(frozen=True, slots=True)
class Apply(VersionedRules):
    replay_revision: str
    plugin: api.Ruleset[Any, Any, Any]
    policy: Contract

    def initial(self) -> Any:
        return self.plugin.rules.initial()

    def advance(
        self, state: Any, previous: core.Observation[Any] | None, current: core.Observation[Any]
    ) -> core.Change[Any, Any]:
        # Replay uses observations from storage and bypasses the decoder.
        if not valid(self.policy, current.value) or (
            previous is not None and not valid(self.policy, previous.value)
        ):
            raise core.InvalidError("historical_contract_violation")
        prior = observe(previous) if previous is not None else None
        try:
            result = self.plugin.rules.advance(state, prior, observe(current))
        except api.RejectError:
            raise core.InvalidError("rule_rejected") from None
        if type(result) is not api.Update:
            raise TypeError("expected_sdk_update")
        return core.Change(result.state, result.events, result.notes)
