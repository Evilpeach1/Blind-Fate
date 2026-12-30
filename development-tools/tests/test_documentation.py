"""Check the two language routes and the runnable examples shipped in the guides."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import ROOT, codegraph, compat_check, graph_text


class Documentation(TestCase):
    def test_navigation_opens_every_document_in_each_language(self):
        page = (ROOT / "README.md").read_text("utf8")
        nav = page.split("\n## ", 1)[0]
        en, zh = [re.findall(r"\]\(([^)]+)\)", row) for row in nav.splitlines() if "](" in row]
        paths = set(en + zh)
        expected = (
            codegraph.ROOT_FILES
            | codegraph.DOCS
            | {"development-tools/" + path for path in codegraph.TOOLS}
        )
        self.assertEqual(paths, {p for p in expected if p.endswith(".md")} - {"README.md"})
        self.assertEqual(len(paths), len(en) + len(zh))
        for english, chinese in zip(en, zh, strict=True):
            if english.endswith(".en.md"):
                self.assertEqual(english.removesuffix(".en.md") + ".md", chinese)
            else:
                self.assertEqual(english.removesuffix(".md") + ".zh-CN.md", chinese)
            for name in (english, chinese):
                self.assertTrue((ROOT / name).is_file(), name)

    def test_graphs_share_the_same_source_locations(self):
        def locations(path):
            return re.findall(r"\]\((\.\./[^)]+\.py(?:#L\d+)?)\)", path.read_text("utf8"))

        locations_zh = locations(codegraph.DEST)
        self.assertTrue(locations_zh)
        self.assertEqual(locations_zh, locations(codegraph.EN_DEST))
        with self.assertRaisesRegex(ValueError, "graph_text"):
            graph_text.summary("new module description", english=True)

    def test_example_requires_two_matching_complete_copies(self):
        with TemporaryDirectory() as folder, patch.object(compat_check, "ROOT", Path(folder)):
            docs = Path(folder) / "docs"
            docs.mkdir()
            sample = "### `demo.py`\n\n```python\nprint(7)\n```\n"
            (docs / "demo.md").write_text(sample, "utf8")
            translated = docs / "demo.en.md"
            translated.write_text(sample, "utf8")
            args = ("demo", "### `demo.py`", "python")
            self.assertEqual(compat_check.guide_example(*args), "print(7)\n")
            for broken in ("", sample + sample, sample[:-4], sample.replace("7", "8")):
                translated.write_text(broken, "utf8")
                with self.subTest(broken=broken), self.assertRaises(AssertionError):
                    compat_check.guide_example(*args)
