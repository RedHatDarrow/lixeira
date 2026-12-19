from __future__ import annotations

import runpy
import unittest
from pathlib import Path
import logging

from setup_core.cli import Mode
from setup_core.errors import PreflightError


PROJECT = Path(__file__).resolve().parents[1]
PHASE06 = runpy.run_path(str(PROJECT / "06_oomd_tuning.py"))


class Phase06PolicyTests(unittest.TestCase):
    def test_oomctl_parser_separates_memory_and_swap_sections(self) -> None:
        sample = """Swap Monitored CGroups:
\tPath: /system.slice
\tPath: /user.slice/user-1000.slice/user@1000.service/app.slice
Memory Pressure Monitored CGroups:
\tPath: /system.slice
\tPath: /user.slice/user-1000.slice/user@1000.service/app.slice
"""
        parsed = PHASE06["parse_oomctl_paths"](sample)
        self.assertEqual(parsed, [
            ("swap", "/system.slice"),
            ("swap", "/user.slice/user-1000.slice/user@1000.service/app.slice"),
            ("memory", "/system.slice"),
            ("memory", "/user.slice/user-1000.slice/user@1000.service/app.slice"),
        ])

    def test_manual_oomd_step_refuses_unattended_install_before_systemd_access(self) -> None:
        logger = logging.getLogger("test.phase06.auto")
        with self.assertRaises(PreflightError):
            PHASE06["run"](Mode.AUTO_INSTALL, logger)

    def test_policy_payloads_keep_the_approved_oomd_values(self) -> None:
        app = PHASE06["APP_CONTENT"]
        self.assertIn("ManagedOOMMemoryPressure=kill", app)
        self.assertIn("ManagedOOMMemoryPressureLimit=60%", app)
        self.assertIn("ManagedOOMMemoryPressureDurationSec=10s", app)
        self.assertIn("ManagedOOMSwap=auto", app)
        self.assertNotIn("MemoryLow=", app)
        self.assertIn("ManagedOOMMemoryPressure=auto", PHASE06["BASE_CONTENT"])
        self.assertIn("ManagedOOMMemoryPressure=auto", PHASE06["SCOPE_CONTENT"])


if __name__ == "__main__":
    unittest.main()
