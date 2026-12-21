from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/006_validar_fase04_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase04_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-04 collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase04ReadOnlyCollectorTests(unittest.TestCase):
    def test_compile_sources_compiles_in_memory_without_pycache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "valid.py").write_text("value = 42\n", encoding="utf-8")
            (root / "invalid.py").write_text("def broken(:\n", encoding="utf-8")
            compiled, failures = MODULE.compile_sources((root,))
            self.assertEqual(compiled, 1)
            self.assertEqual(failures, 1)
            self.assertFalse((root / "__pycache__").exists())

    def test_status_success_is_pass(self):
        result = MODULE.CommandResult(0, "private path should not appear")
        self.assertEqual(MODULE.classify_status(result), ("PASS", "NONE"))

    def test_missing_approved_config_is_classified_without_raw_output(self):
        result = MODULE.CommandResult(
            1, "ERROR: The approved persistent zram configuration is not installed."
        )
        self.assertEqual(MODULE.classify_status(result), ("NOT_INSTALLED", "CONFIG_ABSENT"))

    def test_unexpected_status_error_is_generic(self):
        result = MODULE.CommandResult(1, "secret user path /home/alice/private")
        state, reason = MODULE.classify_status(result)
        self.assertEqual((state, reason), ("FAIL", "UNCLASSIFIED_READ_ONLY_CHECK_FAILURE"))
        report = MODULE.render_report(
            compiled=10,
            compile_failures=0,
            tests=MODULE.CommandResult(0, "Ran 100 tests\nOK"),
            status=result,
            dry_run=MODULE.CommandResult(0, ""),
        )
        self.assertNotIn("/home/alice/private", report)
        self.assertNotIn("secret user path", report)

    def test_timeouts_and_spawn_errors_are_sanitized(self):
        self.assertEqual(
            MODULE.classify_status(MODULE.CommandResult(None, "", timed_out=True)),
            ("TIMEOUT", "TIME_LIMIT"),
        )
        self.assertEqual(
            MODULE.classify_command(MODULE.CommandResult(None, "", spawn_error=True)),
            ("ERROR", "PROCESS_START_FAILED"),
        )

    def test_test_count_is_parsed_without_echoing_test_output(self):
        self.assertEqual(MODULE.test_count("test_a ... ok\nRan 106 tests in 1s\nOK"), 106)
        self.assertIsNone(MODULE.test_count("tests did not start"))


if __name__ == "__main__":
    unittest.main()
