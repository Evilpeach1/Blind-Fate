"""临时副本中的单缺陷注入。只承认测试断言失败，导入失败和异常不算拦截成功。"""

from pathlib import Path
from shutil import copytree
from subprocess import run
from sys import executable
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("invalid_input", "admission", 'raise Invalid("invalid_input")', 'return Gap("invalid_input")'),
    ("gap_note_limit", "values", "len(notes) + reserved > 64", "len(notes) > 64"),
    ("duplicate", "admission", "seq <= last.sequence", "seq < last.sequence"),
    ("wrong_scope", "admission", "if row.source != config.source:", "if False:"),
    ("equal_ms", "admission", "ms < last.ms", "ms <= last.ms"),
    (
        "recycle_clock_error",
        "admission",
        'Admission(consumed, denial="clock_reversed")',
        'Admission(unchanged, denial="clock_reversed")',
    ),
    ("jump", "transition", "None if gate.jumped else old.previous", "old.previous"),
    (
        "bridge_gap",
        "transition",
        "Position(old.state, gate.cursor)",
        "Position(old.state, gate.cursor, old.previous)",
    ),
    ("mutable_event", "transition", "immutable(change.events)", "pass"),
    ("leak_error", "transition", 'return None, "decoder_rejected"', 'return None, "SECRET_RAW_ERROR"'),
    (
        "boolean_as_number",
        "values",
        "return type(value) is int and 0 <= value",
        "return isinstance(value,int) and 0 <= value",
    ),
    (
        "same_event_wrong_source",
        "contracts",
        "EventId(self.entry.config, sequence, i)",
        "EventId(self.entry.config, self.entry.offset, i)",
    ),
    ("release", "session", "self._plugins = None", "self._plugins = self._plugins"),
    ("closed_restart", "session", "or expected.stopped:", "or False:"),
    ("lost_predecessor", "session", "if not identical(session._snapshot(), expected):", "if False:"),
    ("short_history", "recovery", "position.cursor.offset != expected", "False"),
    ("permissive_replay", "recovery", "identical(result.events, actual.events)", "True"),
)


def execute(folder, only=None):
    tests = ["tests.test_" + name for name in ("session", "boundaries", "recovery", "values")]
    return run(
        [executable, "-S", "-B", "-X", "utf8", "-m", "unittest", *([only] if only else tests)],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=30,
        check=False,
    )


def main():
    caught = 0
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("blind_fate", "tests"):
            copytree(ROOT / name, folder / name)
        if execute(folder).returncode != 0:
            raise RuntimeError("baseline_failed")
        for title, module, a, b in CASES:
            path = folder / "blind_fate" / (module + ".py")
            original = path.read_text("utf8")
            if original.count(a) != 1:
                raise RuntimeError(title)
            path.write_text(original.replace(a, b), encoding="utf8")
            result = execute(folder)

            failures = [line for line in result.stderr.splitlines() if line.startswith("FAIL: ")]
            hit = result.returncode == 1 and failures and "ERROR: " not in result.stderr
            if failures and "ERROR: " in result.stderr:
                print(title, "additional errors in full run", result.stderr.splitlines()[-1])
                target = failures[0].split("(", 1)[1].split(")", 1)[0]
                isolated = execute(folder, target)
                hit = (
                    result.returncode == 1
                    and isolated.returncode == 1
                    and failures[0] in isolated.stderr
                    and "ERROR: " not in isolated.stderr
                )
                print("independent assertion check", target, isolated.stderr.splitlines()[-1])
            path.write_text(original, encoding="utf8")
            if hit:
                caught += 1
                print(title, "caught", failures[0])
            else:
                print(title, "UNPROVEN", result.returncode, result.stderr[-300:])
    print("detected", caught, "of", len(CASES))
    return int(caught != len(CASES))


if __name__ == "__main__":
    raise SystemExit(main())
