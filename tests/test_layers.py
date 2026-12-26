"""The optional view, binary adapter, and presentation must remain removable."""

import ast
from unittest import TestCase

from tools.codegraph import EDGES, inspect_source
from tools.hostgraph import HOST, host_edges


class Direction(TestCase):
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
