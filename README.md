# Blind Fate

<p align="center">
  <img src="docs/blind-fate-banner.svg" alt="Blind Fate — a durable kernel for AI-built software" width="100%">
</p>

<p align="center">
  A state and event kernel for Python projects built with AI coding tools.<br>
  Keep the rules explicit, save committed results, and check them again after restart.
</p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> · <a href="docs/design.md">Design and recovery</a> · <a href="docs/plugins.md">Plugin guide</a> · <a href="docs/promotion.md">Promotion notes</a> · <a href="CHANGELOG.md">Changelog</a>
</p>

---

I built Blind Fate around a problem I kept running into with AI-assisted projects. New features arrive quickly. After a few rounds of changes, it gets harder to see which rules are still in force and what should happen after a crash or restart. Blind Fate puts those rules behind a small Python API. It processes inputs in order, saves committed results, and checks the journal again when it opens.

The goal is simple: leave enough structure that a person, or a different coding model, can come back to the project and follow how its state changes. Blind Fate doesn't generate an application or make arbitrary code safe. Your app still owns its business rules, and plugins must be trusted.

## What it gives you

- Inputs are handled in order. State changes and emitted events have explicit contracts.
- The SQLite journal keeps committed results and checks history on replay.
- Optional plugins can read results in a separate process.
- It runs on Python 3.12 or 3.13 and has no runtime dependencies.

## Try it locally

```bash
git clone https://github.com/Evilpeach1/Blind-Fate.git
cd Blind-Fate
python -m pip install .
```

Save the example below as `quickstart.py` in the project directory, then run `python quickstart.py`. It computes a result, commits it to a temporary SQLite database, reopens the database, and verifies the saved history.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from blind_fate import Change, Decoded, Sample, SessionConfig, Source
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
    plugin = Plugin(config, decode, Total())
    with TemporaryDirectory() as folder:
        path = Path(folder) / "total.db"
        with Runtime(plugin, path) as writer:
            result = writer.accept(item)
        with Runtime(plugin, path) as restored:
            print(result.status, restored.snapshot().state, result.events)
```

Expected output:

```text
accepted 7 (7,)
```

## Pick the boundary you need

| API | What it does | A good fit for |
| --- | --- | --- |
| `Latest` | Holds one replaceable frame for a single successful claim | Fresh sensor or UI frames |
| `Session` | Applies deterministic transitions in memory | Pure rules and previews |
| `Runtime` | Commits ordered inputs and results to SQLite | Events that must survive restart |

The caller still owns external side effects and should deduplicate them by event ID. See the sections below for operational limits, extension guidance, and recovery behavior.

## Before you use it

The package is at version 0.4.2. Each history has one writer. The journal is append-only, and Blind Fate doesn't provide multi-machine replication or a plugin marketplace. Read [limits and recovery](docs/design.md) before using it for data you can't afford to lose.

If you've had to pick up an AI-built project after weeks away, I'd like to hear what was hard to understand. A Star helps people find the repository. A concrete issue or example from your own project helps me decide what to improve.

---

## API reference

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
