from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/005_validar_fase01_user_control_paths.py"
SPEC = importlib.util.spec_from_file_location("phase01_user_control_paths", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load collector module")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class UserControlCollectorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.config = self.root / "config"
        self.runtime = self.root / "runtime"

    def tearDown(self):
        self.tmp.cleanup()

    def test_detects_any_user_control_origin(self):
        paths = [
            self.config / "systemd/user.control/session.slice.d/a.conf",
            self.home / ".config/systemd/user.control/session.slice.d/b.conf",
            self.runtime / "systemd/user.control/session.slice.d/c.conf",
            self.root / "other/systemd/user.control/session.slice.d/d.conf",
            self.config / "systemd/user/session.slice.d/e.conf",
        ]
        found, ordinary = MODULE.classify_control_paths(
            paths, home=self.home, config_home=self.config, runtime_dir=self.runtime)
        self.assertEqual(len(found["persistent_xdg"]), 1)
        self.assertEqual(len(found["persistent_default"]), 1)
        self.assertEqual(len(found["runtime_expected"]), 1)
        self.assertEqual(len(found["other_origin"]), 1)
        self.assertEqual(ordinary, 1)

    def test_unknown_origin_content_is_examined(self):
        file = self.root / "other/systemd/user.control/session.slice.d/a.conf"
        file.parent.mkdir(parents=True)
        file.write_text("[Slice]\nCPUWeight=500\nMemorySwapMax=0\n", encoding="utf-8")
        self.assertEqual(MODULE.property_state([file], "CPUWeight"), "EXPECTED")
        self.assertEqual(MODULE.property_state([file], "MemorySwapMax"), "EXPECTED")

    def test_divergent_value_is_reported(self):
        file = self.root / "runtime/systemd/user.control/session.slice.d/a.conf"
        file.parent.mkdir(parents=True)
        file.write_text("[Slice]\nCPUWeight=300\n", encoding="utf-8")
        self.assertEqual(MODULE.property_state([file], "CPUWeight"), "DIFFERENT")

    def test_symlink_is_rejected(self):
        outside = self.root / "outside.conf"
        outside.write_text("[Slice]\nCPUWeight=500\n", encoding="utf-8")
        file = self.root / "runtime/systemd/user.control/session.slice.d/a.conf"
        file.parent.mkdir(parents=True)
        file.symlink_to(outside)
        self.assertEqual(MODULE.property_state([file], "CPUWeight"), "INCOMPLETE_UNSAFE_OR_UNREADABLE")

    def test_hex_escaped_spaces_are_decoded(self):
        self.assertEqual(MODULE.decode_systemd_path("/home/name\\x20with\\x20space/a.conf"),
                         "/home/name with space/a.conf")


if __name__ == "__main__":
    unittest.main()
