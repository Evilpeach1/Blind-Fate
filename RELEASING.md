# Release procedure

## Release scope and versions

The repository contains four formal distributions with independent versions. The following versions describe the current checkout. Read each package's `pyproject.toml` when preparing a release.

| Distribution | Project directory | Current version | Artifact directory |
| --- | --- | --- | --- |
| blind-fate | `.` | 0.4.4 | `blind-fate/` |
| blind-fate-sdk | `sdk/` | 2.0.1 | `blind-fate-sdk/` |
| blind-fate-hooks | `sdk/hooks/` | 1.1.1 | `blind-fate-hooks/` |
| blind-fate-bridge | `sdk/bridge/` | 2.1.1 | `blind-fate-bridge/` |

Only changed packages receive a version bump. Build and validate all four packages together to check their compatibility. Upload only the packages selected for release whose versions have never been published. An unchanged package may already have its current version on PyPI and must remain excluded from upload.

`examples/report` (`blind-fate-report`) is a local installation fixture and must never be published. Exclude all compatibility fixtures and simulated upgrade packages from release artifacts.

## Prepare and verify the candidate

1. Update each changed package's version in its `pyproject.toml` and the corresponding package's `__init__.py` (`__version__`). Update its changelog, the version table above, the [design compatibility table](docs/design.md), and affected dependency constraints. When intentionally changing dependency ranges, synchronize the `PROJECTS` baseline in `tools/sdkgraph.py` with the reviewed declarations. Review public API snapshots. Change a snapshot only for a deliberate, documented contract change with compatibility tests. Check package ownership and the [version and release rules](docs/design.md#版本与发布规则).
2. Confirm that all four projects declare `license = "MIT"` and `license-files = ["LICENSE"]`. Each project's `LICENSE` must contain the complete root license text with identical bytes.
3. Use CPython 3.11 through 3.15 and a development environment outside the checkout. Install verification and release tools there. `build` and `twine` are development/release tools and do not belong in any package's runtime dependencies.

   ```powershell
   python -m pip install -r requirements-dev.txt
   python -m pip install build twine
   ```

4. Finalize the candidate in version control and confirm a clean working tree with `git status --short`. Run the full gate from the repository root and require the supported CI matrix to pass for that exact commit.

   ```powershell
   python -B -X utf8 -m tools.verify
   ```

Stop on any failed command. In PowerShell, check native command exit codes with `$LASTEXITCODE` before continuing. A source or metadata change after verification requires a new verification run.

### Checks already performed by compatibility verification

`tools.verify` includes `tools.compat_check`. Compatibility verification uses temporary directories and installed build dependencies offline. It builds an sdist for each formal package, builds wheels from copied source and from those sdists, and compares their complete uncompressed member contents. ZIP timestamps, compression details, and RECORD row order do not affect that comparison.

It also checks the following artifact properties against the source declarations.

- Every declared license file exists, is nonempty, and has matching bytes in the sdist and both wheels. The sdist's top-level `PKG-INFO` and each wheel's `METADATA` match the package name, version, license expression, license-file declarations, Python requirement, and dependency declarations.
- Wheel Python files and `py.typed` match each explicitly declared package's direct source files. Undeclared subpackages are not automatically included in the expected set. Comparing both wheels alone cannot conceal a shared omission.
- The `WHEEL` metadata is version 1.0, declares purelib and exactly the filename-matching `py3-none-any` tag, and has no build tag. Wheel members are restricted to the declared Python modules, typing markers, license files, and recognized distribution metadata. Add future package resources only with explicit source inventory and byte-comparison tests.
- Wheel entry-point group, name, and target mappings match the declared scripts, GUI scripts, and entry points.
- Wheel RECORD covers every required file exactly once with correct hashes and sizes. RECORD's own hash and size are empty. Standard signature-file exceptions are supported.

Metadata normalization is limited to this repository's declarations. The checker accepts Core Metadata 2.4 and is not a general requirement parser. Compatibility verification also runs isolated installation, plugin installation/removal, replay, and simulated same-generation upgrade/rollback checks. The simulated upgrade does not certify compatibility with an actual unpublished release.

These checks apply to temporary compatibility artifacts. They do not inspect arbitrary output directories created later, and they do not replace `twine check` or validation of the final upload files.

## Build four separate artifact sets

After verification passes, build from a fresh clean checkout of the exact verified commit, using the external release environment. This avoids reusing build directories, egg-info, or other verification leftovers. A root-only `python -m build` covers only `blind-fate`.

Run the following PowerShell commands from that fresh checkout's root. Choose a new artifact directory outside the checkout for each attempt. The commands refuse to reuse an existing directory.

```powershell
$ReleaseArtifacts = Join-Path (Split-Path (Get-Location).Path -Parent) 'blind-fate-release-candidate'
if (Test-Path -LiteralPath $ReleaseArtifacts) {
    throw 'Choose a new, empty release artifact directory.'
}
New-Item -ItemType Directory -Path $ReleaseArtifacts | Out-Null

python -m build --outdir "$ReleaseArtifacts/blind-fate" .
python -m build --outdir "$ReleaseArtifacts/blind-fate-sdk" ./sdk
python -m build --outdir "$ReleaseArtifacts/blind-fate-hooks" ./sdk/hooks
python -m build --outdir "$ReleaseArtifacts/blind-fate-bridge" ./sdk/bridge
```

The default `build` command builds an sdist and then builds its wheel from that sdist. Each directory must contain exactly the expected wheel and sdist for that distribution and its own version. Keep source-built comparison wheels and all fixtures outside these upload directories. Record Python and build-tool versions with the build results. Default isolated builds may install build requirements, so use an approved package source or prepared local wheelhouse when network access is restricted.

## Validate the final files

Run Twine against all four independent artifact directories, checking each exit code.

```powershell
python -m twine check --strict "$ReleaseArtifacts/blind-fate/*"
python -m twine check --strict "$ReleaseArtifacts/blind-fate-sdk/*"
python -m twine check --strict "$ReleaseArtifacts/blind-fate-hooks/*"
python -m twine check --strict "$ReleaseArtifacts/blind-fate-bridge/*"
```

Before approving these exact files for upload, complete the following checks and retain the results.

1. Inspect both archive formats. The sdist must contain the project's complete `LICENSE`, and the wheel must contain it under its `.dist-info/licenses/` directory, byte-identical to source. Check `PKG-INFO` and `METADATA` for the expected name, independent version, `License-Expression`, `License-File`, `Requires-Python`, and `Requires-Dist`. Apply the source-file, entry-point, and RECORD checks described above to the final wheels as well. Twine success alone does not establish these properties.
2. Install the final wheels and, separately, the final sdists in fresh environments outside the checkout, on each supported Python version. Select the exact artifact paths explicitly. For sdist installation, disable pip's wheel cache with `--no-cache-dir` so a cached wheel cannot substitute for a fresh build. Supply the intended companion artifacts and approved dependency versions explicitly so an index cannot silently substitute another Blind Fate release.

   For a partial release, also repeat these installations using the selected release candidates together with the actual already-published artifacts for unchanged companion packages. Keep those published artifacts outside the upload directories, select their exact paths, and record their versions, filenames, source URLs, and SHA-256 checksums separately. Locally rebuilt unchanged packages cannot substitute for this combination check. Complete the checks in the next step for both combinations before uploading any package.

3. Run `python -m pip check`, isolated import checks for core, SDK, and hooks, and the complete bridge combination. Exercise a minimal Runtime, deterministic replay, and recovery against synthetic temporary data. Keep the report example local when it is needed as a plugin fixture.
4. Confirm that only approved files for the intended package versions remain in the artifact directories. Record their exact filenames and SHA-256 checksums. Recheck that tracked source is unchanged from the verified commit. Any rebuild produces a new artifact set that needs approval again.

## Tag and publish the approved subset

Create annotated tags that identify the verified commit and the package/version being released. A core tag can use `v0.4.4`. Use unambiguous package-qualified tags for independently released SDK, hooks, or bridge versions, and record the mapping in the release notes.

Publish only after tags, source metadata, final artifact metadata, and the release notes agree. Prefer trusted publishing over long-lived tokens. Upload the exact approved wheel and sdist paths for each selected distribution. When companion releases are needed, publish dependencies before bridge. Attach the approved artifacts and checksums to the release page.

Never upload a wildcard covering all four directories without first restricting it to the approved, unpublished package versions. Never publish from a dirty working tree. Never reuse a published version, even if its files were deleted from the index. Do not use `--skip-existing` to conceal a version conflict. If an upload partially succeeds, inspect the index before retrying and never replace an existing file. If uploaded content needs correction, increment the affected package's version and repeat verification and artifact approval.

Finally, install the released versions from the public index in fresh environments, confirm the resolved package versions and dependency compatibility, and repeat the import and minimal Runtime/replay/recovery checks. Compare the downloaded files for packages uploaded in this release with the corresponding approved upload-file checksums. For unchanged companion packages, compare the exact downloaded files with their separately recorded published-artifact checksums. A local rebuild of an unchanged version may have different archive bytes and is not the checksum reference for an existing index file. Record the release outcome.
