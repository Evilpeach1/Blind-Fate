"""Tests for verification and cross-interpreter replay checks."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, TestLoader, TestSuite
from unittest.mock import patch

from blind_fate import Sample
from blind_fate.runtime import Codec, Runtime
from tests.sensor import build
from tools import compat_check, negative, verify


class JournalCompatibility(TestCase):
    def test_same_interpreter_cannot_certify_cross_version_replay(self):
        with self.assertRaisesRegex(ValueError, "distinct"):
            compat_check.check_interpreters([sys.executable, sys.executable])

    def test_journal_check_compares_canonical_bytes_even_when_values_compare_equal(self):
        plugin = build()
        codec = Codec(plugin.records)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sensor.db"
            with Runtime(plugin, path) as app:
                row = app.accept(Sample(plugin.config.source, 1, 1, b"101"))
                snapshot = app.snapshot()
            compat_check.check_journal(path, codec, (row,), snapshot)
            self.assertEqual(replace(row, state=0), row)
            self.assertEqual(replace(snapshot, state=0), snapshot)
            with self.assertRaisesRegex(AssertionError, "log"):
                compat_check.check_journal(path, codec, (replace(row, state=0),), snapshot)
            with self.assertRaisesRegex(AssertionError, "tip"):
                compat_check.check_journal(path, codec, (row,), replace(snapshot, state=0))


class VerifyChecks(TestCase):
    def setUp(self):
        self.env = {}

    def test_types_cover_the_interpreter_running_the_suite(self):
        command = verify.commands()["Types"]
        expected = f"{sys.version_info.major}.{sys.version_info.minor}"
        self.assertIn("--python-version", command)
        self.assertEqual(command[command.index("--python-version") + 1], expected)
        self.assertEqual(command[0], sys.executable)

    def test_example_tests_require_completed_discovery(self):
        with TemporaryDirectory() as folder:
            Path(folder, "test_exit.py").write_text("import os\nos._exit(0)\n", "utf8")
            with self.assertRaises(AssertionError):
                compat_check.run(folder, sys.executable, "-m", "unittest", "discover", "-s", folder)

    @patch("tools.compat_check.venv.EnvBuilder")
    def test_compatibility_environment_passes_canonical_path_to_venv(self, builder):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            child = path / "alias"
            child.mkdir()
            env = compat_check.Environment(child / "..", "core")
            self.assertEqual(env.path, path.resolve() / "core")
            builder.return_value.create.assert_called_once_with(env.path)

    def test_verification_cannot_inherit_disabled_assertions(self):
        env = {"PYTHONOPTIMIZE": "2"}
        command = [sys.executable, "-B", "-c", "raise SystemExit(not __debug__)"]
        with patch("builtins.print"):
            self.assertTrue(verify.check("Process recovery", command, env))
        self.assertEqual(env["PYTHONOPTIMIZE"], "2")

    def test_optimized_test_process_cannot_certify_a_run(self):
        result = subprocess.run(
            [
                sys.executable,
                "-O",
                "-B",
                "-m",
                "tools.verify",
                "--tests",
                "tests.test_values.Values.test_size_limits",
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("assertions", result.stderr)
        self.assertFalse(verify.unittest_summary(result.stderr))

    def test_wheel_check_requires_complete_upgrade_and_rollback(self):
        header = "4 sdist/wheel content comparisons, 4 isolated environments, "
        route = header + "pluggy 1.7.0, plugin install/removal, v2/v3, simulated "
        valid = "0.4.9 -> 0.4.10 -> 0.4.9"
        self.assertTrue(verify.stage_passed("Wheel compatibility", route + valid + "\r\n"))
        for output in (
            header,
            route,
            route + "0.4.9 -> 0.4.10",
            route + "0.4.9 -> 0.4.9 -> 0.4.9",
            route + "0.4.9 -> 0.5.10 -> 0.4.9",
            route + "0.4.9 -> 0.4.10 -> 0.4.10",
            route + valid + "\nincomplete",
        ):
            with self.subTest(output=output):
                self.assertFalse(verify.stage_passed("Wheel compatibility", output))

    def test_forced_color_cannot_change_test_summaries(self):
        with patch.dict("os.environ", PYTHON_COLORS="1", FORCE_COLOR="1") as env:
            env.pop("NO_COLOR", None)
            with self.subTest(runner="mutations"):
                result = negative.execute(verify.ROOT, "tests.test_values.Values.test_size_limits")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(verify.unittest_summary(result.stderr), result.stderr)
                self.assertNotIn("\x1b", result.stderr)
            with self.subTest(runner="isolated example"), TemporaryDirectory() as folder:
                Path(folder, "test_pass.py").write_text(
                    "import unittest\nclass Example(unittest.TestCase):\n    def test_ok(self): pass\n",
                    "utf8",
                )
                compat_check.run(folder, sys.executable, "-m", "unittest", "discover", "-s", folder)

    def test_child_stderr_cannot_certify_an_interrupted_parent(self):
        script = (
            "import os, subprocess, sys\n"
            "subprocess.run([sys.executable, '-B', '-m', 'unittest', "
            "'tests.test_values.Values.test_size_limits'], check=True)\n"
            "os._exit(0)"
        )
        with patch("builtins.print"):
            self.assertFalse(verify.check("Tests", [sys.executable, "-B", "-c", script], self.env))

    @patch("tools.verify.subprocess.run")
    def test_release_checks_require_complete_results(self, run):
        for label, output in (
            ("Worker coverage", b""),
            ("Worker coverage", b"Combined 1 file, 1 file errored\n"),
            ("Mutation tests", b""),
            ("Mutation tests", b"detected 0 of 0\n"),
            ("Mutation tests", b"detected 49 of 50\n"),
            ("Wheel compatibility", b""),
        ):
            run.return_value = subprocess.CompletedProcess([], 0, output, b"")
            with self.subTest(label=label, output=output), patch("builtins.print"):
                self.assertFalse(verify.check(label, ["python"], self.env))

    def test_mutations_cannot_claim_preexisting_target_failures(self):
        target = "tests.test_other.Example.test_unrelated"
        with TemporaryDirectory() as folder, patch.dict(negative.TARGETS, sample=target):
            root = Path(folder)
            (root / "example.py").write_text("value = 1\n", "utf8")
            cases = (("sample", "example", "value = 1", "value = 2"),)
            with patch("tools.negative.run") as run:
                run.return_value = subprocess.CompletedProcess([], 1, "", "FAIL: test_unrelated\n")
                with self.assertRaisesRegex(RuntimeError, "baseline_failed"):
                    negative.detect(root, cases, "", bridge=False)
            self.assertIn(target, run.call_args.args[0])
            self.assertIn("tests.test_session", run.call_args.args[0])

    @patch("tools.verify.subprocess.run")
    def test_coverage_needs_fresh_worker_data_and_a_complete_merge(self, run):
        result = subprocess.CompletedProcess([], 0, b"", b"Ran 1 test in 1.001s\n\nOK\nCompleted 1\n")
        with TemporaryDirectory() as folder, patch("builtins.print"):
            data = Path(folder) / "coverage"
            env = {"COVERAGE_FILE": str(data)}
            (data.parent / "coverage.previous").write_bytes(b"first group")

            def write_one(*args, **kwargs):
                (data.parent / "coverage.parent").write_bytes(b"main only")
                return result

            run.side_effect = write_one
            self.assertFalse(verify.check("Stress tests", ["coverage"], env))
            run.side_effect = None
            run.return_value = subprocess.CompletedProcess([], 0, b"Combined 2 files\n", b"")
            self.assertFalse(verify.check("Worker coverage", ["coverage"], env))
            data.write_bytes(b"partial")
            self.assertFalse(verify.check("Worker coverage", ["coverage"], env))

    def test_covered_suites_match_full_discovery_exactly_once(self):
        def names(suite):
            for test in suite:
                if isinstance(test, TestSuite):
                    yield from names(test)
                else:
                    yield test.id()

        commands = verify.commands()
        self.assertIn("Stress tests", commands)
        loader = TestLoader()
        discovered = loader.discover(str(verify.TOOL_ROOT / "tests"), top_level_dir=str(verify.TOOL_ROOT))
        combined = []
        for label in ("Tests", "Stress tests"):
            command = commands[label]
            start = command.index("coverage")
            self.assertEqual(
                command[start : start + 5], ["coverage", "run", "-m", "tools.verify", "--tests"]
            )
            suite = loader.loadTestsFromNames(command[start + 5 :])
            self.assertGreater(suite.countTestCases(), 0)
            combined.extend(names(suite))
        self.assertFalse(loader.errors)
        self.assertCountEqual(combined, names(discovered))
        self.assertEqual(len(combined), len(set(combined)))

    @patch("tools.verify.subprocess.run")
    def test_worker_coverage_rejects_corrupt_data_warning_with_zero_status(self, run):
        run.return_value = subprocess.CompletedProcess(
            [],
            0,
            b"",
            b"Couldn't use data file '.coverage.worker': file is not a database\n",
        )
        with patch("builtins.print") as output:
            self.assertFalse(verify.check("Worker coverage", ["coverage", "combine"], self.env))
        output.assert_called_once()
        self.assertIn("file is not a database", output.call_args.args[-1])

    def test_tests_rejects_clean_zero_exit_without_unittest_summary(self):
        command = [sys.executable, "-B", "-c", "import os; os._exit(0)"]
        with patch("builtins.print") as output:
            self.assertFalse(verify.check("Tests", command, self.env))
        self.assertIn("Tests", output.call_args.args)

    @patch("tools.verify.subprocess.run")
    def test_tests_accepts_nonzero_unittest_summary(self, run):
        self.env["PYTHON_COLORS"] = "1"
        run.return_value = subprocess.CompletedProcess(
            [], 0, b"", b"Ran 12 tests in 0.456s\n\nOK\nCompleted 12\n"
        )
        with patch("builtins.print") as output:
            self.assertTrue(verify.check("Tests", ["python", "-m", "unittest"], self.env))
        self.assertEqual(run.call_args.kwargs["env"]["PYTHON_COLORS"], "0")
        self.assertEqual(self.env["PYTHON_COLORS"], "1")
        output.assert_called_once_with("Tests", "OK", "Ran 12 tests in 0.456s", flush=True)

    @patch("tools.verify.subprocess.run")
    def test_tests_reports_final_count_after_child_processes(self, run):
        run.return_value = subprocess.CompletedProcess(
            [],
            0,
            b"child lifecycle\nRan 3 tests in 0.1s\n\nOK\n",
            b"Ran 2 tests in 0.1s\r\n\r\nOK\r\nRan 12 tests in 0.456s\r\n\r\nOK\r\nCompleted 12\r\n",
        )
        with patch("builtins.print") as output:
            self.assertTrue(verify.check("Tests", ["python", "-m", "unittest"], self.env))
        output.assert_called_once_with("Tests", "OK", "Ran 12 tests in 0.456s", flush=True)

    @patch("tools.verify.subprocess.run")
    def test_child_success_cannot_hide_an_incomplete_or_skipped_suite(self, run):
        child = b"Ran 3 tests in 0.1s\n\nOK\n"
        for summary in (
            b"",
            b"Ran 0 tests in 0.001s\n\nOK\n",
            b"Ran 1 test in 0.001s\n",
            b"Ran 2 tests in 0.001s\n\nOK\nCompleted 1\n",
            b"Ran 1 test in 0.001s\n\nOK (skipped=1)\n",
            b"Ran 2 tests in 0.001s\n\nOK (expected failures=1)\n",
        ):
            run.return_value = subprocess.CompletedProcess([], 0, child, summary)
            for label in ("Tests", "Stress tests"):
                with self.subTest(label=label, summary=summary), patch("builtins.print"):
                    self.assertFalse(verify.check(label, ["python", "-m", "unittest"], self.env))

    @patch("tools.verify.subprocess.run")
    def test_tests_allows_diagnostic_traceback_text_when_process_succeeds(self, run):
        run.return_value = subprocess.CompletedProcess(
            [],
            0,
            b"Traceback (most recent call last): diagnostic child output\n",
            b"Ran 1 test in 0.1s\n\nOK\nCompleted 1\n",
        )
        with patch("builtins.print"):
            self.assertTrue(verify.check("Tests", ["python", "-m", "unittest"], self.env))

    @patch("tools.verify.subprocess.run")
    def test_other_stage_detail_output_is_preserved(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b"detected 3 changes\n", b"")
        with patch("builtins.print") as output:
            self.assertTrue(verify.check("Public API", ["python", "api"], self.env))
        self.assertEqual(
            [call.args for call in output.call_args_list],
            [
                ("detected 3 changes",),
                ("Public API", "OK", "detected 3 changes"),
            ],
        )

    @patch("tools.verify.subprocess.run")
    def test_other_stage_without_detail_still_passes(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b"", b"")
        with patch("builtins.print") as output:
            self.assertTrue(verify.check("Types", ["python", "-m", "mypy"], self.env))
        output.assert_called_once_with("Types", "OK", "", flush=True)

    @patch("tools.verify.subprocess.run")
    def test_tests_rejects_zero_count_summary(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, b"", b"Ran 0 tests in 0.001s\n")
        with patch("builtins.print") as output:
            self.assertFalse(verify.check("Tests", ["python", "-m", "unittest"], self.env))
        self.assertIn("Ran 0 tests", output.call_args.args[-1])
