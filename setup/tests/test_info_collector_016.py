from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools" / "info" / "016_auditar_runtime_politica_apps_readonly.py"
SPEC = importlib.util.spec_from_file_location("runtime_policy_audit", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load runtime policy collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class RuntimePolicyCollectorTests(unittest.TestCase):
    def test_runtime_sample_target_defaults_to_five_minutes_and_is_bounded(self) -> None:
        self.assertEqual(MODULE.MIN_SAMPLE_TARGET_SECONDS, 60)
        self.assertEqual(MODULE.DEFAULT_SAMPLE_TARGET_SECONDS, 300)
        self.assertEqual(MODULE.MAX_SAMPLE_TARGET_SECONDS, 1800)

        parser = MODULE.build_argument_parser()
        self.assertEqual(parser.parse_args([]).duration_seconds, 300)
        self.assertEqual(
            parser.parse_args(["--duration-seconds", "600"]).duration_seconds, 600
        )
        self.assertEqual(MODULE.parse_sample_target_argument("60"), 60)
        self.assertEqual(MODULE.parse_sample_target_argument("1800"), 1800)

        for invalid in (59, 1801, -1, True, False, "300"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    MODULE.validate_sample_target_seconds(invalid)

        with patch.object(MODULE.os, "getuid") as getuid:
            with self.assertRaises(ValueError):
                MODULE.collect(sample_target_seconds=1801)
            getuid.assert_not_called()

    def test_commands_are_read_only_and_unit_argument_is_delimited(self) -> None:
        show = MODULE.show_argv("app-example-123.scope", MODULE.UNIT_PROPERTIES)
        listing = MODULE.list_argv("scope")
        self.assertEqual(show[0:4], ["systemctl", "--user", "--no-pager", "show"])
        self.assertIn("--", show)
        self.assertEqual(show[-1], "app-example-123.scope")
        self.assertIn("--type=scope", listing)
        self.assertNotIn("set-property", show + listing)
        self.assertNotIn("--install", show + listing)
        for invalid in ("../../etc/passwd.scope", "not a unit.scope", "app-x.timer"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    MODULE.show_argv(invalid, MODULE.UNIT_PROPERTIES)

    def test_property_parser_keeps_only_required_values_and_rejects_duplicates(self) -> None:
        raw = "Id=app-example.scope\nActiveState=active\nControlGroup=/private/path\nIgnored=secret\n"
        parsed = MODULE.parse_properties(raw, ("Id", "ActiveState", "ControlGroup"))
        self.assertEqual(parsed, {"Id": "app-example.scope", "ActiveState": "active", "ControlGroup": "/private/path"})
        self.assertIsNone(MODULE.parse_properties(raw + "Id=duplicate\n", ("Id",)))
        self.assertIsNone(MODULE.parse_properties("Id=x\n", ("Id", "Slice")))

    def test_control_group_validation_requires_user_tree_and_rejects_traversal(self) -> None:
        valid = "/user.slice/user-1000.slice/user@1000.service/app.slice"
        self.assertEqual(MODULE.safe_control_group(valid)[-1], "app.slice")
        self.assertIsNone(MODULE.safe_control_group("/system.slice/example.service"))
        self.assertIsNone(MODULE.safe_control_group("/user.slice/../etc"))
        self.assertIsNone(MODULE.safe_control_group("user.slice/user-1000.slice"))
        self.assertIsNone(MODULE.safe_control_group(valid, "/user.slice/user-2000.slice"))

    def test_read_cgroup_file_uses_nofollow_directory_walk(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "user.slice" / "user-1000.slice" / "user@1000.service" / "app.slice"
            path.mkdir(parents=True)
            (path / "memory.current").write_text("12345\n", encoding="ascii")
            cg = "/user.slice/user-1000.slice/user@1000.service/app.slice"
            with patch.object(MODULE, "CGROUP_ROOT", root):
                state, value = MODULE.read_cgroup_file(cg, "memory.current", expected_root=cg)
            self.assertEqual((state, value), ("PASS", "12345"))

    def test_read_cgroup_file_rejects_symlink_component(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            link = root / "user.slice"
            link.symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "CGROUP_ROOT", root):
                state, _ = MODULE.read_cgroup_file("/user.slice/user-1000.slice/app.slice", "memory.current")
            self.assertIn(state, {"UNSAFE_PATH", "UNAVAILABLE"})

    def test_cgroup_file_allowlist_is_closed(self) -> None:
        with self.assertRaises(ValueError):
            MODULE.read_cgroup_file("/user.slice/user-1000.slice", "cmdline")

    def test_io_pressure_is_in_the_cgroup_read_allowlist(self) -> None:
        self.assertIn("io.pressure", MODULE.CGROUP_FILES)

    def test_event_cpu_and_io_parsers_discard_unrecognized_fields(self) -> None:
        events = MODULE.parse_event_counters("low 1\nhigh 2\nmax 3\noom 4\noom_kill 5\n")
        self.assertEqual(events, {"low": 1, "high": 2, "max": 3, "oom": 4, "oom_kill": 5})
        cpu = MODULE.parse_cpu_stat("usage_usec 100\nuser_usec 40\nsystem_usec 60\nnr_throttled 2\nsome_future_key 99\n")
        self.assertEqual(cpu["usage_usec"], 100)
        self.assertNotIn("some_future_key", cpu)
        io = MODULE.parse_io_stat("8:0 rbytes=100 wbytes=200 rios=3 wios=4 dbytes=0 dios=0\n259:0 rbytes=50 wbytes=75 rios=2 wios=1 dbytes=0 dios=0\n")
        self.assertEqual(io["rbytes"], 150)
        self.assertEqual(io["wbytes"], 275)
        self.assertNotIn("8:0", str(io))
        self.assertIsNone(MODULE.parse_io_stat("private device record"))

    def test_memory_stat_parser_keeps_only_allowlisted_reclaim_and_refault_counters(self) -> None:
        raw = (
            "anon 4096\npgscan 12\npgsteal 9\n"
            "pgscan_kswapd 8\npgscan_direct 4\n"
            "pgsteal_kswapd 6\npgsteal_direct 3\n"
            "workingset_refault_anon 5\nworkingset_refault_file 7\n"
            "future_kernel_counter 99\n"
        )
        parsed = MODULE.parse_memory_stat(raw)
        self.assertEqual(parsed["pgscan"], 12)
        self.assertEqual(parsed["pgsteal"], 9)
        self.assertEqual(parsed["workingset_refault_anon"], 5)
        self.assertEqual(parsed["workingset_refault_file"], 7)
        self.assertNotIn("future_kernel_counter", parsed)
        self.assertNotIn("anon", parsed)
        self.assertIsNone(MODULE.parse_memory_stat("pgscan invalid\n"))
        self.assertIsNone(MODULE.parse_memory_stat("pgscan 1\npgscan 2\n"))
        self.assertIsNone(MODULE.parse_memory_stat("future_kernel_counter 1\n"))

    def test_per_unit_read_state_buckets_are_fixed_and_distinguish_failures(self) -> None:
        expected = {
            "PASS": "pass", "MISSING": "missing", "UNAVAILABLE": "unavailable",
            "INVALID": "invalid", "INVALID_ENCODING": "invalid",
            "UNSAFE_PATH": "unsafe", "UNEXPECTED_TYPE": "unsafe",
            "OUTPUT_LIMIT": "other", "CHANGED_DURING_READ": "other",
        }
        for raw, bucket in expected.items():
            with self.subTest(raw=raw):
                self.assertEqual(MODULE.read_state_bucket(raw), bucket)

    def test_read_unit_metric_classifies_invalid_payload_as_invalid(self) -> None:
        with patch.object(MODULE, "read_cgroup_file", return_value=("PASS", "not-a-number")):
            state, value = MODULE.read_unit_metric(
                "/user.slice/example", "memory.current", MODULE.parse_uint,
                expected_root="/user.slice",
            )
        self.assertEqual((state, value), ("INVALID", None))

    def test_scan_reports_memory_cpu_and_io_read_states_separately(self) -> None:
        env = {"PATH": MODULE.MINIMAL_PATH}
        unit = "app-example-123.scope"
        control_group = "/user.slice/user-1000.slice/user@1000.service/app.slice/app-interactive.slice/app-example-123.scope"

        def fake_run(argv, *, env, timeout=MODULE.COMMAND_TIMEOUT):
            if "list-units" in argv:
                return "PASS", f"{unit} loaded active running Example"
            return "PASS", "\n".join((
                f"Id={unit}", "LoadState=loaded", "ActiveState=active",
                "Slice=app-interactive.slice", "ManagedOOMPreference=avoid",
                f"ControlGroup={control_group}", "InvocationID=0123456789abcdef0123456789abcdef",
            ))

        def fake_read(_control_group, filename, *, expected_root=None):
            values = {
                "memory.current": ("PASS", "4096"),
                "cpu.stat": ("MISSING", ""),
                "io.stat": ("PASS", "8:0 rbytes=100 wbytes=50 rios=1 wios=1 dbytes=0 dios=0"),
            }
            return values[filename]

        catalogue = {"groups": {"interactive": {"slice": "app-interactive.slice", "oom_preference": "avoid"}}}
        with (
            patch.object(MODULE, "run_command", side_effect=fake_run),
            patch.object(MODULE, "read_cgroup_file", side_effect=fake_read),
            patch.object(MODULE, "catalogue_group", return_value=("EXPLICIT", "interactive")),
        ):
            state, counts, unclassified, samples = MODULE.scan_runtime_units(
                "scope", env=env, module=object(), catalogue=catalogue,
                patterns=[], root_cgroup="/user.slice/user-1000.slice/user@1000.service",
            )
        item = counts["scope_INTERACTIVE"]
        self.assertEqual((state, unclassified), ("PASS", 0))
        self.assertEqual(item["memory_current_read_pass"], 1)
        self.assertEqual(item["cpu_stat_read_missing"], 1)
        self.assertEqual(item["io_stat_read_pass"], 1)
        self.assertEqual(item["cgroup_read_failed"], 1)
        self.assertEqual(item["memory_current_bytes_total"], 4096)
        self.assertEqual(item["io_read_bytes_cumulative_total"], 100)
        self.assertEqual(item["io_write_bytes_cumulative_total"], 50)
        self.assertEqual(
            samples[unit]["invocation_id"], "0123456789abcdef0123456789abcdef"
        )
        rendered = "\n".join(MODULE.render_group_counts(counts))
        self.assertIn("scope_interactive_memory_current_read_pass: 1", rendered)
        self.assertIn("scope_interactive_cpu_stat_read_missing: 1", rendered)
        self.assertNotIn(unit, str(counts))
        self.assertNotIn(unit, rendered)



    def test_unit_interval_deltas_require_the_same_invocation_and_control_group(self) -> None:
        unit = "app-private.scope"
        control_group = "/user.slice/user-1000.slice/user@1000.service/app.slice/app-private.scope"
        invocation = "0123456789abcdef0123456789abcdef"

        def sample(*, invocation_id=invocation, group="INTERACTIVE", memory=4096,
                   cpu=None, io=None, path=control_group):
            return {
                "group": group,
                "control_group": path,
                "invocation_id": invocation_id,
                "memory_current": memory,
                "cpu_stat": cpu or {
                    "usage_usec": 1000, "nr_throttled": 2, "throttled_usec": 50,
                },
                "io_stat": io or {"rbytes": 300, "wbytes": 200, "rios": 2, "wios": 1},
            }

        before = {
            "scope": {
                unit: sample(),
                "app-ended.scope": sample(),
                "app-restarted.scope": sample(),
                "app-unverified.scope": sample(invocation_id=None),
            },
            "service": {},
        }
        after = {
            "scope": {
                unit: sample(
                    memory=3072,
                    cpu={"usage_usec": 1700, "nr_throttled": 4, "throttled_usec": 140},
                    io={"rbytes": 375, "wbytes": 240, "rios": 5, "wios": 2},
                ),
                "app-new.scope": sample(group="INTERACTIVE"),
                "app-restarted.scope": sample(invocation_id="fedcba9876543210fedcba9876543210"),
                "app-unverified.scope": sample(invocation_id=None),
            },
            "service": {},
        }
        counts = MODULE.empty_unit_counts()
        states = {"scope": "PASS", "service": "PASS"}
        MODULE.apply_unit_interval_metrics(counts, before, after, states, states)
        item = counts["scope_INTERACTIVE"]

        self.assertEqual(item["interval_units_before"], 4)
        self.assertEqual(item["interval_units_after"], 4)
        self.assertEqual(item["interval_units_matched"], 3)
        self.assertEqual(item["interval_units_paired"], 1)
        self.assertEqual(item["interval_units_new"], 1)
        self.assertEqual(item["interval_units_ended"], 1)
        self.assertEqual(item["interval_units_recreated"], 1)
        self.assertEqual(item["interval_units_identity_unverified"], 1)
        self.assertEqual(item["memory_current_delta_bytes_total"], -1024)
        self.assertEqual(item["memory_current_delta_units"], 1)
        self.assertEqual(item["cpu_usage_usec_delta_total"], 700)
        self.assertEqual(item["cpu_usage_delta_units"], 1)
        self.assertEqual(item["cpu_nr_throttled_delta_total"], 2)
        self.assertEqual(item["cpu_throttled_usec_delta_total"], 90)
        self.assertEqual(item["io_read_bytes_delta_total"], 75)
        self.assertEqual(item["io_write_bytes_delta_total"], 40)
        self.assertEqual(item["io_read_ops_delta_total"], 3)
        self.assertEqual(item["io_write_ops_delta_total"], 1)
        self.assertEqual(item["io_delta_units"], 1)

        rendered = "\\n".join(MODULE.render_group_counts(counts))
        self.assertIn("scope_interactive_cpu_usage_usec_delta_total: 700", rendered)
        self.assertIn("scope_interactive_io_read_bytes_delta_total: 75", rendered)
        self.assertNotIn(unit, rendered)
        self.assertNotIn(invocation, rendered)

    def test_unit_interval_metrics_do_not_turn_missing_io_or_counter_resets_into_zero(self) -> None:
        unit = "app-private.scope"
        identity = "0123456789abcdef0123456789abcdef"
        common = {
            "group": "INTERACTIVE",
            "control_group": "/user.slice/user-1000.slice/user@1000.service/app.slice/app-private.scope",
            "invocation_id": identity,
            "memory_current": 4096,
            "io_stat": None,
        }
        before = {
            "scope": {
                unit: {
                    **common,
                    "cpu_stat": {"usage_usec": 900, "nr_throttled": 8, "throttled_usec": 40},
                },
            },
            "service": {},
        }
        after = {
            "scope": {
                unit: {
                    **common,
                    "cpu_stat": {"usage_usec": 100, "nr_throttled": 2, "throttled_usec": 10},
                },
            },
            "service": {},
        }
        counts = MODULE.empty_unit_counts()
        states = {"scope": "PASS", "service": "PASS"}
        MODULE.apply_unit_interval_metrics(counts, before, after, states, states)
        item = counts["scope_INTERACTIVE"]
        self.assertEqual(item["cpu_usage_delta_units"], 0)
        self.assertEqual(item["cpu_counter_reset"], 3)
        self.assertEqual(item["io_delta_units"], 0)
        self.assertEqual(item["io_delta_unavailable"], 1)
        self.assertEqual(item["io_read_bytes_delta_total"], 0)
        self.assertEqual(item["io_write_bytes_delta_total"], 0)

    def test_unit_interval_scan_failure_is_not_reported_as_new_units(self) -> None:
        unit_sample = {
            "group": "INTERACTIVE",
            "control_group": "/user.slice/user-1000.slice/user@1000.service/app.slice/app-private.scope",
            "invocation_id": "0123456789abcdef0123456789abcdef",
            "memory_current": 4096,
            "cpu_stat": {"usage_usec": 10},
            "io_stat": None,
        }
        counts = MODULE.empty_unit_counts()
        MODULE.apply_unit_interval_metrics(
            counts,
            {"scope": {}, "service": {}},
            {"scope": {"app-private.scope": unit_sample}, "service": {}},
            {"scope": "ERROR", "service": "PASS"},
            {"scope": "PASS", "service": "PASS"},
        )
        item = counts["scope_INTERACTIVE"]
        self.assertEqual(item["interval_units_new"], 0)
        self.assertEqual(item["interval_scan_unavailable"], 1)

    def test_pressure_and_weight_parsers_accept_only_numeric_values(self) -> None:
        psi = MODULE.parse_psi(
            "some avg10=0.10 avg60=0.20 avg300=0.30 total=123\n"
            "full avg10=0.00 avg60=0.00 avg300=0.00 total=0\n"
        )
        self.assertEqual(psi["some"]["avg10"], 0.10)
        self.assertEqual(MODULE.parse_default_io_weight("default 300\n8:0 weight=300\n"), 300)
        self.assertIsNone(MODULE.parse_default_io_weight("8:0 weight=300\n"))
        self.assertIsNone(MODULE.parse_psi("some avg10=999 avg60=0 avg300=0 total=1\n"))

    def test_slice_property_expectations_are_fixed(self) -> None:
        props = {
            "MemoryLow": str(2 * 1024**3),
            "ManagedOOMSwap": "auto",
            "ManagedOOMMemoryPressure": "kill",
            "ManagedOOMMemoryPressureLimit": "2576980377",
            "ManagedOOMMemoryPressureDurationUSec": "10000000",
        }
        self.assertEqual(MODULE.expected_slice_state("APP", props), "ALIGNED")
        props["ManagedOOMMemoryPressure"] = "auto"
        self.assertEqual(MODULE.expected_slice_state("APP", props), "DIVERGENT")

    def test_cgroup_policy_compares_memory_and_interactive_weights(self) -> None:
        self.assertEqual(
            MODULE.cgroup_policy_state("APP_INTERACTIVE", {
                "memory_low_bytes": 1024**3, "cpu_weight": 300, "io_default_weight": 300,
            }),
            "ALIGNED",
        )
        self.assertEqual(
            MODULE.cgroup_policy_state("APP_INTERACTIVE", {
                "memory_low_bytes": 1024**3, "cpu_weight": 100, "io_default_weight": 300,
            }),
            "DIVERGENT",
        )
        self.assertEqual(MODULE.cgroup_policy_state("APP", {"memory_low_bytes": None}), "UNVERIFIED")
        self.assertEqual(
            MODULE.expected_slice_state("SESSION", {
                "MemoryLow": str(1024**3), "Slice": "-.slice",
                "ManagedOOMSwap": "auto", "ManagedOOMMemoryPressure": "auto",
            }),
            "ALIGNED",
        )

    def test_scope_and_service_scan_results_merge_without_overwriting_each_other(self) -> None:
        target = MODULE.empty_unit_counts()
        scopes = MODULE.empty_unit_counts()
        services = MODULE.empty_unit_counts()
        scopes["scope_INTERACTIVE"]["count"] = 2
        scopes["scope_INTERACTIVE"]["active"] = 2
        services["service_GRAPHICAL"]["count"] = 3
        services["service_GRAPHICAL"]["active"] = 3
        MODULE.merge_unit_counts(target, scopes, "scope")
        MODULE.merge_unit_counts(target, services, "service")
        self.assertEqual(target["scope_INTERACTIVE"]["count"], 2)
        self.assertEqual(target["scope_INTERACTIVE"]["active"], 2)
        self.assertEqual(target["service_GRAPHICAL"]["count"], 3)
        self.assertEqual(target["service_GRAPHICAL"]["active"], 3)

    def test_system_ancestor_queries_use_read_only_system_manager_properties(self) -> None:
        env = {"PATH": MODULE.MINIMAL_PATH}
        def fake_run(argv: list[str], *, env: dict[str, str], timeout: int = MODULE.COMMAND_TIMEOUT):
            self.assertEqual(argv[:3], ["systemctl", "--no-pager", "show"])
            self.assertNotIn("--user", argv)
            unit = argv[-1]
            code = next(
                code for code in MODULE.SYSTEM_ANCESTOR_CODES
                if MODULE.system_ancestor_contract(code, 1000)[0] == unit
            )
            _expected_unit, expected_group = MODULE.system_ancestor_contract(code, 1000)
            return "PASS", "\n".join((
                f"Id={unit}",
                f"ControlGroup={expected_group}",
                f"MemoryLow={MODULE.SYSTEM_BUDGET_BYTES}",
            )) + "\n"

        with patch.object(MODULE, "run_command", side_effect=fake_run):
            observed = MODULE.query_system_ancestors(1000, env=env)
        self.assertEqual(set(observed), set(MODULE.SYSTEM_ANCESTOR_CODES))
        self.assertTrue(all(item["query_state"] == "PASS" for item in observed.values()))
        self.assertTrue(all(item["policy_state"] == "ALIGNED" for item in observed.values()))
        self.assertTrue(all(item["memory_low_property"] == MODULE.SYSTEM_BUDGET_BYTES
                            for item in observed.values()))

    def test_system_ancestor_contract_is_fixed_and_runtime_only(self) -> None:
        self.assertEqual(
            MODULE.system_ancestor_contract("USER_SLICE", 1000),
            ("user.slice", "/user.slice"),
        )
        self.assertEqual(
            MODULE.system_ancestor_contract("USER_UID_SLICE", 1000),
            ("user-1000.slice", "/user.slice/user-1000.slice"),
        )
        self.assertEqual(
            MODULE.system_ancestor_contract("USER_MANAGER_SERVICE", 1000),
            ("user@1000.service", "/user.slice/user-1000.slice/user@1000.service"),
        )
        with self.assertRaises(ValueError):
            MODULE.system_ancestor_contract("ROOT", 1000)

    def test_catalogue_loader_and_production_matcher(self) -> None:
        state, module, catalogue, patterns = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        match = module.select_matching_pattern("app-menu.kando.Kando-123.scope", "scope", patterns)
        self.assertIsNotNone(match)
        self.assertEqual(match[1], "interactive")
        code, group = MODULE.catalogue_group(module, catalogue, patterns, "app-qimgv@1.service", "service")
        self.assertEqual((code, group), ("EXPLICIT", catalogue["default_group"]))
        fallback_code, fallback_group = MODULE.catalogue_group(
            module, catalogue, patterns, "app-unlisted-runtime@1.service", "service"
        )
        self.assertEqual((fallback_code, fallback_group), ("DEFAULT_SERVICE", catalogue["default_group"]))
        scope_code, scope_group = MODULE.catalogue_group(
            module, catalogue, patterns, "app-unlisted-runtime-123.scope", "scope"
        )
        self.assertEqual((scope_code, scope_group), ("DEFAULT_SCOPE", catalogue["default_group"]))

    def test_scope_and_service_aggregates_do_not_include_dynamic_names(self) -> None:
        result = MODULE.empty_unit_counts()
        rendered = "\n".join(MODULE.render_group_counts(result))
        self.assertIn("scope_interactive_count: 0", rendered)
        self.assertIn("service_graphical_count: 0", rendered)
        self.assertNotIn("app-menu.kando", rendered)
        self.assertNotIn("1000", rendered)

    def test_oomctl_parser_extracts_paths_only_for_internal_comparison(self) -> None:
        paths = MODULE.oomctl_paths(
            "Memory Pressure Monitored CGroups:\n  Path: /user.slice/user-1000.slice/user@1000.service/app.slice\n"
            "Swap Monitored CGroups:\n"
        )
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0][0], "memory")
        result = MODULE.query_oomd if callable(MODULE.query_oomd) else None
        self.assertIsNotNone(result)

    def test_report_contains_only_fixed_categories_and_sanitized_fields(self) -> None:
        counts = MODULE.empty_unit_counts()
        slices = {
            code: {"query_state": "PASS", "policy_state": "ALIGNED", "path_state": "ALIGNED",
                   "memory_low_property": None, "control_group": ""}
            for code in MODULE.SLICE_EXPECTATIONS
        }
        snapshots = {
            code: {
                "memory_current_bytes": 10, "memory_low_bytes": 20,
                "memory_events": {"low": 1, "high": 0, "max": 0, "oom": 0, "oom_kill": 0},
                "memory_events_local": {"low": 1, "high": 0, "max": 0, "oom": 0, "oom_kill": 0},
                "memory_stat": {"pgscan": 8, "pgsteal": 6, "workingset_refault_anon": 2},
                "cpu_stat": {"usage_usec": 100}, "io_stat": {"rbytes": 5, "wbytes": 3},
                "memory_pressure": {"some": {"avg10": 0.1, "avg60": 0.2, "avg300": 0.3, "total": 100}},
                "cpu_pressure": {"some": {"avg10": 0.4, "avg60": 0.5, "avg300": 0.6, "total": 200}},
                "read_states": {
                    "memory_events": "PASS", "memory_events_local": "PASS",
                    "memory_stat": "PASS", "cpu_pressure": "PASS",
                },
            }
            for code in MODULE.SLICE_EXPECTATIONS
        }
        system_ancestors = {
            code: {
                "query_state": "PASS", "policy_state": "ALIGNED",
                "memory_low_property": MODULE.SYSTEM_BUDGET_BYTES,
                "control_group": "/user.slice/uid-private",
            }
            for code in MODULE.SYSTEM_ANCESTOR_CODES
        }
        system_snapshots = {
            code: {
                "memory_current_bytes": 10, "memory_low_bytes": MODULE.SYSTEM_BUDGET_BYTES,
                "memory_stat": {"pgscan": 8, "pgsteal": 6, "workingset_refault_anon": 2},
                "memory_events": {"low": 1, "high": 0, "max": 0, "oom": 0, "oom_kill": 0},
                "memory_events_local": {"low": 1, "high": 0, "max": 0, "oom": 0, "oom_kill": 0},
                "cpu_pressure": {"some": {"avg10": 0.4, "avg60": 0.5, "avg300": 0.6, "total": 200}},
                "memory_pressure": {"some": {"avg10": 0.1, "avg60": 0.2, "avg300": 0.3, "total": 100}},
                "read_states": {},
            }
            for code in MODULE.SYSTEM_ANCESTOR_CODES
        }
        snapshots.update(system_snapshots)
        report = MODULE.render_report(
            collected_at="2026-12-23T00:00:00+00:00",
            environment="READY", catalogue_state="PASS", cgroup_state="READY",
            root_state="READY", slices=slices, system_ancestors=system_ancestors,
            before=snapshots, after=snapshots,
            sample_window_ms=60_000, sample_target_seconds=60,
            unit_sample_window_ms=60_125,
            oomd={"state": "PASS", "topology": "EXPECTED", "memory_count": 1, "swap_count": 0},
            unit_baseline_scan_states={"scope": "PASS", "service": "PASS"},
            unit_scan_states={"scope": "PASS", "service": "PASS"},
            unit_counts=counts, unclassified_scopes=2,
        )
        self.assertIn("RESULTADO_GLOBAL:", report)
        self.assertIn("sample_target_seconds: 60", report)
        self.assertIn("sample_window_ms: 60000", report)
        self.assertIn("unit_sample_window_ms: 60125", report)
        self.assertIn("unit_metric_interval_state: PASS", report)
        self.assertIn("scope_baseline_scan: PASS", report)
        self.assertIn("scope_unclassified_total: 2", report)
        self.assertNotIn("/user.slice", report)
        self.assertNotIn("app-menu.kando", report)
        self.assertNotIn("1000", report)
        self.assertNotIn("private", report)
        self.assertIn("raw_cgroup_file_contents_written: NO", report)
        self.assertIn("slice_app_cpu_pressure_some_avg10: 0.4", report)
        self.assertIn("slice_app_cpu_pressure_some_total_delta_usec: 0", report)
        self.assertIn("slice_app_memory_pressure_some_total_delta_usec: 0", report)
        self.assertIn("slice_app_memory_events_low_delta: 0", report)
        self.assertIn("slice_app_memory_stat_pgscan_delta_pages: 0", report)
        self.assertNotIn("future_kernel_counter", report)

    def test_report_writer_creates_private_unique_file_and_rejects_symlinks(self) -> None:
        with TemporaryDirectory() as temporary:
            report_dir = Path(temporary) / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o700)
            report_dir.chmod(0o700)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                path = MODULE.write_report("sanitized\n")
                second = MODULE.write_report("sanitized\n")
            self.assertNotEqual(path, second)
            self.assertEqual(stat_mode(path), 0o600)
            outside = Path(temporary) / "outside"
            outside.mkdir()
            link = Path(temporary) / "link"
            link.symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "REPORT_DIR", link / "reports"):
                with self.assertRaisesRegex(OSError, "unsafe report path"):
                    MODULE.write_report("must not be written\n")
            self.assertFalse((outside / "reports").exists())


def stat_mode(path: Path) -> int:
    import stat
    return stat.S_IMODE(path.stat().st_mode)


if __name__ == "__main__":
    unittest.main()
