from __future__ import annotations

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/009_auditar_fase07_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase07_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-07 read-only collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase07ReadOnlyCollectorTests(unittest.TestCase):
    def manifest_text(self, *, state: str = "COMMITTED", overrides: dict[str, str] | None = None) -> bytes:
        values = {
            "FORMAT": "2",
            "STATE": state,
            "APP_ACTION": "CREATE",
            "GRAPHICAL_ACTION": "KEEP",
            "INTERACTIVE_ACTION": "CREATE",
            **MODULE.MANIFEST_HASHES,
        }
        values.update(overrides or {})
        return ("\n".join(f"{key}={value}" for key, value in values.items()) + "\n").encode("ascii")

    def test_minimal_environment_sets_user_systemd_bus_without_inheriting_session_variables(self):
        env = MODULE.minimal_environment(Path("/home/test-user"), uid=4242)
        runtime_dir = "/run/user/4242"

        self.assertEqual(env["XDG_RUNTIME_DIR"], runtime_dir)
        self.assertEqual(
            env["DBUS_SESSION_BUS_ADDRESS"],
            f"unix:path={runtime_dir}/bus",
        )
        self.assertEqual(
            set(env),
            {
                "PATH",
                "HOME",
                "XDG_RUNTIME_DIR",
                "DBUS_SESSION_BUS_ADDRESS",
                "LC_ALL",
                "LANG",
                "PYTHONPATH",
                "PYTHONDONTWRITEBYTECODE",
                "SYSTEMD_PAGER",
                "SYSTEMD_COLORS",
            },
        )
        self.assertNotIn("DISPLAY", env)
        self.assertNotIn("WAYLAND_DISPLAY", env)

    def test_unittest_issue_parser_extracts_static_identifiers_and_exception_types(self):
        output = (
            "FAIL: test_alpha (test_core.CoreTests.test_alpha)\n"
            "Traceback (most recent call last):\n"
            '  File "/home/private/test.py", line 4, in test_alpha\n'
            "    setup_core.errors.PermissionError: /home/private/secret\n"
            "ERROR: test_beta (test_runner.RunnerTests.test_beta)\n"
            "Traceback (most recent call last):\n"
            "builtins.AssertionError: private host data\n"
        )
        issues = MODULE.parse_test_issues(output)
        self.assertEqual(len(issues), 2)
        self.assertEqual(
            [(item.kind, item.identifier, item.exception_type) for item in issues],
            [
                ("FAIL", "test_core.CoreTests.test_alpha", "PermissionError"),
                ("ERROR", "test_runner.RunnerTests.test_beta", "AssertionError"),
            ],
        )
        self.assertNotIn("/home/private", str(issues))
        self.assertNotIn("private host data", str(issues))

    def test_unittest_issue_report_is_bounded_and_excludes_tracebacks(self):
        failures = "".join(
            f"FAIL: test_case_{index} (test_sample.SampleTests.test_case_{index})\n"
            "Traceback (most recent call last):\n"
            "AssertionError: /home/private/secret\n"
            for index in range(13)
        )
        common = dict(
            collected_at="2026-12-22T00:00:00+00:00",
            compiled=("PASS", 50, 0),
            tests=MODULE.CommandResult(1, "Ran 173 tests in 1.0s\n" + failures),
            bash_syntax=MODULE.CommandResult(0),
            phase07_dry_run=MODULE.CommandResult(0),
            private_state_state="PASS",
            catalogue_state="PASS",
            phase07_file_states={"app_parent": "EXACT"},
            manifest_state="VALID_COMMITTED",
            runtime_state="PASS",
            oomd_state="PASS",
            cgroup_memory_state="PASS",
            cgroup_io_state="PASS",
            kando_files={"service_dropin": "EXACT"},
        )
        report = MODULE.render_report(**common)
        self.assertIn("unittest_issue_count: 13", report)
        self.assertRegex(report, r"python_runtime: \d+\.\d+\.\d+")
        self.assertIn("unittest_issue_01: FAIL test_sample.SampleTests.test_case_0 AssertionError", report)
        self.assertIn("unittest_issues_omitted: 1", report)
        self.assertNotIn("/home/private", report)
        self.assertNotIn("Traceback", report)

    def test_unittest_nonzero_exit_without_safe_identifiers_is_unclassified(self):
        common = dict(
            collected_at="2026-12-22T00:00:00+00:00",
            compiled=("PASS", 50, 0),
            tests=MODULE.CommandResult(1, "failure contains /home/private details"),
            bash_syntax=MODULE.CommandResult(0),
            phase07_dry_run=MODULE.CommandResult(0),
            private_state_state="PASS",
            catalogue_state="PASS",
            phase07_file_states={"app_parent": "EXACT"},
            manifest_state="VALID_COMMITTED",
            runtime_state="PASS",
            oomd_state="PASS",
            cgroup_memory_state="PASS",
            cgroup_io_state="PASS",
            kando_files={"service_dropin": "EXACT"},
        )
        report = MODULE.render_report(**common)
        self.assertIn("unittest_issue_count: 0", report)
        self.assertIn("unittest_issue_diagnostic: UNCLASSIFIED", report)
        self.assertNotIn("/home/private", report)

    def test_identity_manifest_accepts_private_committed_journal(self):
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "07_app_memory_slices.json"
            payload = {
                "schema": 1,
                "component": "07_app_memory_slices",
                "state": "committed",
                "transaction_kind": "identity-create-only-v1",
                "metadata": {},
                "files": {},
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            path.chmod(0o600)
            self.assertEqual(
                MODULE.inspect_identity_manifest(path, uid=os.getuid(), gid=os.getgid()),
                "VALID_COMMITTED",
            )

    def test_identity_manifest_rejects_hardlinks_and_invalid_schema(self):
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "07_app_memory_slices.json"
            path.write_text('{"schema":1}', encoding="utf-8")
            path.chmod(0o600)
            self.assertEqual(
                MODULE.inspect_identity_manifest(path, uid=os.getuid(), gid=os.getgid()),
                "INVALID",
            )
            os.link(path, Path(temporary_directory) / "external-link")
            self.assertEqual(
                MODULE.inspect_identity_manifest(path, uid=os.getuid(), gid=os.getgid()),
                "UNSAFE_METADATA",
            )

    def test_read_only_snapshot_detects_private_state_changes(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            systemd_dir = home / ".config/systemd/user"
            systemd_dir.mkdir(parents=True)
            before = MODULE.snapshot_phase07_readonly_paths(home, systemd_dir)
            state_dir = home / ".local/state/hypr-setup"
            state_dir.mkdir(parents=True, mode=0o700)
            changed = MODULE.snapshot_phase07_readonly_paths(home, systemd_dir)
            self.assertNotEqual(before, changed)

    def test_phase07_manifest_accepts_exact_committed_format2(self):
        self.assertEqual(MODULE.parse_phase07_manifest(self.manifest_text()), "VALID_COMMITTED")

    def test_phase07_manifest_classifies_prepared_without_treating_it_as_committed(self):
        self.assertEqual(
            MODULE.parse_phase07_manifest(self.manifest_text(state="PREPARED")),
            "VALID_PREPARED",
        )

    def test_phase07_manifest_rejects_duplicates_unknown_fields_and_invalid_actions(self):
        valid = self.manifest_text().decode("ascii")
        duplicate = (valid + "STATE=COMMITTED\n").encode("ascii")
        unknown = (valid + "UNKNOWN=value\n").encode("ascii")
        bad_action = self.manifest_text(overrides={"APP_ACTION": "DELETE"})
        self.assertEqual(MODULE.parse_phase07_manifest(duplicate), "INVALID")
        self.assertEqual(MODULE.parse_phase07_manifest(unknown), "INVALID")
        self.assertEqual(MODULE.parse_phase07_manifest(bad_action), "INVALID")

    def test_phase07_manifest_checks_current_policy_hashes(self):
        changed = self.manifest_text(overrides={"APP_SHA256": "0" * 64})
        self.assertEqual(MODULE.parse_phase07_manifest(changed), "POLICY_MISMATCH")

    def test_private_state_preflight_accepts_missing_state_and_safe_existing_state(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "PASS",
            )
            state_dir = home / ".local/state/hypr-setup"
            state_dir.mkdir(parents=True, mode=0o700)
            state_dir.chmod(0o700)
            for filename in ("07_app_memory_slices_4g.log", "07_app_memory_slices_4g.lock"):
                path = state_dir / filename
                path.write_text("", encoding="utf-8")
                path.chmod(0o600)
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "PASS",
            )

    def test_private_state_preflight_rejects_symlinked_state_directory(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            outside = home / "outside"
            outside.mkdir()
            (home / ".local").mkdir()
            (home / ".local/state").mkdir()
            (home / ".local/state/hypr-setup").symlink_to(outside, target_is_directory=True)
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "UNSAFE_SYMLINK",
            )

    def test_private_state_preflight_rejects_state_directory_mode_that_dry_run_would_change(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            state_dir = home / ".local/state/hypr-setup"
            state_dir.mkdir(parents=True, mode=0o755)
            state_dir.chmod(0o755)
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "STATE_DIRECTORY_MODE_WOULD_CHANGE",
            )

    def test_private_state_preflight_rejects_symlinked_log_or_lock(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            state_dir = home / ".local/state/hypr-setup"
            state_dir.mkdir(parents=True, mode=0o700)
            state_dir.chmod(0o700)
            outside = home / "outside"
            outside.write_text("preserve", encoding="utf-8")
            (state_dir / "07_app_memory_slices_4g.log").symlink_to(outside)
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "UNSAFE_SYMLINK",
            )
            self.assertEqual(outside.read_text(encoding="utf-8"), "preserve")

    def test_private_state_preflight_rejects_hardlinked_log_or_lock(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            state_dir = home / ".local/state/hypr-setup"
            state_dir.mkdir(parents=True, mode=0o700)
            state_dir.chmod(0o700)
            log_file = state_dir / "07_app_memory_slices_4g.log"
            log_file.write_text("private", encoding="utf-8")
            log_file.chmod(0o600)
            os.link(log_file, home / "outside-link")
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "UNSAFE_PRIVATE_FILE",
            )

    def test_private_state_preflight_rejects_non_private_log_permissions(self):
        with TemporaryDirectory() as temporary_directory:
            home = Path(temporary_directory)
            state_dir = home / ".local/state/hypr-setup"
            state_dir.mkdir(parents=True, mode=0o700)
            state_dir.chmod(0o700)
            log_file = state_dir / "07_app_memory_slices_4g.log"
            log_file.write_text("", encoding="utf-8")
            log_file.chmod(0o644)
            self.assertEqual(
                MODULE.inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid()),
                "UNSAFE_PRIVATE_FILE",
            )

    def test_catalogue_declares_kando_interactive(self):
        state, _ = MODULE.load_kando_policy(MODULE.CATALOG)
        self.assertEqual(state, "PASS")

    def test_regular_file_inspection_distinguishes_missing_exact_and_different(self):
        with TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "drop-in.conf"
            self.assertEqual(
                MODULE.inspect_regular_file(path, "expected\n", uid=os.getuid(), gid=os.getgid()),
                "MISSING",
            )
            path.write_text("expected\n", encoding="utf-8")
            path.chmod(0o644)
            self.assertEqual(
                MODULE.inspect_regular_file(path, "expected\n", uid=os.getuid(), gid=os.getgid()),
                "EXACT",
            )
            self.assertEqual(
                MODULE.inspect_regular_file(path, "other\n", uid=os.getuid(), gid=os.getgid()),
                "DIFFERENT",
            )

    def test_dry_run_classifier_uses_allowlisted_reason_and_hides_unknown_output(self):
        known = MODULE.CommandResult(1, "External app-interactive.slice IOWeight=250; private")
        unknown = MODULE.CommandResult(1, "private host path /home/example")
        self.assertEqual(
            MODULE.classify_dry_run(known),
            ("FAIL", "EXTERNAL_IO_WEIGHT_CONFLICT"),
        )
        state, reason = MODULE.classify_dry_run(unknown)
        self.assertEqual((state, reason), ("FAIL", "UNCLASSIFIED_FAILURE"))
        self.assertNotIn("/home/example", reason)

    def test_report_fails_if_status_fails_or_read_only_snapshot_changes(self):
        common = dict(
            collected_at="2026-12-22T00:00:00+00:00",
            compiled=("PASS", 50, 0),
            tests=MODULE.CommandResult(0, "Ran 200 tests in 1.0s\nOK\n"),
            bash_syntax=MODULE.CommandResult(0),
            phase07_dry_run=MODULE.CommandResult(0),
            phase07_status=MODULE.CommandResult(1, "private details"),
            readonly_state_unchanged="CHANGED",
            private_state_state="PASS",
            catalogue_state="PASS",
            phase07_file_states={"app_parent": "EXACT"},
            manifest_state="VALID_COMMITTED",
            identity_manifest_state="ABSENT",
            runtime_state="PASS",
            oomd_state="PASS",
            cgroup_memory_state="PASS",
            cgroup_io_state="PASS",
            kando_files={"service_dropin": "EXACT"},
        )
        report = MODULE.render_report(**common)
        self.assertIn("phase07_status: FAIL", report)
        self.assertIn("phase07_readonly_state_unchanged: CHANGED", report)
        self.assertIn("RESULTADO_GLOBAL: FAIL", report)
        self.assertNotIn("private details", report)

    def test_report_is_sanitized_and_private_state_is_required_for_global_pass(self):
        common = dict(
            collected_at="2026-12-21T00:00:00+00:00",
            compiled=("PASS", 50, 0),
            tests=MODULE.CommandResult(0, "Ran 153 tests in 1.0s\nOK\n"),
            bash_syntax=MODULE.CommandResult(0),
            phase07_dry_run=MODULE.CommandResult(0),
            catalogue_state="PASS",
            phase07_file_states={"app_parent": "MISSING"},
            manifest_state="ABSENT",
            runtime_state="PASS",
            oomd_state="PASS",
            cgroup_memory_state="PASS",
            cgroup_io_state="PASS",
            kando_files={"service_dropin": "MISSING", "scope_dropin": "MISSING"},
        )
        report = MODULE.render_report(**common, private_state_state="PASS")
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        unsafe_report = MODULE.render_report(**common, private_state_state="UNSAFE_SYMLINK")
        self.assertIn("RESULTADO_GLOBAL: FAIL", unsafe_report)
        self.assertNotIn("/home/", report + unsafe_report)

    def test_cgroup_runtime_matches_systemd_memory_and_io_properties(self):
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            units = ("app.slice", "app-graphical.slice", "app-interactive.slice")
            groups = {
                "app.slice": "/user.slice/app.slice",
                "app-graphical.slice": "/user.slice/app.slice/app-graphical.slice",
                "app-interactive.slice": "/user.slice/app.slice/app-interactive.slice",
            }
            expected = {
                "app.slice": "2147483648",
                "app-graphical.slice": "1073741824",
                "app-interactive.slice": "1073741824",
            }
            properties = {}
            for unit in units:
                directory = root / groups[unit].lstrip("/")
                directory.mkdir(parents=True)
                (directory / "memory.low").write_text(expected[unit], encoding="ascii")
                properties[("user", unit, "ControlGroup")] = groups[unit]
                properties[("user", unit, "MemoryLow")] = expected[unit]
            interactive_dir = root / groups["app-interactive.slice"].lstrip("/")
            (interactive_dir / "io.weight").write_text("default 300\n8:0 200\n", encoding="ascii")
            properties[("user", "app-interactive.slice", "IOWeight")] = "300"
            with patch.object(MODULE, "CGROUP_ROOT", root), patch.object(
                MODULE,
                "systemctl_property",
                side_effect=lambda manager, unit, prop, env: properties.get((manager, unit, prop)),
            ):
                self.assertEqual(MODULE.inspect_cgroup_runtime(env={}), ("PASS", "PASS"))
                (interactive_dir / "io.weight").write_text("default 250\n", encoding="ascii")
                self.assertEqual(MODULE.inspect_cgroup_runtime(env={}), ("PASS", "MISMATCH"))

    def test_cgroup_runtime_reports_uncreated_slices_without_guessing_values(self):
        values = {
            ("user", unit, "ControlGroup"): ""
            for unit in ("app.slice", "app-graphical.slice", "app-interactive.slice")
        }
        values.update({
            ("user", unit, "MemoryLow"): "0"
            for unit in ("app.slice", "app-graphical.slice", "app-interactive.slice")
        })
        values[("user", "app-interactive.slice", "IOWeight")] = "100"
        with patch.object(
            MODULE,
            "systemctl_property",
            side_effect=lambda manager, unit, prop, env: values.get((manager, unit, prop)),
        ):
            self.assertEqual(
                MODULE.inspect_cgroup_runtime(env={}),
                ("NOT_CREATED", "NOT_CREATED"),
            )

    def test_write_report_accepts_checkout_directory_and_keeps_report_private(self):
        with TemporaryDirectory() as temporary_directory:
            report_dir = Path(temporary_directory) / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o755)
            report_dir.chmod(0o755)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                path = MODULE.write_report("sanitized\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "sanitized\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_write_report_rejects_group_or_world_writable_directory(self):
        with TemporaryDirectory() as temporary_directory:
            report_dir = Path(temporary_directory) / "reports"
            report_dir.mkdir()
            report_dir.chmod(0o775)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                with self.assertRaisesRegex(OSError, "unsafe report directory"):
                    MODULE.write_report("must not be written\n")

    def test_phase07_runtime_defaults_are_read_without_mutation(self):
        values = {
            ("user", "app.slice", "MemoryLow"): "2147483648",
            ("user", "app-graphical.slice", "MemoryLow"): "1073741824",
            ("user", "app-interactive.slice", "MemoryLow"): "1073741824",
            ("user", "app-interactive.slice", "CPUWeight"): "300",
            ("user", "app-interactive.slice", "IOWeight"): "300",
        }
        with patch.object(MODULE, "systemctl_property", side_effect=lambda manager, unit, prop, env: values[(manager, unit, prop)]):
            self.assertEqual(MODULE.phase07_runtime_preflight(env={}), "PASS")


if __name__ == "__main__":
    unittest.main()
