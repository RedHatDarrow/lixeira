from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT_ROOT / "tools" / "info" / "017_diagnosticar_io_controller_readonly.py"
SPEC = importlib.util.spec_from_file_location("io_controller_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load IO-controller collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class IoControllerCollectorTests(unittest.TestCase):
    def test_commands_are_read_only_and_use_fixed_properties(self) -> None:
        show = MODULE.show_argv("app-example-123.scope")
        root = MODULE.show_argv("-.slice", ("Id", "ControlGroup"))
        listing = MODULE.list_argv("scope")
        self.assertIn("--user", show)
        self.assertIn("--", show)
        self.assertEqual(show[-1], "app-example-123.scope")
        self.assertEqual(root[-1], "-.slice")
        self.assertIn("--type=scope", listing)
        joined = show + root + listing
        for forbidden in ("set-property", "daemon-reload", "start", "stop", "restart", "--install", "--rollback"):
            self.assertNotIn(forbidden, joined)
        with self.assertRaises(ValueError):
            MODULE.list_argv("timer")
        with self.assertRaises(ValueError):
            MODULE.show_argv("../../bad.scope")

    def test_controller_list_parser_handles_available_and_enabled_formats(self) -> None:
        self.assertEqual(MODULE.parse_controller_list("cpu io memory pids\n", allow_prefix=False), frozenset({"cpu", "io", "memory", "pids"}))
        self.assertEqual(MODULE.parse_controller_list("+cpu +io +memory\n", allow_prefix=True), frozenset({"cpu", "io", "memory"}))
        self.assertEqual(MODULE.parse_controller_list("cpu io\n", allow_prefix=True), frozenset({"cpu", "io"}))
        self.assertEqual(MODULE.parse_controller_list("  \n", allow_prefix=False), frozenset())
        self.assertIsNone(MODULE.parse_controller_list("+io", allow_prefix=False))
        self.assertIsNone(MODULE.parse_controller_list("io io", allow_prefix=False))
        self.assertIsNone(MODULE.parse_controller_list("io;memory", allow_prefix=False))
        self.assertIsNone(MODULE.parse_controller_list("-io", allow_prefix=True))

    def test_uid_paths_are_fixed_and_include_expected_slice_ancestry(self) -> None:
        uid = 1000
        paths = MODULE.target_parts(uid)
        root = ("user.slice", f"user-{uid}.slice", f"user@{uid}.service")
        self.assertEqual(paths["CGROUP_ROOT"], ())
        self.assertEqual(paths["USER_SLICE"], ("user.slice",))
        self.assertEqual(paths["USER_UID_SLICE"], root[:2])
        self.assertEqual(paths["USER_MANAGER_SERVICE"], root)
        self.assertEqual(paths["APP_GRAPHICAL"], root + ("app.slice", "app-graphical.slice"))
        with self.assertRaises(ValueError):
            MODULE.target_parts(0)

    def test_control_group_validation_rejects_traversal_and_wrong_tree(self) -> None:
        valid = "/user.slice/user-1000.slice/user@1000.service/app.slice/app-example-123.scope"
        self.assertEqual(MODULE.safe_control_group(valid)[-1], "app-example-123.scope")
        self.assertIsNone(MODULE.safe_control_group("/system.slice/example.service"))
        self.assertIsNone(MODULE.safe_control_group("/user.slice/../etc"))
        self.assertIsNone(MODULE.safe_control_group("user.slice/user-1000.slice"))
        self.assertIsNone(MODULE.safe_control_group(valid, "/user.slice/user-2000.slice"))

    def test_unit_parent_is_verified_only_for_direct_child_of_expected_slice(self) -> None:
        root = ("user.slice", "user-1000.slice", "user@1000.service")
        good = "/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-example-77.scope"
        props = {"Slice": "app-graphical.slice"}
        self.assertEqual(MODULE.expected_parent_code(props, good, root), "APP_GRAPHICAL")
        nested = good + "/child.scope"
        self.assertIsNone(MODULE.expected_parent_code(props, nested, root))
        wrong_slice = good.replace("app-graphical.slice", "app-interactive.slice")
        self.assertIsNone(MODULE.expected_parent_code(props, wrong_slice, root))
        outside = "/system.slice/app-example.scope"
        self.assertIsNone(MODULE.expected_parent_code(props, outside, root))

    def test_cgroup_reader_reads_allowlisted_files_with_nofollow_walk(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "user.slice" / "user-1000.slice" / "user@1000.service" / "app.slice"
            path.mkdir(parents=True)
            (path / "cgroup.controllers").write_text("cpu io memory\n", encoding="ascii")
            (path / "cgroup.subtree_control").write_text("+cpu +io\n", encoding="ascii")
            parts = ("user.slice", "user-1000.slice", "user@1000.service", "app.slice")
            with patch.object(MODULE, "CGROUP_ROOT", root):
                state, content = MODULE.read_cgroup_file(parts, "cgroup.controllers")
                enabled_state, enabled = MODULE.read_cgroup_file(parts, "cgroup.subtree_control")
            self.assertEqual((state, content), ("PASS", "cpu io memory"))
            self.assertEqual((enabled_state, enabled), ("PASS", "+cpu +io"))
            with self.assertRaises(ValueError):
                MODULE.read_cgroup_file(parts, "io.stat")

    def test_cgroup_reader_rejects_oversized_controller_files(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "user.slice"
            path.mkdir()
            (path / "cgroup.controllers").write_text("cpu " + ("x" * (MODULE.MAX_FILE_BYTES + 10)), encoding="ascii")
            with patch.object(MODULE, "CGROUP_ROOT", root):
                state, content = MODULE.read_cgroup_file(("user.slice",), "cgroup.controllers")
            self.assertEqual(state, "OUTPUT_LIMIT")
            self.assertEqual(content, "")

    def test_cgroup_reader_rejects_symlink_component(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            (outside / "cgroup.controllers").write_text("cpu io\n", encoding="ascii")
            (root / "user.slice").symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "CGROUP_ROOT", root):
                state, content = MODULE.read_cgroup_file(("user.slice",), "cgroup.controllers")
            self.assertEqual(state, "UNAVAILABLE")
            self.assertEqual(content, "")

    def test_parser_rejects_duplicate_properties(self) -> None:
        raw = "Id=app-example.scope\nActiveState=active\nSlice=app.slice\nControlGroup=/user.slice/x\nIgnored=secret\n"
        self.assertEqual(MODULE.parse_properties(raw, MODULE.UNIT_PROPERTIES), {
            "Id": "app-example.scope", "ActiveState": "active", "Slice": "app.slice",
            "ControlGroup": "/user.slice/x",
        })
        self.assertIsNone(MODULE.parse_properties(raw + "Id=duplicate\n", ("Id",)))
        self.assertIsNone(MODULE.parse_properties("Id=x\n", ("Id", "Slice")))

    def test_report_is_aggregate_and_pass_does_not_mean_io_enabled(self) -> None:
        targets = {
            code: {
                "controllers_read": "PASS", "subtree_control_read": "PASS",
                "io_available": "YES", "io_enabled": "NO", "active_catalogued_units": 0,
            }
            for code in MODULE.TARGETS
        }
        scans = {
            kind: {
                "scan_state": "PASS", "matched_total": 1, "active_total": 1,
                "inactive_total": 0, "query_failed_total": 0,
                "parent_verified_total": 1, "parent_unverified_total": 0,
                "active_by_parent": {code: int(code == "APP_GRAPHICAL") for code in MODULE.SLICE_SUFFIXES},
            }
            for kind in ("scope", "service")
        }
        report = MODULE.render_report(
            collected_at="2026-12-23T14:00:00+00:00", environment="READY",
            catalogue_state="PASS", manager_root_state="READY", cgroup_state="READY",
            targets=targets, scans=scans,
        )
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        self.assertIn("app_graphical_io_enabled_for_children: NO", report)
        self.assertIn("active_catalogued_units_by_parent_app_graphical: 2", report)
        self.assertIn("unit_names_written: NO", report)
        self.assertIn("control_group_paths_or_user_ids_written: NO", report)
        self.assertNotIn("app-example-77.scope", report)
        self.assertNotIn("user-1000.slice", report)
        self.assertNotIn("/user.slice/", report)
        self.assertNotIn("raw_cgroup_contents", report)
        self.assertIn("PASS significa coleta completa", report)

    def test_unit_scan_counts_only_catalogue_matches_and_discards_dynamic_ids(self) -> None:
        class FakePolicy:
            @staticmethod
            def select_matching_pattern(unit, unit_type, patterns):
                if unit == "app-example-77.scope" and unit_type == "scope":
                    return ("app-example-*.scope", "graphical")
                return None

        listing = "app-example-77.scope active running Example\nunknown-991.scope active running Unknown\n"
        properties = (
            "Id=app-example-77.scope\nActiveState=active\n"
            "Slice=app-graphical.slice\n"
            "ControlGroup=/user.slice/user-1000.slice/user@1000.service/app.slice/app-graphical.slice/app-example-77.scope\n"
        )
        def fake_run(argv, *, env, timeout=MODULE.COMMAND_TIMEOUT):
            if "list-units" in argv:
                return "PASS", listing
            return "PASS", properties

        with patch.object(MODULE, "run_command", side_effect=fake_run):
            result = MODULE.scan_units(
                "scope", env={}, module=FakePolicy(), catalogue={"default_group": "graphical"},
                patterns=[], manager_root=("user.slice", "user-1000.slice", "user@1000.service"),
            )
        self.assertEqual(result["scan_state"], "PASS")
        self.assertEqual(result["matched_total"], 1)
        self.assertEqual(result["active_total"], 1)
        self.assertEqual(result["parent_verified_total"], 1)
        self.assertEqual(result["active_by_parent"]["APP_GRAPHICAL"], 1)
        self.assertNotIn("app-example-77.scope", str(result))
        self.assertNotIn("unknown-991.scope", str(result))

    def test_io_no_is_not_treated_as_read_failure(self) -> None:
        self.assertEqual(MODULE.controller_state("PASS", frozenset({"cpu", "memory"})), "NO")
        self.assertEqual(MODULE.controller_state("PASS", frozenset({"io", "memory"})), "YES")
        self.assertEqual(MODULE.controller_state("MISSING", None), "UNAVAILABLE")
        self.assertEqual(MODULE.controller_state("PASS", None), "INVALID")
        self.assertEqual(MODULE.controller_state("INVALID", None), "INVALID")


if __name__ == "__main__":
    unittest.main()
