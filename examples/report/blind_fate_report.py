"""Print one JSON object per committed result."""

import json

from blind_fate_hooks.events import hookimpl


@hookimpl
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
