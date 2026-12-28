"""Keep application dependencies out of the kernel and runtime."""

import ast
from unittest import TestCase

from tools.codegraph import EDGES, inspect_source
from tools.hostgraph import HOST, host_edges
from tools.sdkgraph import dependencies


class Direction(TestCase):
    def test_signature_inspection_grants_only_the_required_imports(self):
        allowed = "import sys\nfrom annotationlib import Format\ndef version(): return sys.version_info"
        inspect_source("validation", allowed)
        inspect_source("validation", "from functools import partial, partialmethod")
        inspect_source("validation", "from inspect import getattr_static, isfunction, ismethod")
        dependencies(
            "blind_fate_bridge.catalog",
            ast.parse("from blind_fate.validation import bind_arguments, is_synchronous"),
        )
        for text in (
            "from annotationlib import Format",
            "from functools import partial, partialmethod",
            "from blind_fate.validation import validate_record",
            "from blind_fate.validation import is_synchronous, validate_result",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                dependencies("blind_fate_bridge.catalog", ast.parse(text))
        for text in (
            "import sys as system",
            "from sys import version_info",
            "import sys\ndef inspect(): return sys.path",
            "import sys\ndef inspect(): return getattr(sys, 'path')",
            "from inspect import getmembers",
            "from types import MemberDescriptorType",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                inspect_source("validation", text)
        for text in (
            "import annotationlib",
            "from annotationlib import Format, get_annotations",
            "import functools",
            "from functools import partial, cache",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                dependencies("blind_fate_bridge.catalog", ast.parse(text))
            with self.subTest(text=text), self.assertRaises(ValueError):
                inspect_source("validation", text)
        for module in EDGES.keys() - {"validation"}:
            for text in ("import sys", "from annotationlib import Format", "from functools import partial"):
                with self.subTest(module=module, text=text), self.assertRaises(ValueError):
                    inspect_source(module, text)

    def test_type_aliases_require_unshadowed_generics(self):
        imports = "from typing import TypeAlias\nfrom collections.abc import Callable\n"
        registry = "class Registry:\n def __class_getitem__(cls, key): return []\n"
        for code in (
            "class Callable(Registry): pass\nValue: TypeAlias = Callable[[int], bool]",
            "class tuple(Registry): pass\nValue: TypeAlias = tuple[int]",
            "class Model((tuple := Registry)): pass\nValue: TypeAlias = tuple[int]",
            "def example(x: (tuple := Registry)): pass\nValue: TypeAlias = tuple[int]",
            "tuple = Registry\nValue: TypeAlias = list[tuple[int]]",
            "other = dict = Registry\nValue: TypeAlias = dict[str, int]",
            "Callable: type = Registry\nValue: TypeAlias = Callable[..., int]",
            "from typing import Literal as Callable\nValue: TypeAlias = Callable[[int], bool]",
            "import typing as set\nValue: TypeAlias = set[int]",
            "def list(): pass\nValue: TypeAlias = list[int]",
            "class Model:\n tuple = Registry\n Value: TypeAlias = tuple[int]",
            "type = Registry\nclass Model:\n Value: TypeAlias = type[int]",
        ):
            with self.subTest(code=code), self.assertRaises(ValueError):
                inspect_source("values", imports + registry + code)
        inspect_source(
            "values",
            imports
            + "def local():\n tuple = int\n"
            + "class Model:\n list = int\n Value: TypeAlias = Callable[..., tuple[int, ...]]\n"
            + "Value: TypeAlias = dict[str, list[frozenset[set[type[int]]]]]\n"
            + "Callable = int\nfrom typing import Callable\nOther: TypeAlias = Callable[[int], bool]",
        )

    def test_no_reverse_dependencies(self):
        for text in (
            "import ui",
            "from ui import demo",
            "import tkinter",
            "import ctypes",
            "import gpu",
            "from gpu import NativeCounter",
        ):
            for unit in EDGES:
                with self.subTest(unit=unit, text=text), self.assertRaises(ValueError):
                    inspect_source(unit, text)
            for unit in HOST:
                with self.subTest(unit=unit, text=text), self.assertRaises(ValueError):
                    host_edges(unit, ast.parse(text))
