from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/010_auditar_fase08_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase08_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-08 read-only collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase08ReadOnlyCollectorTests(unittest.TestCase):
    def test_command_builder_allows_only_status_and_dry_run(self) -> None:
        common = {
            "catalog_path": Path("/project/setup/data/app-policy.toml"),
            "state_dir": Path("/home/example/.local/state/hypr-setup/app-policy"),
            "systemd_dir": Path("/home/example/.config/systemd/user"),
        }
        status = MODULE.phase_command_argv("status", **common)
        dry_run = MODULE.phase_command_argv("dry-run", **common)
        self.assertIn("--status", status)
        self.assertIn("--dry-run", dry_run)
        for argv in (status, dry_run):
            self.assertNotIn("--install", argv)
            self.assertNotIn("--rollback", argv)
            self.assertNotIn("systemctl", argv)
            self.assertNotIn("pkexec", argv)
        for forbidden in ("install", "rollback", "--install", "--rollback"):
            with self.assertRaises(ValueError):
                MODULE.phase_command_argv(forbidden, **common)

    def test_minimal_environment_does_not_inherit_graphical_session(self) -> None:
        env = MODULE.minimal_environment(Path("/home/example"))
        self.assertEqual(
            set(env),
            {
                "PATH", "HOME", "LC_ALL", "LANG", "PYTHONPATH",
                "PYTHONDONTWRITEBYTECODE", "SYSTEMD_PAGER", "SYSTEMD_COLORS",
            },
        )
        self.assertNotIn("DISPLAY", env)
        self.assertNotIn("WAYLAND_DISPLAY", env)
        self.assertEqual(env["PYTHONDONTWRITEBYTECODE"], "1")

    def test_state_ancestry_accepts_private_path_and_rejects_shared_writable_parent(self) -> None:
        with TemporaryDirectory() as temporary:
            home = Path(temporary)
            safe_state = home / ".local" / "state" / "hypr-setup" / "app-policy"
            self.assertEqual(
                MODULE.inspect_state_ancestry(safe_state, uid=os.getuid()),
                "ABSENT",
            )
            shared = home / "shared"
            shared.mkdir()
            shared.chmod(0o777)
            unsafe_state = shared / "nested" / "app-policy"
            self.assertEqual(
                MODULE.inspect_state_ancestry(unsafe_state, uid=os.getuid()),
                "UNSAFE_PERMISSIONS",
            )

    def test_private_state_reports_owner_and_mode_separately(self) -> None:
        with TemporaryDirectory() as temporary:
            state = Path(temporary) / "app-policy"
            state.mkdir(mode=0o700)
            state.chmod(0o700)
            self.assertEqual(
                MODULE.inspect_private_state_details(state, uid=os.getuid() + 1),
                ("UNSAFE_OWNER", "OTHER", "EXACT_0700"),
            )
            state.chmod(0o750)
            self.assertEqual(
                MODULE.inspect_private_state_details(state, uid=os.getuid()),
                ("UNSAFE_MODE", "EXPECTED", "OTHER"),
            )
            self.assertEqual(
                MODULE.inspect_private_state_details(state, uid=os.getuid() + 1),
                ("UNSAFE_OWNER_AND_MODE", "OTHER", "OTHER"),
            )

    def test_private_state_accepts_only_owner_private_directory_and_journals(self) -> None:
        with TemporaryDirectory() as temporary:
            state = Path(temporary) / "app-policy"
            state.mkdir(mode=0o700)
            state.chmod(0o700)
            journal = state / "identity-transaction.json"
            journal.write_text("private", encoding="utf-8")
            journal.chmod(0o600)
            self.assertEqual(
                MODULE.inspect_private_state(state, uid=os.getuid()),
                "PASS",
            )
            journal.chmod(0o644)
            self.assertEqual(
                MODULE.inspect_private_state(state, uid=os.getuid()),
                "UNSAFE_PRIVATE_FILE",
            )

    def test_private_state_rejects_symlink_and_hardlink(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "app-policy"
            state.mkdir(mode=0o700)
            state.chmod(0o700)
            outside = root / "outside"
            outside.write_text("private", encoding="utf-8")
            (state / "manifest.json").symlink_to(outside)
            self.assertEqual(
                MODULE.inspect_private_state(state, uid=os.getuid()),
                "UNSAFE_SYMLINK",
            )
            (state / "manifest.json").unlink()
            journal = state / "identity-transaction.json"
            journal.write_text("private", encoding="utf-8")
            journal.chmod(0o600)
            os.link(journal, root / "external-link")
            self.assertEqual(
                MODULE.inspect_private_state(state, uid=os.getuid()),
                "UNSAFE_PRIVATE_FILE",
            )

    def test_snapshot_detects_file_and_directory_metadata_changes(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "dropins"
            directory.mkdir()
            target = directory / "policy.conf"
            target.write_text("first", encoding="utf-8")
            paths = {"directory": directory, "file": target}
            before = MODULE.snapshot_paths(paths)
            target.write_text("second-content", encoding="utf-8")
            after = MODULE.snapshot_paths(paths)
            self.assertNotEqual(before, after)

    def test_status_parser_counts_only_static_markers(self) -> None:
        output = (
            "  EXACT    /home/private/user/file.conf\n"
            "  AUSENTE  /home/private/user/missing.conf\n"
            "  ALTERADO /home/private/user/changed.conf\n"
            "generation=private-token\n"
        )
        self.assertEqual(
            MODULE.status_counts(output),
            {"EXACT": 1, "AUSENTE": 1, "ALTERADO": 1},
        )

    def test_status_parser_counts_legacy_ok_as_exact(self) -> None:
        output = chr(10).join((
            "  OK       /home/private/legacy.conf",
            "  OK       /home/private/legacy-scope.conf",
            "  AUSENTE  /home/private/missing.conf",
            "  generation=private-token",
        ))
        self.assertEqual(
            MODULE.status_counts(output),
            {"EXACT": 2, "AUSENTE": 1, "ALTERADO": 0},
        )

    def test_test_issue_parser_discards_paths_and_messages(self) -> None:
        output = (
            "FAIL: test_example (test_phase08.Phase08Tests.test_example)\n"
            "Traceback (most recent call last):\n"
            '  File "/home/private/test.py", line 4, in test_example\n'
            "    setup_core.errors.PermissionError: /home/private/secret\n"
        )
        issues = MODULE.parse_test_issues(output)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].identifier, "test_phase08.Phase08Tests.test_example")
        self.assertEqual(issues[0].exception_type, "PermissionError")
        self.assertNotIn("/home/private", str(issues))

    def test_report_excludes_raw_output_and_requires_readonly_snapshot(self) -> None:
        tests = MODULE.CommandResult(0, "Ran 309 tests in 1.0s\nOK\n")
        status = MODULE.CommandResult(
            0,
            "EXACT /home/private/secret.conf\ngeneration=private-token\n",
        )
        dry_run = MODULE.CommandResult(1, "private host failure /home/private/secret")
        common = {
            "collected_at": "2026-12-22T00:00:00+00:00",
            "compiled": ("PASS", 80, 0),
            "tests": tests,
            "status": status,
            "dry_run": MODULE.CommandResult(0),
            "private_state": "PASS",
            "state_owner": "EXPECTED",
            "state_mode": "EXACT_0700",
            "state_ancestry": "PASS",
            "readonly_gate": "EXECUTED",
            "manifest_present": True,
            "snapshot_state": "PASS",
            "changed_labels": (),
            "catalogue_state": "PASS",
        }
        report = MODULE.render_report(**common)
        self.assertIn("phase08_managed_file_health: EXACT", report)
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        self.assertNotIn("/home/private", report)
        self.assertNotIn("private-token", report)
        self.assertNotIn("private host failure", report)
        changed = MODULE.render_report(**{**common, "snapshot_state": "CHANGED"})
        self.assertIn("RESULTADO_GLOBAL: FAIL", changed)

    def test_preflight_block_is_reported_as_not_run_with_safe_metadata_classes(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            compiled=("PASS", 80, 0),
            tests=MODULE.CommandResult(0, "Ran 319 tests in 1.0s\nOK\n"),
            status=MODULE.CommandResult(None, skipped=True),
            dry_run=MODULE.CommandResult(None, skipped=True),
            private_state="UNSAFE_OWNER",
            state_owner="OTHER",
            state_mode="EXACT_0700",
            state_ancestry="PASS",
            readonly_gate="BLOCKED_PRIVATE_STATE",
            manifest_present=True,
            snapshot_state="PASS",
            changed_labels=(),
            catalogue_state="PASS",
        )
        self.assertIn("phase08_state_directory_owner: OTHER", report)
        self.assertIn("phase08_state_directory_mode: EXACT_0700", report)
        self.assertIn("phase08_readonly_gate: BLOCKED_PRIVATE_STATE", report)
        self.assertIn("phase08_status: NOT_RUN", report)
        self.assertIn("phase08_status_exit_code: NOT_RUN", report)
        self.assertIn("phase08_dry_run: NOT_RUN", report)
        self.assertIn("RESULTADO_GLOBAL: FAIL", report)
        self.assertNotIn(str(os.getuid()), report)

    def test_no_managed_state_is_distinguished_from_drift(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            compiled=("PASS", 80, 0),
            tests=MODULE.CommandResult(0, "Ran 309 tests in 1.0s\nOK\n"),
            status=MODULE.CommandResult(0, "Manifesto: ausente\n"),
            dry_run=MODULE.CommandResult(0),
            private_state="ABSENT",
            state_owner="ABSENT",
            state_mode="ABSENT",
            state_ancestry="ABSENT",
            readonly_gate="EXECUTED",
            manifest_present=False,
            snapshot_state="PASS",
            changed_labels=(),
            catalogue_state="PASS",
        )
        self.assertIn("phase08_managed_file_health: NO_MANAGED_STATE", report)
        self.assertIn("RESULTADO_GLOBAL: PASS", report)


if __name__ == "__main__":
    unittest.main()
