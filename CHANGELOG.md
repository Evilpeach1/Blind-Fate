# Changelog

## Blind Fate 0.4.6 · V2 · P1 and Bridge 2.1.2

- Select run or debug mode and save progress independently for each `RecordingRuntime`. Both logs default to off. A temporary session no longer constructs a store or accumulates encoded rows for storage. It retains the validated in-memory snapshot for worker replacement.
- Use `logs/progress/<source digest>.sqlite3` for managed progress and `logs/development/blind-fate.log` for bounded, asynchronous development logging. Existing `Runtime` paths, Store protocols, SDK, hooks and SQLite format 2 remain unchanged. No files move on upgrade or rollback.
- **Privacy change.** Debug output has no per-result records or business fields. It reports lifecycle and coordination failures only. Handlers run asynchronously. Inspect `diagnostic_error` and `diagnostic_dropped` after close. Callers that need confirmed results can read their saved history. The previous `errors` option still restricts output to errors.
- Bridge 2.1.2 requires runtime 0.4.6 and accepts an optional logger during `connect`. It raises `ContractError` for a failed contract check. The high bit of the internal response length identifies this exception in debug mode without modifying stored results. Restart the host and workers together. Only names selected from installed registration metadata identify the decoder and rules. Log files never supply recovery inputs.
- Append checkpoints using already validated bytes. Normal appends no longer query prior log rows. Use `python -B -X utf8 development-tools/verify.py .` for the complete checks.
- Check the stored prefix with its original seal before changing replay revisions. Include the selected contract provider, entry point and validator in the replay identity. Keep the original database identity. Validate historical values before rules can classify business rejections, including previews.
- Reject empty storage batches and incomplete sequence-gap acknowledgments before committing. Count synchronous reporting errors through `DevelopmentLog.handle_error` without changing cleanup or the caller's exception.
- Keep verification, tests, API snapshots and installation fixtures in `development-tools/` alongside the tested revision. CI needs one checkout. The runner also supports version 1 downstream project manifests, native commands and optional JSON Lines checks. No runtime or stored data migration is needed.

## Blind Fate 0.4.5 · V2 · P1

See the [compatibility table](docs/compatibility.md) for package versions, interface generations, and tested combinations.

- Add `FastVerifiedJournal` for trusted SQLite storage. Startup checks the last committed result and matching replay checkpoint without scanning the verified prefix. The fast checkpoint advances in the same transaction as the results and snapshot. Existing opening and complete verification paths remain available.
- Add `RecordingRuntime` with `debug`, `errors`, and `off` modes. Debug appends all confirmed results and faults to a separate diagnostic output, errors records faults only, and off writes no diagnostics. All three modes start fresh without replay. The existing `Runtime` continues to use its replayable journal.
- Keep the SDK, hooks, and bridge versions and dependency ranges unchanged for this kernel-only release.
- Resolve Windows temporary paths before creating verification environments so path alias warnings do not invalidate successful installation checks.

## blind-fate 0.4.4

### Package versions in that checkout

- `blind-fate` 0.4.4 shares synchronous signature validation between sessions and the bridge. The SQLite format remains 2.
- `blind-fate-sdk` 2.0.1 and `blind-fate-hooks` 1.1.1 extend interpreter metadata without changing module generations.
- `blind-fate-bridge` 2.1.1 requires `blind-fate>=0.4.4,<0.5` for the shared validator. Metadata queries still run without loading the kernel.

### Changes

- Support CPython 3.11 through 3.15 across the release packages and example, including metadata, tooling and CI. Replace Python 3.12-only type-alias syntax without changing interfaces or persisted data.
- Check journal replay, append and downgrade across Python minor versions against canonical history, events and snapshots.
- Run strict type checks against the active Python minor version, including the annotation APIs added in Python 3.14. Keep assertions enabled in verification subprocesses and check the complete package upgrade and rollback result.
- Record existing generic parameter order and method binding in API snapshots. Compare nested annotations across interpreters without rewriting literals or defaults.
- Bind plugin parameters and record constructors with deferred annotations on CPython 3.14 and later. Accept documented dataclass fields without storing their documentation.
- Check the signatures of decorated callbacks, event wrappers and record initializers before use. Reject Pluggy `specname` overrides on contract hooks and custom record equality in dynamically defined modules.
- Check the underlying callable of a partial and all record construction steps for synchronous execution. Report broken rule attributes at assembly before opening a journal.
- Keep a late parent exit from interrupting normal worker cleanup. A worker still blocked when its parent exits remains subject to termination.
- Run the plugin guide in minimal SDK and hooks environments and install the combined template. Check that its decoder and contract agree on the percentage range.
- Isolate installation checks from the host's Python and pip configuration. Exercise both installed console commands alongside the corresponding Python modules.
- Run regular and stress tests under separate time limits. Check exact discovery, test completion, coverage data and all mutation targets before accepting a run.
- Restore checkpoint cache state when an append transaction fails, including SQLite COMMIT failures, so retries and reopened journals agree.
- Send ready input batches to the worker in one request and validate each bounded reply before receiving the next. Preserve ordered results and all-or-nothing journal commits. Persisted formats and public signatures are unchanged.
- Monitor each worker execution independently of host validation through a private control pipe. Keep transport deadlines and reject over-deadline results before commit.
- Recheck queued completion without waiting when the execution monitor resumes across a deadline, avoiding a false timeout after an empty poll without extending the original budget.
- Cover worker exit during a batch, nonterminating rules during host validation, large pipe replies, and early result-limit rejection with recovery tests.
- Add storage contract and wire fuzz tests, AI module development guidance, and error catalog consistency checks.
- Test process exit during partial batch insertion and after commit, rollback failure, and execution-monitor shutdown races. Check error inheritance and bounded static error-code expressions in the architecture gate.
- Retain worker ownership after cleanup fails so an explicit close can retry reclamation. Make successful worker cleanup idempotent and track storage closure independently.
- Preserve the original commit exception and its cause when cleanup also fails. Append only the cleanup exception type and a close-retry hint using standard exception notes, without changing public signatures or persisted formats.
- Compare wheels rebuilt from all four release source archives with direct builds before exercising isolated installations.
- Include the complete MIT license in every release package and reject license drift in source archives, wheels, and distribution metadata.
- Reject ambiguous release metadata, inconsistent pure-Python wheel tags, and undeclared artifact members. Require actual test completion and reject damaged worker-coverage data even when a tool exits successfully.


## blind-fate 0.4.3

- Reject truncated or length-inconsistent runtime diagnostic frames before decoding.
- Add regression coverage for malformed worker responses.


## blind-fate 0.4.2

- Add `Runtime.stats().worker_replacements` and `last_replacement_error` for worker recovery monitoring without changing result or storage semantics.
- Add a copyable AI implementation prompt to the plugin guide.
- Clarify that `startup_ms` covers worker startup and rule replay, not Store I/O or digest verification.

## blind-fate 0.4.1

First source baseline for Python 3.12 and 3.13.

- Validate source identity, sequence and time before decoding. Reject other input types without consuming a position. Persist accepted sequence gaps, never recycle occupied positions, and refuse an exhausted offset before decoding.
- Check immutable values, strict scalar types, text encoding, note codes and shared state/event node budgets. Reject user-defined equality on persisted records. Preserve the last good state on decoder or rule failure and compare replayed values by exact type.
- Commit results and snapshots together in SQLite format 2. Verify input identity, admission decisions, predecessor and worker snapshot before committing. Reopen and verify history, retain deterministic result/event identifiers, and expose independent read-only access.
- Support batches of up to 32 inputs, explicit `Store`, `BatchStore`, `CheckpointStore` and `VerifiedStore` protocols, history paging, checkpoint verification and deadline-bound workers. A malformed replacement cannot displace a valid pending frame.
- Keep `Latest` as a single-slot, in-memory path for replaceable frames. Keep runtime writes synchronous, single-writer and durable with SQLite `delete` journaling and `EXTRA` synchronization by default.

## blind-fate-sdk 2.0.0

- Provide dependency-free v2 decoder, rule and value contracts for separately installed modules. Keep pluggy, runtime and bridge imports out of the SDK.

## blind-fate-hooks 1.1.0

- Specify one contract per schema and an independent reader for committed results. Declare the supported Pluggy range as `>=1.6,<2`.

## blind-fate-bridge 2.1.0

- Discover entry points without importing providers. Reject missing or ambiguous modules, invalid signatures, ordering flags on state-path contracts and non-importable implementations before opening storage.
- Keep package upgrades separate from data identity. Validate strict boolean contract results and registered records. Run explicitly selected event readers outside the writer and report their failed offset without changing committed data.

## Verification

- Freeze six public surfaces and check package versions, dependency direction, separate line and branch coverage, mutation detection, installation, removal and replay. CI covers CPython 3.11 through 3.15 with Pluggy 1.6 and 1.7 on Windows and Ubuntu.
