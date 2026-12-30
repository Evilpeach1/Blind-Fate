"""Recovery must reject altered contracts, corrupted bytes and inconsistent worker output."""

import sqlite3
import sys
import tomllib
import unittest
from contextlib import closing
from dataclasses import replace
from importlib.metadata import Distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from blind_fate import DivergedError, InvalidError, Session
from blind_fate.runtime import (
    CheckpointJournal,
    Codec,
    DevelopmentLog,
    FastVerifiedJournal,
    FormatError,
    Plugin,
    RecordingRuntime,
    Runtime,
    StorageError,
    VerifiedJournal,
    WorkerLostError,
)
from blind_fate.runtime.journal import Journal
from blind_fate.runtime.worker import Worker
from tools import ROOT

from .support import CONFIG, SOURCE, Counter, read, sample
from .test_fast_journal import FastRules

PACKAGES = [ROOT, ROOT / "sdk", ROOT / "sdk/hooks", ROOT / "sdk/bridge"]
PLUGIN = Plugin(CONFIG, read, Counter())
CODEC = Codec(())


def metadata(folder, name, version, top="", entries=""):
    """只模拟本进程的安装元数据，不写入 site-packages。"""
    info = folder / f"{name.replace('-', '_')}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Name: {name}\nVersion: {version}\n", "utf8")
    if top:
        (info / "top_level.txt").write_text(top + "\n", "utf8")
    if entries:
        (info / "entry_points.txt").write_text(entries, "utf8")


def policy_entry(test, version, target):
    folder = test.enterContext(TemporaryDirectory())
    metadata(
        Path(folder),
        "review-policy",
        version,
        entries=f"[blind_fate.contract.v1]\nreview.number = {target}\n",
    )
    (entry,) = next(Distribution.discover(path=[folder])).entry_points
    return entry


def assemble(folder, version, validator, logger=None):
    # 每次装配只出现一个契约提供者。它从同一工具包选择一个顶层校验函数。
    src = folder / version
    name = f"review_hook_{validator}"
    metadata(src, "review-policy", version, name, f"[blind_fate.contract.v1]\nreview.number = {name}\n")
    (src / f"{name}.py").write_text(
        f"""
from blind_fate_hooks.v1 import Contract, hookimpl
from review_predicates import {validator} as accepts

@hookimpl
def get_contract(schema):
    return Contract(schema=schema, accepts=accepts)
""",
        "utf8",
    )
    with patch.object(sys, "path", [str(src), *sys.path]):
        from blind_fate_bridge import connect

        return connect(SOURCE, decoder="review.decode", rules="review.rules", logger=logger)


class BridgeReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.enterClassContext(
            patch.object(sys, "path", [str(cls.root), *map(str, PACKAGES[1:]), *sys.path])
        )
        for project in PACKAGES:
            spec = tomllib.loads((project / "pyproject.toml").read_text("utf8"))["project"]
            metadata(cls.root, spec["name"], spec["version"])
        metadata(cls.root, "review-predicates", "1", "review_predicates")
        (cls.root / "review_predicates.py").write_text(
            """
def loose(value):
    return type(value) is int and value >= 0

def strict(value):
    return type(value) is int and 0 <= value < 40
""",
            "utf8",
        )
        metadata(
            cls.root,
            "review-compute",
            "1",
            "review_compute",
            """[blind_fate.decoder.v2]
review.decode = review_compute:decoder
[blind_fate.rules.v2]
review.rules = review_compute:ruleset
""",
        )
        (cls.root / "review_compute.py").write_text(
            """
from blind_fate_sdk.v2 import Decoder, Reading, RejectError, Ruleset, Update

def decode(frame):
    return Reading(int(frame.content))

class Sum:
    def initial(self):
        return 0

    def advance(self, state, previous, current):
        if current.value == 43:
            raise RejectError()
        return Update(state + current.value)

def decoder():
    return Decoder(schema="review.number", revision="v1", decode=decode)

def ruleset():
    return Ruleset(schema="review.number", revision="v1", rules=Sum())
""",
            "utf8",
        )
        cls.old = assemble(cls.root, "1", "loose")
        cls.new = assemble(cls.root, "2", "strict")

    def test_assembly_logging_failure_does_not_change_selection(self):
        from blind_fate_bridge import ModuleError, connect

        with FailingLog(self.root) as logger:
            plugin = assemble(self.root, "3", "strict", logger)
            self.assertEqual(plugin.config, self.new.config)
            with self.assertRaisesRegex(ModuleError, "missing_module"):
                connect(SOURCE, decoder="absent", rules="review.rules", logger=logger)
            self.assertEqual(logger.diagnostic_dropped, 2)
            self.assertEqual(logger.diagnostic_error, "OSError")

    def test_contract_provider_upgrade(self):
        """新契约排除旧值 42，快启应和全量重放作出相同判断。"""
        self.assertTrue(self.old.rules.policy.accepts(42))
        self.assertFalse(self.new.rules.policy.accepts(42))
        self.assertTrue(self.old.rules.replay_revision, "模拟安装元数据未生效")
        path = self.root / "upgrade.db"
        with Runtime(self.old, path, store_factory=FastVerifiedJournal) as host:
            self.assertEqual(host.accept(sample(1, b"42")).state, 42)
        with self.assertRaises(FormatError), Runtime(self.new, path):
            self.fail("全量重放意外接受了 42")
        self.assertEqual(self.old.config, self.new.config)
        self.assertNotEqual(self.old.rules.replay_revision, self.new.rules.replay_revision)
        before = path.read_bytes()
        with self.assertRaises(FormatError), Runtime(self.new, path, store_factory=FastVerifiedJournal):
            self.fail("fast recovery accepted an obsolete value")
        self.assertEqual(path.read_bytes(), before)

    def test_replay_identity_covers_the_entry_and_validator_individually(self):
        from importlib.metadata import EntryPoint

        from blind_fate_bridge.assembly import _revision
        from review_predicates import loose, strict

        entry = EntryPoint("review.number", "policy:factory", "blind_fate.contract.v1")
        self.assertEqual(_revision(entry, loose, "1", "1"), "")
        first = policy_entry(self, "1", "policy:factory")
        original = _revision(first, loose, "1", "1")
        self.assertTrue(original)
        self.assertNotEqual(original, _revision(first, strict, "1", "1"))
        self.assertNotEqual(original, _revision(policy_entry(self, "1", "policy:other"), loose, "1", "1"))
        self.assertNotEqual(original, _revision(policy_entry(self, "2", "policy:factory"), loose, "1", "1"))

    def test_preview_values_also_require_a_valid_contract_during_replay(self):
        source = replace(SOURCE, kind="preview")
        config = replace(self.old.config, source=source)
        with closing(Session(config, self.old.decode, self.old.rules)) as live:
            row = live.accept(replace(sample(1, b"42"), source=source, sequence=None, sampled_ms=None))
            tip = live.snapshot()
        self.assertEqual(row.status, "preview")
        with self.assertRaises(DivergedError):
            Session.recover(config, self.new.decode, self.new.rules, (row,), expected=tip)

    def test_historical_contract_violation(self):
        """旧规则已拒绝的值，仍须通过恢复时的契约核验。"""
        with closing(Session(self.old.config, self.old.decode, self.old.rules)) as live:
            rows = tuple(live.accept(sample(i, val)) for i, val in enumerate((b"7", b"43", b"8"), 1))
            tip = live.snapshot()
        self.assertEqual(rows[1].notes, ("rule_rejected",))
        self.assertFalse(self.new.rules.policy.accepts(43))
        with self.assertRaises(DivergedError, msg="新契约拒绝 43，重放却接受了这条历史"):
            Session.recover(self.new.config, self.new.decode, self.new.rules, rows, expected=tip)


class Persistence(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_revision_change_preserves_corruption_detection(self):
        for cls, revision in (
            (VerifiedJournal, "v2"),
            (FastVerifiedJournal, "v2"),
            (FastVerifiedJournal, ""),
        ):
            with self.subTest(store=cls.__name__, revision=revision):
                self.check_corruption(cls, revision)

    def check_corruption(self, cls, revision):
        path = self.root / f"{cls.__name__}-{revision}.db"
        old = Plugin(CONFIG, read, FastRules("v1"))
        new = Plugin(CONFIG, read, FastRules(revision))
        with Runtime(old, path, store_factory=FastVerifiedJournal) as host:
            host.accept_many((sample(1, b"?"), sample(2)))
        with closing(sqlite3.connect(path, isolation_level=None)) as db:
            original = db.execute("SELECT body FROM log WHERE n=1").fetchone()[0]
            changed = original.replace(b"sensor.missing", b"sensor.missinf")
            self.assertEqual(sum(x != y for x, y in zip(original, changed, strict=True)), 1)
            db.execute("UPDATE log SET body=? WHERE n=1", (changed,))
        before = path.read_bytes()
        with self.assertRaisesRegex(FormatError, "verified_history_changed"):
            self.enterContext(Runtime(new, path, store_factory=cls))
        self.assertEqual(path.read_bytes(), before)

    def test_empty_storage_batch(self):
        """通过公开的存储接口提交空批次，不应改写旧位置的快照。"""
        with closing(Session(CONFIG, read, Counter())) as session:
            body = CODEC.encode(session.accept(sample(1)))
            old = session.snapshot()
            different = CODEC.encode(replace(old, state=old.state + 1))
        for cls in (Journal, CheckpointJournal, VerifiedJournal, FastVerifiedJournal):
            path = self.root / (cls.__name__ + ".db")
            with self.subTest(store=cls.__name__), closing(cls(path, CODEC.encode(CONFIG))) as store:
                if isinstance(store, VerifiedJournal):
                    store.bind("v1")
                    store.confirm(0, None)
                store.commit(0, body, CODEC.encode(old))
                before = path.read_bytes()
                with self.assertRaisesRegex(InvalidError, "invalid_batch"):
                    store.commit_many(1, (), different)
                self.assertEqual(tuple(store.rows(0, 1)), (body,))
                self.assertEqual(store.checkpoint(), (1, CODEC.encode(old)))
                self.assertEqual(path.read_bytes(), before)
                store.commit(1, body, different)
                self.assertEqual(store.checkpoint(), (2, different))

    def test_missing_sequence_gap(self):
        path = self.root / "gap.db"
        with Runtime(PLUGIN, path) as host:
            first = host.accept(sample(1))
            with (
                patch.object(Worker, "evaluate", return_value=missing_note()),
                self.assertRaisesRegex(FormatError, "wrong_tip"),
            ):
                host.accept(sample(3))
            self.assertEqual(host.history(), (first,))
            self.assertEqual(host.stats().worker_replacements, 1)
            self.assertEqual(host.accept(sample(3)).notes, ("sequence_gap",))
            tip = host.snapshot()
        with Runtime(PLUGIN, path) as restored:
            self.assertEqual(restored.snapshot(), tip)

    def test_logging_cannot_mask_commit_error(self):
        error = StorageError("commit_unconfirmed")
        for mode in ("off", "debug"):
            with (
                self.subTest(mode=mode),
                FailingLog(self.root) as logger,
                RecordingRuntime(
                    PLUGIN,
                    root=self.root,
                    mode=mode,
                    logger=logger,
                    save_progress=True,
                    path=self.root / f"{mode}.db",
                ) as host,
                patch.object(Journal, "commit", side_effect=error),
            ):
                with self.assertRaises(StorageError) as caught:
                    host.accept(sample(1))
                self.assertEqual(host.snapshot().offset, 0)
                self.assertIs(caught.exception, error)
                self.assertTrue(host.stats().closed)
                self.assertEqual(host.diagnostic_dropped, 3 if mode == "debug" else 0)

    def test_logging_cannot_prevent_worker_replacement(self):
        with FailingLog(self.root) as logger, RecordingRuntime(PLUGIN, mode="debug", logger=logger) as host:
            with self.assertRaisesRegex(WorkerLostError, "rule_failure_uncommitted"):
                host.accept(sample(1, b"43"))
            self.assertEqual(host.stats().worker_replacements, 1)
            self.assertEqual(host.accept(sample(1)).entry.offset, 1)
            self.assertEqual(host.diagnostic_error, "OSError")
        self.assertEqual(logger.diagnostic_dropped, 4)


class FailingLog(DevelopmentLog):
    def loaded(self, revision, decoder, rules):
        raise OSError("private activation failure")

    def load_failed(self, stage, failure, decoder="", rules=""):
        raise OSError("private selection failure")

    def report(self, revision, stage, event, *, failure="", offset=None):
        raise OSError("private diagnostic failure")


def missing_note():
    with closing(Session(CONFIG, read, Counter())) as session:
        session.accept(sample(1))
        row = session.accept(sample(3))
        assert row.notes == ("sequence_gap",)
        body = CODEC.encode(replace(row, notes=()))
        return len(body).to_bytes(4) + body + CODEC.encode(session.snapshot())
