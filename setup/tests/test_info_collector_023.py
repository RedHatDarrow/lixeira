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


def make_process(
    root: Path,
    pid: int,
    cgroup: str,
    *,
    comm: str = "demo-app",
    starttime: int = 100,
    executable_target: str | None = None,
    argv: tuple[str, ...] | None = ("/usr/bin/demo",),
) -> Path:
    directory = root / str(pid)
    directory.mkdir()
    (directory / "comm").write_text(comm + "\n", encoding="ascii")
    (directory / "stat").write_text(proc_stat_text(pid, comm, starttime), encoding="ascii")
    (directory / "cgroup").write_text("0::" + cgroup + "\n", encoding="ascii")
    if executable_target is not None:
        (directory / "exe").symlink_to(executable_target)
    if argv is not None:
        (directory / "cmdline").write_bytes(
            b"\\0".join(argument.encode("utf-8") for argument in argv) + b"\\0"
        )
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

    def test_executable_origin_classifier_returns_only_fixed_categories(self):
        cases = (
            ("/usr/bin/AppImageUpdate", "APPIMAGE_UPDATE_TOOL"),
            ("/tmp/.mount_AppManager-random/usr/bin/AppManager (deleted)", "APPMANAGER_APPIMAGE_MOUNT"),
            ("/tmp/.mount_other-random/AppRun", "APPIMAGE_MOUNT"),
            ("/home/private/Downloads/tool.AppImage", "APPIMAGE_FILE"),
            ("/usr/bin/firefox", "OTHER"),
            ("relative/AppRun", "INVALID"),
            ("/tmp/bad\npath", "INVALID"),
        )
        for target, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(MODULE.executable_origin_code("PASS", target), expected)
        self.assertEqual(MODULE.executable_origin_code("PERMISSION_DENIED", ""), "UNAVAILABLE")
        self.assertEqual(MODULE.executable_origin_code("INVALID", ""), "INVALID")

    def test_background_update_mode_matches_only_exact_two_argument_signature(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            process = make_process(
                root, 480,
                "/" + "/".join((*MODULE.PROC_AUDIT.user_cgroup_root(os.getuid()), "app.slice", "test.scope")),
                argv=("/home/private/AppManager.AppImage", "--background-update"),
            )
            fd = os.open(process, MODULE.DIR_FLAGS)
            try:
                self.assertEqual(MODULE.read_proc_background_update_mode(fd), ("PASS", True))
            finally:
                os.close(fd)

            (process / "cmdline").write_bytes(
                b"/usr/bin/editor\\0--background-update\\0extra-private-value\\0"
            )
            fd = os.open(process, MODULE.DIR_FLAGS)
            try:
                self.assertEqual(MODULE.read_proc_background_update_mode(fd), ("PASS", False))
            finally:
                os.close(fd)

    def test_background_update_mode_rejects_malformed_or_unbounded_argv0(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            process = make_process(root, 481, "/test.scope", argv=None)
            (process / "cmdline").write_bytes(b"/usr/bin/app\\0--background-update")
            fd = os.open(process, MODULE.DIR_FLAGS)
            try:
                self.assertEqual(MODULE.read_proc_background_update_mode(fd), ("INVALID", False))
            finally:
                os.close(fd)

            (process / "cmdline").write_bytes(
                (b"x" * (MODULE.MAX_COMMAND_LINE_ARG0_BYTES + 1)) + b"\\0--background-update\\0"
            )
            fd = os.open(process, MODULE.DIR_FLAGS)
            try:
                self.assertEqual(MODULE.read_proc_background_update_mode(fd), ("INVALID", False))
            finally:
                os.close(fd)

    def test_proc_scan_identifies_appmanager_background_update_mode_without_persisting_argv(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "app-private-app-123.scope"
            group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(unit, group, "READY", "APP", "NONE", "app.slice")
            process_path = "/home/private/AppManager.AppImage"
            private_token = "private-token"
            target = f"/tmp/.mount_AppManager-{private_token}/usr/bin/AppManager (deleted)"
            make_process(
                root, 482, "/" + "/".join(group),
                executable_target=target,
                argv=(process_path, "--background-update"),
            )
            stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)

        self.assertEqual(state, "PASS")
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].background_update_code, "YES")
        rendered = "\\n".join(MODULE.render_candidate_details([candidate], observations))
        self.assertIn("appmanager_background_update_mode=YES:1", rendered)
        for private_value in (process_path, private_token, "--background-update"):
            self.assertNotIn(private_value, rendered)

    def test_background_update_mode_change_during_snapshot_is_unverified(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "app-private-app-123.scope"
            group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(unit, group, "READY", "APP", "NONE", "app.slice")
            make_process(root, 483, "/" + "/".join(group))
            with patch.object(MODULE, "read_proc_background_update_mode", side_effect=[
                ("PASS", False), ("PASS", True),
            ]):
                stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)

        self.assertEqual(state, "PASS")
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].background_update_code, "UNVERIFIED")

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

    def test_query_failure_reason_is_fixed_and_report_is_self_contained(self):
        uid = os.getuid()
        unit = "uruntime-AppManager-1471.scope"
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
        self.assertIn(
            "scope_candidate_01: family=APP_MANAGER_RUNTIME,prefix=URUNTIME,"
            "query=COMMAND_NONZERO_EXIT,slice=UNAVAILABLE,oom=UNAVAILABLE,processes=0",
            report,
        )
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
            first = make_process(root, 501, prefix + "/" + unit, comm="demo-app")
            (first / "comm").unlink()
            make_process(root, 502, prefix + "/" + unit + "/worker", comm="helper")
            unrelated = make_process(root, 503, prefix + "/another.scope", comm="unrelated")
            (unrelated / "comm").unlink()
            stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)

        self.assertEqual(state, "PASS")
        self.assertEqual(len(observations), 2)
        self.assertEqual({item.unit for item in observations}, {unit})
        self.assertEqual(stats["proc_matching_processes_total"], 2)

    def test_proc_scan_classifies_appimage_origin_without_persisting_executable_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "uruntime-fuse-AppManager-123.scope"
            group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(unit, group, "READY", "APP", "NONE", "app.slice")
            target = "/tmp/.mount_AppManager-private-token/usr/bin/AppManager (deleted)"
            make_process(root, 504, "/" + "/".join(group), executable_target=target)
            stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)

        self.assertEqual(state, "PASS")
        self.assertEqual(stats["proc_matching_processes_total"], 1)
        self.assertEqual(observations[0].executable_code, "APPMANAGER_APPIMAGE_MOUNT")
        detail = "\n".join(MODULE.render_candidate_details([candidate], observations))
        self.assertIn("APPMANAGER_APPIMAGE_MOUNT:1", detail)
        self.assertNotIn("/tmp/", detail)
        self.assertNotIn("private-token", detail)
        self.assertNotIn("AppManager", detail)

    def test_executable_change_during_process_snapshot_is_unverified(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            unit = "app-private-app-123.scope"
            group = (*MODULE.PROC_AUDIT.user_cgroup_root(uid), "app.slice", unit)
            candidate = MODULE.ScopeCandidate(unit, group, "READY", "APP", "NONE", "app.slice")
            make_process(root, 505, "/" + "/".join(group))
            with patch.object(MODULE, "read_proc_executable_target", side_effect=[
                ("PASS", "/usr/bin/AppRun"),
                ("PASS", "/tmp/.mount_other/AppRun"),
            ]):
                stats, observations, state = MODULE.scan_proc_once([candidate], root, uid)

        self.assertEqual(state, "PASS")
        self.assertEqual(len(observations), 1)
        self.assertEqual(observations[0].executable_code, "UNVERIFIED")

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
        observations = [MODULE.ProcessAssociation(987654, 123456, private_unit)]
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
        self.assertIn(
            "proc_executable_origin_distribution: APPIMAGE_UPDATE_TOOL=0,APPMANAGER_APPIMAGE_MOUNT=0,"
            "APPIMAGE_MOUNT=0,APPIMAGE_FILE=0,OTHER=0,UNAVAILABLE=1,UNVERIFIED=0,INVALID=0",
            report,
        )
        self.assertIn(
            "proc_appmanager_background_update_mode_distribution: "
            "YES=0,NO=0,UNAVAILABLE=1,UNVERIFIED=0,INVALID=0",
            report,
        )
        self.assertIn("scope_policy_slice_distribution: APP=1", report)
        self.assertIn("scope_policy_oom_distribution: NONE=1", report)
        self.assertIn("scope_app_prefix_total: 1", report)
        self.assertIn("scope_app_prefix_other_policy_total: 1", report)
        self.assertIn(
            "scope_candidate_01: family=APP_OTHER,prefix=APP,query=READY,slice=APP,oom=NONE,processes=1,"
            "executables=APPIMAGE_UPDATE_TOOL:0,APPMANAGER_APPIMAGE_MOUNT:0,APPIMAGE_MOUNT:0,"
            "APPIMAGE_FILE:0,OTHER:0,UNAVAILABLE:1,UNVERIFIED:0,INVALID:0,"
            "appmanager_background_update_mode=YES:0,NO:0,UNAVAILABLE:1,UNVERIFIED:0,INVALID:0",
            report,
        )
        self.assertIn("unit_family_codes_persisted_as_fixed_categories: YES", report)
        self.assertIn("process_executable_paths_or_names_written: NO", report)
        self.assertIn("process_executable_origins_persisted_as_fixed_buckets: YES", report)
        self.assertIn("appmanager_background_update_mode_persisted_as_fixed_buckets: YES", report)
        self.assertIn("raw_command_line_contents_written: NO", report)
        self.assertNotIn("--background-update", report)
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        for private_value in ("987654", "123456", "private-app", private_unit, "user-1000", "/user.slice", "ControlGroup="):
            self.assertNotIn(private_value, report)

    def test_unit_family_codes_are_fixed_and_cover_known_families(self):
        self.assertEqual(MODULE.unit_family_code(r"app-desktop\x2dplus-915184.scope"), "DESKTOP_PLUS")
        self.assertEqual(MODULE.unit_family_code("uruntime-AppManager-1471.scope"), "APP_MANAGER_RUNTIME")
        self.assertEqual(MODULE.unit_family_code("uruntime-fuse-AppManager-1471.scope"), "APP_MANAGER_FUSE_RUNTIME")
        self.assertEqual(MODULE.unit_family_code("tmux-spawn-123.scope"), "TMUX_SPAWN")
        self.assertEqual(MODULE.unit_family_code("app-private.scope"), "APP_OTHER")
        self.assertEqual(MODULE.unit_family_code("unknown-private.scope"), "OTHER")
        self.assertEqual(MODULE.unit_prefix_code("uruntime-AppManager-1471.scope"), "URUNTIME")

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
