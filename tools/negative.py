"""临时副本中的单缺陷注入。只承认测试断言失败，导入失败和异常不算拦截成功。"""

from pathlib import Path
from shutil import copytree
from subprocess import run
from sys import executable
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CASES = (
    ("offset_limit", "admission", "if not natural(next_offset):", "if False:"),
    ("denial_mismatch", "validation", "if gate.denial and row.notes != (gate.denial,):", "if False:"),
    (
        "worker_snapshot",
        "runtime/engine",
        "if not matches_snapshot(previous, item, row, snap):",
        "if False:",
    ),
    (
        "batch_result_code",
        "runtime/engine",
        'raise InvalidError("batch_result_too_large")',
        'raise InvalidError("batch_input_too_large")',
    ),
    (
        "runtime_offset",
        "runtime/engine",
        "if self._checkpoint.offset + len(items) > MAX_STAMP:",
        "if False:",
    ),
    ("invalid_input", "admission", 'raise InvalidError("invalid_input")', 'return Gap("invalid_input")'),
    ("gap_note_limit", "values", "len(notes) + reserved > MAX_NOTES", "len(notes) > MAX_NOTES"),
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
    (
        "mutable_event",
        "transition",
        "validate_change(change.state, change.events, limits=limits, offset=offset)",
        "validate_change(change.state, (), limits=limits, offset=offset)",
    ),
    ("split_budget", "values", "limits.change_nodes - used)", "limits.change_nodes - used + 1)"),
    ("decoded_budget", "validation", "nodes=limits.decoded_nodes", "nodes=limits.state_nodes"),
    ("initial_budget", "session", "nodes=limits.initial_nodes", "nodes=limits.decoded_nodes"),
    ("state_budget", "values", "min(limits.state_nodes,", "min(limits.decoded_nodes,"),
    ("events_budget", "values", "min(limits.events_nodes,", "min(limits.decoded_nodes,"),
    ("depth_budget", "values", "count and not depth", "count and depth < 0"),
    ("deepest_path", "values", "self.depth <= child.depth", "self.depth < child.depth"),
    ("custom_equality", "values", "equality is not None", "False"),
    (
        "read_budget",
        "validation",
        "validate_change(result.state, result.events, limits=limits, project=project, offset=offset)",
        "immutable(result.state, project=project)",
    ),
    ("revision_text", "runtime/journal", "not valid_text(revision, MAX_REVISION)", "not revision"),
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


BRIDGE_CASES = (
    ("contract_order", "contracts", "hook.tryfirst or hook.trylast", "False"),
    ("spawn_decode", "assembly", 'top_level(decoder.decode, "activation_failed")', "pass"),
    ("spawn_rules", "assembly", 'top_level(type(ruleset.rules), "activation_failed")', "pass"),
    ("spawn_record", "assembly", 'top_level(cls, "invalid_record")', "pass"),
    ("validator_name", "contracts", 'top_level(contract.accepts, "top_level_validator_required")', "pass"),
    (
        "missing_contract",
        "contracts",
        'registration.select(GROUP, schema, "module")',
        'registration.select(GROUP, schema, "contract")',
    ),
    ("strict_bool", "contracts", "if type(result) is not bool:", "if False:"),
    (
        "event_result_required",
        "events",
        'if "result" not in hook.argnames:',
        "if False:",
    ),
    (
        "event_specname",
        "events",
        'if hook.opts["specname"] is not None:',
        "if False:",
    ),
)


ARCHITECTURE_CASES = (
    (
        "exception_suffix",
        "codegraph",
        'if not name.endswith("Error")',
        "if False",
    ),
)


def execute(folder, only=None, *, bridge=False):
    names = ("plugins",) if bridge else ("session", "boundaries", "recovery", "values", "budget")
    tests = ["tests.test_" + name for name in names]
    flags = [] if bridge else ["-S"]
    return run(
        [executable, *flags, "-B", "-X", "utf8", "-m", "unittest", *([only] if only else tests)],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=120,
        check=False,
    )


def detect(folder, cases, package, *, bridge):
    if execute(folder, bridge=bridge).returncode != 0:
        raise RuntimeError("baseline_failed")
    caught = 0
    for title, module, a, b in cases:
        path = folder / package / (module + ".py")
        original = path.read_text("utf8")
        if original.count(a) != 1:
            raise RuntimeError(title)
        path.write_text(original.replace(a, b), encoding="utf8")
        only = (
            "tests.test_host.Host.test_inconsistent_snapshot_cannot_be_committed"
            if title == "worker_snapshot"
            else "tests.test_batch.Batch.test_oversized_results_replace_worker_without_committing_batch"
            if title == "batch_result_code"
            else "tests.test_host.Host.test_runtime_rejects_exhausted_offset_before_worker"
            if title == "runtime_offset"
            else "tests.test_events.Events.test_real_pluggy_manager_and_registration_are_local"
            if title in ("event_result_required", "event_specname")
            else "tests.test_architecture.Architecture.test_exception_names_follow_pep8"
            if title == "exception_suffix"
            else None
        )
        result = execute(folder, only, bridge=bridge)

        failures = [line for line in result.stderr.splitlines() if line.startswith("FAIL: ")]
        hit = result.returncode == 1 and failures and "ERROR: " not in result.stderr
        if failures and "ERROR: " in result.stderr:
            print(title, "additional errors in full run", result.stderr.splitlines()[-1])
            target = failures[0].split("(", 1)[1].split(")", 1)[0]
            isolated = execute(folder, target, bridge=bridge)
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
    return caught


def main():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("blind_fate", "tests", "sdk", "tools"):
            copytree(ROOT / name, folder / name)
        caught = detect(folder, CASES, "blind_fate", bridge=False)
        caught += detect(folder, BRIDGE_CASES, "sdk/bridge/blind_fate_bridge", bridge=True)
        caught += detect(folder, ARCHITECTURE_CASES, "tools", bridge=False)
    total = len(CASES) + len(BRIDGE_CASES) + len(ARCHITECTURE_CASES)
    print("detected", caught, "of", total)
    return int(caught != total)


if __name__ == "__main__":
    raise SystemExit(main())
