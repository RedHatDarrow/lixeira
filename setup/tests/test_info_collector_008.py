from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/008_diagnosticar_fase05.py"
SPEC = importlib.util.spec_from_file_location("phase05_diagnostic_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-05 diagnostic collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase05DiagnosticCollectorTests(unittest.TestCase):
    def test_test_count_parser(self):
        self.assertEqual(MODULE.test_count("Ran 128 tests in 1s\nFAILED (failures=1)"), 128)
        self.assertIsNone(MODULE.test_count("summary unavailable"))

    def test_test_failures_are_reduced_to_static_identifiers_and_types(self):
        output = (
            "FAIL: test_sample (test_phase05.SampleTests.test_sample)\n"
            "Traceback (most recent call last):\n"
            '  File "/home/private/test.py", line 4, in test_sample\n'
            "AssertionError: private data should not appear\n"
            "ERROR: test_second (test_process.ProcessTests.test_second)\n"
            "Traceback (most recent call last):\n"
            "PermissionError: /home/private/file\n"
        )
        issues = MODULE.parse_test_issues(output)
        self.assertEqual(len(issues), 2)
        self.assertEqual(issues[0].kind, "FAIL")
        self.assertEqual(issues[0].identifier, "test_phase05.SampleTests.test_sample")
        self.assertEqual(issues[0].exception_type, "AssertionError")
        self.assertEqual(issues[1].exception_type, "PermissionError")
        self.assertNotIn("/home/private", str(issues))

    def test_vfs_cache_pressure_error_has_a_fixed_reason_code(self):
        result = MODULE.CommandResult(1, "ERROR: vm.vfs_cache_pressure is not 50; private value")
        self.assertEqual(
            MODULE.classify_phase_result(result),
            ("FAIL", "VFS_CACHE_PRESSURE_MISMATCH"),
        )

    def test_known_zram_error_has_a_fixed_reason_code(self):
        result = MODULE.CommandResult(1, "ERROR: /dev/zram0 is not active as swap")
        self.assertEqual(
            MODULE.classify_phase_result(result),
            ("FAIL", "ZRAM_NOT_ACTIVE_AS_SWAP"),
        )

    def test_unknown_output_is_not_disclosed(self):
        secret = "PermissionError: /home/private/secret"
        result = MODULE.CommandResult(1, secret)
        self.assertEqual(
            MODULE.classify_phase_result(result),
            ("FAIL", "ACCESS_DENIED"),
        )
        report = MODULE.render_report(
            tests=MODULE.CommandResult(1, "FAIL: test_a (test_sample.Sample.test_a)\nAssertionError: " + secret),
            status=result,
            dry_run=MODULE.CommandResult(1, "unknown " + secret),
            collected_at="2026-12-21T00:00:00+00:00",
        )
        self.assertNotIn(secret, report)
        self.assertNotIn("/home/private", report)
        self.assertIn("RESULTADO_GLOBAL: FAIL", report)

    def test_unknown_phase_failure_is_generic(self):
        result = MODULE.CommandResult(1, "private host detail")
        self.assertEqual(
            MODULE.classify_phase_result(result),
            ("FAIL", "UNCLASSIFIED_FAILURE"),
        )

    def test_symlink_component_scan_accepts_missing_regular_components(self):
        with TemporaryDirectory() as temporary_directory:
            report_dir = Path(temporary_directory) / "new" / "nested"
            self.assertFalse(MODULE.has_symlink_component(report_dir))

    def test_symlink_component_scan_rejects_symlink_parent(self):
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to(target, target_is_directory=True)
            self.assertTrue(MODULE.has_symlink_component(link / "missing"))

    def test_write_report_creates_private_report_in_safe_directory(self):
        with TemporaryDirectory() as temporary_directory:
            report_dir = Path(temporary_directory) / "reports"
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                report = MODULE.write_report("sanitized report\\n")
            self.assertEqual(report.read_text(encoding="utf-8"), "sanitized report\\n")
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)

    def test_write_report_refuses_symlinked_parent(self):
        with TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to(target, target_is_directory=True)
            report_dir = link / "reports"
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                with self.assertRaisesRegex(OSError, "unsafe report path"):
                    MODULE.write_report("must not be written\\n")
            self.assertFalse((target / "reports").exists())

    def legacy_manifest_text(self, *, state="COMMITTED"):
        values = {
            "FORMAT": "2",
            "STATE": state,
            "SYSCTL_CREATED": "1",
            "UDEV_CREATED": "1",
            "SYSCTL_SHA256": "a" * 64,
            "UDEV_SHA256": "b" * 64,
        }
        values.update({f"BEFORE_{key}": "50" for key in MODULE.LEGACY_TARGET_VALUES})
        values.update({f"TARGET_{key}": str(value) for key, value in MODULE.LEGACY_TARGET_VALUES.items()})
        return "\\n".join(f"{key}={value}" for key, value in values.items()) + "\\n"

    def test_legacy_format2_manifest_is_structurally_recognized(self):
        result = MODULE.classify_root_journal_bytes(self.legacy_manifest_text().encode("utf-8"))
        self.assertEqual(result, "LEGACY_FORMAT_2_VALID_COMMITTED")

    def test_incomplete_legacy_format2_manifest_is_not_accepted(self):
        text = self.legacy_manifest_text().replace("UDEV_CREATED=1\\n", "")
        self.assertEqual(
            MODULE.classify_root_journal_bytes(text.encode("utf-8")),
            "LEGACY_FORMAT_2_INVALID",
        )

    def test_legacy_format2_manifest_reports_prepared_state_without_accepting_it_as_committed(self):
        text = self.legacy_manifest_text(state="PREPARED")
        self.assertEqual(
            MODULE.classify_root_journal_bytes(text.encode("utf-8")),
            "LEGACY_FORMAT_2_VALID_PREPARED",
        )

    def test_nonlegacy_malformed_journal_is_classified_as_invalid_json(self):
        self.assertEqual(MODULE.classify_root_journal_bytes(b"not a journal"), "INVALID_JSON")

    def test_exception_group_type_is_reduced_to_its_class_name(self):
        output = (
            "ERROR: test_group (test_sample.SampleTests.test_group)\\n"
            "Traceback (most recent call last):\\n"
            "ExceptionGroup: sanitized synthetic failure\\n"
        )
        issues = MODULE.parse_test_issues(output)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].exception_type, "ExceptionGroup")


if __name__ == "__main__":
    unittest.main()
