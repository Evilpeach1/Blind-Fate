"""Tests for the output and completion checks in tools.verify."""

import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch

from tools import verify


class VerifyChecks(TestCase):
    def setUp(self):
        self.env = {}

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
        run.return_value = subprocess.CompletedProcess([], 0, b"", b"Ran 12 tests in 0.456s\n\nOK\n")
        with patch("builtins.print") as output:
            self.assertTrue(verify.check("Tests", ["python", "-m", "unittest"], self.env))
        output.assert_called_once_with("Tests", "OK", "Ran 12 tests in 0.456s", flush=True)

    @patch("tools.verify.subprocess.run")
    def test_tests_accepts_multiple_nonzero_summaries_from_child_processes(self, run):
        run.return_value = subprocess.CompletedProcess(
            [], 0, b"child lifecycle\nRan 3 tests in 0.1s\n", b"Ran 12 tests in 0.456s\n"
        )
        with patch("builtins.print") as output:
            self.assertTrue(verify.check("Tests", ["python", "-m", "unittest"], self.env))
        self.assertIn("Ran 3 tests", output.call_args.args[-1])

    @patch("tools.verify.subprocess.run")
    def test_tests_allows_diagnostic_traceback_text_when_process_succeeds(self, run):
        run.return_value = subprocess.CompletedProcess(
            [], 0, b"Traceback (most recent call last): diagnostic child output\nRan 2 tests in 0.1s\n", b""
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
