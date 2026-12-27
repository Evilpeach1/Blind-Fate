# Contributing

Blind Fate is maintained for people and AI agents. Small, reviewable changes are preferred over broad rewrites.

## Workflow

1. Read `AGENTS.md` and the relevant design documents.
2. Write a short change statement and identify the invariant under test.
3. Make the smallest coherent design change. Keep unrelated cleanup separate. When adding modules, follow the [module registration steps](docs/module-development.md#registering-a-module).
4. Add a regression test before or with the implementation.
5. Run the relevant test slice, then `python -B -X utf8 -m tools.verify`.
6. Re-read every changed file and inspect `git diff --check`.

## Review checklist

- Is the dependency direction still valid?
- Is the failure mode explicit and stable?
- Can a new agent discover the rule from repository files?
- Does a restart, replay, crash, or partial write preserve the invariant?
- Did the change add unnecessary nesting, mutable global state, or a new dependency?
- Are public API snapshots, design docs, and changelog entries synchronized?

## Tests

Use `python -B -X utf8 -m unittest discover -s tests -t .` for the core suite. If `pytest` is installed, `python -B -X utf8 -m pytest -q` is also supported and is scoped to `tests/`. Use `python -B -X utf8 -m tools.verify` for the release gate. A passing test suite does not replace replay, storage, and protocol review.
