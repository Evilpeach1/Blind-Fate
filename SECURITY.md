# Security Policy

[Project overview](README.md) · [中文](SECURITY.zh-CN.md) · [Threat model](docs/design.en.md#threat-model-and-non-goals) · [Recovery](docs/design.en.md#checkpoints-and-replay)

## Scope

Security-sensitive surfaces include plugin isolation, worker IPC, record decoding, SQLite journals, replay, and resource limits.

Plugins are trusted local Python code. They may execute during activation in the calling process and retain the user's operating-system privileges. Worker processes contain crashes and support timeout recovery. They provide no operating-system sandbox. Run code from unknown publishers under a separate account or external sandbox.

The parent-to-worker connection uses Python object serialization and must remain private to the owning processes. Never expose it as a network or cross-user endpoint. Worker result bytes are validated before commit. Journal digests detect accidental changes and provide no authenticity guarantee against a writer that can replace both history and digests.

Timeout recovery depends on the operating system successfully terminating the worker and closing its pipe endpoints. The transport uses blocking sends and receives. If termination fails while a worker keeps its endpoint open, an in-flight call can remain blocked beyond its deadline. A deadline is therefore not a bounded-return guarantee under operating-system termination failure. Deployments requiring that guarantee need an external supervisor capable of reclaiming the entire host process.

## Progress and diagnostic files

Protect progress databases and their backups as application data. They can contain decoded values and state needed for replay. Development logs are diagnostic files and cannot restore progress. Use synthetic inputs in reports and remove identifying information before sharing diagnostics.

## Reporting

Do not publish exploit details before a fix is available. Report the affected version, a minimal reproduction, expected behavior, actual behavior, and whether data integrity or process isolation is affected through a private GitHub security advisory.

## Design requirements

- Decode only registered canonical records.
- Check transport sizes before decoding where framing permits, validate decoded domain values before rule execution and candidate transitions before commit, and stop retaining batch replies when their aggregate result limit is reached.
- Treat worker output as untrusted input.
- Preserve the last committed checkpoint after worker or storage failure.
- Never log secrets or raw application records in diagnostic errors.
