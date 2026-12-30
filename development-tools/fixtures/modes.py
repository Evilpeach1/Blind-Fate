import sys
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from blind_fate import Change, Decoded, InvalidError, Sample, SessionConfig, Source
from blind_fate.runtime import ContractError, Plugin, RecordingRuntime, VersionedRules

source = Source("sample", "simulation", 1, "private", "synthetic")


def decode(item):
    if item.content == b"fail":
        raise ContractError("private-text")
    if item.content == b"no":
        raise InvalidError("contract_rejected")
    return Decoded(int(item.content))


class Rules(VersionedRules):
    replay_revision = "v1"

    def initial(self):
        return 0

    def advance(self, state, previous, current):
        return Change(state + current.value)


def run(mode, save):
    plugin = Plugin(SessionConfig(source, "v1"), decode, Rules())
    inputs = tuple(Sample(source, i, i, v) for i, v in enumerate((b"1234567", b"fail", b"no", b"2"), 1))
    with TemporaryDirectory() as d:
        root = Path(d)
        with RecordingRuntime(plugin, mode=mode, root=root, save_progress=save) as host:
            rows = host.accept_many(inputs)
            assert [r.status for r in rows] == ["accepted", "rejected", "rejected", "accepted"]
            assert host.snapshot().state == 1234569
        assert host.diagnostic_error is None and host.diagnostic_dropped == 0
        log = root / "logs/development/blind-fate.log"
        assert log.exists() == (mode == "debug")
        if log.exists():
            text = log.read_text("utf8")
            assert (
                len(text.splitlines()) == 3
                and text.count("contract_rejected") == 1
                and "private" not in text
                and "1234567" not in text
            )
        assert len(list(root.rglob("*.sqlite3"))) == int(save)
        with RecordingRuntime(plugin, root=root, save_progress=save) as reopened:
            assert reopened.snapshot().offset == (4 if save else 0)
            if save:
                assert (
                    reopened.stats().startup_mode == "verified_checkpoint"
                    and reopened.stats().startup_replay_rows == 0
                )
                assert reopened.history() == rows
        print(sys.version.split()[0], version("blind-fate"), mode, save, "OK", flush=True)


if __name__ == "__main__":
    for mode, save in [("off", False), ("off", True), ("debug", False), ("debug", True)]:
        run(mode, save)
