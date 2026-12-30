# Release procedure

[Home](../../README.md) · [中文](RELEASING.zh-CN.md) · [Compatibility](../../docs/compatibility.en.md) · [Change log](../../CHANGELOG.md) · [Release rules](../../docs/design.en.md#versioning-and-release-rules) · [Verification](../README.en.md)

Run commands from a clean repository root. Record the commit containing the four distributions, development-tools directory, tests, and API snapshots. Verify and build that same commit.

## Release scope and versions

The kernel checkout contains four formal distributions with independent versions. Check their `pyproject.toml` files against the kernel file `docs/compatibility.md` before preparing a release.

The release display name is **Blind Fate 0.4.6 · V2 · P1**. The install specifier is `blind-fate==0.4.6` and the Git tag is `v0.4.6`. V2 denotes the current module SDK generation. P1 summarizes the plugin interfaces. List each affected capability, its current generation, and the generations actually supported in the release notes.

Only changed distributions receive a version bump. This release changes `blind-fate` to 0.4.6 and `blind-fate-bridge` to 2.1.2. Bridge accepts an optional assembly logger and requires `blind-fate>=0.4.6,<0.5` for the typed contract rejection. Keep Bridge 2.1.1 with older runtimes. Restart workers with their host when switching versions. Check all four combinations in `tests.test_modes`, verify that healthy traffic adds no development records, and reopen an older SQLite copy in both directions before tagging.

Computational plugins and modules declare a range for the SDK generation they use, such as `blind-fate-sdk>=2,<3`. Contract and event plugins declare a range for their hooks generation, such as `blind-fate-hooks>=1.1,<2`. Providers with both capabilities declare both ranges. Storage extensions using the public Runtime and Store APIs declare the compatible `blind-fate` range for those APIs. Each provider keeps its own distribution version.

Build and validate all four distributions together to check their compatibility. Upload only the selected distributions with unpublished versions.

`development-tools/fixtures/report` (`blind-fate-report`) is a local installation fixture and must never be published. Exclude all compatibility fixtures and simulated upgrade packages from release artifacts.

## Prepare and verify the candidate

1. Update each changed package's version in its `pyproject.toml` and the corresponding package's `__init__.py` (`__version__`). Update the changelog, kernel file `docs/compatibility.md` and any affected dependency constraints. Confirm the display name, install version, Git tag, and each interface generation separately. Verify the SQLite format, any optional indexes, and the external PostgreSQL format independently. When intentionally changing dependency ranges, synchronize the `PROJECTS` baseline in `development-tools/tools/sdkgraph.py` with the reviewed declarations. Review public API snapshots. Change a snapshot only for a deliberate, documented contract change with compatibility tests. Check package ownership and the rules in the kernel file `docs/design.md`.
2. Confirm that all four projects declare `license = "MIT"` and `license-files = ["LICENSE"]`. Each project's `LICENSE` must contain the complete root license text with identical bytes.
3. Use CPython 3.11 through 3.15 and a development environment outside the checkout. Install verification and release tools there. `build` and `twine` are development/release tools and do not belong in any package's runtime dependencies.

   ```powershell
   python -m pip install -r development-tools/requirements-dev.txt
   python -m pip install build twine
   ```

4. Finalize the candidate in version control and confirm a clean working tree with `git status --short`. Run the full gate from the repository root and require the supported CI matrix to pass for that exact commit.

   ```powershell
   python -B -X utf8 development-tools/verify.py .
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

   For a partial release, also repeat these installations with the previously published companion versions. Use the exact published installation files when available. For a GitHub release with source-only companions, build from their published tags and record the source revisions and the checks as source-based. Keep all companion files outside the upload directories. Record the filenames and SHA-256 checksums used in each test.

3. Run `python -m pip check`, isolated import checks for core, SDK, and hooks, and the complete bridge combination. Use synthetic temporary data to record the installed versions and the results of startup, replay, append, and rollback for each tested combination. Check both cold verification and matching-checkpoint startup for `FastVerifiedJournal`. Check that diagnostic modes start without reading their output. Keep the report example local when it is needed as a plugin fixture. List external plugin combinations only after their own installation and recovery checks pass.
4. Confirm that only approved files for the intended package versions remain in the artifact directories. Record their exact filenames and SHA-256 checksums. Recheck that tracked source is unchanged from the verified commit. Any rebuild produces a new artifact set that needs approval again.

## Tag and publish the approved subset

Create annotated tags that identify the verified commit and the package/version being released. A core tag can use `v0.4.6`. Use unambiguous package-qualified tags for independently released SDK, hooks, or bridge versions, and record the mapping in the release notes.

Publish only after tags, source metadata, final artifact metadata, and the release notes agree. Prefer trusted publishing over long-lived tokens. Upload the exact approved wheel and sdist paths for each selected distribution. When companion releases are needed, publish dependencies before bridge. Attach the approved artifacts and checksums to the release page.

Never upload a wildcard covering all four directories without first restricting it to the approved, unpublished package versions. Never publish from a dirty working tree. Never reuse a published version, even if its files were deleted from the index. Do not use `--skip-existing` to conceal a version conflict. If an upload partially succeeds, inspect the index before retrying and never replace an existing file. If uploaded content needs correction, increment the affected package's version and repeat verification and artifact approval.

Finally, download the published files from their release channel, verify their checksums, and repeat the isolated installation and minimal Runtime/replay/recovery checks. For unchanged companion packages with published files, use their recorded published-artifact checksums. For a GitHub-only release, verify the attached files and document any companions installed from source. Record the release outcome and whether an index publication exists.
