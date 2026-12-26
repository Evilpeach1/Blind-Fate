# Blind Fate

[中文说明](README.zh-CN.md) · [Plugin example](examples/report/) · [Design and limits](docs/design.md) · [Changes](CHANGELOG.md)

Blind Fate is a Python state kernel for projects you maintain with coding agents. A new agent can add a feature as a plugin. If it changes an existing rule, you can replay saved history to see whether the results still match.

For example, ask the agent to add a report to an alarm system. Give it the [plugin guide in Chinese](docs/plugins.md) and a [working example](examples/report/). The report runs in a separate process and reads committed results from SQLite, so the agent can leave the alarm code alone.

In the [sensor example](tests/sensor.py), two consecutive readings above 100 trigger an alarm. The app reads 101, restarts, then reads 102. Only the second reading should trigger an alarm. Change the rule to fire on the first high reading and reopen the same history under the same session identity. The default replay detects the mismatch and refuses to open the journal.

Run the [replay demo](tests/replay_demo.py) from the repository root with Python 3.12 or 3.13 and SQLite. It uses a temporary database and prints the results in Chinese. No installation is needed.

```sh
python -B -X utf8 -m tests.replay_demo
```

The second example changes `> 100` to `>= 100`. Both rules agree on 101 and 102, so replay passes. The demo then tries 100 and 101 to expose the difference. Each local journal has one writer.

## Run a session and recover it

Use Python 3.12 or 3.13 with SQLite. From the repository root in a fresh environment, run `python -m pip install .`. The core and optional runtime use only the standard library.

Save this as `quickstart.py` outside the checkout and run `python quickstart.py`. The first result is computed in memory. The writer then commits the same input to a temporary file. Reopening the file checks the history before returning the saved state.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from blind_fate import Change, Decoded, Sample, Session, SessionConfig, Source
from blind_fate.runtime import Plugin, Runtime


def decode(sample):
    return Decoded(int(sample.content))


class Total:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(state + current.value, (current.value,))


if __name__ == "__main__":
    source = Source("run", "local", 1, "meter", "synthetic")
    config = SessionConfig(source, "total.v1")
    item = Sample(source, 1, 10, b"7")
    session = Session(config, decode, Total())
    expected = session.accept(item)
    session.close()
    plugin = Plugin(config, decode, Total())
    with TemporaryDirectory() as folder:
        path = Path(folder) / "total.db"
        with Runtime(plugin, path) as writer:
            committed = writer.accept(item)
            assert committed == expected
        with Runtime(plugin, path) as restored:
            assert restored.history() == (expected,)
            print(committed.status, restored.snapshot().state, committed.events)
```

Expected output is `accepted 7 (7,)`. Keep worker entry points importable and launch the runtime under the main guard. Replace the temporary path with a persistent one for real data and continue with a new sequence number.

## Choose an input path

| Path | Guarantee | Application responsibility |
| --- | --- | --- |
| `Latest` | One replaceable frame, one successful claim before expiry | Call `latest.claim(token)` immediately before acting. Drop the result if it returns false. |
| `Session` | Deterministic transitions for pure rules, with the old state preserved on failure | Keep history and snapshots if recovery is needed. Retry a busy call in order. |
| `Runtime` | The caller receives results only after a successful commit. A batch of 1–32 inputs commits together. | Reopen and check the last committed offset after a storage error. Deduplicate external actions by event ID. |

Send replaceable frames to `Latest`. Reserve `Runtime` for events that must survive a restart. Replay checks stored observations without calling the decoder or publishing events. An independent reader can deliver a committed event again after a restart.

The default `Journal` replays the full history at startup. Worker startup and rule replay are bounded by `startup_ms`, while Store opening and checkpoint or digest I/O are not covered by that worker deadline. For long histories, explicitly use `CheckpointJournal` or a revisioned `VerifiedJournal`. Inspect `Runtime.stats().startup_mode` and `startup_replay_rows` to see the actual startup path and how many records reran their rules. These modes still read history to check continuity or integrity.

`Runtime.stats().worker_replacements` reports successful worker recovery events for operational monitoring.

## Extend an existing application

Install the optional packages with `python -m pip install ./sdk ./sdk/hooks ./sdk/bridge`. Discover providers with `blind-fate-modules list`. Only explicitly selected modules run. The [report example](examples/report/) reads committed results in a separate process. Installing it leaves the writer and its database unchanged. [Plugin guide](docs/plugins.md) covers names, contracts and removal.

## Scope and security

Use trusted local modules and one writer per history. The worker isolates crashes and timeouts. It runs with your account's permissions. The journal checks accidental corruption and conflicting writes. It cannot defend against a writer that alters both history and checksums. Report security issues privately to the repository owner with a minimal reproducer and synthetic data.

Applications own domain models, recognition, devices, rendering, game logic, UI, operations and networking. There is no plugin marketplace, multi-machine writer or cross-host replication. An external data service can partition inputs before a local writer receives them.

The journal is append-only. Blind Fate does not compact or delete committed history, because recovery, pages and event positions depend on a complete log. Applications that archive data must keep archived material outside the active journal and define their own retention boundary.

## Contribute

Install `python -m pip install -r requirements-dev.txt` and run `python -B -X utf8 -m tools.verify`. Include a failing regression first. Review the [dependency graph](docs/CODEGRAPH.md), public signatures and [release rules](docs/design.md) before changing any contract. For reproducible local measurements use `python -B -S -m tools.bench`.
