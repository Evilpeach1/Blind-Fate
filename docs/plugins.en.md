# Building modules and Pluggy plugins

[Home](../README.md) · [中文](plugins.md) · [Read-only event plugins](#read-only-event-plugins) · [Computation template](#choose-a-template-by-capability) · [Host setup](#select-modules-in-the-host) · [Pre-release checklist](#pre-release-checklist) · [Compatibility](compatibility.en.md)

## AI prompt for implementing a module

Give the following prompt to your AI assistant along with this repository. Before writing any code, the assistant must read the complete specification below, `docs/design.en.md` and `development-tools/tools/api/*.api`. The repository specifications take precedence over the assistant’s assumptions.

```text
You maintain Blind Fate modules. Before writing code, read these files in full:
docs/plugins.en.md, docs/design.en.md, development-tools/tools/api/*.api,
sdk/blind_fate_sdk/v2.py, sdk/hooks/blind_fate_hooks/v1.py and
sdk/hooks/blind_fate_hooks/events.py.

First decide which capabilities to deliver. A standalone computation module depends
only on blind-fate-sdk>=2,<3. A standalone contract or event plugin depends only
on blind-fate-hooks>=1.1,<2. Declare both dependencies in a combined package that
uses both. Place computation and hook entry points in separate modules. Keep optional
dependencies out of shared package initialization. Import and invoke the entry points
in their respective minimal environments. For a combined package, also test assembly
and replay in a separate host environment. Never depend on blind-fate,
blind-fate-bridge, private kernel modules or test helpers. Use the frozen entry point
groups, public types, field names and signatures exactly as specified. Do not invent
aliases, legacy fields or compatibility layers.

The decoder and ruleset factories must be top-level synchronous functions without
arguments. The contract entry point loads a module or object implementing the
get_contract(schema) hook, which returns a Contract. Computation factories, decoders,
rules, contract resolution and validation must be deterministic. Never read clocks,
random numbers, environment variables, files, networks or devices in this code.
Do not use mutable global state, threads, coroutines or generators. In the decoder,
return Reading(None, notes) for missing data, raise RejectError for clearly invalid
data and propagate genuine faults unchanged. The ruleset must act deterministically,
handle previous being None and return an Update with the same state type and tuples
for events and notes. Contract.accepts(value) must be a top-level synchronous pure
function that returns a strict bool.

Computation modules and contract validators cannot use Pluggy wrapping or ordering.
The get_contract hook forbids wrapper, hookwrapper, tryfirst, trylast and specname.
Event readers allow wrapper, hookwrapper, tryfirst and trylast but forbid specname.
Ordinary event callbacks must be synchronous. Event wrappers follow Pluggy’s
single-yield protocol. The ban on generators in computation code does not apply to
these wrappers.

Event consumers may access files, networks or devices during explicit calls. They
manage their own progress, idempotency and recovery. They cannot participate in
kernel state transitions or write to the kernel journal. No component may connect
to an external system, perform external actions or start background work at import
time. Calling events.load or manager.hook directly runs plugin code in the caller’s
process. Use the separate reader command for process isolation.

Choose settings independently for each data source. Do not add a global switch.
Run mode disables development logging. Debug mode enables it. Both modes can save
progress or keep it in memory, giving four combinations. Both settings default to
off. Enable development logging only for AI-assisted development or debugging and
turn it off afterward. When debugging an existing project, retain the progress
setting, path, storage factory, source and rule identity. Debugging must preserve
confirmation, recovery after restart and historical replay behavior.

The host supplies the application project root as root. The runtime creates
logs/development/blind-fate.log and logs/progress/<source-id>.sqlite3 as needed.
The runtime derives the identifier from Source. Retain explicit legacy paths and
storage plugins. Never move old databases. The progress journal supports recovery
and replay. Use in-memory progress during execution. At startup, verify available
checkpoints first. Follow the design for corruption, version changes and explicit
audits. Never confirm early or skip verification to improve speed. With progress
saving off, create no database and start fresh after application restart.
Application modules manage their own business logs.

When debugging assembly, the host passes the same DevelopmentLog to connect and
RecordingRuntime. Use only registered, uniquely selected decoder and rules identifiers
and actual processing stages. Omit unknowns. Never derive identity from business
payloads, source names, exceptions or notes. Limit the development log to loading,
startup, shutdown, worker failures and recovery, communication or contract faults
and kernel errors. Never log normal messages, per-item summaries, business rejections,
Result objects, raw payloads, decoded values, state, event content, notes, business
data such as temperatures, or exception text. Use standard timestamps, fixed fault
codes, bounded asynchronous writes and independent rotation. When the queue is
full, drop and count only development records. Recovery never reads development logs.

Bridge 2.1.2 requires runtime 0.4.6. The SDK’s RejectError always indicates business
rejection. Bridge reports contract_rejected only when the contract validator
explicitly returns false. Preserve existing result semantics in both cases.
Never infer the rejection reason from exception text or the result.

During recovery, verify the old checkpoint’s integrity against its original revision
and historical bytes before deciding whether to reuse it. Replay all records when
the identity of the contract provider, entry point or validation function changes.
Replay first checks that decoded values still satisfy the contract, including
previews and values previously rejected by business rules. Count diagnostic failures
separately. They must never mask the original exception or interfere with cleanup.
Reject empty batches and missing sequence-gap markers before commit.

Test the four combinations, simultaneous temporary and saved sessions, no new log
entries for healthy traffic, identifiers and privacy, slow disks, failed writes,
a full queue, cleanup, abnormal exits, compatibility with older databases and
performance differences. Distinguish simulated process interruption from physical
power loss.

Use dataclass(frozen=True, slots=True) for custom records. Derive directly from
object and include every field in initialization. Disallow bytes, float, dict,
list, set, paths, handles and custom equality methods. Record class names, field
names and field order are part of the persistence interface. Structural changes
require a new schema and record type. Never modify the old schema or migrate data
automatically. Event plugins may read only committed Result objects and must leave
the writer unaffected.

List the files you read and the frozen interfaces before implementing and testing.
Use the checklist at the end of this guide to install and test your module in an
isolated environment. Repository checks do not automatically cover external plugins.
Activate a separate development environment outside the repository. Run the following
from the repository root.

python -m pip install -r development-tools/requirements-dev.txt
python -B -X utf8 development-tools/verify.py .

Full verification includes interface, regression, stress, mutation and installation
compatibility checks. If a check fails, fix the root cause. Never remove assertions,
weaken checks or add noqa or type: ignore. Report changed files, test commands,
actual output, unverified items and known limits. Do not claim perfection or
compatibility with untested versions.
```

Applications that save results in SQLite can add reports, statistics and exports independently. The application continues running as usual. A separate reader command runs the event plugin in its own process and reads results in commit order. Installing the package alone leaves the plugin inactive.

## Run and debug modes

| Mode | Save progress | Development log | Per-source arguments |
| --- | --- | --- | --- |
| Run | Off | Off | Default |
| Run | On | Off | `save_progress=True` |
| Debug | Off | On | `mode="debug"` |
| Debug | On | On | `mode="debug", save_progress=True` |

The example uses entry points installed from the combined package template on this page. The host selects registered names and Bridge checks uniqueness and the contract. The development log records the selected decoder and rules so you can trace the handoff between them. If the host supplies no evidence of registration, the log shows only known processing stages. Share one `DevelopmentLog` among the project’s debugging instances and close it afterward. The worker does not hold the log.

```python
from pathlib import Path
from blind_fate import Sample, Source
from blind_fate.runtime import DevelopmentLog, RecordingRuntime
from blind_fate_bridge import connect

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    source = Source("demo", "local", 1, "meter", "synthetic")
    with DevelopmentLog(root) as logger:
        plugin = connect(source, decoder="sensor.percent", rules="sensor.percent", logger=logger)
        with RecordingRuntime(plugin, root=root, mode="debug", save_progress=True, logger=logger) as app:
            n = app.snapshot().offset + 1
            app.accept(Sample(source, n, n, b"7"))
    print(logger.diagnostic_error, logger.diagnostic_dropped)
```

This example uses a single simulated source that supplies numbers in order. Real devices follow their own protocols for sequence numbers, sampling times and reconnections. The offset and source sequence number may differ. For run mode, omit `DevelopmentLog`, both `logger` arguments and `mode="debug"`, keeping the progress setting unchanged. The installed SDK, hooks and independent plugins retain their import restrictions. Pass the logical paths for storage extensions according to their existing contracts. See the [runtime guide](design.en.md#run-and-debug-modes).

## Read-only event plugins

A package that provides only an event hook can use a module containing the marked function as its entry point. This example is for a standalone event package.

```toml
[project.entry-points."blind_fate.events.v1"]
report = "blind_fate_summary"
```

Define a synchronous function in `blind_fate_summary.py`. Only standalone output commands should use standard output. Computation modules must never print.

```python
from blind_fate_hooks.events import hookimpl


@hookimpl
def after_commit(result):
    print(result.entry.offset, result.status, len(result.events))
```

[Pluggy](https://pluggy.readthedocs.io/en/stable/) manages, registers and invokes plugins. The host declares the hook names and arguments. The [blind_fate_hooks.events](../sdk/hooks/blind_fate_hooks/events.py) module defines `after_commit(result)`. Both `hookimpl` and `hookspec` use Pluggy markers directly.

Event implementations must be synchronous and accept `result` with the declared signature. The reader allows Pluggy’s `wrapper`, `hookwrapper`, `tryfirst` and `trylast` markers because it runs as a separate command, reads only committed results and cannot change writer state or commits. The reader forbids `specname`. The Python method name must match the frozen hook name `after_commit`. Computation modules and contract validators cannot rely on these ordering or wrapping semantics.

In an environment containing Bridge and the event package above, run the reader in a separate process against an existing SQLite journal. Replace the sample path with the actual file path. With `--after 0`, the command starts at the first committed result and exits at the end. Add `--follow` to keep waiting for new results.

```sh
blind-fate-events list
blind-fate-events run report "path/to/archive.sqlite3" --after 0
```

Each `run` loads a single named entry point. To manage plugins yourself, call `blind_fate_bridge.events.load(name, distribution=...)` to obtain a native [PluginManager](https://pluggy.readthedocs.io/en/stable/api_reference.html). Calling `load` or `manager.hook` directly in the application executes plugin code in the current process. Use the command above for process isolation. The reader command reports event consumer exceptions. Committed results remain unchanged and the writer can continue.

## Data and failure handling

- The plugin receives every committed `Result`, including rejections and interruptions. If you need only business events, use `result.messages()` to get `(EventId, event)` pairs. Rolled-back batches leave no records. Restoring or querying the application never triggers these plugins.
- Readers need no imports of the application’s custom dataclasses. These values become `blind_fate.runtime.reader.Record` instances. The `name` is the original class name. Use `dict(value.fields)` to look up fields by name. Numbers, tuples and built-in types retain their representation. Writing and recovery still require registration of custom types.
- At the end of the journal, `--follow` polls every 0.1 seconds. Each query closes its connection before the reader invokes the plugin. Processes still share disk and system resources. If a plugin raises an exception, the command reports the plugin name and failing offset, then exits. You can terminate a stalled plugin separately.
- The plugin stores the last successfully processed `result.entry.offset` and `result.entry.config`. On restart, select the matching journal and pass `--after`. Using `--follow` without `--after` skips records written during downtime. Retries may repeat work. Deduplicate external writes using the session and offset, or `EventId`.
- Install only trusted plugins. The command opens the journal read-only but retains the current account’s permissions. Use a separate system account and file permissions to restrict access.

## Assembling computation modules

Decoders and rules use `blind_fate.decoder.v2` and `blind_fate.rules.v2`, respectively. Validators use `blind_fate.contract.v1` and `get_contract(schema)`. Select modules explicitly through `connect(source, decoder=..., rules=...)`. Duplicate names in the same group cause rejection to prevent silent replacement. When the meaning of a rule changes, use a new revision identifier and verify historical data. The SQLite commands above cannot directly read an in-memory `Session` or custom storage.

### Naming and versioning

For a module that supports CPython 3.11–3.15, write syntax compatible with the oldest version. Use string annotations for names that exist only during type checking or add `from __future__ import annotations` at the top of the module. Pluggy 1.6 also inspects signatures when registering hooks. Keep function calls and external actions out of annotations. To annotate a generic return value, use `reading: Reading[int] = Reading(7)` so the interpreter need not add type information to a frozen instance.

With decorators, both the advertised signature and the wrapper that receives the actual arguments must accept the prescribed call. Every layer exposed by `functools.wraps`, every bound method and the underlying targets of `partial` and `partialmethod` must be synchronous. Record construction and initialization checks must also complete synchronously. Assembly may miss a regular function that returns a coroutine internally. Check return values directly in module tests.

| Item | Examples and constraints |
| --- | --- |
| Distribution | `blind-fate-sensor`. Use lowercase names with hyphens and independent semantic versioning. Check distribution and import names for conflicts first. |
| Import name | `blind_fate_sensor`. Use snake_case. Define factories, records, validation functions and rule classes at the top level of an importable module. Avoid dependencies on the main script. |
| Entry point | `sensor.percent`. The whole name must match `[a-z][a-z0-9._-]{0,63}`. Freeze the name on release. |
| Data contract | `sensor.percent.v1`. The contract entry point name must equal the schema. Use a new schema when data semantics change and preserve existing behavior. |
| Revision | For example, `v1`. Follow the same code format as entry points, starting with a lowercase letter. Change the revision when rule or data semantics change. Equivalent optimizations can keep it. |
| Interface generation | SDK v2 defines decoders and rules. Hooks v1 defines the two hook types. When upgrading a distribution, decide on the generation, schema and revision separately. |

Computation modules declare the SDK dependency they use. Contract and event plugins declare their hooks dependency. Compatible kernel updates preserve these conventions, so plugins need no version bump just to track the kernel version. The host application uses Bridge for assembly. Extensions that implement Runtime storage directly must separately declare and verify the host version range they support. The [compatibility matrix](compatibility.en.md) lists current generations and tested combinations.

### Choose a template by capability

This module reads integer percentages from 0 to 100 and emits the difference between consecutive readings as an event. In a separate project, create `pyproject.toml`, `blind_fate_sensor/__init__.py` and an empty `blind_fate_sensor/py.typed`. Choose the source files and configuration from the table and keep the imports unchanged. Add a short README that fits on one screen and a `tests/` directory before releasing.

| Deliverable | Additional package files | `dependencies` | Entry point groups to keep |
| --- | --- | --- | --- |
| Decoder and rules | `compute.py` | `["blind-fate-sdk>=2,<3"]` | `blind_fate.decoder.v2`, `blind_fate.rules.v2` |
| Contract | `contract.py` | `["blind-fate-hooks>=1.1,<2"]` | `blind_fate.contract.v1` |
| Combined package | `compute.py` and `contract.py` | Use the configuration below unchanged | All three |

The following configuration covers the combined package. To deliver a subset, replace `dependencies` as shown in the table and remove unused entry point groups in full, including all their entries. Quote entry point names containing dots. You can test the computation module alone without installing the contract. When the host calls `connect`, it needs exactly one contract provider installed for that schema. If you publish computation and contract packages separately, choose unique distribution names, import package names and directories for each, update the corresponding TOML paths and keep the same schema.

#### `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "blind-fate-sensor"
version = "0.1.0"
requires-python = ">=3.11,<3.16"
dependencies = ["blind-fate-sdk>=2,<3", "blind-fate-hooks>=1.1,<2"]

[project.entry-points."blind_fate.decoder.v2"]
"sensor.percent" = "blind_fate_sensor.compute:decoder"

[project.entry-points."blind_fate.rules.v2"]
"sensor.percent" = "blind_fate_sensor.compute:ruleset"

[project.entry-points."blind_fate.contract.v1"]
"sensor.percent.v1" = "blind_fate_sensor.contract"

[tool.setuptools]
packages = ["blind_fate_sensor"]

[tool.setuptools.package-data]
blind_fate_sensor = ["py.typed"]
```

#### `blind_fate_sensor/__init__.py`

```python
SCHEMA = "sensor.percent.v1"


def accepts(value):
    return type(value) is int and 0 <= value <= 100
```

#### `blind_fate_sensor/contract.py`

```python
from blind_fate_hooks.v1 import Contract, hookimpl

from . import SCHEMA, accepts


@hookimpl
def get_contract(schema):
    return Contract(schema=SCHEMA, accepts=accepts)
```

#### `blind_fate_sensor/compute.py`

```python
from blind_fate_sdk.v2 import Decoder, Reading, RejectError, Ruleset, Update

from . import SCHEMA, accepts


def decode(frame):
    if frame.content == b"?":
        return Reading(None, ("missing",))
    if len(frame.content) > 3 or not frame.content.isdigit():
        raise RejectError
    value = int(frame.content)
    if not accepts(value):
        raise RejectError
    return Reading(value)


class Level:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        events = () if previous is None else (current.value - previous.value,)
        return Update(current.value, events)


def decoder():
    return Decoder(schema=SCHEMA, revision="v1", decode=decode, records=())


def ruleset():
    return Ruleset(schema=SCHEMA, revision="v1", rules=Level(), records=())
```

### Decoders and rules

- The decoder factory takes no arguments and returns a `Decoder`. The synchronous `decode(frame)` receives read-only `Frame.content` between 1 byte and 64 MiB. For missing data, return `Reading(None, notes)` to produce `rejected/no_observation`. For definitely invalid input, raise `RejectError` to produce `rejected/decoder_rejected`. Propagate genuine faults unchanged to produce `failed/decoder_failed`. Never retain raw frames, source objects, screenshots or device handles. Up to 64 decoder notes go into `entry.decoded.notes`.
- The rule factory takes no arguments and returns a `Ruleset`. Implement `initial()` and `advance(state, previous, current)`. The first input and inputs following a sequence gap, interruption, rejection or failure can have `previous` set to `None`. Return `Update(state, events, notes)`. The new state must have exactly the same type as the old one. Use fields to represent phases. Both events and notes must be tuples. Keep rule notes to 63 or fewer to leave room for `sequence_gap` after a skipped sequence number. With no skip, the kernel allows 64 notes.
- Identical inputs in independent processes must give identical results. Construct a new value or use `dataclasses.replace` to update state. Supply time, random outcomes and external observations explicitly as inputs. Decoders, rules and validators must never read clocks, the environment, files, networks or devices. Avoid mutable global caches, connections at import time, background threads, coroutines, generators, standard output and calls to other modules’ private APIs.
- Use only the SDK’s `RejectError` for business rejection. Never swallow exceptions or treat the host’s `InvalidError`, `UnavailableError` or `BusyError` as business rejection. A host `BusyError` indicates contention prevented processing. An `UnavailableError` means a dependency was unavailable. Neither consumes the input. See [failure semantics](design.en.md#limits-and-failures).

### Contracts and records

Register one ordinary `@hookimpl` implementation of `get_contract(schema)` per schema. Return a `Contract` with the same name. Its `accepts(value)` must be a pure top-level function that returns a strict bool. Return False outside the valid range. Exceptions count as faults. Contracts forbid `wrapper`, `hookwrapper`, `tryfirst`, `trylast` and multiple implementations. Each resolution creates a local manager. State transitions invoke only ordinary functions. Reader plugins can use Pluggy wrappers in their independent calls, but cannot participate in state transitions or write back to the kernel. Callback return values do not affect commits. Queue expensive work on the reader’s own work queue.

Supported values include `None`, strict booleans, integers whose absolute values fit in 128 bits, valid Unicode strings of up to 1024 characters, finite Decimal values with at most 64 coefficient digits and an absolute adjusted exponent of at most 128, tuples and registered records. Records must use `@dataclass(frozen=True, slots=True)`, inherit directly from object and include every field in initialization. Custom equality methods are forbidden. Put the types in `records`. Once decoder and rule registrations are combined, each class name must identify a single type. Avoid scalar subclasses, floating-point numbers, byte strings, mutable containers, paths and functions. Represent mappings as ordered tuples of key-value pairs and consider fixed-point integers for decimal values.

Record class names, field names and field order persist in results and form part of the schema’s storage interface. Keep them fixed after release. For structural changes, introduce a new schema and record class name and retain the old implementation to read previous data. The application must explicitly choose a new source identity for the new structure. Never migrate automatically or guess old fields.

An upgraded distribution may include both old and new entry points. The host stores and explicitly selects the decoder and rules entry point names for each source. Their factories return the corresponding schema. If the host selects an old entry point that has been uninstalled, Bridge’s `connect` reports the missing module before creating a Runtime. The host cannot rely on `connect` to pick entry points from existing journals. The storage layer checks the selected configuration against the database when it opens it.

Each decoded value defaults to 65,536 nodes. Initial state, new state and the full event tuple each default to 4,096 nodes. The combined limit for new state and all events also defaults to 4,096. Root depth is 0 and the default maximum depth is 16. Every root and every repeated reference counts. An empty event tuple counts as one node. The host adjusts these six budgets independently with [ValueLimits](design.en.md#limits) and can inspect usage, limits and paths with `limit_violations()`. Document your plugin’s budget requirements while keeping the SDK interface unchanged. Validate fields explicitly even when annotated. Use `type(value) is int` to exclude booleans from integers. Limit violations and invalid transitions preserve the old state.

### Select modules in the host

Activate a host environment with Bridge installed. Assuming the host project and the combined template directory `blind-fate-sensor` are siblings, run the following commands from the host project directory. Keep the plugin source directory off the host’s `sys.path`. Otherwise, discovery can find the local build metadata and installed entry points twice, triggering `ambiguous_module`.

```sh
python -m pip install ../blind-fate-sensor
python -m pip check
blind-fate-modules query decoder sensor.percent
blind-fate-modules check sensor.percent sensor.percent
```

`query` reads only metadata and should show `blind-fate-sensor`. The `check` command assembles and verifies the selected modules. The host explicitly calls `connect(source, decoder="sensor.percent", rules="sensor.percent")` to obtain a `Plugin` and then passes it to `Runtime(plugin, path)`. Choose a new path for new semantics. Unselected modules do not run. For custom storage, use `Store`, `BatchStore`, `CheckpointStore` or `VerifiedStore` and implement transactions and recovery according to the [checkpoint contract](design.en.md#checkpoints-and-replay).

### Pre-release checklist

Run `python -B -X utf8 development-tools/verify.py . compat_check` from the repository root to verify installation and rollback. External module authors must cover these cases in their own projects.

1. In a clean environment with only declared dependencies, import each entry point and invoke the computation factories. Test standalone SDK-only computation packages and hooks-only contract or event packages in their respective minimal environments. Combined packages can install both SDK and hooks. Their shared modules need not import when a declared dependency is missing.
2. Test missing data, explicit rejection and real failures separately. Check decoded results and exception types.
3. Process the same input in two independent processes and compare encoded bytes.
4. Accept input, reopen, verify the full history, append and reopen again. Compare results, events and snapshots.
5. Check that the first input, a skipped sequence number and an input after a `Gap` each have no predecessor. Ensure the rules make no inferences across interruptions.
6. Test 63 notes together with a sequence gap, exact node limits, excessive depth, length and other limits, and preservation of the old state on failure.
7. Compare results and counts for unrelated sessions before and after installation and removal. Assert that metadata queries leave the plugin out of `sys.modules`. Reject duplicate, missing and malformed modules before opening the database.
8. Verify event immutability. Replay twice and confirm no callbacks run again. A callback that raises, blocks or exits must never block the writer.
9. Assert `is True` inside the declared range and `is False` outside it. Assembly must reject duplicate registrations, a wrong schema, asynchronous validation and ordering markers.
