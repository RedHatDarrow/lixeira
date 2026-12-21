from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/007_validar_fase05_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase05_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-05 collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase05ReadOnlyCollectorTests(unittest.TestCase):
    def test_compile_sources_in_memory_without_bytecode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "valid.py").write_text("value = 42\n", encoding="utf-8")
            (root / "invalid.py").write_text("def broken(:\n", encoding="utf-8")
            self.assertEqual(MODULE.compile_sources((root,)), (1, 1))
            self.assertFalse((root / "__pycache__").exists())

    def test_symlinked_source_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to(target, target_is_directory=True)
            self.assertEqual(MODULE.compile_sources((link,)), (0, 1))

    def test_command_classification(self):
        self.assertEqual(
            MODULE.classify_command(MODULE.CommandResult(0, "private")),
            ("PASS", "NONE"),
        )
        self.assertEqual(
            MODULE.classify_command(MODULE.CommandResult(1, "private")),
            ("FAIL", "NONZERO_EXIT"),
        )

    def test_timeout_and_spawn_errors_are_generic(self):
        self.assertEqual(
            MODULE.classify_command(MODULE.CommandResult(None, timed_out=True)),
            ("TIMEOUT", "TIME_LIMIT"),
        )
        self.assertEqual(
            MODULE.classify_command(MODULE.CommandResult(None, spawn_error=True)),
            ("ERROR", "PROCESS_START_FAILED"),
        )

    def test_test_count_parser(self):
        self.assertEqual(MODULE.test_count("Ran 121 tests in 1s\nOK"), 121)
        self.assertIsNone(MODULE.test_count("tests did not start"))

    def test_report_discards_raw_command_output(self):
        private = "private path /home/alice/top-secret"
        report = MODULE.render_report(
            compiled=40,
            compile_failures=0,
            tests=MODULE.CommandResult(0, private + "\nRan 121 tests in 1s\nOK"),
            status=MODULE.CommandResult(0, private),
            dry_run=MODULE.CommandResult(0, private),
            collected_at="2026-12-21T00:00:00+00:00",
        )
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        self.assertIn("unittest_count: 121", report)
        self.assertNotIn(private, report)
        self.assertNotIn("/home/alice", report)

    def test_missing_test_summary_fails_report(self):
        report = MODULE.render_report(
            compiled=40,
            compile_failures=0,
            tests=MODULE.CommandResult(0, "no test summary"),
            status=MODULE.CommandResult(0),
            dry_run=MODULE.CommandResult(0),
        )
        self.assertIn("TEST_COUNT_UNAVAILABLE", report)
        self.assertIn("RESULTADO_GLOBAL: FAIL", report)


if __name__ == "__main__":
    unittest.main()
