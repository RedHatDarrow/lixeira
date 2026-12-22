from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
