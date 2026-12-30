# Module development standard

[Home](../../README.md) · [中文](module-development.zh-CN.md) · [Maintenance rules](../../AGENTS.md) · [Dependency graph](../../docs/CODEGRAPH.en.md) · [Verification](../README.en.md) · [Release procedure](RELEASING.md)

Every new module must answer these questions before implementation.

## Module contract

```text
Name:
Layer: kernel | runtime | sdk | hooks | bridge | tool
Single responsibility:
Public symbols:
Allowed imports:
Forbidden imports:
Input types and limits:
Output types and canonical form:
State owned by this module:
Invariants preserved:
Failure classes and recovery behavior:
Persistence or protocol impact:
```

The module must have one reason to change. If a proposal needs both a protocol change and a storage change, split the work into separately testable modules or document the explicit boundary.

## Layer rules

Package dependency directions are defined in the kernel checkout’s `AGENTS.md`.

### Kernel

Kernel modules are deterministic and import only the standard library and other kernel modules. They must not know about SQLite, multiprocessing, IPC, plugin discovery, SDK packages, or application logging.

### Runtime

Runtime modules translate external failures at their boundary. `codec` owns canonical bytes, `worker` owns process transport, `journal` owns SQLite transactions, `history` owns stored-record validation, and `engine` coordinates them through contracts. Do not move responsibilities across these boundaries for convenience.

### SDK and bridge

SDK types are dependency-light extension contracts. Bridge discovery validates providers before opening storage. Provider code must not reach into kernel internals or depend on private runtime symbols.

## Implementation rules

- Prefer immutable dataclasses and explicit protocols at boundaries.
- Keep public functions narrow and side effects visible.
- Convert third-party exceptions only at the module boundary.
- Avoid broad exception handling inside pure computations. Decoder and rule invocation boundaries may classify exceptions according to their existing contracts. Preserve exceptions that must propagate, and never turn a failure into apparent success or change state-preservation semantics.
- Do not return partially valid state after a failed commit or replay.
- Do not change record field order, frame layout, error meaning, or SQLite schema without a compatibility decision.
- Avoid hidden caches and module-level mutable state.
- Add a named helper when a branch has a distinct invariant. Avoid nesting a second protocol inside an orchestration function.

## Registering a module

Run commands from the repository root. These steps apply to additions inside the kernel checkout. Independently packaged providers follow the [plugin guide](../../docs/plugins.en.md).

1. Register each new production module and its allowed dependencies in `development-tools/tools/codegraph.py` (`EDGES`) for kernel modules, `development-tools/tools/hostgraph.py` (`HOST`) for runtime modules, or `development-tools/tools/sdkgraph.py` (`SDK`) for SDK, hooks, and bridge modules. For standard-library imports, check `codegraph.LIB` and the per-module names in `codegraph.IMPORTS`, `hostgraph.BASE` and `EXTRA`, or the module's `sdkgraph.SDK` entry. Keep an individual module's extra imports scoped to that module.
2. For new directories or file paths outside existing patterns, update `codegraph.DIRECTORIES`, `allowed_path`, and the applicable `ROOT_FILES`, `DOCS`, or `TOOLS` sets as needed. For development files, check `TOOL_DIRECTORIES`, `tool_path`, and `TOOLS` relative to `development-tools/`. Directory registration alone does not permit its files.
3. When a module docstring changes, update its bilingual summary in `development-tools/tools/graph_text.py`. Regenerate `docs/CODEGRAPH.md` and `docs/CODEGRAPH.en.md` with `python -B -X utf8 development-tools/verify.py . codegraph`, inspect the generated diff, then run `python -B -X utf8 development-tools/verify.py . codegraph --check` alongside the relevant verification steps below. Keep layout, dependency, and cycle checks enabled when updating registrations.

## Required tests

Every module change adds the smallest applicable set:

- pure behavior and boundary tests
- invalid input and failure classification tests
- state-preservation tests after failure
- restart/replay tests for persistent behavior
- contract tests for every implementation of a protocol
- property or fuzz tests for parsers, codecs, and frame boundaries
- benchmark before and after for hot paths

Tests must assert observable invariants such as offset, committed bytes, snapshot identity, exception type, and worker state. A test that only asserts that a call returns is insufficient for a kernel module.

## Enforcement and review

| Requirement | Evidence |
| --- | --- |
| Allowed dependencies and source structure | `python -B -X utf8 development-tools/verify.py . codegraph --check` |
| Frozen public signatures and record fields | `python -B -X utf8 development-tools/verify.py . interface` |
| Error documentation and exception inheritance | Architecture tests and the code graph check |
| Canonical records, rollback, replay, and process recovery | The relevant regression tests followed by `python -B -X utf8 development-tools/verify.py .` |
| Correct responsibility, useful abstractions, and adequate failure coverage | Review the changed code and explain the design decision in the change record |

Automated checks enforce specific properties. They cannot establish that an arbitrary module is pure, that its business rules are correct, or that another AI agent followed every instruction. Keep the written contract and executable tests in sync so reviewers can check the intended behavior. Never update an API baseline or weaken a check merely to make a failing change pass.

The code graph CLI checks error documentation and the complete ordered tuple of direct bases for each public, top-level class whose name ends in `Error` in `blind_fate` and `sdk`. Duplicate names across these classes are rejected. Bases are compared as source expressions without resolving imports or computing the runtime method resolution order.

Error-code scanning covers Python files in `blind_fate` and `sdk/bridge/blind_fate_bridge`. It matches the simple name or final attribute of constructors listed in `ERROR_CONSTRUCTORS` and inspects their first positional argument. It extracts the first whitespace-delimited token from string literals, folded literal concatenations, and fixed prefixes of f-strings or concatenations. Only a no-argument `.rstrip()` wrapper is supported. Empty or wholly dynamic prefixes yield no code. Extracted tokens ending in `_` are checked as code families, which does not enumerate every possible suffix. Import aliases, symbol identity, dynamic bindings, keyword or unpacked arguments, and general expression evaluation are outside coverage. Matching by short name can include unrelated same-named calls, and unsupported expressions can be missed. Review these cases explicitly when changing error paths. Exception naming also uses syntactic base names without import resolution.

## External adapters and durable evolution

Adapters own source subscriptions, bounded queues, overload reporting, and shutdown. They assign stable source identities and ordered sequences, reconcile restart positions with committed history, and emit `Gap` for known continuity interruptions or detectable omissions, recording the known reason. Do not claim to detect unobservable upstream loss. Before submission, copy or encode external mutable inputs into immutable bytes satisfying the `Sample.content` contract. After admission, the decoder produces supported immutable domain values, which are validated before rule execution. Keep integration discovery and lifecycle outside the kernel.

When adapting asynchronous executors, define execution identity and attempt identity separately. Specify how duplicate, stale, and late reports are admitted. A process exit code alone must not replace the authoritative business state. For time-dependent rules, provide time as explicit input, state its precision and inclusive or exclusive boundaries, and test the exact boundary and the nearest representable values around it. `sampled_ms` is the caller-provided sampling time in milliseconds. Admission validates it according to the source kind and ordering rules. Preserve independent business time or finer precision in the application value when needed, and document its time basis. For aggregate decisions, define which members participate, which are excluded, and how exceptional or removed members affect the result.

These requirements draw on the [Airflow scheduler's executor report handling](https://github.com/apache/airflow/blob/54bd5d8cd9f6f477cc83445737614dec81c4323c/airflow-core/src/airflow/jobs/scheduler_job_runner.py#L874-L907), [retry time boundary tests](https://github.com/apache/airflow/blob/54bd5d8cd9f6f477cc83445737614dec81c4323c/airflow-core/tests/unit/models/test_taskinstance.py#L476-L520), and [run-state leaf selection](https://github.com/apache/airflow/blob/54bd5d8cd9f6f477cc83445737614dec81c4323c/airflow-core/src/airflow/models/dagrun.py#L955-L978). They impose no Airflow dependency or scheduling feature on the kernel.

External actions require an application-owned idempotency and recovery contract. Per-event processing can use `EventId`, while per-result processing can use `(config, offset)`. Include an action identifier or business key when necessary, and document key scope and retry behavior. A committed result does not establish exactly-once execution of an HTTP request, payment, or other external action. Scheduling, retries, leases, and cross-host ownership need independent contracts before implementation.

For persistence changes, document database layout, record encoding, checkpoint representation, and audit metadata compatibility separately, even when they currently share a format version. A future migration tool must read the source without modification, write a separate destination, replay and verify the full result, and retain the source on failure. No migration capability is implied by this requirement.

Per-record digests, multiple checkpoints, external anchors, and durable effect delivery remain design proposals until their compatibility, failure behavior, and measured value have been verified.

## Change record

Each non-trivial module change should leave a short note in the pull request or changelog with the old contract, new contract, migration behavior, and verification commands. AI agents must include this information in their final report even when no pull request is used.
