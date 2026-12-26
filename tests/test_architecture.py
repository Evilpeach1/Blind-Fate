import ast
import sys
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import blind_fate
from tools import codegraph, hostgraph, interface, sdkgraph
from tools.codegraph import ROOT, build, check_structure, inspect_source
from tools.sdkgraph import dependencies


class Architecture(TestCase):
    def test_exception_names_follow_pep8(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            core = root / "blind_fate"
            core.mkdir()
            sdk = root / "sdk"
            sdk.mkdir()
            source = core / "errors.py"
            source.write_text(
                "class InvalidError(ValueError): pass\n"
                "class StorageError(RuntimeError): pass\n"
                "class RootError(Exception): pass\n"
                "class ChildError(RootError): pass\n",
                "utf8",
            )
            (sdk / "errors.py").write_text("class RejectError(ValueError): pass\n", "utf8")
            codegraph.check_exception_names(root)
            source.write_text(source.read_text("utf8") + "class Bad(ValueError): pass\n", "utf8")
            with self.assertRaisesRegex(ValueError, "nonstandard exception names.*Bad"):
                codegraph.check_exception_names(root)

    def test_distribution_metadata_fields_are_required(self):
        project = {
            "readme": "README.md",
            "license": "MIT",
            "authors": [{"name": "Owner"}],
            "urls": {"Repository": "https://example.invalid/project"},
            "classifiers": ["Programming Language :: Python :: 3 :: Only"],
        }
        sdkgraph.check_metadata("package", project)
        for field in project:
            invalid = dict(project, **{field: ""})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "incomplete"):
                sdkgraph.check_metadata("package", invalid)
        invalid = dict(project, license="Apache-2.0")
        with self.assertRaisesRegex(ValueError, "does not match"):
            sdkgraph.check_metadata("package", invalid)

    def test_error_codes_must_be_documented(self):
        codes = codegraph.error_codes(ROOT)
        design = (ROOT / "docs/design.md").read_text("utf8")
        code = next(value for value in sorted(codes) if design.count(value) == 1)
        with TemporaryDirectory() as folder:
            document = Path(folder) / "design.md"
            document.write_text(design.replace(code, "", 1), "utf8")
            with self.assertRaisesRegex(ValueError, "undocumented error codes"):
                codegraph.check_error_docs(ROOT, document)
        codegraph.check_error_docs(ROOT)

    def test_qualified_error_calls_are_documented(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            module = root / "sdk/bridge/blind_fate_bridge/adapter.py"
            module.parent.mkdir(parents=True)
            module.write_text('raise core.InvalidError("missing_code")', "utf8")
            document = root / "docs/design.md"
            document.parent.mkdir()
            document.write_text("", "utf8")
            self.assertEqual(codegraph.error_codes(root), {"missing_code"})
            with self.assertRaisesRegex(ValueError, "missing_code"):
                codegraph.check_error_docs(root)

    def test_uses_local_implementation(self):
        self.assertEqual(Path(blind_fate.__file__).resolve(), ROOT / "blind_fate" / "__init__.py")

    def test_statically_checked_kernel(self):
        graph, rows = build("Session.accept")
        self.assertEqual(len(rows), 1)
        self.assertIn("blind_fate/session.py", graph)

    def test_only_the_registered_runtime_directory_is_allowed(self):
        with TemporaryDirectory() as folder, patch("tools.codegraph.ROOT", Path(folder)):
            package = copytree(ROOT / "blind_fate", Path(folder) / "blind_fate")
            for rel in ("extra/runtime/session.py", "extra/session.py", "runtime/extra/codec.py"):
                extra = package / rel
                extra.parent.mkdir(parents=True, exist_ok=True)
                extra.write_text("import sqlite3", "utf8")
                with self.subTest(file=rel), self.assertRaisesRegex(ValueError, rel):
                    build()
                extra.unlink()

    def test_injected_bad_dependencies_are_detected(self):
        violations = (
            "import os",
            "import blind_fate.session",
            "from .session import Session",
            "from ..clients import data",
            "from subprocess import run",
            "import socket as net",
            "from pathlib import Path",
            "__import__('os')",
            "open('x')",
            "globals()",
            "thing.open()",
            "def f():\n global state",
            "import re  # noqa",
            "import re  #NoQa: F401",
            "# FIXME",
            "from .values import _names as names",
            "def f(peer):\n return peer._internal()",
            "def f(peer):\n return getattr(peer, '_internal')()",
            "def f():\n return poker_table",
            'def f():\n return "chess_board"',
            "cache = {}",
            "cache: set[str] = set()",
            "state = ([],)",
            "class Registry:\n items = []",
            "def f(state=[]): pass",
            "register()",
            "source = subscribe()",
            "@register\ndef f(): pass",
            "def f(item=subscribe()): pass",
            "class A:\n subscribe()",
            "def f(x: subscribe()): pass",
            "def f() -> subscribe(): pass",
            "item: subscribe() = 1",
            "def f(item):\n return item.hook.after_commit()",
            "def f():\n return 'pluggy'",
            "async def worker():\n pass",
            "def outer():\n def inner():\n  pass",
            "if a:\n if b:\n  pass",
            "for i in items:\n while i:\n  pass",
            "if a:\n pass\nelse:\n if b: pass",
            "if a:\n with lock:\n  if b: pass",
            "if a:\n pass\nelse:\n for i in items: pass",
            "x = [i+j for i in a for j in b]",
            "for i in a:\n b = tuple(x for x in i)",
            "class Outer:\n class Inner: pass",
            "def f():\n return lambda: 1",
            "value = a if x else b if y else c",
            "def worker():\n" + " pass\n" * 60,
        )
        for code in violations:
            with self.subTest(code=code), self.assertRaises(ValueError):
                inspect_source("contracts", code)

    def test_extension_uses_only_contracts(self):
        inspect_source("admission", "from .contracts import Gap\nfrom dataclasses import dataclass")
        with self.assertRaises(ValueError):
            inspect_source("hidden_module", "pass")

    def test_sdk_dependencies(self):
        for module, code in (
            ("blind_fate_sdk.v2", "import pluggy"),
            ("blind_fate_hooks.v1", "from blind_fate import Result"),
            ("blind_fate_hooks.events", "from . import v1"),
            ("blind_fate_bridge.catalog", "import blind_fate"),
            ("blind_fate_bridge.events", "from . import assembly"),
            ("blind_fate_bridge.events", "from blind_fate.runtime import engine"),
            ("blind_fate_bridge.events", "from blind_fate.runtime import Runtime"),
            ("blind_fate_bridge.events", "from blind_fate.runtime.journal import Journal"),
            ("blind_fate_bridge.assembly", "from .events import run"),
            ("blind_fate_sdk.v2", "from typing import *"),
            ("blind_fate_sdk.v2", "def long():\n" + " pass\n" * 56),
            ("blind_fate_bridge.events", "from .catalog import _entries"),
            ("blind_fate_bridge.catalog", "registry = []"),
        ):
            with self.subTest(module=module, code=code), self.assertRaises(ValueError):
                dependencies(module, ast.parse(code))
        check_structure("example", ast.parse("if a: pass\nelif b: pass\nelse: pass"))
        graph, rows = build("validate_result")
        self.assertIn("sdk/bridge/blind_fate_bridge/events.py", graph)
        self.assertEqual(len(rows), 1)

    def test_layer_cycles_are_rejected(self):
        with (
            patch.dict(codegraph.EDGES, {"values": {"session"}}),
            self.assertRaisesRegex(ValueError, "cycle"),
        ):
            build()

    def test_no_hook_dispatch_outside_assembly_or_event_delivery(self):
        tree = ast.parse("def update(manager): manager.hook.after_commit()")
        for module in hostgraph.HOST:
            with self.subTest(module=module), self.assertRaises(ValueError):
                hostgraph.host_edges(module, tree)
        for module in ("blind_fate_sdk.v2", "blind_fate_bridge.adapter"):
            with self.subTest(module=module), self.assertRaises(ValueError):
                dependencies(module, tree)

    def test_worker_cannot_start_a_network_listener(self):
        for code in (
            "from multiprocessing.connection import Listener",
            "from multiprocessing import connection",
            "from multiprocessing import Manager",
        ):
            with self.subTest(code=code), self.assertRaises(ValueError):
                hostgraph.host_edges("worker", ast.parse(code))

    def test_every_frozen_file_is_checked_by_the_command(self):
        with patch("sys.path", list(sys.path)), redirect_stdout(StringIO()) as output:
            interface.main()
        expected = {p.stem for p in (ROOT / "tools/api").glob("*.api")}
        self.assertEqual(len(expected), 6)
        self.assertEqual({row.split()[0] for row in output.getvalue().splitlines()}, expected)

    def test_inherited_methods_and_exception_constructors_are_frozen(self):
        from blind_fate import runtime

        with patch("sys.path", list(sys.path)), redirect_stdout(StringIO()):
            interface.main()
            import blind_fate_bridge

        with patch.object(runtime.CheckpointJournal.__base__, "commit", lambda self, x: None):
            self.assertTrue(interface.check(ROOT / "tools/api", runtime))
        with patch.object(blind_fate_bridge.ModuleError, "__init__", lambda self: None):
            self.assertTrue(interface.check(ROOT / "tools/api", blind_fate_bridge))
        with patch.object(runtime.VersionedRules, "__annotations__", {"replay_revision": int}):
            self.assertTrue(interface.check(ROOT / "tools/api", runtime))

    def test_unexpected_empty_directory_cannot_survive(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "unused").mkdir()
            with self.assertRaisesRegex(ValueError, "unexpected directory"):
                codegraph.check_repository(root)

    def test_document_and_repository_policy(self):
        self.assertIn("LICENSE", codegraph.ROOT_FILES)
        for relative in (
            "docs/old.md",
            "tools/obsolete.py",
            "sdk/extra.py",
            "data.db",
            ".github/notes.txt",
        ):
            with self.subTest(relative=relative), self.assertRaises(ValueError):
                codegraph.check_file(Path(relative), "")
        for text in (
            "ep" + "och",
            "fore" + "ign_" + "ori" + "gin",
            "batch_" + "rec" + "eipt_too_large",
            "Ori" + "gin",
            "St" + "ream",
            "Rece" + "ipt",
            "no_" + "votes",
            "p" + "f.",
            "cus" + "tom.",
            "distrib" + "uted",
            "高吞吐" + "流处理",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                codegraph.check_file(Path("README.md"), text)

    def test_package_drift_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in (
                *ROOT.glob("**/pyproject.toml"),
                *ROOT.glob("**/__init__.py"),
                ROOT / "LICENSE",
                ROOT / "docs/design.md",
                ROOT / "requirements-dev.txt",
            ):
                target = root / path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(path, target)
            sdkgraph.check_packages(root)
            version = blind_fate.__version__
            for path, old, new in (
                ("sdk/pyproject.toml", 'license = "MIT"', 'license = "Apache-2.0"'),
                ("LICENSE", "MIT License", "Apache License"),
                ("sdk/hooks/pyproject.toml", "pluggy>=1.6,<2", "pluggy" + "==1.6.0"),
                ("sdk/bridge/pyproject.toml", "pluggy>=1.6,<2", "pluggy>=1.7,<2"),
                ("sdk/pyproject.toml", "dependencies = []", 'dependencies = ["pluggy>=1.6,<2"]'),
                (
                    "sdk/pyproject.toml",
                    'packages = ["blind_fate_sdk"]',
                    'packages = ["blind_fate_sdk", "blind_fate"]',
                ),
                ("examples/report/pyproject.toml", "blind-fate-sdk>=2,<3", "blind-fate>=0.4.1,<0.5"),
                ("blind_fate/__init__.py", f'"{version}"', f'"{version}.post1"'),
                ("docs/design.md", "pluggy>=1.6,<2", "pluggy>=1.7,<2"),
                ("requirements-dev.txt", "pluggy>=1.6,<2", "pluggy" + "==1.6.0"),
                ("requirements-dev.txt", "pluggy>=1.6,<2", "pluggy>=1.7,<2"),
            ):
                file = root / path
                original = file.read_text("utf8")
                self.assertIn(old, original)
                file.write_text(original.replace(old, new), "utf8")
                with self.subTest(path=path), self.assertRaises(ValueError):
                    sdkgraph.check_packages(root)
                file.write_text(original, "utf8")
            (root / "sdk/extra").mkdir()
            (root / "sdk/extra/pyproject.toml").write_text("[project]", "utf8")
            with self.assertRaises(ValueError):
                sdkgraph.check_packages(root)
