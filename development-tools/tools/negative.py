"""临时副本中的单缺陷注入。只承认测试断言失败，导入失败和异常不算拦截成功。"""

from pathlib import Path
from shutil import copyfile, copytree
from subprocess import run
from sys import executable
from tempfile import TemporaryDirectory

from . import ROOT, TOOL_ROOT, verify

CASES = (
    (
        "gap_marker",
        "validation",
        'if gate.jumped and row.status == "accepted" and row.notes[:1] != ("sequence_gap",):',
        "if False:",
    ),
    (
        "audit_revision",
        "runtime/journal",
        "if checkpoint_seal(revision, digest, body) != seal:",
        "if False:",
    ),
    (
        "partial_callback",
        "validation",
        "if isinstance(target, partial | partialmethod):",
        "if isinstance(target, partialmethod):",
    ),
    ("bound_partial", "validation", "pending.append(_bound_partial(target))", "pass"),
    ("bound_function", "validation", " or ismethod(target)", ""),
    (
        "callable_target",
        "validation",
        'pending.append(getattr_static(type(target), "__call__", None))',
        "pass",
    ),
    (
        "wrapped_target",
        "validation",
        'pending.append(getattr_static(target, "__wrapped__", None))',
        "pass",
    ),
    (
        "record_post_init",
        "validation",
        '("__new__", "__init__", "__post_init__")',
        '("__new__", "__init__")',
    ),
    ("partial_method", "validation", "isinstance(descriptor, partialmethod)", "False"),
    (
        "partial_record",
        "validation",
        "is_synchronous(getattr(cls, name), cls, name)",
        "is_synchronous(getattr(cls, name))",
    ),
    ("deferred_record", "validation", "not is_synchronous(getattr(cls, name), cls, name)", "False"),
    (
        "session_descriptor",
        "session",
        'raise InvalidError("plugin_signature") from exc',
        'raise InvalidError("not_callable") from exc',
    ),
    ("session_binding", "session", "bind_arguments(function, *([None] * n))", "pass"),
    ("record_binding", "validation", "bind_arguments(cls, **arguments)", "pass"),
    ("record_initializer", "validation", "bind_arguments(cls.__init__, *receiver, **arguments)", "pass"),
    (
        "wrapped_callback",
        "validation",
        "for follow_wrapped in (True, False):",
        "for follow_wrapped in (True,):",
    ),
    ("late_parent_exit", "runtime/worker", "if exit_claim.acquire(blocking=False):", "if True:"),
    (
        "replacement_history",
        "runtime/engine",
        "base = self._base_checkpoint(checkpoint)",
        "base = self._base_checkpoint(checkpoint)\n        tuple(self._store.rows(0, self._checkpoint.offset))",
    ),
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
    ("custom_equality", "values", 'vars(cls).get("__eq__", generated)', "generated"),
    (
        "dynamic_equality",
        "values",
        "equality.__code__.co_qualname != generated.__code__.co_qualname",
        "False",
    ),
    ("record_slots", "values", "tuple(slots) != names", "set(slots) != set(names)"),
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
    ("replay_provider", "assembly", "entry.dist.version,", ""),
    ("replay_contract", "adapter", 'raise core.InvalidError("historical_contract_violation")', "pass"),
    (
        "partial_rule",
        "catalog",
        "if not is_synchronous(fn, owner, name, allow_generator=wrapper):",
        "if False:",
    ),
    (
        "partial_method_rule",
        "catalog",
        "is_synchronous(fn, owner, name, allow_generator=wrapper)",
        "is_synchronous(fn, allow_generator=wrapper)",
    ),
    ("event_generator", "catalog", "allow_generator=wrapper", "allow_generator=True"),
    (
        "rule_descriptor",
        "assembly",
        'raise ModuleError("activation_failed", back.name, type(exc).__name__)',
        'raise ModuleError("activation_failed", back.name, str(exc))',
    ),
    ("plugin_binding", "catalog", "bind_arguments(fn, *([None] * arity))", "pass"),
    (
        "wrapped_decoder",
        "catalog",
        "bind_arguments(fn, *([None] * arity))",
        'if not hasattr(fn, "__wrapped__"):\n            bind_arguments(fn, *([None] * arity))',
    ),
    (
        "event_wrapper_signature",
        "events",
        "synchronous(hook.function, len(hook.argnames), wrapper=hook.wrapper or hook.hookwrapper)",
        "if not hook.wrapper and not hook.hookwrapper:\n        synchronous(hook.function, len(hook.argnames))",
    ),
    ("contract_order", "contracts", "hook.tryfirst or hook.trylast", "False"),
    ("contract_specname", "contracts", 'hook.opts["specname"] is not None', "False"),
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
    ("type_target", "verify", ', "--python-version", version', ""),
    ("assertions", "verify", 'PYTHONOPTIMIZE="0"', 'PYTHONOPTIMIZE="2"'),
    ("runner_optimization", "verify", "if not __debug__:", "if False:"),
    ("rollback_route", "verify", "int(route[3]) == int(route[2]) + 1", "True"),
    ("generic_parameters", "interface", "{_type_parameters(obj)}", ""),
    ("variable_bound", "interface", "if variable.__bound__ is not None:", "if False:"),
    ("method_binding", "interface", "{binding}{key}", "{key}"),
    (
        "ci_triggers",
        "sdkgraph",
        'if _ci_list(workflow["on"]) != sorted(("push", "pull_request", "workflow_dispatch")):',
        "if False:",
    ),
    (
        "exception_suffix",
        "codegraph",
        'if not name.endswith("Error")',
        "if False",
    ),
)


TARGETS = {
    "replay_provider": "tests.test_review.BridgeReplay.test_replay_identity_covers_the_entry_and_validator_individually",
    "replay_contract": "tests.test_review.BridgeReplay.test_historical_contract_violation",
    "gap_marker": "tests.test_review.Persistence.test_missing_sequence_gap",
    "audit_revision": "tests.test_review.Persistence.test_revision_change_preserves_corruption_detection",
    "contract_order": "tests.test_plugins.Plugins.test_order_flags_are_not_contracts",
    "contract_specname": "tests.test_plugins.Plugins.test_order_flags_are_not_contracts",
    "spawn_decode": "tests.test_plugins.Plugins.test_activation_must_fail_before_spawn",
    "spawn_rules": "tests.test_plugins.Plugins.test_activation_must_fail_before_spawn",
    "spawn_record": "tests.test_plugins.Plugins.test_activation_must_fail_before_spawn",
    "validator_name": "tests.test_plugins.Plugins.test_validator_must_be_importable_by_name",
    "missing_contract": "tests.test_plugins.Plugins.test_contract_must_be_present_and_unique",
    "strict_bool": "tests.test_plugins.Plugins.test_validator_must_return_bool",
    "type_target": "tests.test_verify.VerifyChecks.test_types_cover_the_interpreter_running_the_suite",
    "assertions": "tests.test_verify.VerifyChecks.test_verification_cannot_inherit_disabled_assertions",
    "runner_optimization": "tests.test_verify.VerifyChecks.test_optimized_test_process_cannot_certify_a_run",
    "rollback_route": "tests.test_verify.VerifyChecks.test_wheel_check_requires_complete_upgrade_and_rollback",
    "generic_parameters": "tests.test_architecture.Architecture.test_interface_freezes_type_parameter_order_and_count",
    "variable_bound": "tests.test_architecture.Architecture.test_interface_freezes_type_variable_restrictions",
    "method_binding": "tests.test_architecture.Architecture.test_interface_distinguishes_method_bindings",
    "ci_triggers": "tests.test_architecture.Architecture.test_ci_requires_active_triggers_jobs_and_complete_steps",
    "bound_partial": "tests.test_boundaries.Review.test_bound_callbacks_cannot_hide_a_deferred_call",
    "bound_function": "tests.test_boundaries.Review.test_bound_callbacks_cannot_hide_a_deferred_call",
    "callable_target": "tests.test_boundaries.Review.test_bound_callbacks_cannot_hide_a_deferred_call",
    "wrapped_target": "tests.test_boundaries.Review.test_decorated_callbacks_must_be_synchronous_at_every_layer",
    "record_post_init": "tests.test_boundaries.Review.test_wrapped_record_checks_must_finish_before_decoding",
    "event_generator": "tests.test_events.Events.test_only_synchronous_wrappers_may_yield",
    "partial_callback": "tests.test_boundaries.Review.test_partial_callables_must_be_synchronous_before_admission",
    "partial_method": "tests.test_boundaries.Review.test_partial_methods_are_checked_before_binding",
    "partial_record": "tests.test_boundaries.Review.test_partial_record_checks_cannot_silently_skip_validation",
    "partial_method_rule": "tests.test_plugins.Plugins.test_partial_method_rules_cannot_hide_a_deferred_call",
    "deferred_record": "tests.test_boundaries.Review.test_record_construction_must_complete_synchronously",
    "session_descriptor": "tests.test_boundaries.Review.test_invalid_rule_descriptors_fail_during_validation",
    "partial_rule": "tests.test_plugins.Plugins.test_partial_rules_are_checked_before_activation",
    "rule_descriptor": "tests.test_plugins.Plugins.test_broken_rule_descriptors_fail_only_the_selected_provider",
    "session_binding": "tests.test_boundaries.Review.test_parameter_binding_does_not_require_type_imports",
    "record_binding": "tests.test_boundaries.Review.test_record_binding_does_not_require_type_imports",
    "record_initializer": "tests.test_boundaries.Review.test_record_initializer_must_accept_the_stored_fields",
    "wrapped_callback": "tests.test_boundaries.Review.test_decorated_callbacks_must_accept_the_actual_call",
    "wrapped_decoder": "tests.test_plugins.Plugins.test_decorated_decoder_must_accept_the_actual_call",
    "dynamic_equality": "tests.test_values.Values.test_generated_and_user_equality_in_dynamic_modules_are_distinct",
    "plugin_binding": "tests.test_plugins.Plugins.test_activation_must_fail_before_spawn",
    "late_parent_exit": "tests.test_worker_faults.WorkerFaults.test_late_parent_exit_does_not_interrupt_worker_cleanup",
    "replacement_history": "tests.test_host.Host.test_full_replay_replacement_uses_committed_memory_checkpoint",
    "worker_snapshot": "tests.test_host.Host.test_inconsistent_snapshot_cannot_be_committed",
    "batch_result_code": "tests.test_batch.Batch.test_oversized_results_replace_worker_without_committing_batch",
    "runtime_offset": "tests.test_host.Host.test_runtime_rejects_exhausted_offset_before_worker",
    "event_wrapper_signature": "tests.test_events.Events.test_wrapper_signatures_are_checked_before_delivery",
    "event_result_required": "tests.test_events.Events.test_real_pluggy_manager_and_registration_are_local",
    "event_specname": "tests.test_events.Events.test_real_pluggy_manager_and_registration_are_local",
    "exception_suffix": "tests.test_architecture.Architecture.test_exception_names_follow_pep8",
}


def execute(folder, only=None, *, bridge=False, extra=()):
    names = ("plugins",) if bridge else ("session", "boundaries", "recovery", "values", "budget")
    tests = ["tests.test_" + name for name in names]
    tests.extend(target for target in sorted(set(extra)) if target.rsplit(".", 2)[0] not in tests)
    flags = [] if bridge else ["-S"]
    return run(
        [
            executable,
            *flags,
            "-B",
            "-X",
            "utf8",
            "-m",
            "tools.verify",
            "--tests",
            *([only] if only else tests),
        ],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf8",
        timeout=120,
        check=False,
    )


def detect(folder, cases, package, *, bridge):
    extra = [TARGETS[title] for title, *_ in cases if title in TARGETS]
    baseline = execute(folder, bridge=bridge, extra=extra)
    if baseline.returncode or not verify.unittest_summary(baseline.stderr):
        raise RuntimeError(f"baseline_failed\n{baseline.stderr}")
    caught = 0
    for title, module, a, b in cases:
        path = folder / package / (module + ".py")
        original = path.read_text("utf8")
        if original.count(a) != 1:
            raise RuntimeError(title)
        path.write_text(original.replace(a, b), encoding="utf8")
        result = execute(folder, TARGETS.get(title), bridge=bridge)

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
        copyfile(ROOT / "pyproject.toml", folder / "pyproject.toml")
        for name in ("blind_fate", "sdk", ".github"):
            copytree(ROOT / name, folder / name)
        for name in ("tests", "tools"):
            copytree(TOOL_ROOT / name, folder / name)
        caught = detect(folder, CASES, "blind_fate", bridge=False)
        caught += detect(folder, BRIDGE_CASES, "sdk/bridge/blind_fate_bridge", bridge=True)
        caught += detect(folder, ARCHITECTURE_CASES, "tools", bridge=False)
    total = len(CASES) + len(BRIDGE_CASES) + len(ARCHITECTURE_CASES)
    print("detected", caught, "of", total)
    return int(caught != total)


if __name__ == "__main__":
    raise SystemExit(main())
