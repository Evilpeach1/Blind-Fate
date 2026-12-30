"""Independent SDK factories and read-only Pluggy hooks in one local example."""

import json
from types import SimpleNamespace

SCHEMA = "sensor.level.v1"


def accepts(value):
    return type(value) is int and 0 <= value < 2**128


def decode(frame):
    from blind_fate_sdk.v2 import Reading, RejectError

    data = frame.content
    if data == b"?":
        return Reading(None)
    if not data.isdigit() or len(data) > 39:
        raise RejectError
    number = int(data)
    if not accepts(number):
        raise RejectError
    return Reading(number)


class Total:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        from blind_fate_sdk.v2 import RejectError, Update

        total = state + current.value
        if not accepts(total):
            raise RejectError
        return Update(total, (current.value,))


def decoder():
    from blind_fate_sdk.v2 import Decoder

    return Decoder(schema=SCHEMA, revision="v1", decode=decode)


def ruleset():
    from blind_fate_sdk.v2 import Ruleset

    return Ruleset(schema=SCHEMA, revision="v1", rules=Total())


def get_contract(schema):
    from blind_fate_hooks.v1 import Contract

    return Contract(schema=SCHEMA, accepts=accepts)


def after_commit(result):
    print(
        json.dumps(
            {
                "offset": result.entry.offset,
                "status": result.status,
                "notes": result.notes,
                "events": len(result.events),
            }
        ),
        flush=True,
    )


def __getattr__(name):
    """Load markers only for explicitly selected hooks, keeping SDK factories independent."""
    if name == "contract_plugin":
        from blind_fate_hooks.v1 import hookimpl

        return SimpleNamespace(get_contract=hookimpl(get_contract))
    if name == "report":
        from blind_fate_hooks.events import hookimpl

        return SimpleNamespace(after_commit=hookimpl(after_commit))
    raise AttributeError(name)
