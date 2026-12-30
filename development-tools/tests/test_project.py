"""Exercise the downstream runner independently of the language used by providers."""

import json
import subprocess
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import TOOL_ROOT, probe, project


class Projects(TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        self.root = tmp / "模块 1"
        self.root.mkdir()
        self.file = self.root / project.FILE
        self.output = self.enterContext(redirect_stdout(StringIO()))

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-S", "-X", "utf8", str(TOOL_ROOT / "verify.py"), str(self.root), *args],
            cwd=self.root.parent,
            capture_output=True,
            encoding="utf8",
            timeout=30,
            check=False,
        )

    def save(self, **settings):
        self.file.write_text(
            json.dumps({"kind": "module", "language": "C++", "version": 1, **settings}), "utf8"
        )

    def test_root_alias_resolves_before_project_path_checks(self):
        alias = self.root / ".." / self.root.name
        self.save()
        (self.root / "reader.rs").write_text("fn Entry() {}", "utf8")
        project.run(alias, "context", ["--query", "Entry"])
        self.assertIn("reader.rs:1 ", self.output.getvalue())
        (self.root.parent / "outside").write_text("private", "utf8")
        self.save(components={"../outside": []})
        with self.assertRaisesRegex(ValueError, "expected a path within project"):
            project.run(alias, "context", ["--query", "private"])

    def test_native_cli_preserves_arguments_and_uses_selected_directory(self):
        result = self.cli(
            "init",
            "--language",
            "C#",
            "--kind",
            "app",
            "--test",
            "{python}",
            "-c",
            "import os,sys;print('loud');sys.exit(not (os.path.isfile('blind-fate.tools.json') and sys.argv[1]=='a b'))",
            "a b",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        previous = self.file.read_bytes()
        result = self.cli("init", "--language", "C", "--kind", "module")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.file.read_bytes(), previous)
        result = self.cli("verify")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unittest OK", result.stdout)
        self.assertIn("not configured", result.stdout)
        self.assertNotIn("loud", result.stdout + result.stderr)
        self.assertEqual(list(self.root.iterdir()), [self.file])

    def test_adapter_and_reference(self):
        script = self.root / "test.py"
        script.write_text(
            "import json,sys\nfor row in sys.stdin:\n"
            " v=json.loads(row)['value']\n"
            " print(json.dumps({'value':v,'status':'accepted'} if v else {'status':'rejected'}))\n",
            "utf8",
        )
        project.run(
            self.root,
            "init",
            ["--kind", "plugin", "--language", "Python", "--adapter", "{python}", script.name],
        )
        config = probe.load(self.file.read_text("utf8"))
        config["reference"] = config["adapter"]
        self.save(**config)
        self.assertEqual(project.run(self.root, "verify", []), 0)
        for text in ("negative OK", "compat_check OK 2 cases x 2 + reference", "bench OK"):
            self.assertIn(text, self.output.getvalue())
        config["reference"] = ["{python}", "-c", "print(1)"]
        self.save(**config)
        with self.assertRaisesRegex(ValueError, "compat_check FAILED"):
            project.run(self.root, "compat_check", [])

    def test_empty_or_invalid_project_cannot_pass(self):
        self.save()
        for name in ("verify", "quick", "negative", "interface", "bench", "compat_check"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                project.run(self.root, name, [])
        for settings in (
            {"version": True},
            {"commands": {"bench": "python"}},
            {"commands": {"typo": ["x"]}},
            {"components": {"a": ["b"]}},
            {"components": {"a": ["b"], "b": ["a"]}},
            {"components": {"../": []}},
            {"timeout": False},
            {"unknown": 0},
            {"adapter": ["x"], "cases": []},
            {"cases": [{}]},
            {"adapter": ["x"], "cases": [{"name": "x", "input": 0, "expect": 0, "negative": 1}]},
        ):
            self.save(**settings)
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                project.run(self.root, "codegraph", ["--check"])

    def test_only_explicit_snapshot_creates_a_baseline(self):
        contract = self.root / "event.proto"
        contract.write_bytes(b"v1")
        self.save(contracts=[contract.name])
        with self.assertRaises(ValueError):
            project.run(self.root, "interface", [])
        project.run(self.root, "interface", ["--snapshot"])
        project.run(self.root, "interface", [])
        contract.write_bytes(b"v2")
        with self.assertRaises(FileExistsError):
            project.run(self.root, "interface", ["--snapshot"])
        with self.assertRaisesRegex(ValueError, "contract drift"):
            project.run(self.root, "interface", [])
        self.save(contracts=["../outside"])
        with self.assertRaises(ValueError):
            project.run(self.root, "interface", ["--snapshot"])

    def test_context_does_not_execute_native_commands_and_query_is_bounded(self):
        self.save(commands={"codegraph": ["missing"]})
        (self.root / ".env").write_text("Entry secret", "utf8")
        (self.root / "reader.rs").write_text("fn Entry() {}\n" * 18, "utf8")
        project.run(self.root, "context", [])
        project.run(self.root, "context", ["--query", "entry"])
        text = self.output.getvalue()
        self.assertNotIn("secret", text)
        self.assertEqual(text.count("reader.rs:"), 12)
        self.assertIn("reader.rs:1 ", text)
        with self.assertRaisesRegex(ValueError, "codegraph FAILED"):
            project.run(self.root, "codegraph", ["--check"])

    def test_strict_output(self):
        cases = [{"name": "case", "expect": 1}]
        for row in (b"", b"1\n1", b"true", b"1.0", b"NaN", b"invalid", b"\xff", b'{"n":1,"n":2}'):
            with self.subTest(row=row), self.assertRaises(ValueError):
                probe.check_rows(row, cases)

    def test_nonzero_and_timeout_are_failures(self):
        self.save(commands={"unittest": ["{python}", "-c", "raise SystemExit(7)"]})
        result = self.cli("quick")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exited 7", result.stderr)
        with (
            patch("tools.probe.subprocess.run", side_effect=subprocess.TimeoutExpired("x", 3)),
            self.assertRaisesRegex(ValueError, "timed out"),
        ):
            probe.execute(self.root, ["x"], 3)
