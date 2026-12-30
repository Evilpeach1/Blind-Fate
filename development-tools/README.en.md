# Blind Fate development tools

[Home](../README.md) · [中文](README.md) · [Kernel checks](#kernel-checks) · [Downstream projects](#downstream-projects)

Use `verify.py`, the tests, the six API snapshots and the installation fixtures from the same checkout. The four distributions run independently of these tools. Before changing the kernel, read [AGENTS.md](../AGENTS.md), the [module development standard](docs/module-development.md) and the [release checklist](docs/RELEASING.md). If you develop a separate application, plugin or module, go to [downstream projects](#downstream-projects).

## Kernel checks

Create and activate a Python 3.11–3.15 environment outside the repository. Run the following commands from the repository root. To run them elsewhere, replace both the script path and the target directory `.` with absolute paths.

```powershell
python -m pip install -r development-tools/requirements-dev.txt
python -m pip check
python -B -X utf8 development-tools/verify.py . context --query Session.accept
python -B -X utf8 development-tools/verify.py . quick
python -B -X utf8 development-tools/verify.py . unittest tests.test_review
python -B -X utf8 development-tools/verify.py .
```

Use `context --query` to locate a symbol. It returns up to 12 matches. Read the relevant files at the indicated lines to avoid pasting the entire dependency graph into a conversation. After making changes, run the targeted tests first and then the full checks in the [verification matrix](../AGENTS.md#verification-matrix). For static checks alone, use `quick`.

| Arguments after the target directory | Behavior in the kernel repository |
| --- | --- |
| `context` | Show entry points, layers, common commands and documentation paths. |
| `quick` | Check dependencies and public interfaces. Run Ruff lint and format checks, Pyflakes and mypy. Skip tests. |
| `codegraph --check` | Check the dependencies of the kernel, runtime, SDK, hooks and Bridge, as well as directories, error codes, CI and both the English and Chinese source indexes. |
| `codegraph --query Session.accept` | Locate a symbol by name. Use `--limit 5` to restrict the results. |
| `codegraph` | Regenerate the [English index](../docs/CODEGRAPH.en.md) and the [Chinese index](../docs/CODEGRAPH.md). When a module description changes, update both summaries in [development-tools/tools/graph_text.py](tools/graph_text.py). Run `codegraph --check` and review both files before committing. |
| `interface` | Compare public signatures with `tools/api/`. Never rewrite the snapshots automatically. |
| `unittest tests.test_project` | Test only the downstream tools. Substitute a module, class or individual test method. Omit the name to discover all tests. |
| `negative` | Inject defects into temporary copies. Only an assertion failure counts as detection. |
| `bench` | Measure session operations, individual commits and batch commits. Use `--smoke` for a shorter run, or choose `--compare-ipc` or `--compare-startup`. |
| `compat_check` | Build and check all four packages. Test isolated installation, plugin installation and removal, upgrade and rollback. For multiple Python minor versions, append interpreter paths such as `--interpreters python3.11 python3.12`. |
| `verify` or no command | Run full verification, including regular tests, stress tests, coverage, process recovery, fault injection, a benchmark smoke test and installation compatibility. |

## Downstream projects

The runner uses the Python 3.11+ standard library. Projects can use any language. Keep the project’s own build, test and release processes and choose an existing directory as the target. **Run commands only for trusted projects and review the commands first.** They execute with the current user’s permissions. `context` and `context --query` only read files.

For example, from the kernel repository root, connect an existing Rust module to its native tests. Downstream mode requires only the project’s toolchain. You can skip the kernel’s development dependencies.

```powershell
python -B -X utf8 development-tools/verify.py ../meter init --kind module --language Rust --test cargo test --locked
python -B -X utf8 development-tools/verify.py ../meter context
python -B -X utf8 development-tools/verify.py ../meter context --query decode
python -B -X utf8 development-tools/verify.py ../meter quick
python -B -X utf8 development-tools/verify.py ../meter verify
```

`init` creates only `blind-fate.tools.json` in the target directory and refuses to overwrite an existing file. Set `--kind` to `app`, `plugin` or `module`. The `--language` value is descriptive. Put `--test` or `--adapter` last. All remaining arguments become the command array unchanged. A Go application can use `--kind app --language Go --test go test ./...`. Quote each argument containing spaces separately.

### Project configuration

This minimal configuration works for an application that already uses the Node.js test runner.

```json
{
  "version": 1,
  "kind": "app",
  "language": "JavaScript",
  "commands": {"unittest": ["node", "--test"]}
}
```

- `components` maps project-relative paths to lists of direct dependency paths. For example, `{"src/app":["src/core"],"src/core":[]}`. The default is the current directory. Initialization prefers `src` when it exists. The tool checks paths, missing dependencies and cycles. To check actual imports in the project’s language, configure `commands.codegraph`.
- `context --query term` and `codegraph --query term` search the declared paths for text. Results contain up to 12 lines with excerpts of at most 140 characters each. Directory searches skip hidden entries, common build and dependency directories, files over 1 MiB and non-UTF-8 text. Narrow `components` to reduce the scan.
- `contracts` lists the files to freeze, for example `["api/event.proto","api/schema.json"]`. Run `interface --snapshot` once to create `blind-fate.api.json`, review it and add it to version control with the files. Subsequent `interface` runs check the file set and SHA-256 digests, including changes to line endings. For deliberate changes, review compatibility first and keep the old baseline. New snapshots cannot overwrite existing files.
- `commands` supports six native checks, `codegraph`, `interface`, `unittest`, `negative`, `compat_check` and `bench`. Each value is an argument array. The working directory is the target project root. `"{python}"` denotes the interpreter running the tools. The runner never concatenates arguments into a shell command. Exit code 0 means the native command succeeded. The project is responsible for what it actually tests.
- `timeout` sets the time limit per invocation in seconds. The default is 120, with an allowed range of 1 to 3600. By default, the runner reports status, elapsed time or the last 1500 bytes of failure output. Add `--verbose` to see native command output or the adapter’s standard error.
- In downstream projects, `quick` runs the configured dependency, interface and unit checks. `verify` runs all configured stages, stops on an error and returns a nonzero status on failure. Both require native unit tests or positive cases. The runner lists unconfigured stages. Explicitly requesting an unconfigured check fails. Downstream checks alone cannot establish that the kernel passed verification.

### Test different languages with the same inputs

If you already have an executable, `init --kind plugin --language JavaScript --adapter node src/adapter.cjs` generates two starter cases. The adapter reads UTF-8 JSON one line at a time from standard input, writes one JSON value per line to standard output and sends diagnostics to standard error. Save this example in the target project as `src/adapter.cjs` for a trial run. Replace the conditional with a call to your module when integrating it.

```javascript
const readline = require("node:readline");
readline.createInterface({input: process.stdin}).on("line", line => {
    const {value} = JSON.parse(line);
    const out = Number.isInteger(value) ? {value, status: "accepted"} : {status: "rejected"};
    console.log(JSON.stringify(out));
});
```

`adapter` is a command array. `cases` holds test cases in input order, each with a unique `name`, an `input`, an `expect` value and optionally `"negative": true`. Replace the generated samples with your own acceptance criteria. You can configure both native commands and an adapter. Both must pass.

| Command | Adapter checks |
| --- | --- |
| `unittest` | Send the positive cases in order and compare the outputs with the expected values. |
| `negative` | Send negative cases separately and verify the expected rejections. A crash, a nonzero exit or a missing line fails the check. |
| `compat_check` | Run every case in each of two new processes and compare each line with the frozen expectations. Add `"reference": ["./previous-adapter"]` to check an earlier version or an implementation in another language against the same expectations. |
| `bench` | Run the batch five times in new processes, verify the outputs and report the median time for the full batch, including startup. |

Each adapter invocation can write up to 8 MiB to standard output. Object key order does not affect comparisons. Duplicate keys, non-finite numbers, line count changes and type changes fail the check. Agree on string representations when large integers or decimals require exact precision. Each stage starts independently, so cases should run independently. For stateful workflows, submit the complete input sequence as one case.

These black-box checks run during development. They leave the [Blind Fate plugin interfaces](../docs/plugins.en.md), journal encoding and process communication protocol unchanged. Components written in other languages still need an adapter to integrate with the existing host. Supply native project commands for actual plugin installation and removal, cross-version journals or local mutation tests.
