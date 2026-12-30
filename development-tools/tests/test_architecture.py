import ast
import sys
from contextlib import redirect_stdout
from inspect import get_annotations
from io import StringIO
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory
from types import ModuleType
from typing import Generic, Literal, TypeVar
from unittest import TestCase
from unittest.mock import patch

import blind_fate
from tools import TOOL_ROOT, codegraph, hostgraph, interface, sdkgraph
from tools.codegraph import (
    ROOT,
    build,
    check_error_catalog,
    check_error_classification,
    check_structure,
    error_classification,
    inspect_source,
)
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
            "classifiers": sorted(sdkgraph.PYTHON_CLASSIFIERS),
        }
        sdkgraph.check_metadata("package", project)
        for field in project:
            invalid = dict(project, **{field: ""})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "incomplete"):
                sdkgraph.check_metadata("package", invalid)
        invalid = dict(project, license="Apache-2.0")
        with self.assertRaisesRegex(ValueError, "does not match"):
            sdkgraph.check_metadata("package", invalid)
        for labels in (
            project["classifiers"][:-1],
            project["classifiers"] + ["Programming Language :: Python :: 3.10"],
        ):
            with self.subTest(labels=labels), self.assertRaisesRegex(ValueError, "Python classifiers"):
                sdkgraph.check_metadata("package", dict(project, classifiers=labels))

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

    def test_error_catalog_and_classification_are_current(self):
        check_error_catalog(ROOT)
        self.assertIn("incompatible_data", codegraph.error_codes(ROOT))

    def test_error_catalog_is_checked_by_cli(self):
        with (
            patch.object(sys, "argv", ["codegraph", "--check"]),
            patch.object(codegraph, "_graphs", return_value=({}, [])),
            patch.object(
                codegraph, "check_error_classification", side_effect=ValueError("classification_marker")
            ) as classification,
            self.assertRaisesRegex(ValueError, "classification_marker"),
        ):
            codegraph.main()
        classification.assert_called_once_with(ROOT)

    def test_error_classification_drift_is_rejected(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            copytree(ROOT / "blind_fate", root / "blind_fate")
            copytree(ROOT / "sdk", root / "sdk")
            source = root / "blind_fate/session.py"
            source.write_text(
                source.read_text("utf8").replace(
                    "class BusyError(RuntimeError):", "class BusyError(ValueError):"
                ),
                "utf8",
            )
            self.assertNotEqual(error_classification(root), codegraph.ERROR_CLASSIFICATION)
            with self.assertRaisesRegex(ValueError, "error classification drift"):
                check_error_classification(root)

    def test_error_classification_records_all_direct_bases(self):
        for bases in ("RuntimeError, ValueError", "ValueError, RuntimeError", "other.RuntimeError", ""):
            with self.subTest(bases=bases), TemporaryDirectory() as folder:
                root = Path(folder)
                source = root / "blind_fate/errors.py"
                source.parent.mkdir()
                source.write_text(f"class BusyError({bases}): pass\n", "utf8")
                expected = tuple(bases.split(", ")) if bases else ()
                self.assertEqual(error_classification(root), {"BusyError": expected})
                with (
                    patch.dict(
                        codegraph.ERROR_CLASSIFICATION, {"BusyError": ("RuntimeError",)}, clear=True
                    ),
                    self.assertRaisesRegex(ValueError, "error classification drift"),
                ):
                    check_error_classification(root)

    def test_duplicate_error_class_names_are_rejected(self):
        definition = "class BusyError(RuntimeError): pass\n"
        for files in (
            {"blind_fate/errors.py": definition * 2},
            {"blind_fate/a.py": definition, "blind_fate/b.py": definition},
            {"blind_fate/errors.py": definition, "sdk/errors.py": definition},
        ):
            with self.subTest(files=tuple(files)), TemporaryDirectory() as folder:
                root = Path(folder)
                for name, text in files.items():
                    source = root / name
                    source.parent.mkdir(parents=True, exist_ok=True)
                    source.write_text(text, "utf8")
                with self.assertRaisesRegex(ValueError, "duplicate error class.*BusyError"):
                    error_classification(root)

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

    def test_dynamic_error_code_families_are_documented(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            module = root / "blind_fate/runtime/worker.py"
            module.parent.mkdir(parents=True)
            module.write_text(
                'raise core.InvalidError(f"mismatch_at_{index}")\n'
                'raise core.InvalidError("missing_" + kind)\n',
                "utf8",
            )
            document = root / "docs/design.md"
            document.parent.mkdir()
            document.write_text("mismatch_at_<位置> missing_plugin", "utf8")
            self.assertEqual(codegraph.error_codes(root), {"mismatch_at_", "missing_"})
            codegraph.check_error_docs(root, document)

    def test_error_code_expression_prefixes(self):
        cases = (
            ('"worker_failed detail"', "worker_failed"),
            ('" \\tworker_failed\\n detail"', "worker_failed"),
            ('f"worker_failed {detail}"', "worker_failed"),
            ('"worker_failed " + detail', "worker_failed"),
            ('"missing_" + "module"', "missing_module"),
            ('"mis" + ("sing_" + "module")', "missing_module"),
            ('("missing_" + kind) + "_suffix"', "missing_"),
            ('"missing_" + f"module_{kind}"', "missing_module_"),
            ('"" + "invalid_input"', "invalid_input"),
            ('"   " + "invalid_input"', "invalid_input"),
            ('""', None),
            ('" \\t\\n"', None),
            ('"" + kind', None),
            ('" \\t\\n" + kind', None),
            ('f"{kind}_suffix"', None),
            ('("incompatible_data " + detail).rstrip()', "incompatible_data"),
            ('"missing_ ".rstrip() + "module"', "missing_module"),
            ('" ".rstrip() + "invalid_input"', "invalid_input"),
            ('"   ".rstrip()', None),
            ('"invalid_input".rstrip("x")', None),
            ('"invalid_input".rstrip(chars="x")', None),
            ('"invalid_input".strip()', None),
            ('"invalid_%s" % kind', None),
            ("make_code()", None),
            ("kind", None),
            ("42", None),
        )
        for expression, expected in cases:
            with self.subTest(expression=expression):
                tree = ast.parse(f"raise InvalidError({expression})")
                actual = codegraph._error_codes_in_tree(tree)
                self.assertEqual(actual, {expected} if expected else set())

    def test_literal_error_code_concatenation_requires_full_documentation(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "blind_fate/errors.py"
            source.parent.mkdir()
            source.write_text('raise InvalidError("missing_" + "new_kind")', "utf8")
            document = root / "design.md"
            document.write_text("missing_module", "utf8")
            with self.assertRaisesRegex(ValueError, "undocumented error codes.*missing_new_kind"):
                codegraph.check_error_docs(root, document)
            document.write_text("missing_new_kind", "utf8")
            codegraph.check_error_docs(root, document)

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
        expected = {p.stem for p in (TOOL_ROOT / "tools/api").glob("*.api")}
        self.assertEqual(len(expected), 6)
        self.assertEqual({row.split()[0] for row in output.getvalue().splitlines()}, expected)

    def test_interface_preserves_calling_conventions_and_defaults(self):
        def sample(value=3, /, *items, option: str = "~T", **extras) -> int:
            return value

        self.assertEqual(
            interface.format_signature(sample),
            "(value=3, /, *items, option: str = '~T', **extras) -> int",
        )
        self.assertEqual(interface.format_signature(lambda value: value), "(value)")

    def test_interface_checks_generic_and_class_annotations(self):
        from blind_fate import Decoded, ValueLimitError, runtime

        self.assertIn("value: Optional[~Value]", " ".join(interface.methods(Decoded)))
        self.assertIn(
            "    decode(self, data: bytes, expected: type[T]) -> T", interface.methods(runtime.Codec)
        )
        with patch.object(ValueLimitError, "__annotations__", {"violation": int}):
            self.assertTrue(interface.check(TOOL_ROOT / "tools/api", blind_fate))
        with patch.object(
            runtime.Codec.decode, "__annotations__", {"data": bytes, "expected": type[int], "return": int}
        ):
            self.assertTrue(interface.check(TOOL_ROOT / "tools/api", runtime))

    def test_interface_distinguishes_type_variables_from_names_in_literals(self):
        from blind_fate import Decoded, Entry

        independent = TypeVar("Value")
        optional = independent | None

        def sample(x: optional[int], y: tuple[independent, Literal["~Value"]]) -> independent | None: ...

        self.assertEqual(
            interface.format_signature(sample, Decoded),
            "(x: int | None, y: tuple[Value, typing.Literal['~Value']]) -> Optional[Value]",
        )
        for record, field, hint in (
            (Decoded, "value", optional),
            (Entry, "decoded", Decoded[independent] | None),
        ):
            hints = get_annotations(record.__init__)
            hints[field] = hint
            with self.subTest(record=record), patch.object(record.__init__, "__annotations__", hints):
                self.assertTrue(interface.check(TOOL_ROOT / "tools/api", blind_fate))

    def test_interface_preserves_optional_types_inside_tuples(self):
        from blind_fate import Decoded

        value = Decoded.__parameters__[0]

        def sample() -> tuple[value | None, ...]: ...

        self.assertEqual(interface.format_signature(sample, Decoded), "() -> tuple[Optional[~Value], ...]")

    def test_interface_freezes_type_parameter_order_and_count(self):
        from blind_fate import Change, Result

        self.assertFalse(interface.check(TOOL_ROOT / "tools/api", blind_fate))
        for cls, parameters in (
            (Change, Change.__parameters__[::-1]),
            (Result, (*Result.__parameters__, TypeVar("Extra"))),
        ):
            with self.subTest(cls=cls), patch.object(cls, "__parameters__", parameters):
                self.assertTrue(interface.check(TOOL_ROOT / "tools/api", blind_fate))

    def test_interface_freezes_type_variable_restrictions(self):
        def declaration(parameter):
            class Box(Generic[parameter]):
                def get(self) -> parameter: ...

            module = ModuleType("example")
            module.__all__ = ("Box",)
            module.Box = Box
            return interface.describe(module)

        versions = [
            TypeVar("X"),
            TypeVar("X", bound=int),
            TypeVar("X", bound=str),
            TypeVar("X", str, int),
            TypeVar("X", covariant=True),
            TypeVar("X", contravariant=True),
        ]
        if sys.version_info >= (3, 13):
            versions.extend((TypeVar("X", default=int), TypeVar("X", default=None)))
        self.assertEqual(len({tuple(declaration(var)) for var in versions}), len(versions))

    def test_interface_distinguishes_method_bindings(self):
        from blind_fate import Session

        self.assertFalse(interface.check(TOOL_ROOT / "tools/api", blind_fate))
        for key, replacement in (
            ("accept", staticmethod(Session.accept)),
            ("resume", staticmethod(Session.resume)),
            ("validate_plugins", Session.validate_plugins),
        ):
            with self.subTest(key=key), patch.object(Session, key, replacement):
                self.assertTrue(interface.check(TOOL_ROOT / "tools/api", blind_fate))

    def test_interface_normalizes_the_nested_type_not_its_spelling(self):
        from blind_fate import Decoded

        element = TypeVar("Element")

        def sample(paths: list[Path], items: Decoded[Path]) -> dict[str, element | None]: ...

        def label(value: Literal["typing.Any", "pathlib._local.Path"]) -> tuple[element | int | None]: ...

        self.assertEqual(
            interface.format_signature(sample),
            "(paths: list[pathlib.Path], items: blind_fate.contracts.Decoded[pathlib.Path])"
            " -> dict[str, Optional[Element]]",
        )
        self.assertEqual(
            interface.format_signature(label),
            "(value: Literal['typing.Any', 'pathlib._local.Path']) -> tuple[Element | int | None]",
        )

    def test_interface_keeps_module_paths_in_string_values(self):
        def label(name: Literal["pluggy._manager.PluginManager"] = "pathlib._local.Path"): ...

        module = ModuleType("example")
        module.__all__ = ("label",)
        module.label = label
        self.assertEqual(
            interface.describe(module),
            ["example.label(name: Literal['pluggy._manager.PluginManager'] = 'pathlib._local.Path')"],
        )

    def test_codec_decode_matches_the_requested_type_without_constraints(self):
        from blind_fate.runtime import Codec

        hints = get_annotations(Codec.decode)
        result = hints["return"]
        self.assertIsInstance(result, TypeVar)
        self.assertEqual(hints["expected"], type[result])
        self.assertIsNone(result.__bound__)
        self.assertEqual(result.__constraints__, ())

    def test_type_alias_declarations_are_static_bindings(self):
        imports = "from collections.abc import Callable\nfrom typing import TypeAlias\n"
        for expression in (
            "tuple[int, ...]",
            "Callable[[object], tuple[str, int] | None] | None",
            "Callable[..., int]",
        ):
            with self.subTest(expression=expression):
                inspect_source("values", f"{imports}Value: TypeAlias = {expression}")
        inspect_source("values", "import typing\nValue: typing.TypeAlias = tuple[int, str]")

    def test_type_aliases_cannot_skip_import_checks(self):
        for statement in (
            "Value: TypeAlias = register()",
            "Value: TypeAlias = tuple[register(), ...]",
            "Value: TypeAlias = Callable[[register()], int]",
            "Value: TypeAlias = []",
            "Value: TypeAlias = {}",
            "Value: TypeAlias = tuple[[]]",
            "Value: TypeAlias = (cache := int)",
            "Value: TypeAlias = registry[key]",
            "owner.value: TypeAlias = int",
            "owner[key]: TypeAlias = int",
            "class C:\n Value: TypeAlias = register()",
        ):
            with self.subTest(statement=statement), self.assertRaises(ValueError):
                inspect_source("values", f"from typing import TypeAlias\n{statement}")
        with self.assertRaises((SyntaxError, ValueError)):
            inspect_source("values", "type Value = register()")

    def test_inherited_methods_and_exception_constructors_are_frozen(self):
        from blind_fate import runtime

        with patch("sys.path", list(sys.path)), redirect_stdout(StringIO()):
            interface.main()
            import blind_fate_bridge

        with patch.object(runtime.CheckpointJournal.__base__, "commit", lambda self, x: None):
            self.assertTrue(interface.check(TOOL_ROOT / "tools/api", runtime))
        with patch.object(blind_fate_bridge.ModuleError, "__init__", lambda self: None):
            self.assertTrue(interface.check(TOOL_ROOT / "tools/api", blind_fate_bridge))
        with patch.object(runtime.VersionedRules, "__annotations__", {"replay_revision": int}):
            self.assertTrue(interface.check(TOOL_ROOT / "tools/api", runtime))

    def test_unexpected_empty_directory_cannot_survive(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "unused").mkdir()
            with self.assertRaisesRegex(ValueError, "unexpected directory"):
                codegraph.check_repository(root)

    def test_only_managed_local_logs_are_excluded_from_source_inspection(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        development = root / "logs/development"
        progress = root / "logs/progress"
        development.mkdir(parents=True)
        progress.mkdir()
        for suffix in ("", ".1", ".2"):
            (development / ("blind-fate.log" + suffix)).write_bytes(b"\xff")
        for suffix in (".sqlite3", ".sqlite3-journal"):
            (progress / ("a" * 64 + suffix)).write_bytes(b"\xff")
        self.assertEqual(list(codegraph.project_files(root)), [])
        for path in (development / "blind-fate.log.3", progress / "x.sqlite3", progress / "unused.py"):
            path.touch()
            with self.assertRaisesRegex(ValueError, "unexpected project file"):
                list(codegraph.project_files(root))
            path.unlink()

    def test_directory_links_cannot_bypass_repository_checks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sdk").mkdir()
            with (
                patch.object(Path, "is_symlink", return_value=True),
                self.assertRaisesRegex(ValueError, "unexpected project file: sdk"),
            ):
                codegraph.check_repository(root)

    def test_document_and_repository_policy(self):
        self.assertIn("LICENSE", codegraph.ROOT_FILES)
        for relative in ("sdk/LICENSE", "sdk/hooks/LICENSE", "sdk/bridge/LICENSE"):
            codegraph.check_file(Path(relative), "MIT License")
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

    def test_ci_jobs_run_the_supported_matrix_and_replay_route(self):
        text = (ROOT / ".github/workflows/verify.yml").read_text("utf8")
        verify, replay = text.split("replay:")
        for job, old, new in (
            ("verify", "windows-latest", "ubuntu-latest"),
            ("verify", "matrix.os", "matrix.python"),
            ("verify", '"3.13"', '"3.12"'),
            ("verify", '"1.6"', '"1.7"'),
            ("verify", "matrix.python", "matrix.pluggy"),
            ("verify", "matrix.pluggy", "matrix.python"),
            ("verify", "actions/checkout", "actions/setup-python"),
            ("verify", "checkout@v7", "checkout@v1"),
            ("verify", "timeout-minutes: 40", "timeout-minutes: 1"),
            ("verify", "timeout-minutes: 40", ""),
            ("verify", "- run: python -B", "- run: echo python -B"),
            ("verify", "matrix:", "matrix:\n        exclude: [{python: '3.15'}]"),
            ("replay", "ubuntu-latest", "windows-latest"),
            ("replay", "${{ matrix.os }}", "windows-latest"),
            ("replay", "setup-python", "checkout"),
            ("replay", "setup-python@v7", "setup-python@v999"),
            ("replay", "timeout-minutes: 10", "timeout-minutes: 0"),
            ("replay", "fail-fast: false", "fail-fast: true"),
            ("replay", "fail-fast: false", ""),
            ("replay", "fail-fast: false", "fail-fast: invalid"),
            ("replay", "id: py314", "id: py312"),
            ("replay", 'python-version: "3.14"', 'python-version: "3.12"'),
            ("replay", "steps.py312.", "steps.py313."),
            ("replay", "steps.py314.outputs.python-path", "steps.py314.outputs.python-version"),
            ("replay", "python -B", "echo python -B"),
            ("replay", "--interpreters", "--help"),
            ("replay", "run: >-", "run: |"),
            ("replay", "run: >-", "if: false\n        run: >-"),
            ("replay", replay, ""),
        ):
            parts = {"verify": verify, "replay": replay}
            self.assertIn(old, parts[job])
            parts[job] = parts[job].replace(old, new, 1)
            with self.subTest(job=job, change=old[:48]), self.assertRaises(ValueError):
                sdkgraph.check_workflow("replay:".join(parts.values()))
        spaced = text.replace(", ", ",   ").replace(": ", ":    ").replace(" }}", "}}")
        sdkgraph.check_workflow(spaced)

    def test_ci_requires_active_triggers_jobs_and_complete_steps(self):
        text = (ROOT / ".github/workflows/verify.yml").read_text("utf8")
        sdkgraph.check_workflow(text)
        checkout = text[
            text.index("      - uses: actions/checkout") : text.index("      - uses: actions/setup")
        ]
        cleanup = text[
            text.index("      - name: Check for generated files") : text.index("  replay:")
        ].rstrip()
        for old, new in (
            ("push, ", ""),
            ("pull_request, ", ""),
            ("[push,", "['\"push\"',"),
            ('"3.11",', "'\"3.11\"',"),
            ("on: ", "disabled: "),
            ("contents: read", "contents: write"),
            ("fail-fast: false", "fail-fast: true"),
            ("fail-fast: false", ""),
            (
                "- run: python -m pip check",
                "- name:\n          if: false\n        run: python -m pip check",
            ),
            ("jobs:", "defaults:\n  run:\n    shell: echo {0}\njobs:"),
            ("verify:\n", "verify:\n    'if': false\n"),
            ("replay:\n", "replay:\n    if: false\n"),
            ("strategy:", "defaults:\n      run:\n        shell: echo {0}\n    strategy:"),
            (checkout, ""),
            ("persist-credentials: false", "persist-credentials: true"),
            ("with:", "'if': false\n        with:"),
            ("- run: python -B", "- if: false\n        run: python -B"),
            (
                "development-tools/verify.py .\n",
                "development-tools/verify.py .\n        continue-on-error: true\n",
            ),
            ("persist-credentials: false", "persist-credentials: false\n          ref: main"),
            ("development-tools/requirements-dev.txt", "requirements-dev.txt"),
            (cleanup, ""),
            ("shell: bash", "'if': false\n        shell: bash"),
            ("shell: bash", "shell: echo {0}"),
            ("run: |", "run: >-"),
            ("test -z", "echo test -z"),
            ("--interpreters\n", "--interpreters\n\n"),
            ("--interpreters\n", "--interpreters\n  "),
            ('          "${{ steps.py313', '\n          "${{ steps.py313'),
        ):
            self.assertIn(old, text)
            with self.subTest(change=old[:40], replacement=new[:40]), self.assertRaises(ValueError):
                sdkgraph.check_workflow(text.replace(old, new, 1))
        sdkgraph.check_workflow(text.replace("name: Verify", "# Verification workflow"))

    def test_package_drift_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "kernel"
            tools = root / "development-tools"
            for path in (
                *ROOT.glob("**/pyproject.toml"),
                *ROOT.glob("**/__init__.py"),
                *ROOT.glob("**/LICENSE"),
                ROOT / "docs/compatibility.md",
                ROOT / "docs/design.md",
                ROOT / "docs/plugins.md",
                ROOT / ".github/workflows/verify.yml",
            ):
                target = root / path.relative_to(ROOT)
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(path, target)
            for name in ("pyproject.toml", "requirements-dev.txt", "fixtures/report/pyproject.toml"):
                target = tools / name
                target.parent.mkdir(parents=True, exist_ok=True)
                copyfile(TOOL_ROOT / name, target)
            sdkgraph.check_packages(root, tools)
            version = blind_fate.__version__
            bridge_core = "blind-fate>=0.4.6,<0.5"
            for path, old, new in (
                ("pyproject.toml", 'target-version = "py311"', 'target-version = "py312"'),
                ("pyproject.toml", 'python_version = "3.11"', 'python_version = "3.12"'),
                ("pyproject.toml", "strict = true", "strict = false"),
                ("pyproject.toml", "warn_unreachable = true", "warn_unreachable = false"),
                ("pyproject.toml", '"sdk","tests/sensor.py"', '"tests/sensor.py"'),
                ("sdk/hooks/pyproject.toml", ">=3.11,<3.16", ">=3.12,<3.16"),
                ("fixtures/report/pyproject.toml", ">=3.11,<3.16", ">=3.11,<3.15"),
                ("docs/design.md", "3.11 至 3.15", "3.12 至 3.15"),
                ("docs/plugins.md", ">=3.11,<3.16", ">=3.12,<3.16"),
                (".github/workflows/verify.yml", ". compat_check", ". bench"),
                ("sdk/pyproject.toml", 'license = "MIT"', 'license = "Apache-2.0"'),
                ("sdk/pyproject.toml", 'license-files = ["LICENSE"]', "license-files = []"),
                ("LICENSE", "MIT License", "Apache License"),
                ("sdk/LICENSE", "Copyright", "Changed copyright"),
                ("sdk/hooks/LICENSE", "Permission", "Changed permission"),
                ("sdk/bridge/LICENSE", "MIT License", "Changed license"),
                ("sdk/hooks/pyproject.toml", "pluggy>=1.6,<2", "pluggy" + "==1.6.0"),
                ("sdk/bridge/pyproject.toml", "pluggy>=1.6,<2", "pluggy>=1.7,<2"),
                ("sdk/bridge/pyproject.toml", bridge_core, "blind-fate>=0.4.3,<0.5"),
                ("sdk/bridge/pyproject.toml", bridge_core, "blind-fate>=0.4.4,<0.5"),
                ("sdk/bridge/pyproject.toml", bridge_core, "blind-fate>=0.4.7,<0.5"),
                ("sdk/pyproject.toml", "dependencies = []", 'dependencies = ["pluggy>=1.6,<2"]'),
                (
                    "sdk/pyproject.toml",
                    'packages = ["blind_fate_sdk"]',
                    'packages = ["blind_fate_sdk", "blind_fate"]',
                ),
                ("fixtures/report/pyproject.toml", "blind-fate-sdk>=2,<3", "blind-fate>=0.4.1,<0.5"),
                ("blind_fate/__init__.py", f'"{version}"', f'"{version}.post1"'),
                ("docs/compatibility.md", "pluggy>=1.6,<2", "pluggy>=1.7,<2"),
                ("requirements-dev.txt", "pluggy>=1.6,<2", "pluggy" + "==1.6.0"),
                ("requirements-dev.txt", "pluggy>=1.6,<2", "pluggy>=1.7,<2"),
            ):
                base = (
                    tools
                    if path in ("pyproject.toml", "fixtures/report/pyproject.toml", "requirements-dev.txt")
                    else root
                )
                file = base / path
                original = file.read_text("utf8")
                self.assertIn(old, original)
                file.write_text(original.replace(old, new), "utf8")
                with self.subTest(path=path), self.assertRaises(ValueError):
                    sdkgraph.check_packages(root, tools)
                file.write_text(original, "utf8")
            (root / "sdk/extra").mkdir()
            (root / "sdk/extra/pyproject.toml").write_text("[project]", "utf8")
            with self.assertRaises(ValueError):
                sdkgraph.check_packages(root, tools)
