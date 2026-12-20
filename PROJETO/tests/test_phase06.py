from __future__ import annotations

import runpy
import unittest
from pathlib import Path
import logging
from unittest.mock import patch

from setup_core.cli import Mode
from setup_core.errors import PreflightError


PROJECT = Path(__file__).resolve().parents[1]
PHASE06 = runpy.run_path(str(PROJECT / "src" / "06_oomd_tuning.py"))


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

    def test_static_preflight_probes_user_root_without_dumping_environment(self) -> None:
        class FakeUser:
            def __init__(self) -> None:
                self.show_calls = []

            def version(self) -> int:
                return 262

            def show(self, unit: str, *properties: str) -> dict[str, str]:
                self.show_calls.append((unit, properties))
                return {"ControlGroup": "/user.slice/user-1000.slice/user@1000.service"}

        class FakeSystem:
            def is_active(self, unit: str) -> bool:
                return unit == "systemd-oomd"

        class FakeOomd:
            def dump(self) -> str:
                return "Memory Pressure Monitored CGroups:\\n"

        user = FakeUser()
        with (
            patch.object(PHASE06["os"], "geteuid", return_value=1000),
            patch.object(PHASE06["shutil"], "which", return_value="/usr/bin/mock"),
            patch.object(Path, "exists", return_value=True),
        ):
            PHASE06["check_static_prerequisites"](user, FakeSystem(), FakeOomd())

        self.assertEqual(user.show_calls, [("-.slice", ("ControlGroup",))])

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
