"""Run against the installed example with python -m unittest discover -s examples/report/tests."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import blind_fate_report as report
from blind_fate_bridge import connect
from blind_fate_sdk.v2 import Frame, Reading, RejectError

from blind_fate import Gap, Sample, Source
from blind_fate.runtime import Runtime


class Report(TestCase):
    def test_decode_distinguishes_missing_invalid_and_faults(self):
        from blind_fate_sdk.v2 import Source

        frame = Frame(Source("check", "test", 0, "meter", "synthetic"), 1, 1, b"?")
        decode = report.decoder().decode
        self.assertEqual(decode(frame), Reading(None))
        for invalid in (b"abc", b"-1", b"1" * 5000, str(2**128).encode()):
            with self.subTest(invalid=invalid[:10]), self.assertRaises(RejectError):
                decode(replace(frame, content=invalid))
        with (
            patch.object(report, "accepts", side_effect=RuntimeError("fault")),
            self.assertRaises(RuntimeError),
        ):
            decode(replace(frame, content=b"1"))

    def test_contract_returns_strict_booleans(self):
        accepts = report.get_contract("sensor.level.v1").accepts
        for value in (0, 7, 2**128 - 1):
            self.assertIs(accepts(value), True)
        for value in (True, -1, 2**128, None, "1"):
            self.assertIs(accepts(value), False)

    def test_replay_and_append(self):
        source = Source("check", "test", 0, "meter", "synthetic")
        plugin = connect(source, decoder="sensor.level", rules="sensor.level")
        items = (Sample(source, 1, 1, b"2"), Gap(), Sample(source, 3, 3, b"5"))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.db"
            with Runtime(plugin, path) as writer:
                rows = writer.accept_many(items)
                self.assertEqual(rows[-1].notes, ("sequence_gap",))
                self.assertEqual((rows[-1].state, rows[-1].events), (7, (5,)))
            with Runtime(plugin, path) as writer:
                self.assertEqual(writer.history(), rows)
                last = writer.accept(Sample(source, 4, 4, b"1"))
                self.assertEqual(last.state, 8)
            with Runtime(plugin, path) as writer:
                self.assertEqual(writer.history(), (*rows, last))
                self.assertEqual(writer.stats().committed, 0)
