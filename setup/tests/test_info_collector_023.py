from __future__ import annotations

import importlib.util
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/023_auditar_scopes_process_cgroups_readonly.py"
SPEC = importlib.util.spec_from_file_location("unknown_scope_proc_cgroup_audit", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load unknown-scope process collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def proc_stat_text(pid: int, comm: str = "demo", starttime: int = 100) -> str:
    fields = ["S", "1"] + ["0"] * 17 + [str(starttime)] + ["0"] * 4
    return f"{pid} ({comm}) " + " ".join(fields) + "\n"


def make_process(root: Path, pid: int, cgroup: str, *, comm: str = "demo-app", starttime: int = 100) -> Path:
    directory = root / str(pid)
    directory.mkdir()
    (directory / "comm").write_text(comm + "\n", encoding="ascii")
    (directory / "stat").write_text(proc_stat_text(pid, comm, starttime), encoding="ascii")
    (directory / "cgroup").write_text("0::" + cgroup + "\n", encoding="ascii")
    return directory


class UnknownScopeProcCgroupCollectorTests(unittest.TestCase):
    def test_scope_listing_and_show_commands_are_read_only(self):
        listing = MODULE.list_scopes_command()
        self.assertEqual(listing[:4], ["systemctl", "--user", "--no-pager", "list-units"])
        self.assertIn("--type=scope", listing)
        showing = MODULE.show_scope_command("app-private-app-123.scope")
        self.assertIn("show", showing)
        self.assertIn("--", showing)
        self.assertEqual(showing[-1], "app-private-app-123.scope")
        self.assertIn("-p", showing)
        self.assertIn("Slice", showing)
        self.assertIn("ManagedOOMPreference", showing)
        for forbidden in ("start", "stop", "restart", "daemon-reload", "set-property", "kill"):
            self.assertNotIn(forbidden, listing + showing)
        for bad in ("bad\nunit.scope", "../scope.scope", "bad name.scope", "bad\tunit.scope"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                MODULE.show_scope_command(bad)

    def test_parse_properties_requires_unique_fixed_fields(self):
        valid = (
            "Id=app-private-app-123.scope\n"
            "ActiveState=active\n"
            "ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-private-app-123.scope\n"
            "Slice=app-graphical.slice\n"
            "ManagedOOMPreference=none\n"
        )
        parsed = MODULE.parse_scope_properties(valid)
        self.assertEqual(parsed["ActiveState"], "active")
        self.assertEqual(parsed["Slice"], "app-graphical.slice")
        self.assertEqual(parsed["ManagedOOMPreference"], "none")
        self.assertIsNone(MODULE.parse_scope_properties(valid + "ActiveState=inactive\n"))
        self.assertIsNone(MODULE.parse_scope_properties("Id=app-private-app-123.scope\n"))
        self.assertEqual(
            set(parsed),
            {"Id", "ActiveState", "ControlGroup", "Slice", "ManagedOOMPreference"},
        )
        self.assertEqual(
            set(MODULE.parse_scope_properties(valid.split("Slice=")[0])),
            {"Id", "ActiveState", "ControlGroup"},
        )

    def test_control_group_must_be_under_exact_user_root_and_end_in_unit(self):
        uid = os.getuid()
        root = "/" + "/".join((*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice"))
        unit = "app-private-app-123.scope"
        self.assertEqual(
            MODULE.parse_control_group(root + "/" + unit, uid, unit),
            (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit),
        )
        self.assertIsNone(MODULE.parse_control_group("/system.slice/" + unit, uid, unit))
        self.assertIsNone(MODULE.parse_control_group(root + "/different.scope", uid, unit))
        self.assertIsNone(MODULE.parse_control_group(root + "/../" + unit, uid, unit))
        self.assertIsNone(MODULE.parse_control_group(root + "/" + unit + "/", uid, unit))

    def test_path_match_uses_components_and_not_string_prefixes(self):
        scope = ("user.slice", "user-1000.slice", "user@1000.service", "app.slice", "unknown.scope")
        self.assertTrue(MODULE.path_matches_scope(scope, scope))
        self.assertTrue(MODULE.path_matches_scope(scope + ("worker",), scope))
        self.assertFalse(MODULE.path_matches_scope(scope[:-1] + ("unknown.scope-other",), scope))
        self.assertFalse(MODULE.path_matches_scope(scope[:-1], scope))

    def test_unknown_scope_resolver_uses_existing_allowlist_and_queries_controlgroup(self):
        uid = os.getuid()
        unit = "app-private-app-123.scope"
        control_group = "/" + "/".join((*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit))
        listing = (
            "kitty-1-0.scope loaded active running Kitty\n"
            f"{unit} loaded active running unknown description\n"
            "init.scope loaded active running init\n"
        )
        properties = (
            f"Id={unit}\nActiveState=active\nControlGroup={control_group}\n"
            "Slice=app.slice\nManagedOOMPreference=none\n"
        )
        with patch.object(MODULE, "run_command", side_effect=[
            MODULE.CommandResult(0, listing),
            MODULE.CommandResult(0, properties),
        ]) as runner:
            state, candidates, stats = MODULE.resolve_unknown_scopes(env={}, uid=uid)
        self.assertEqual(state, "PASS")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].control_group[-1], unit)
        self.assertEqual(candidates[0].slice_code, "APP")
        self.assertEqual(candidates[0].oom_code, "NONE")
        self.assertEqual(candidates[0].slice_label, "app.slice")
        self.assertEqual(stats["scope_known_allowlist_total"], 1)
        self.assertEqual(stats["scope_unknown_candidates_total"], 1)
        self.assertEqual(stats["scope_query_passed_total"], 1)
        self.assertEqual(stats["scope_query_failed_total"], 0)
        self.assertEqual(stats["scope_policy_slice_unavailable_total"], 0)
        self.assertEqual(stats["scope_policy_oom_unavailable_total"], 0)
        self.assertEqual(runner.call_count, 2)
        self.assertNotIn(unit, str(stats))

    def test_query_failure_reason_is_fixed_and_scope_identity_is_terminal_only(self):
        uid = os.getuid()
        unit = "app-private-app-123.scope"
        listing = f"{unit} loaded active running unknown description\\n"
        failure_output = "Failed to get properties: private bus diagnostic"
        with patch.object(MODULE, "run_command", side_effect=[
            MODULE.CommandResult(0, listing),
            MODULE.CommandResult(1, failure_output),
        ]) as runner:
            state, candidates, stats = MODULE.resolve_unknown_scopes(env={}, uid=uid)
        self.assertEqual(state, "PASS")
        self.assertEqual(runner.call_count, 2)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].unit, unit)
        self.assertEqual(candidates[0].query_state, "COMMAND_NONZERO_EXIT")
        self.assertEqual(stats["scope_query_failed_total"], 1)
        self.assertEqual(stats["scope_query_command_nonzero_exit_total"], 1)
        terminal = MODULE.render_terminal_candidates(candidates, [])
        self.assertIn(unit, terminal)
        self.assertIn("consulta=COMMAND_NONZERO_EXIT", terminal)
        scope_stats = {
            "scope_units_listed_total": 1,
            "scope_known_allowlist_total": 0,
            "scope_unknown_candidates_total": 1,
            "scope_query_passed_total": 0,
            "scope_query_failed_total": 1,
            **{key: 0 for key in MODULE.QUERY_FAILURE_STATS.values()},
            "scope_query_command_nonzero_exit_total": 1,
            "scope_policy_slice_unavailable_total": 0,
            "scope_policy_oom_unavailable_total": 0,
            "scope_control_group_invalid_total": 0,
            "scope_outside_user_tree_total": 0,
            "scope_duplicate_control_group_total": 0,
            "scope_candidate_limit_exceeded_total": 0,
        }
        report = MODULE.render_report(
            collected_at="2026-12-29T00:00:00+00:00",
            environment_state_value="READY",
            scope_list_state="PASS",
            scope_stats=scope_stats,
            candidates=candidates,
            proc_scan_state="PASS",
            proc_stats=MODULE.empty_proc_stats(),
            observations=[],
        )
        self.assertIn("scope_query_failed_total: 1", report)
        self.assertNotIn(unit, report)
        self.assertNotIn(failure_output, report)

    def test_query_failure_classifier_separates_execution_failures(self):
        cases = [
            (MODULE.CommandResult(None, timed_out=True), "COMMAND_TIMEOUT"),
            (MODULE.CommandResult(None, spawn_error=True), "COMMAND_SPAWN_ERROR"),
            (MODULE.CommandResult(0, output_limit=True), "COMMAND_OUTPUT_LIMIT"),
            (MODULE.CommandResult(1), "COMMAND_NONZERO_EXIT"),
        ]
        for result, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(MODULE.scope_query_command_failure(result), expected)

    def test_failed_candidates_do_not_enter_policy_buckets(self):
        candidates = [
            MODULE.ScopeCandidate("app-policy-failed.scope", None, "COMMAND_NONZERO_EXIT"),
            MODULE.ScopeCandidate(
                "app-control-invalid.scope", None, "CONTROL_GROUP_INVALID",
                "APP", "NONE", "app.slice",
            ),
        ]
        summary = MODULE.scope_policy_summary(candidates)
        self.assertEqual(summary["app_prefix_total"], 1)
        self.assertEqual(summary["slice_counts"]["APP"], 1)
        self.assertEqual(summary["oom_counts"]["NONE"], 1)

    def test_duplicate_candidate_mapping_is_treated_as_ambiguous(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "app-private-app-123.scope"
            path = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(
                unit, path, "READY", "APP", "NONE", "app.slice"
            )
            make_process(root, 599, "/" + "/".join(path))
            stats, observations, state = MODULE.scan_proc_once(
                [candidate, candidate], root, uid
            )
        self.assertEqual(state, "PASS")
        self.assertEqual(observations, [])
        self.assertEqual(stats["proc_matching_process_ambiguous_total"], 1)

    def test_proc_scan_matches_only_processes_in_candidate_scope(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "app-private-app-123.scope"
            prefix = "/" + "/".join((*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice"))
            group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(
                unit, group, "READY", "APP", "NONE", "app.slice"
            )
            make_process(root, 501, prefix + "/" + unit, comm="demo-app")
            make_process(root, 502, prefix + "/" + unit + "/worker", comm="helper")
            unrelated = make_process(root, 503, prefix + "/another.scope", comm="unrelated")
            (unrelated / "comm").unlink()
            stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)

        self.assertEqual(state, "PASS")
        self.assertEqual(len(observations), 2)
        self.assertEqual({item.unit for item in observations}, {unit})
        self.assertEqual({item.comm_label for item in observations}, {"demo-app", "helper"})
        self.assertEqual(stats["proc_matching_processes_total"], 2)
        self.assertEqual(stats["proc_matching_process_comm_read_failed_total"], 0)

    def test_proc_scan_rejects_process_if_cgroup_is_outside_candidate(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "app-private-app-123.scope"
            group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(
                unit, group, "READY", "APP", "NONE", "app.slice"
            )
            other = "/" + "/".join((*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", "not-this.scope"))
            make_process(root, 601, other)
            stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)
        self.assertEqual(state, "PASS")
        self.assertEqual(observations, [])
        self.assertEqual(stats["proc_matching_processes_total"], 0)

    def test_report_contains_only_fixed_counts_and_states(self):
        uid = os.getuid()
        private_unit = "app-private-26cf04ff-55a2-4553-aa7b-4a8e315a8ce9.scope"
        group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", private_unit)
        candidates = [
            MODULE.ScopeCandidate(private_unit, group, "READY", "APP", "NONE", "app.slice")
        ]
        observations = [MODULE.ProcessAssociation(987654, 123456, private_unit, "private-app")]
        scope_stats = {
            "scope_units_listed_total": 1,
            "scope_known_allowlist_total": 0,
            "scope_unknown_candidates_total": 1,
            "scope_query_passed_total": 1,
            "scope_query_failed_total": 0,
            **{key: 0 for key in MODULE.QUERY_FAILURE_STATS.values()},
            "scope_policy_slice_unavailable_total": 0,
            "scope_policy_oom_unavailable_total": 0,
            "scope_control_group_invalid_total": 0,
            "scope_outside_user_tree_total": 0,
            "scope_duplicate_control_group_total": 0,
            "scope_candidate_limit_exceeded_total": 0,
        }
        report = MODULE.render_report(
            collected_at="2026-12-29T00:00:00+00:00",
            environment_state_value="READY",
            scope_list_state="PASS",
            scope_stats=scope_stats,
            candidates=candidates,
            proc_scan_state="PASS",
            proc_stats=MODULE.empty_proc_stats(),
            observations=observations,
        )
        self.assertIn("scope_candidates_with_process_total: 1", report)
        self.assertIn("scope_process_association_total: 1", report)
        self.assertIn("scope_policy_slice_distribution: APP=1", report)
        self.assertIn("scope_policy_oom_distribution: NONE=1", report)
        self.assertIn("scope_app_prefix_total: 1", report)
        self.assertIn("scope_app_prefix_other_policy_total: 1", report)
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        for private_value in ("987654", "123456", "private-app", private_unit, "user-1000", "/user.slice", "ControlGroup="):
            self.assertNotIn(private_value, report)

    def test_terminal_view_is_local_only_and_sanitizes_process_labels(self):
        unit = "app-private-app-123.scope"
        group = ("user.slice", "user-1000.slice", "user@1000.service", "app.slice", unit)
        candidates = [
            MODULE.ScopeCandidate(unit, group, "READY", "APP", "NONE", "app.slice")
        ]
        observations = [
            MODULE.ProcessAssociation(99, 100, unit, "safe-app"),
            MODULE.ProcessAssociation(100, 101, unit, "LABEL_NOT_DISPLAYED"),
        ]
        terminal = MODULE.render_terminal_candidates(candidates, observations)
        self.assertIn(unit, terminal)
        self.assertIn("safe-app", terminal)
        self.assertIn("Slice=app.slice", terminal)
        self.assertIn("ManagedOOMPreference=none", terminal)
        self.assertIn("LABEL_NOT_DISPLAYED", terminal)
        self.assertNotIn("99", terminal)
        self.assertNotIn("/user.slice", terminal)

    def test_policy_buckets_never_persist_or_display_unsafe_values(self):
        self.assertEqual(MODULE.slice_code("app.slice"), "APP")
        self.assertEqual(MODULE.slice_code("app-desktop-plus.slice"), "OTHER")
        self.assertEqual(MODULE.slice_code(None), "UNAVAILABLE")
        self.assertEqual(MODULE.oom_code("none"), "NONE")
        self.assertEqual(MODULE.oom_code("sensitive-value"), "OTHER")
        self.assertEqual(MODULE.safe_slice_label("app-desktop-plus.slice"), "app-desktop-plus.slice")
        self.assertEqual(MODULE.safe_slice_label("bad/name.slice"), "OTHER")
        self.assertEqual(MODULE.safe_slice_label(None), "UNAVAILABLE")

    def test_policy_missing_properties_are_reported_as_unavailable(self):
        uid = os.getuid()
        unit = "app-private-app-123.scope"
        control_group = "/" + "/".join((*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit))
        listing = f"{unit} loaded active running unknown description\n"
        properties = f"Id={unit}\nActiveState=active\nControlGroup={control_group}\n"
        with patch.object(MODULE, "run_command", side_effect=[
            MODULE.CommandResult(0, listing),
            MODULE.CommandResult(0, properties),
        ]):
            state, candidates, stats = MODULE.resolve_unknown_scopes(env={}, uid=uid)
        self.assertEqual(state, "PASS")
        self.assertEqual(candidates[0].slice_code, "UNAVAILABLE")
        self.assertEqual(candidates[0].oom_code, "UNAVAILABLE")
        self.assertEqual(stats["scope_policy_slice_unavailable_total"], 1)
        self.assertEqual(stats["scope_policy_oom_unavailable_total"], 1)

    def test_policy_summary_separates_app_prefix_from_other_scopes(self):
        items = [
            MODULE.ScopeCandidate("app-default.scope", None, "READY", "APP_GRAPHICAL", "NONE", "app-graphical.slice"),
            MODULE.ScopeCandidate("app-custom.scope", None, "READY", "APP", "NONE", "app.slice"),
            MODULE.ScopeCandidate("uruntime-helper.scope", None, "READY", "APP", "NONE", "app.slice"),
        ]
        summary = MODULE.scope_policy_summary(items)
        self.assertEqual(summary["app_prefix_total"], 2)
        self.assertEqual(summary["app_prefix_graphical_none_total"], 1)
        self.assertEqual(summary["app_prefix_other_policy_total"], 1)

    def test_invalid_process_comm_is_not_displayed_as_supplied(self):
        self.assertEqual(MODULE.safe_comm_label("private app"), "LABEL_NOT_DISPLAYED")
        self.assertEqual(MODULE.safe_comm_label("safe_name-1"), "safe_name-1")
        self.assertEqual(MODULE.safe_comm_label("line\nbreak"), "LABEL_NOT_DISPLAYED")

    def test_report_writer_is_private_unique_and_rejects_symlink_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            report_dir = base / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o700)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                first = MODULE.write_report("safe\n")
                second = MODULE.write_report("safe\n")
            self.assertNotEqual(first, second)
            self.assertEqual(stat.S_IMODE(first.stat().st_mode), 0o600)
            outside = base / "outside"
            outside.mkdir()
            link = base / "link"
            link.symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "REPORT_DIR", link / "reports"), self.assertRaisesRegex(OSError, "unsafe report path"):
                MODULE.write_report("must not be written\n")


if __name__ == "__main__":
    unittest.main()
