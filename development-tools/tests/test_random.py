"""独立参照模型。只依赖公共 API，不复用内核处理或回放代码。"""

from dataclasses import replace
from unittest import TestCase

from hypothesis import given, settings
from hypothesis import strategies as st

from blind_fate import Gap, Sample, Session

from .support import CONFIG, SOURCE, Counter, new, read


class Model:
    def __init__(self):
        self.total = 0
        self.sequence = -1
        self.ms = -1
        self.adjacent = False

    def step(self, item):
        adjacent = self.adjacent
        self.adjacent = False
        if isinstance(item, Gap):
            return "gap", ()
        if item.source != SOURCE or item.sequence is None or item.sequence <= self.sequence:
            return "rejected", ()
        continuous = adjacent and self.sequence + 1 == item.sequence
        self.sequence = item.sequence
        if item.sampled_ms is None or item.sampled_ms < self.ms:
            return "rejected", ()
        self.ms = item.sampled_ms
        if item.content in (b"io", b"43"):
            return "failed", ()
        if item.content not in (b"7", b"0"):
            return "rejected", ()
        self.total += 1
        self.adjacent = True
        return "accepted", (int(item.content), continuous)


def inputs(steps):
    number, ms = 0, 0
    for tag, jump, tick in steps:
        number = max(0, number + jump)
        ms = max(0, ms + tick)
        if tag == 0:
            yield Gap()
        else:
            source = replace(SOURCE, scope="wrong") if tag == 1 else SOURCE
            payload = {4: b"io", 5: b"?", 6: b"43", 7: b"42", 8: b"", 9: b"0"}.get(tag, b"7")
            yield Sample(source, None if tag == 2 else number, None if tag == 3 else ms, payload)


class Property(TestCase):
    @settings(max_examples=16384, deadline=None, derandomize=True, database=None)
    @given(
        st.lists(
            st.tuples(
                st.integers(0, 25), st.sampled_from([-1, 0, 1, 1, 1, 2]), st.sampled_from([-1, 0, 1, 1, 2])
            ),
            min_size=1,
            max_size=100,
        ),
        st.integers(0, 100),
    )
    def test_model_and_restart(self, steps, cut):
        s, oracle = new(), Model()
        rows = list(inputs(steps))
        history = []
        ends = [s.snapshot()]
        for offset, item in enumerate(rows, 1):
            result = s.accept(item)
            status, events = oracle.step(item)
            self.assertEqual(
                (result.entry.offset, result.status, result.events, result.state),
                (offset, status, events, oracle.total),
            )
            self.assertEqual(
                s.snapshot().highest_sequence, oracle.sequence if oracle.sequence >= 0 else None
            )
            self.assertEqual(s.snapshot().highest_ms, oracle.ms if oracle.ms >= 0 else None)
            history.append(result)
            ends.append(s.snapshot())
        n = cut % (len(history) + 1)
        resumed = Session.recover(CONFIG, read, Counter(), history[:n], expected=ends[n])
        self.assertEqual([resumed.accept(i) for i in rows[n:]], history[n:])
        self.assertEqual(resumed.close(), s.close())
