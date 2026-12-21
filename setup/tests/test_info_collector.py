from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools" / "info" / "004_inspectar_fase01_runtime_user_control.py"
SPEC = importlib.util.spec_from_file_location("phase01_runtime_info_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Could not load phase-01 runtime info collector.")
COLLECTOR_MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = COLLECTOR_MODULE
SPEC.loader.exec_module(COLLECTOR_MODULE)


class Phase01RuntimeInfoCollectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.control = self.root / "runtime" / "systemd" / "user.control" / "session.slice.d"
        self.control.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_dropin_paths_are_classified_without_exposing_unknown_paths(self) -> None:
        roots = {
            "persistent_user_config": self.root / "config" / "systemd" / "user" / "session.slice.d",
            "persistent_user_control": self.root / "config" / "systemd" / "user.control" / "session.slice.d",
            "runtime_user_control": self.control,
            "runtime_user_config": self.root / "runtime" / "systemd" / "user" / "session.slice.d",
        }
        runtime_file = self.control / "50-CPUWeight.conf"
        other_file = self.root / "elsewhere" / "override.conf"
        classified, unknown = COLLECTOR_MODULE.classify_paths(
            f"{runtime_file} {other_file} relative.conf", roots
        )
        self.assertEqual(classified["runtime_user_control"], [runtime_file])
        self.assertEqual(unknown, 2)

    def test_only_slice_properties_are_read_and_expected_values_are_classified(self) -> None:
        config = self.control / "50-runtime.conf"
        config.write_text(
            "[Service]\nCPUWeight=100\n[Slice]\nCPUWeight=500\nMemorySwapMax=0\n",
            encoding="utf-8",
        )
        self.assertEqual(
            COLLECTOR_MODULE.value_state([config], "CPUWeight"), "EXPECTED"
        )
        self.assertEqual(
            COLLECTOR_MODULE.value_state([config], "MemorySwapMax"), "EXPECTED"
        )

    def test_different_value_is_reported_without_returning_file_content(self) -> None:
        config = self.control / "50-runtime.conf"
        config.write_text("[Slice]\nCPUWeight=300\n", encoding="utf-8")
        self.assertEqual(
            COLLECTOR_MODULE.value_state([config], "CPUWeight"), "DIFFERENT"
        )

    def test_symlinked_dropin_is_not_followed(self) -> None:
        target = self.root / "outside.conf"
        target.write_text("[Slice]\nCPUWeight=500\n", encoding="utf-8")
        link = self.control / "50-runtime.conf"
        link.symlink_to(target)
        self.assertEqual(
            COLLECTOR_MODULE.value_state([link], "CPUWeight"),
            "INCOMPLETE_UNSAFE_OR_UNREADABLE",
        )


if __name__ == "__main__":
    unittest.main()
