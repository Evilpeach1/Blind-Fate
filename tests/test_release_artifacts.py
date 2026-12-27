"""Release artifact checks using synthetic source files and small ZIP archives."""

import base64
import csv
import hashlib
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from tools import compat_check


class ReleaseArtifacts(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.source = Path(folder.name)
        self.path = self.source / "demo_pkg-1.0-py3-none-any.whl"
        self.info = "demo_pkg-1.0.dist-info"
        self.record = f"{self.info}/RECORD"
        self.files = {
            "demo_pkg/__init__.py": b"",
            "demo_pkg/logic.py": b"value = 1\n",
            "demo_pkg/inner/__init__.py": b"",
            "demo_pkg/inner/logic.py": b"value = 2\n",
            "demo_pkg/inner/py.typed": b"",
            "demo_pkg/py.typed": b"",
        }
        for name, content in self.files.items():
            target = self.source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        (self.source / "demo_pkg/ignored.txt").write_text("fixture", "utf8")
        self.licenses = {"LICENSE": b"Synthetic license text\n"}
        self.project = {
            "name": "demo-pkg",
            "version": "1.0",
            "license": "MIT",
            "requires-python": ">=3.12,<3.14",
            "dependencies": [
                "dep_name>=1.0,<2",
                'Other-Pkg[extra_two,extra-one]>=2; python_version < "3.13"',
            ],
            "scripts": {"DemoTool": "demo_pkg.logic:main"},
            "gui-scripts": {"DemoGui": "demo_pkg.logic:gui"},
            "entry-points": {"demo.plugins": {"UpperCase": "demo_pkg.logic:plugin"}},
        }
        self.config = {
            "project": self.project,
            "tool": {"setuptools": {"packages": ["demo_pkg", "demo_pkg.inner"]}},
        }
        self.metadata = (
            "Metadata-Version: 2.4\nName: demo-pkg\nVersion: 1.0\n"
            "License-Expression: MIT\nLicense-File: LICENSE\n"
            "Requires-Python: <3.14, >=3.12\n"
            "Requires-Dist: dep-name (<2, >=1.0)\n"
            "Requires-Dist: other_pkg[extra-one,extra-two] (>=2); python_version < '3.13'\n\n"
        )
        self.entries = (
            "[console_scripts]\nDemoTool = demo_pkg.logic : main\n"
            "[gui_scripts]\nDemoGui = demo_pkg.logic:gui\n"
            "[demo.plugins]\nUpperCase = demo_pkg.logic:plugin\n"
        )

    def members(self):
        return self.files | {
            f"{self.info}/METADATA": self.metadata.encode("utf8"),
            f"{self.info}/WHEEL": b"Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            f"{self.info}/licenses/LICENSE": self.licenses["LICENSE"],
            f"{self.info}/entry_points.txt": self.entries.encode("utf8"),
        }

    def records(self, members, algorithm="sha256"):
        rows = []
        for name, content in members.items():
            digest = hashlib.new(algorithm, content).digest()
            encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
            rows.append([name, f"{algorithm}={encoded}", str(len(content))])
        return [*rows, [self.record, "", ""]]

    def write_wheel(self, members=None, rows=None):
        members = self.members() if members is None else members
        rows = self.records(members) if rows is None else rows
        output = StringIO(newline="")
        csv.writer(output).writerows(rows)
        with ZipFile(self.path, "w") as archive:
            for name, content in members.items():
                archive.writestr(name, content)
            archive.writestr(self.record, output.getvalue().encode("utf8"))

    def check_wheel(self):
        return compat_check.wheel_contents(self.path, self.config, self.licenses, self.files)

    def test_valid_normalized_metadata_and_complete_sources(self):
        self.write_wheel()
        contents, records = self.check_wheel()
        self.assertNotIn(self.record, contents)
        self.assertEqual(len(records), len(contents) + 1)

    def test_metadata_singletons_cannot_be_missing_or_duplicated(self):
        original = self.metadata
        fields = {
            "Metadata-Version": "2.4",
            "Name": "demo-pkg",
            "Version": "1.0",
            "License-Expression": "MIT",
            "Requires-Python": "<3.14, >=3.12",
        }
        for field, value in fields.items():
            line = f"{field}: {value}\n"
            for replacement in ("", line + line, line + f"{field}: conflicting\n"):
                with self.subTest(field=field, replacement=replacement), self.assertRaises(AssertionError):
                    self.metadata = original.replace(line, replacement)
                    self.write_wheel()
                    self.check_wheel()

    def test_repository_descriptive_singletons_cannot_be_duplicated(self):
        original = self.metadata
        for field in (
            "Summary",
            "Description",
            "Description-Content-Type",
            "Keywords",
            "Home-page",
            "Download-URL",
            "Author",
            "Author-email",
            "Maintainer",
            "Maintainer-email",
            "License",
        ):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                self.metadata = original.replace(
                    "Metadata-Version:", f"{field}: one\n{field}: two\nMetadata-Version:"
                )
                self.write_wheel()
                self.check_wheel()

    def test_unsupported_metadata_versions_are_rejected(self):
        original = self.metadata
        for version in ("2.3", "2.5", "999.0", "invalid"):
            with self.subTest(version=version), self.assertRaisesRegex(AssertionError, "Metadata-Version"):
                self.metadata = original.replace("Metadata-Version: 2.4", f"Metadata-Version: {version}")
                self.write_wheel()
                self.check_wheel()

    def test_wheel_required_fields_cannot_be_missing_or_duplicated(self):
        original = self.members()
        key = f"{self.info}/WHEEL"
        for line in (b"Wheel-Version: 1.0\n", b"Root-Is-Purelib: true\n", b"Tag: py3-none-any\n"):
            for replacement in (b"", line + line):
                with self.subTest(line=line, replacement=replacement), self.assertRaises(AssertionError):
                    self.write_wheel(original | {key: original[key].replace(line, replacement)})
                    self.check_wheel()

    def test_wheel_values_and_tags_must_match_repository_build(self):
        original = self.members()
        key = f"{self.info}/WHEEL"
        cases = (
            (b"Wheel-Version: 1.0", b"Wheel-Version: 2.0"),
            (b"Wheel-Version: 1.0", b"Wheel-Version: invalid"),
            (b"Root-Is-Purelib: true", b"Root-Is-Purelib: false"),
            (b"Tag: py3-none-any", b"Tag: cp999-cp999-win32"),
            (b"Tag: py3-none-any", b"Tag: py3-none-any\nTag: cp312-none-any"),
            (b"Tag: py3-none-any", b"Tag: py3-none-any\nBuild: 1"),
            (b"Tag: py3-none-any", b"Tag: py3-none-any\nGenerator: one\nGenerator: two"),
        )
        for old, new in cases:
            with self.subTest(new=new), self.assertRaises(AssertionError):
                self.write_wheel(original | {key: original[key].replace(old, new)})
                self.check_wheel()

    def test_wheel_filename_must_match_identity_and_tag(self):
        for filename in (
            "other_pkg-1.0-py3-none-any.whl",
            "demo_pkg-2.0-py3-none-any.whl",
            "demo_pkg-1.0-cp312-none-any.whl",
            "demo_pkg-1.0-1-py3-none-any.whl",
        ):
            with self.subTest(filename=filename), self.assertRaises(AssertionError):
                self.path = self.source / filename
                self.write_wheel()
                self.check_wheel()

    def test_unexpected_non_python_members_are_rejected(self):
        for name in (
            "demo_pkg/extra.pyd",
            "demo_pkg/extra.so",
            "demo_pkg/config.json",
            "demo_pkg/__pycache__/logic.cpython-312.pyc",
            "demo_pkg-1.0.data/scripts/extra",
            "other_pkg-1.0.dist-info/METADATA",
            f"{self.info}/extra.bin",
            f"{self.info}/licenses/UNDECLARED",
            "../outside.txt",
        ):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(AssertionError, "unexpected wheel members"),
            ):
                self.write_wheel(self.members() | {name: b"synthetic fixture"})
                self.check_wheel()

    def test_setuptools_top_level_and_optional_generator_are_allowed(self):
        members = self.members()
        key = f"{self.info}/WHEEL"
        members[key] += b"Generator: setuptools (82.0.0)\n"
        members[f"{self.info}/top_level.txt"] = b"demo_pkg\n"
        self.write_wheel(members)
        self.check_wheel()

    def test_purelib_boolean_case_is_accepted(self):
        members = self.members()
        key = f"{self.info}/WHEEL"
        members[key] = members[key].replace(b"Root-Is-Purelib: true", b"Root-Is-Purelib: TRUE")
        self.write_wheel(members)
        self.check_wheel()

    def test_record_order_does_not_change_comparison(self):
        self.write_wheel()
        original = self.check_wheel()
        self.write_wheel(rows=list(reversed(self.records(self.members()))))
        self.assertEqual(self.check_wheel(), original)

    def test_sha512_record_is_supported(self):
        self.write_wheel(rows=self.records(self.members(), "sha512"))
        self.check_wheel()

    def test_record_requires_exactly_one_row_per_file(self):
        valid = self.records(self.members())
        cases = {
            "missing": valid[1:],
            "duplicate": valid + [valid[0]],
            "unknown": valid + [["absent.py", "sha256=invalid", "1"]],
            "short": [valid[0][:2], *valid[1:]],
            "long": [[*valid[0], "extra"], *valid[1:]],
        }
        for label, rows in cases.items():
            with self.subTest(case=label), self.assertRaises(AssertionError):
                self.write_wheel(rows=rows)
                self.check_wheel()

    def test_record_rejects_bad_hashes_sizes_and_self_fields(self):
        cases = (
            (0, 1, ""),
            (0, 1, "sha256=invalid"),
            (0, 1, self.records(self.members())[0][1] + "="),
            (0, 1, "unknown=invalid"),
            (0, 2, ""),
            (0, 2, "-1"),
            (0, 2, "not-a-size"),
            (0, 2, "1"),
            (-1, 1, "sha256=invalid"),
            (-1, 2, "0"),
        )
        for row, column, value in cases:
            with self.subTest(row=row, column=column, value=value), self.assertRaises(AssertionError):
                rows = self.records(self.members())
                rows[row][column] = value
                self.write_wheel(rows=rows)
                self.check_wheel()

    def test_weak_hash_algorithms_are_rejected(self):
        for algorithm in ("md5", "sha1", "sha224"):
            with self.subTest(algorithm=algorithm), self.assertRaises(AssertionError):
                self.write_wheel(rows=self.records(self.members(), algorithm))
                self.check_wheel()

    def test_record_detects_changed_bytes(self):
        members = self.members()
        rows = self.records(members)
        members[f"{self.info}/WHEEL"] += b"Generator: changed after RECORD generation\n"
        self.write_wheel(members, rows)
        with self.assertRaisesRegex(AssertionError, "hash"):
            self.check_wheel()

    def test_missing_or_changed_source_members_are_rejected(self):
        for name in self.files:
            for replacement in (None, b"changed"):
                with self.subTest(name=name, replacement=replacement), self.assertRaises(AssertionError):
                    members = self.members()
                    if replacement is None:
                        del members[name]
                    else:
                        members[name] = replacement
                    self.write_wheel(members)
                    self.check_wheel()

    def test_undeclared_python_member_is_rejected(self):
        self.write_wheel(self.members() | {"unrelated.py": b""})
        with self.assertRaisesRegex(AssertionError, "source"):
            self.check_wheel()

    def test_source_inventory_matches_explicit_packages_and_type_markers(self):
        self.assertEqual(compat_check.package_contents(self.source, self.config), self.files)
        config = deepcopy(self.config)
        config["tool"]["setuptools"]["packages"] = ["demo_pkg"]
        expected = {
            name: content for name, content in self.files.items() if not name.startswith("demo_pkg/inner/")
        }
        self.assertEqual(compat_check.package_contents(self.source, config), expected)

    def test_unlisted_subpackage_can_be_excluded_from_wheel(self):
        self.config["tool"]["setuptools"]["packages"] = ["demo_pkg"]
        expected = compat_check.package_contents(self.source, self.config)
        members = {
            name: content
            for name, content in self.members().items()
            if not name.startswith("demo_pkg/inner/")
        }
        self.write_wheel(members)
        compat_check.wheel_contents(self.path, self.config, self.licenses, expected)

    def test_unlisted_subpackage_is_not_allowed_in_wheel(self):
        self.config["tool"]["setuptools"]["packages"] = ["demo_pkg"]
        expected = compat_check.package_contents(self.source, self.config)
        self.write_wheel()
        with self.assertRaisesRegex(AssertionError, "source"):
            compat_check.wheel_contents(self.path, self.config, self.licenses, expected)

    def test_missing_source_package_is_rejected(self):
        self.config["tool"]["setuptools"]["packages"].append("missing")
        with self.assertRaises(AssertionError):
            compat_check.package_contents(self.source, self.config)

    def test_python_constraint_drift_is_rejected(self):
        original = self.metadata
        for value in ("", ">=3.11", ">=3.12,<3.14\nRequires-Python: >=3.12,<3.14"):
            with self.subTest(value=value), self.assertRaisesRegex(AssertionError, "Requires-Python"):
                self.metadata = original.replace("<3.14, >=3.12", value)
                self.write_wheel()
                self.check_wheel()

    def test_dependency_drift_duplicates_and_extra_dependencies_are_rejected(self):
        original = self.metadata
        for replacement in (
            "",
            "Requires-Dist: dep-name<3,>=1.0\n",
            "Requires-Dist: dep-name<2,>=1.0\nRequires-Dist: dep-name<2,>=1.0\n",
            "Requires-Dist: dep-name<2,>=1.0\nRequires-Dist: extra-dep>=1\n",
        ):
            with (
                self.subTest(replacement=replacement),
                self.assertRaisesRegex(AssertionError, "Requires-Dist"),
            ):
                self.metadata = original.replace("Requires-Dist: dep-name (<2, >=1.0)\n", replacement)
                self.write_wheel()
                self.check_wheel()

    def test_marker_variable_and_literal_are_distinguished(self):
        self.metadata = self.metadata.replace("python_version < '3.13'", "'python_version' < '3.13'")
        self.write_wheel()
        with self.assertRaisesRegex(AssertionError, "Requires-Dist"):
            self.check_wheel()

    def test_marker_folding_preserves_string_whitespace(self):
        self.project["dependencies"] = ['example>=1; os_name == "two words" and python_version < "3.13"']
        self.metadata = self.metadata.split("Requires-Dist:", 1)[0] + (
            "Requires-Dist: Example (>=1); os_name == 'two words' and\n python_version < '3.13'\n\n"
        )
        self.write_wheel()
        self.check_wheel()

    def test_dependency_extras_and_markers_cannot_disappear(self):
        original = self.metadata
        for old, new in (("[extra-one,extra-two]", "[extra-one]"), ("; python_version < '3.13'", "")):
            with self.subTest(old=old), self.assertRaisesRegex(AssertionError, "Requires-Dist"):
                self.metadata = original.replace(old, new)
                self.write_wheel()
                self.check_wheel()

    def test_entry_point_mapping_drift_is_rejected(self):
        original = self.entries
        for replacement in ("demo_pkg.logic:wrong", "demo_pkg.logic:main [extra]", "other:main"):
            with (
                self.subTest(replacement=replacement),
                self.assertRaisesRegex(AssertionError, "entry point"),
            ):
                self.entries = original.replace("demo_pkg.logic : main", replacement)
                self.write_wheel()
                self.check_wheel()

    def test_missing_extra_or_duplicate_entry_points_are_rejected(self):
        original = self.entries
        for value in (
            original.replace("DemoTool = demo_pkg.logic : main\n", ""),
            original + "Extra = demo_pkg.logic:main\n",
            original + "UpperCase = demo_pkg.logic:plugin\n",
            original.replace("UpperCase", "uppercase"),
        ):
            with self.subTest(value=value), self.assertRaisesRegex(AssertionError, "entry point"):
                self.entries = value
                self.write_wheel()
                self.check_wheel()

    def test_missing_entry_point_file_is_rejected(self):
        members = self.members()
        del members[f"{self.info}/entry_points.txt"]
        self.write_wheel(members)
        with self.assertRaises(AssertionError):
            self.check_wheel()

    def test_entry_point_extras_allow_name_and_order_normalization(self):
        self.project["scripts"]["DemoTool"] += " [extra_two, extra-one]"
        self.entries = self.entries.replace(
            "demo_pkg.logic : main", "demo_pkg.logic:main [extra-one,extra-two]"
        )
        self.write_wheel()
        self.check_wheel()

    def test_empty_dependencies_and_entry_points_are_supported(self):
        self.project["dependencies"] = []
        for key in ("scripts", "gui-scripts", "entry-points"):
            del self.project[key]
        self.metadata = self.metadata.split("Requires-Dist:", 1)[0] + "\n"
        members = self.members()
        del members[f"{self.info}/entry_points.txt"]
        self.write_wheel(members)
        self.check_wheel()

    def test_undeclared_entry_point_groups_are_rejected(self):
        self.project.pop("entry-points")
        self.write_wheel()
        with self.assertRaisesRegex(AssertionError, "entry point"):
            self.check_wheel()

    def test_entry_point_defaults_are_rejected(self):
        self.entries = "[DEFAULT]\nInjected = demo_pkg:main\n" + self.entries
        self.write_wheel()
        with self.assertRaisesRegex(AssertionError, "entry point"):
            self.check_wheel()

    def test_both_signature_formats_are_excluded_from_record(self):
        members = self.members()
        rows = self.records(members)
        members[f"{self.info}/RECORD.p7s"] = b"signature fixture"
        self.write_wheel(members, rows)
        self.check_wheel()
        self.write_wheel(members)
        with self.assertRaisesRegex(AssertionError, "RECORD"):
            self.check_wheel()

    def test_signature_files_and_directory_entries_do_not_require_record_rows(self):
        members = self.members()
        rows = self.records(members)
        members[f"{self.info}/RECORD.jws"] = b"signature fixture"
        members["demo_pkg/"] = b""
        self.write_wheel(members, rows)
        self.check_wheel()
