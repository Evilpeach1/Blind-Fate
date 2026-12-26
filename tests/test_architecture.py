import ast
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import blind_fate
from tools.codegraph import ROOT, build, check_structure, inspect_source
from tools.sdkgraph import dependencies


class Architecture(TestCase):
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
        ):
            with self.subTest(module=module, code=code), self.assertRaises(ValueError):
                dependencies(module, ast.parse(code))
        check_structure("example", ast.parse("if a: pass\nelif b: pass\nelse: pass"))
        graph, rows = build("validate_result")
        self.assertIn("sdk/bridge/blind_fate_bridge/events.py", graph)
        self.assertEqual(len(rows), 1)
