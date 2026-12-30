# Blind Fate 0.4.6 · V2 · P1

[Home](../README.md) · [中文](compatibility.md) · [Interface generations](#interface-generations-and-capabilities) · [Data formats](#data-formats) · [Tested plugins](#tested-combinations-for-independent-plugins) · [Changelog](../CHANGELOG.md)

The installation version is `blind-fate==0.4.6` and the Git tag is [`v0.4.6`](https://github.com/Evilpeach1/Blind-Fate/releases/tag/v0.4.6). The labels `V2` and `P1` describe interface generations. Omit them from package names, dependency constraints and tags.

## Distributions

| Distribution | Source version | Direct dependencies |
| --- | --- | --- |
| blind-fate | 0.4.6 | None |
| blind-fate-sdk | 2.0.1 | None |
| blind-fate-hooks | 1.1.1 | pluggy>=1.6,<2 |
| blind-fate-bridge | 2.1.2 | blind-fate-sdk>=2,<3, blind-fate-hooks>=1.1,<2, blind-fate>=0.4.6,<0.5, pluggy>=1.6,<2 |

All four packages declare support for CPython 3.11 through 3.15. The built-in SQLite journal and Reader require SQLite 3.37.0 or later. Record the declared support range separately from the actual acceptance results. Before publishing, verify the artifacts against the [release checklist](../development-tools/docs/RELEASING.md) from the same commit.

Version 0.4.6 lets each data source choose independently whether to save progress and whether to log development diagnostics. Existing calls to `Runtime(plugin, path)` and the storage interfaces stay unchanged. Existing `RecordingRuntime` calls still keep progress in memory by default. The development log now records lifecycle events and faults asynchronously and omits full results. Recovery neither requires nor accepts old diagnostic files. Reports that need individual results should explicitly read the saved progress journal.

Bridge 2.1.2 accepts an optional assembly logger in `connect`. It uses `ContractError`, introduced in runtime 0.4.6, to distinguish contract rejection from business rejection. Applications on 0.4.4 or 0.4.5 can keep Bridge 2.1.1. The internal debugging channel requires the same version in the parent and child processes. The journal format stays unchanged. See [run and debug modes](design.en.md#run-and-debug-modes).

The recovery fixes in Blind Fate 0.4.6 and Bridge 2.1.2 preserve storage identity, SQLite format 2, SDK v2 and the hook interfaces. The replay revision now includes the identities of the contract provider and the specific validator. Existing databases may need a full replay the first time the new Bridge opens them. Test both versions on consistent copies first. If recovery fails, preserve the original database and keep its indexes intact. If an earlier version incorrectly confirmed corrupt data, the upgrade alone cannot restore it. Compare the records with a trusted backup.

## Interface generations and capabilities

| Label | Interface | Contract |
| --- | --- | --- |
| V2 | Module SDK v2 | `blind_fate_sdk.v2`, `blind_fate.decoder.v2`, `blind_fate.rules.v2` |
| P1 | Runtime/Store v1 | `Runtime`, `Store`, `BatchStore`, `CheckpointStore`, `VerifiedStore`. Version 0.4.5 added the optional `RecordingRuntime` and `FastVerifiedJournal`. Existing signatures and storage protocols remain at v1. |
| P1 | Contract hook v1 | `blind_fate.contract.v1` |
| P1 | Event hook v1 | `blind_fate.events.v1` |

P1 is a collective label for the plugin interfaces. Determine compatibility from the capabilities and generations each plugin uses. Computation modules depend on the SDK, hook plugins depend on the hooks package, and extensions that call the runtime directly or implement storage declare their supported host package range.

For compatible fixes and optional additions, bump only the versions of the packages that change. If a calling convention must break, introduce a new generation for that interface and document the compatibility path and tests. Other interfaces keep their own generations.

### Current generation and actual support

Version 0.4.6 uses V2 for computation modules and loads only V2. A review of SDKs and computation entry points in this repository from `v0.4.1` through `v0.4.4` found no published V1 computation module contract. The v1 in the hook names belongs to the P1 plugin interfaces.

If V3 is introduced while V2 is still in use, first consider maintaining separate V2 and V3 entry points in Bridge. Verify assembly, historical replay and rollback with released V2 modules before claiming support for both generations. Package versions and display names alone cannot establish backward compatibility. When adding an adapter entry point for computation modules, retain the unchanged P1 storage and hook contracts.

## Data formats

| Data | Current format or identity |
| --- | --- |
| SQLite journals | Format 2. Starting with 0.4.5, the optional `fast_tip_v1` index speeds up startup. Existing tables, journal bytes and read interfaces stay unchanged. |
| PostgreSQL plugin journals | Format 6, managed by the plugin. |
| Application data | Module authors own the `schema` and semantic `revision`. Changing package versions does not automatically migrate old data. |

## Tested combinations for independent plugins

The plugin repositories report the following combinations tested on Windows. For other versions or operating systems, consult each plugin’s installation metadata and test records.

| Plugin display name | Install version | Tested dependencies | Environment and scope |
| --- | --- | --- | --- |
| blind-fate-compat 0.1.1 · P1 | 0.1.1 | SDK 2.0.0, 2.0.1 | Windows, CPython 3.12 and 3.13. Uses only the V2 SDK. With SDK 2.0.1 unchanged, a kernel upgrade does not require a plugin release. |
| blind-fate-store-postgresql 0.1.1 · P1 | 0.1.1 | Kernel 0.4.3, 0.4.4 | Windows, CPython 3.12 and 3.13, PostgreSQL 17. Uses Runtime/Store v1. Reopening, appending and rollback were tested on format 6. Requires `blind-fate>=0.4.3,<=0.4.4`. |

The PostgreSQL plugin has yet to declare support for 0.4.5 or 0.4.6. Verify installation, recovery, appends and rollback against the final kernel source before releasing an updated plugin dependency range.
