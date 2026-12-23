from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "tools" / "info" / "013_diagnosticar_falha_migracao_legacy_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase08_migration_failure_probe_tests", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-08 migration failure probe")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase08MigrationFailureProbeTests(unittest.TestCase):
    def test_exact_legacy_manifest_shape_is_accepted(self) -> None:
        manifest = {
            "format": 1,
            "catalog_sha256": "0" * 64,
            "dropin_basename": "90-cachyos-app-policy.conf",
            "default_group": "graphical",
            "files": {},
        }
        self.assertEqual(MODULE.classify_manifest_shape(manifest), "EXACT_LEGACY_SCHEMA")
        manifest["legacy_removed"] = {}
        self.assertEqual(MODULE.classify_manifest_shape(manifest), "EXACT_LEGACY_SCHEMA")

    def test_unknown_legacy_manifest_fields_are_classified(self) -> None:
        manifest = {
            "format": 1,
            "catalog_sha256": "0" * 64,
            "dropin_basename": "90-cachyos-app-policy.conf",
            "default_group": "graphical",
            "files": {},
            "unexpected": "must-not-be-printed",
        }
        self.assertEqual(MODULE.classify_manifest_shape(manifest), "UNKNOWN_FIELDS")

    def test_identity_v3_manifest_is_not_misclassified_as_legacy(self) -> None:
        manifest = {
            "format": 1,
            "transaction_kind": MODULE.PHASE.IDENTITY_TRANSACTION_KIND,
            "catalog_sha256": "0" * 64,
            "dropin_basename": "90-cachyos-app-policy.conf",
            "default_group": "graphical",
            "files": {},
        }
        self.assertEqual(MODULE.classify_manifest_shape(manifest), "IDENTITY_V3")

    def test_missing_required_fields_are_classified(self) -> None:
        self.assertEqual(MODULE.classify_manifest_shape({"format": 1}), "MISSING_REQUIRED_FIELDS")
        self.assertEqual(MODULE.classify_manifest_shape(None), "INVALID")

    def test_exact_migration_plan_contract_is_recognized(self) -> None:
        desired = {"app-example.service.d/90-policy.conf": "content"}
        systemd = Path("/tmp/systemd")
        state = Path("/tmp/state")
        plan = [
            (systemd / "app-example.service.d/90-policy.conf", "KEEP"),
            (state / "manifest.json", "UPDATE"),
            (state / "last-transaction.json", "REMOVE"),
        ]
        self.assertEqual(MODULE.verify_migration_plan(plan, desired, systemd, state), "PASS")
        altered = list(plan)
        altered[0] = (altered[0][0], "UPDATE")
        self.assertEqual(
            MODULE.verify_migration_plan(altered, desired, systemd, state),
            "CONTRACT_MISMATCH",
        )

    def test_exception_classification_never_returns_raw_message(self) -> None:
        private_marker = "/home/private-user/private-path"
        error = MODULE.PHASE.PolicyError(
            f"Managed drop-in changed during legacy migration preflight ({private_marker})."
        )
        result = MODULE.classify_migration_exception(error)
        self.assertEqual(result, "MANAGED_DROPIN_MISMATCH")
        self.assertNotIn(private_marker, result)

    def test_report_rejects_unallowlisted_keys_and_values(self) -> None:
        private_marker = "/home/private-user/private-path"
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            checks={"state_ancestry": private_marker, private_marker: private_marker},
            desired_count=9,
            status_state="NOT_RUN_UNSAFE_PRIVATE_STATE",
            dry_run_state="NOT_RUN_UNSAFE_PRIVATE_STATE",
            snapshot_state="PASS",
            current_preflight="BLOCKED",
            historical_failure="NOT_RECONSTRUCTABLE_FROM_REPORT_014",
        )
        self.assertNotIn(private_marker, report)
        self.assertIn("state_ancestry: UNCLASSIFIED", report)

    def test_report_contains_only_fixed_classifications(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            checks={"state_ancestry": "PASS", "legacy_state_exactness": "BLOCKED_PRIVATE_STATE"},
            desired_count=9,
            status_state="NOT_RUN_UNSAFE_PRIVATE_STATE",
            dry_run_state="NOT_RUN_UNSAFE_PRIVATE_STATE",
            snapshot_state="PASS",
            current_preflight="BLOCKED",
            historical_failure="NOT_RECONSTRUCTABLE_FROM_REPORT_014",
        )
        self.assertIn("RESULTADO_GLOBAL: REVIEW_REQUIRED", report)
        self.assertNotIn("/home/", report)
        self.assertNotIn("sha256", report)


    def test_private_file_metadata_classifier_reports_only_static_states(self) -> None:
        with TemporaryDirectory() as temporary:
            state_dir = Path(temporary) / "app-policy"
            state_dir.mkdir(mode=0o700)
            state_dir.chmod(0o700)
            states = MODULE.inspect_private_files(state_dir, uid=os.getuid())
            self.assertEqual(
                states,
                {
                    "manifest": "ABSENT",
                    "legacy_journal": "ABSENT",
                    "identity_journal": "ABSENT",
                },
            )

            marker = "private-content-must-not-escape"
            manifest = state_dir / MODULE.PHASE.MANIFEST_NAME
            manifest.write_text(marker, encoding="utf-8")
            manifest.chmod(0o600)
            states = MODULE.inspect_private_files(state_dir, uid=os.getuid())
            self.assertEqual(states["manifest"], "PASS")
            self.assertNotIn(marker, str(states))

            manifest.chmod(0o644)
            states = MODULE.inspect_private_files(state_dir, uid=os.getuid())
            self.assertEqual(states["manifest"], "UNSAFE_METADATA")

    def test_private_file_metadata_classifier_rejects_wrong_group(self) -> None:
        with TemporaryDirectory() as temporary:
            state_dir = Path(temporary) / "app-policy"
            state_dir.mkdir(mode=0o700)
            state_dir.chmod(0o700)
            manifest = state_dir / MODULE.PHASE.MANIFEST_NAME
            manifest.write_text("private", encoding="utf-8")
            manifest.chmod(0o600)
            actual_gid = os.getgid()
            with patch.object(MODULE.os, "getgid", return_value=actual_gid + 1):
                states = MODULE.inspect_private_files(state_dir, uid=os.getuid())
            self.assertEqual(states["manifest"], "UNSAFE_METADATA")

    def test_private_file_metadata_classifier_rejects_symlinks(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            state_dir = root / "app-policy"
            state_dir.mkdir(mode=0o700)
            state_dir.chmod(0o700)
            outside = root / "outside"
            outside.write_text("private", encoding="utf-8")
            (state_dir / MODULE.PHASE.MANIFEST_NAME).symlink_to(outside)
            states = MODULE.inspect_private_files(state_dir, uid=os.getuid())
            self.assertEqual(states["manifest"], "UNSAFE_SYMLINK")

    def test_private_file_metadata_classifier_rejects_hardlinks(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            state_dir = root / "app-policy"
            state_dir.mkdir(mode=0o700)
            state_dir.chmod(0o700)
            journal = state_dir / MODULE.PHASE.TRANSACTION_NAME
            journal.write_text("private", encoding="utf-8")
            journal.chmod(0o600)
            os.link(journal, root / "external-link")
            states = MODULE.inspect_private_files(state_dir, uid=os.getuid())
            self.assertEqual(states["legacy_journal"], "UNSAFE_METADATA")

    def test_baseline_collector_dependencies_match_available_api(self) -> None:
        required = (
            "has_symlink_component",
            "inspect_state_ancestry",
            "inspect_private_state_details",
            "snapshot_paths",
        )
        for name in required:
            with self.subTest(name=name):
                self.assertTrue(callable(getattr(MODULE.BASE, name, None)))




    @staticmethod
    def _valid_legacy_preflight_checks() -> dict[str, str]:
        return {
            "state_ancestry": "PASS",
            "private_state": "PASS",
            "catalogue": "PASS",
            "manifest_schema": "EXACT_LEGACY_SCHEMA",
            "legacy_state_exactness": "PASS",
            "private_identity_capture": "PASS",
            "identity_dry_run_plan": "PASS",
            "private_manifest_metadata": "PASS",
            "legacy_journal_metadata": "PASS",
            "identity_journal_metadata": "ABSENT",
        }

    def test_current_preflight_accepts_exact_legacy_schema(self) -> None:
        checks = self._valid_legacy_preflight_checks()
        result = MODULE.classify_current_preflight(
            checks,
            status_state="PASS",
            dry_run_state="PASS",
            snapshot_state="PASS",
        )
        self.assertEqual(result, "PASS")

    def test_current_preflight_does_not_treat_identity_v3_as_legacy(self) -> None:
        checks = self._valid_legacy_preflight_checks()
        checks["manifest_schema"] = "IDENTITY_V3"
        result = MODULE.classify_current_preflight(
            checks,
            status_state="PASS",
            dry_run_state="PASS",
            snapshot_state="PASS",
        )
        self.assertEqual(
            result,
            "IDENTITY_V3_PRESENT_NOT_A_LEGACY_MIGRATION_CANDIDATE",
        )

    def test_current_preflight_blocks_unknown_manifest_schema(self) -> None:
        checks = self._valid_legacy_preflight_checks()
        checks["manifest_schema"] = "UNKNOWN_FIELDS"
        result = MODULE.classify_current_preflight(
            checks,
            status_state="PASS",
            dry_run_state="PASS",
            snapshot_state="PASS",
        )
        self.assertEqual(result, "BLOCKED")

    def test_current_preflight_blocks_any_failed_metadata_or_readonly_gate(self) -> None:
        cases = (
            ("private_manifest_metadata", "UNSAFE_METADATA", "PASS", "PASS", "PASS"),
            ("identity_journal_metadata", "PASS", "PASS", "PASS", "PASS"),
            ("legacy_state_exactness", "DRIFT", "PASS", "PASS", "PASS"),
            ("identity_dry_run_plan", "CONTRACT_MISMATCH", "PASS", "PASS", "PASS"),
            (None, None, "NONZERO_EXIT", "PASS", "PASS"),
            (None, None, "PASS", "NONZERO_EXIT", "PASS"),
            (None, None, "PASS", "PASS", "CHANGED"),
        )
        for key, value, status, dry_run, snapshot in cases:
            with self.subTest(key=key, status=status, dry_run=dry_run, snapshot=snapshot):
                checks = self._valid_legacy_preflight_checks()
                if key is not None:
                    checks[key] = value
                result = MODULE.classify_current_preflight(
                    checks,
                    status_state=status,
                    dry_run_state=dry_run,
                    snapshot_state=snapshot,
                )
                self.assertEqual(result, "BLOCKED")


    def test_migration_result_requires_committed_identity_and_readonly_verification(self) -> None:
        checks = {"manifest_schema": "IDENTITY_V3", "identity_journal_state": "COMMITTED"}
        success = MODULE.classify_migration_result(
            0, checks,
            current_preflight="IDENTITY_V3_PRESENT_NOT_A_LEGACY_MIGRATION_CANDIDATE",
            status_state="PASS", dry_run_state="PASS", snapshot_state="PASS",
        )
        self.assertEqual(success, "MIGRATION_COMMITTED_AND_READONLY_VERIFIED")

        checks["identity_journal_state"] = "PREPARED"
        pending = MODULE.classify_migration_result(
            1, checks,
            current_preflight="IDENTITY_V3_PRESENT_NOT_A_LEGACY_MIGRATION_CANDIDATE",
            status_state="PASS", dry_run_state="NONZERO_EXIT", snapshot_state="PASS",
        )
        self.assertEqual(pending, "IDENTITY_V3_TRANSACTION_PENDING_MANUAL_REVIEW")

        legacy = MODULE.classify_migration_result(
            1, {"manifest_schema": "EXACT_LEGACY_SCHEMA"},
            current_preflight="PASS", status_state="PASS", dry_run_state="PASS", snapshot_state="PASS",
        )
        self.assertEqual(legacy, "MIGRATION_NOT_COMMITTED_LEGACY_STATE_REMAINS")

    def test_post_migration_report_records_only_exit_code_and_fixed_outcome(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-23T00:00:00+00:00",
            checks={"manifest_schema": "EXACT_LEGACY_SCHEMA", "identity_journal_state": "NOT_RUN"},
            desired_count=9, status_state="PASS", dry_run_state="PASS", snapshot_state="PASS",
            current_preflight="PASS",
            historical_failure="NOT_RECONSTRUCTABLE_FROM_REPORT_014",
            migration_exit_code=1,
        )
        self.assertIn("migration_command_exit_code: 1", report)
        self.assertIn("migration_command_invoked: YES", report)
        self.assertIn("identity_transaction_apply_attempted: NOT_MEASURED_BY_POSTCHECK", report)
        self.assertIn("RESULTADO_GLOBAL: MIGRATION_NOT_COMMITTED_LEGACY_STATE_REMAINS", report)
        self.assertNotIn("traceback", report.casefold())
        self.assertNotIn("/home/", report)

    def test_argument_parser_accepts_only_process_exit_codes(self) -> None:
        parser = MODULE.build_argument_parser()
        self.assertEqual(parser.parse_args(["--migration-exit-code", "1"]).migration_exit_code, 1)
        with self.assertRaises(SystemExit):
            parser.parse_args(["--migration-exit-code", "256"])


if __name__ == "__main__":
    unittest.main()
