from __future__ import annotations

import importlib.util
import os
import stat
import sys
import unittest
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools" / "info" / "015_instalar_catalogo_scopes.py"
SPEC = importlib.util.spec_from_file_location("phase09_scope_catalogue_installer", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-09 scope catalogue installer")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase09ScopeCatalogueInstallerTests(unittest.TestCase):
    def test_command_builder_allows_only_status_dry_run_and_install(self) -> None:
        for mode, flag in (
            ("status", "--status"),
            ("dry-run", "--dry-run"),
            ("install", "--install"),
        ):
            with self.subTest(mode=mode):
                argv = MODULE.phase_command_argv(mode)
                self.assertIn("sync", argv)
                self.assertIn(flag, argv)
                self.assertNotIn("--rollback", argv)
                self.assertNotIn("--migrate-legacy", argv)
        for mode in ("rollback", "migrate-legacy", "recover", "daemon-reload"):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError):
                    MODULE.phase_command_argv(mode)

    def test_install_environment_preserves_only_user_manager_connection_values(self) -> None:
        fake_base = type(
            "Base",
            (),
            {"minimal_environment": staticmethod(lambda home: {
                "PATH": "/usr/bin",
                "HOME": str(home),
                "LANG": "C",
                "LC_ALL": "C",
                "PYTHONPATH": "/synthetic/src",
                "PYTHONDONTWRITEBYTECODE": "1",
                "SYSTEMD_PAGER": "",
                "SYSTEMD_COLORS": "0",
            })},
        )
        with patch.object(MODULE, "load_preflight_module", return_value=fake_base):
            with patch.dict(
                os.environ,
                {
                    "XDG_RUNTIME_DIR": "/run/user/1000",
                    "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus",
                    "WAYLAND_DISPLAY": "wayland-1",
                    "DISPLAY": ":0",
                    "SECRET_TEST_VALUE": "do-not-inherit",
                },
                clear=True,
            ):
                env = MODULE.installation_environment(Path("/synthetic/home"))
        self.assertEqual(env["XDG_RUNTIME_DIR"], "/run/user/1000")
        self.assertEqual(env["DBUS_SESSION_BUS_ADDRESS"], "unix:path=/run/user/1000/bus")
        self.assertNotIn("WAYLAND_DISPLAY", env)
        self.assertNotIn("DISPLAY", env)
        self.assertNotIn("SECRET_TEST_VALUE", env)

    def test_runtime_directory_requires_private_real_directory_owned_by_user(self) -> None:
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "runtime"
            path.mkdir(mode=0o700)
            path.chmod(0o700)
            self.assertEqual(
                MODULE.runtime_directory_state({"XDG_RUNTIME_DIR": str(path)}),
                "READY",
            )
            link = Path(temporary) / "runtime-link"
            link.symlink_to(path, target_is_directory=True)
            self.assertEqual(
                MODULE.runtime_directory_state({"XDG_RUNTIME_DIR": str(link)}),
                "UNSAFE",
            )
            self.assertEqual(MODULE.runtime_directory_state({}), "MISSING")

    def test_user_manager_probe_uses_read_only_show_environment_and_sanitizes_state(self) -> None:
        with patch.object(
            MODULE,
            "run_command",
            return_value=MODULE.CommandResult(0, "SECRET=not-written\n"),
        ) as run:
            self.assertEqual(
                MODULE.user_manager_connection_state({"HOME": "/synthetic/home"}),
                "PASS",
            )
        self.assertEqual(
            run.call_args.args[0],
            ["systemctl", "--user", "--no-pager", "show-environment"],
        )
        with patch.object(
            MODULE,
            "run_command",
            return_value=MODULE.CommandResult(1, "private error"),
        ):
            self.assertEqual(
                MODULE.user_manager_connection_state({"HOME": "/synthetic/home"}),
                "FAIL",
            )

    def test_status_parser_counts_only_fixed_classifications(self) -> None:
        output = (
            "Manifesto identity-v3: 14 drop-ins gerenciados.\n"
            "  EXACT    /home/private/one.conf\n"
            "  EXACT    /home/private/two.conf\n"
            "  AUSENTE  /home/private/three.conf\n"
            "  ALTERADO /home/private/four.conf\n"
            "private free-form output\n"
        )
        self.assertEqual(
            MODULE.parse_status_counts(output),
            {"EXACT": 2, "AUSENTE": 1, "ALTERADO": 1},
        )
        self.assertEqual(MODULE.manifest_dropin_count(output), 14)
        self.assertEqual(MODULE.manifest_dropin_count("no manifest"), None)

    def test_restart_warnings_are_aggregated_without_unit_names(self) -> None:
        output = (
            "unit-one: já estava carregada antes da sincronização; reinicie.\n"
            "unit-two: já estava carregada antes da sincronização; reinicie.\n"
            "private unrelated line\n"
        )
        self.assertEqual(MODULE.restart_advisory_count(output), 2)

    def test_install_gate_blocks_any_incomplete_prerequisite(self) -> None:
        valid = {
            "catalogue_state": "PASS",
            "catalogue_contract_state": "PASS",
            "mapping_state": "PASS",
            "pending_application_count": 0,
            "identity_state": "COMMITTED",
            "status_state": "PASS",
            "dry_run_state": "PASS",
            "plan_state": "PASS",
            "snapshot_state": "PASS",
            "runtime_state": "READY",
            "manager_connection_state": "PASS",
            "terminal": "READY",
        }
        self.assertEqual(MODULE.install_gate_state(**valid), "READY")
        for key, value in (
            ("catalogue_contract_state", "REVIEW_REQUIRED"),
            ("pending_application_count", 1),
            ("plan_state", "REVIEW_REQUIRED"),
            ("identity_state", "NOT_COMMITTED"),
            ("snapshot_state", "CHANGED"),
            ("runtime_state", "UNSAFE"),
            ("manager_connection_state", "FAIL"),
            ("terminal", "NOT_INTERACTIVE"),
        ):
            changed = dict(valid)
            changed[key] = value
            with self.subTest(key=key):
                self.assertEqual(MODULE.install_gate_state(**changed), "BLOCKED")

    def test_report_contains_only_aggregates_and_fixed_states(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            catalogue_state="PASS",
            catalogue_contract_state="PASS",
            mapping_state="PASS",
            app_count=11,
            scope_rule_count=6,
            desired_dropin_count=14,
            pending_application_count=0,
            runtime_state="READY",
            manager_connection_state="PASS",
            terminal="READY",
            pre_status_state="PASS",
            pre_identity_state="COMMITTED",
            dry_run_state="PASS",
            action_counts={"CREATE": 1, "KEEP": 13, "UPDATE": 1, "REMOVE": 0},
            plan_state="PASS",
            pre_snapshot_state="PASS",
            install_attempted=True,
            install_state="PASS",
            install_exit_code=0,
            reload_state="SUCCESS_CONFIRMED",
            restart_warnings=5,
            post_status_state="PASS",
            post_identity_state="COMMITTED",
            registered_count=14,
            post_counts={"EXACT": 14, "AUSENTE": 0, "ALTERADO": 0},
            post_snapshot_state="PASS",
        )
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        self.assertIn("loaded_unit_restart_advisory_count: 5", report)
        self.assertIn("phase08_daemon_reload: SUCCESS_CONFIRMED", report)
        self.assertIn("user_manager_connection: PASS", report)
        for forbidden in ("/home/", "unit-one", "private", "generation=", "app-org.chromium"):
            self.assertNotIn(forbidden, report)

    def test_report_pass_requires_exact_postinstall_inventory(self) -> None:
        args = {
            "collected_at": "2026-12-22T00:00:00+00:00",
            "catalogue_state": "PASS",
            "catalogue_contract_state": "PASS",
            "mapping_state": "PASS",
            "app_count": 11,
            "scope_rule_count": 6,
            "desired_dropin_count": 14,
            "pending_application_count": 0,
            "runtime_state": "READY",
            "manager_connection_state": "PASS",
            "terminal": "READY",
            "pre_status_state": "PASS",
            "pre_identity_state": "COMMITTED",
            "dry_run_state": "PASS",
            "action_counts": {"CREATE": 1, "KEEP": 13, "UPDATE": 1, "REMOVE": 0},
            "plan_state": "PASS",
            "pre_snapshot_state": "PASS",
            "install_attempted": True,
            "install_state": "PASS",
            "install_exit_code": 0,
            "reload_state": "SUCCESS_CONFIRMED",
            "restart_warnings": 0,
            "post_status_state": "PASS",
            "post_identity_state": "COMMITTED",
            "registered_count": 14,
            "post_counts": {"EXACT": 13, "AUSENTE": 1, "ALTERADO": 0},
            "post_snapshot_state": "PASS",
        }
        report = MODULE.render_report(**args)
        self.assertIn("RESULTADO_GLOBAL: REVIEW_REQUIRED", report)

    def test_collect_passes_manager_state_and_blocks_install_when_manager_probe_fails(self) -> None:
        applications = [
            {"scope_units": [f"synthetic-{index}"]} if index < 6 else {"scope_units": []}
            for index in range(11)
        ]
        catalogue = {"applications": applications}
        phase08 = SimpleNamespace(identify_pending=lambda _catalogue: [])
        desired = {f"dropin-{index}": "" for index in range(14)}
        capture = Mock(
            side_effect=[
                ("PASS", {"snapshot": "stable"}),
                ("PASS", {"snapshot": "stable"}),
            ]
        )
        base = SimpleNamespace(
            load_catalogue=lambda: ("PASS", phase08, catalogue),
            validate_scope_mapping=lambda _module, _catalogue: ("PASS", desired),
            snapshot_targets=lambda _module, _desired: {Path("/synthetic/snapshot")},
            capture_snapshot=capture,
            identity_journal_state=lambda _output: "COMMITTED",
            parse_action_counts=lambda _output: {
                "CREATE": 1,
                "KEEP": 13,
                "UPDATE": 1,
                "REMOVE": 0,
            },
            plan_contract_state=lambda _counts: "PASS",
        )
        commands = Mock(
            side_effect=[
                MODULE.CommandResult(0, "synthetic status"),
                MODULE.CommandResult(0, "synthetic dry-run"),
            ]
        )

        with (
            patch.dict(MODULE.os.environ, {"HOME": "/synthetic/home"}, clear=True),
            patch.object(MODULE.os, "getuid", return_value=1000),
            patch.object(MODULE.os, "geteuid", return_value=1000),
            patch.object(MODULE.pwd, "getpwuid", return_value=SimpleNamespace(pw_dir="/synthetic/home")),
            patch.object(MODULE, "load_preflight_module", return_value=base),
            patch.object(MODULE, "installation_environment", return_value={"HOME": "/synthetic/home"}),
            patch.object(MODULE, "runtime_directory_state", return_value="READY"),
            patch.object(MODULE, "user_manager_connection_state", return_value="FAIL"),
            patch.object(MODULE, "terminal_state", return_value="READY"),
            patch.object(MODULE, "run_command", commands),
        ):
            report, terminal_output = MODULE.collect()

        self.assertIn("user_manager_connection: FAIL", report)
        self.assertIn("installation_gate: BLOCKED", report)
        self.assertIn("install_attempted: NO", report)
        self.assertIn("phase08_install: NOT_RUN", report)
        self.assertEqual(terminal_output, "")
        self.assertEqual(commands.call_count, 2)
        self.assertEqual(
            [call.args[0][-1] for call in commands.call_args_list],
            ["--status", "--dry-run"],
        )

    def test_write_report_creates_private_file(self) -> None:
        with TemporaryDirectory() as temporary:
            report_dir = Path(temporary) / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o700)
            report_dir.chmod(0o700)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                path = MODULE.write_report("sanitized\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "sanitized\n")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_write_report_rejects_symlinked_parent(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            link = root / "link"
            link.symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "REPORT_DIR", link / "reports"):
                with self.assertRaisesRegex(OSError, "unsafe report path"):
                    MODULE.write_report("must not be written\n")
            self.assertFalse((outside / "reports").exists())


if __name__ == "__main__":
    unittest.main()
