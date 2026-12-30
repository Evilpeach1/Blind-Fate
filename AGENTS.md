# AI Agent Development Contract

This file is the first instruction for any agent changing this repository.

## Development tools

Use the matching `development-tools/` in this checkout. Install `development-tools/requirements-dev.txt` in a Python environment outside the repository. Keep temporary output outside the checkout. Production packages must remain independent of development tools.

From the repository root run `python -B -X utf8 development-tools/verify.py .` for full verification. Append `context --query Session.accept` to locate a symbol, `quick` for static checks, `unittest tests.test_review` for review cases, `interface` for snapshots, `codegraph --check` for dependencies, `codegraph` to regenerate the index, `negative` for mutation tests, `bench` for measurements, or `compat_check` for isolated builds. From elsewhere use absolute paths to the runner and target. For downstream applications, modules and plugins see the [tool guide](development-tools/README.md). Inspect a project's commands before running them.

## Before editing

1. Read `README.md`, `docs/design.md`, `docs/plugins.md`, and `docs/CODEGRAPH.md`.
2. Run the smallest relevant test command and record the baseline.
3. State the behavior being changed, the invariant that must remain true, and the files in scope.
4. Inspect the dependency graph before introducing an import.

## Module boundaries

- `blind_fate` is the deterministic kernel. It must remain free of optional runtime, SDK, bridge, and application imports.
- `session.py` coordinates admission, decoding, and rule transitions. Do not add storage, IPC, discovery, or reporting there.
- `validation.py`, `values.py`, `admission.py`, and `transition.py` own pure domain checks and transitions.
- `blind_fate.runtime` owns process isolation, persistence, recovery, framing, and runtime diagnostics.
- `sdk`, `hooks`, and `bridge` are extension packages. Do not move their contracts into the kernel.
- `tools` may inspect or verify the repository. Production code must not import from `tools`.

SDK and hooks are independent contract packages and must not import kernel or runtime. Bridge may depend on SDK, hooks, runtime, and kernel. Runtime may depend on kernel. Kernel must not import these higher layers. Application hosts may use the public bridge, runtime, and kernel APIs. External computation and hook providers follow the dependency rules in [docs/plugins.md](docs/plugins.md). Module-specific import allowlists apply in addition to these package boundaries.

## Change rules

- Preserve deterministic replay, byte-canonical records, offset monotonicity, and atomic result/checkpoint commits.
- Treat public signatures, record field order, SQLite schema, IPC frame layout, and error codes as contracts.
- A contract change requires a version or migration decision, documentation, and compatibility tests. Update API snapshots only for intentional public API changes after reviewing compatibility.
- Prefer a new focused module or interface over expanding an orchestration module. Follow the [module registration steps](development-tools/docs/module-development.md#registering-a-module) when adding modules.
- Do not hide failures with broad exception handling or silently change old data.
- Do not add a dependency without documenting why the standard library and existing packages are insufficient.

## Verification matrix

- Domain or validation change: targeted tests, boundary tests, property tests, mutation tests, full verify.
- Runtime or IPC change: process exit/recovery tests, malformed frame tests, timeout tests, full verify.
- Journal or codec change: canonical encoding, corruption, rollback, replay, compatibility tests, full verify.
- Public API change: API snapshot, type check, import surface check, docs, full verify.
- Performance change: benchmark before and after, correctness tests, and no regression in durability or replay.
- Release change: build wheel and sdist, `twine check`, clean-environment install, and the checklist in `development-tools/docs/RELEASING.md`.

## Required final report

Report changed files, preserved invariants, commands run with results, known limitations, and whether the working tree was committed or pushed. Never claim perfection. State what remains unverified.
