# Changelog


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

- Freeze six public surfaces and check package versions, dependency direction, separate line and branch coverage, mutation detection, installation, removal and replay. Configure CI to exercise Python 3.12 and 3.13 with Pluggy 1.6 and 1.7 on Windows and Ubuntu.
