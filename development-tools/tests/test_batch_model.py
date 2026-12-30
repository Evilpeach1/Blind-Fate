"""Seeded sequential models for real worker batches, commits and restarts."""

from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from blind_fate import Change, Decoded, Gap, InvalidError, Sample, Session, SessionConfig, Source
from blind_fate.runtime import Codec, Plugin, Runtime, WorkerLostError

SOURCE = Source("batch-model", "regression", 1, "input", "synthetic")
CONFIG = SessionConfig(SOURCE, "batch-model.v1")
BATCH_SIZES = (1, 2, 8, 32, 8, 2, 1, 32)


def decode_model(item):
    if item.content == b"failure":
        raise ValueError("model decoder failure")
    if item.content == b"reject":
        raise InvalidError("model decoder rejection")
    if item.content == b"missing":
        return Decoded(None, ("model.missing",))
    return Decoded(int(item.content))


class ModelRules:
    def initial(self):
        return (0, 0, 0)

    def advance(self, state, previous, current):
        value = current.value
        if value == -100:
            raise InvalidError("model rule rejection")
        if value == -999:
            raise ValueError("model rule failure")
        prior = None if previous is None else previous.value
        total, count, continuous = state
        return Change(
            (total + value + (prior or 0), count + 1, continuous + (previous is not None)),
            ((value, prior),),
            ("model.accepted",),
        )


def mixed_inputs(seed, count):
    """Shuffle a balanced set of cases while keeping failures admissible."""
    random = Random(seed)
    cases = (
        "value",
        "gap",
        "duplicate",
        "out_of_order",
        "decoder_failure",
        "decoder_rejected",
        "missing",
        "rule_rejected",
        "clock_reversed",
        "empty",
        "foreign",
    )
    actions = [cases[i % len(cases)] for i in range(count - 1)]
    random.shuffle(actions)
    sequence, stamp = 1, 10
    latest = Sample(SOURCE, sequence, stamp, b"5")
    items = [latest]
    payloads = {
        "decoder_failure": b"failure",
        "decoder_rejected": b"reject",
        "missing": b"missing",
        "rule_rejected": b"-100",
        "empty": b"",
    }
    for action in actions:
        if action == "gap":
            items.append(Gap("model.gap"))
        elif action == "duplicate":
            items.append(latest)
        elif action == "out_of_order":
            items.append(Sample(SOURCE, sequence - 1, stamp, b"3"))
        elif action == "foreign":
            items.append(Sample(replace(SOURCE, name="other"), sequence + 1, stamp, b"3"))
        else:
            sequence += random.choice((1, 1, 3))
            sampled_ms = stamp - 1 if action == "clock_reversed" else stamp + random.randrange(3)
            payload = payloads.get(action, str(random.randint(-9, 9)).encode("ascii"))
            latest = Sample(SOURCE, sequence, sampled_ms, payload)
            items.append(latest)
            stamp = max(stamp, sampled_ms)
    return tuple(items)


class BatchModel(TestCase):
    def assert_batch_matches(self, runtime, model, items):
        expected, snapshots = [], []
        for item in items:
            expected.append(model.accept(item))
            snapshots.append(model.snapshot())

        # The public snapshot changes only after the atomic commit. Observe the
        # real decoded worker candidates to check every intermediate snapshot too.
        candidates = []
        decode_candidate = runtime._decode_candidate

        def observe(*args):
            response = decode_candidate(*args)
            candidates.append(response.snapshot)
            return response

        with patch.object(runtime, "_decode_candidate", side_effect=observe):
            actual = runtime.accept_many(items)
        self.assertEqual(len(actual), len(items))
        self.assertEqual(len(candidates), len(items))
        codec = Codec(())
        for index, (row, expected_row, snapshot, expected_snapshot) in enumerate(
            zip(actual, expected, candidates, snapshots, strict=True)
        ):
            with self.subTest(offset=expected_row.entry.offset, batch_index=index):
                self.assertEqual(row, expected_row)
                self.assertEqual(codec.encode(row), codec.encode(expected_row))
                self.assertEqual(snapshot, expected_snapshot)
                self.assertEqual(codec.encode(snapshot), codec.encode(expected_snapshot))
        self.assertEqual(runtime.snapshot(), model.snapshot())
        return actual

    def test_seeded_mixed_batches_match_each_step_across_restarts(self):
        required_notes = {
            "model.gap",
            "old_sequence",
            "decoder_failed",
            "decoder_rejected",
            "no_observation",
            "rule_rejected",
            "clock_reversed",
            "invalid_payload",
            "foreign_source",
            "sequence_gap",
        }
        for seed in (1729, 8675309):
            with self.subTest(seed=seed), TemporaryDirectory() as folder, ExitStack() as stack:
                path = Path(folder) / "model.db"
                model = Session(CONFIG, decode_model, ModelRules())
                stack.callback(model.close)
                plugin = Plugin(CONFIG, decode_model, ModelRules())
                runtime = stack.enter_context(Runtime(plugin, path))
                items = mixed_inputs(seed, sum(BATCH_SIZES))
                history = []
                offset = 0
                for batch_index, size in enumerate(BATCH_SIZES):
                    with self.subTest(batch=batch_index, size=size):
                        batch = items[offset : offset + size]
                        history.extend(self.assert_batch_matches(runtime, model, batch))
                        offset += size
                        self.assertEqual(runtime.snapshot().offset, offset)
                        self.assertEqual(runtime.history(limit=len(items)), tuple(history))
                        if batch_index in (2, 5, 7):
                            runtime.close()
                            runtime = stack.enter_context(Runtime(plugin, path))
                            self.assertEqual(runtime.snapshot(), model.snapshot())
                            self.assertEqual(runtime.history(limit=len(items)), tuple(history))
                self.assertEqual(offset, len(items))
                self.assertEqual({row.status for row in history}, {"accepted", "gap", "rejected", "failed"})
                self.assertTrue(required_notes <= {note for row in history for note in row.notes})

    def test_rule_failure_rolls_back_batch_and_retry_matches_model(self):
        with TemporaryDirectory() as folder, ExitStack() as stack:
            path = Path(folder) / "rollback.db"
            model = Session(CONFIG, decode_model, ModelRules())
            stack.callback(model.close)
            plugin = Plugin(CONFIG, decode_model, ModelRules())
            runtime = stack.enter_context(Runtime(plugin, path))
            history = list(self.assert_batch_matches(runtime, model, (Sample(SOURCE, 1, 1, b"5"),)))
            for size in (1, 2, 8, 32):
                with self.subTest(size=size):
                    before = model.snapshot()
                    items = tuple(
                        Sample(SOURCE, before.highest_sequence + i + 1, before.highest_ms + i + 1, b"7")
                        for i in range(size)
                    )
                    failure_index = size // 2
                    failing = list(items)
                    failing[failure_index] = replace(failing[failure_index], content=b"-999")
                    speculative = Session.recover(
                        CONFIG, decode_model, ModelRules(), history, expected=before
                    )
                    try:
                        for item in failing[:failure_index]:
                            self.assertEqual(speculative.accept(item).status, "accepted")
                        state_before_failure = speculative.snapshot().state
                        failure = speculative.accept(failing[failure_index])
                        self.assertEqual((failure.status, failure.notes), ("failed", ("rule_failed",)))
                        self.assertEqual(failure.state, state_before_failure)
                        self.assertEqual(speculative.snapshot().state, state_before_failure)
                        self.assertIsNone(speculative.snapshot().previous)
                    finally:
                        speculative.close()
                    with self.assertRaisesRegex(WorkerLostError, "^rule_failure_uncommitted$"):
                        runtime.accept_many(tuple(failing))
                    self.assertEqual(runtime.snapshot(), before)
                    self.assertEqual(runtime.history(), tuple(history))
                    self.assertFalse(runtime.stats().closed)
                    history.extend(self.assert_batch_matches(runtime, model, items))
                    runtime.close()
                    runtime = stack.enter_context(Runtime(plugin, path))
                    self.assertEqual(runtime.snapshot(), model.snapshot())
                    self.assertEqual(runtime.history(), tuple(history))
