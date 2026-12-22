from __future__ import annotations

import importlib.util
import os
import stat
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "tools/maintenance/001_reparar_modo_diretorio_fase08.py"
SPEC = importlib.util.spec_from_file_location("phase08_private_mode_repair", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-08 private mode repair")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


@unittest.skipIf(os.getuid() == 0, "maintenance requires a regular user")
class Phase08PrivateModeRepairTests(unittest.TestCase):
    def make_state(self, root: Path, *, mode: int = 0o750) -> Path:
        state = root / ".local" / "state" / "hypr-setup" / "app-policy"
        state.mkdir(parents=True)
        state.chmod(mode)
        manifest = state / "manifest.json"
        manifest.write_text("manifest-placeholder", encoding="utf-8")
        manifest.chmod(0o600)
        legacy = state / "last-transaction.json"
        legacy.write_text("legacy-placeholder", encoding="utf-8")
        legacy.chmod(0o600)
        return state

    def test_repairs_only_directory_mode_and_preserves_private_file_metadata(self) -> None:
        with TemporaryDirectory() as temporary:
            state = self.make_state(Path(temporary))
            before_dir = state.lstat()
            file_paths = MODULE.private_file_paths(state)
            before_files = MODULE.BASE.snapshot_paths(file_paths)

            result = MODULE.repair_private_state_directory(state, uid=os.getuid())

            after_dir = state.lstat()
            after_files = MODULE.BASE.snapshot_paths(file_paths)
            self.assertEqual(result["action"], "APPLIED")
            self.assertEqual(stat.S_IMODE(after_dir.st_mode), 0o700)
            self.assertEqual(after_dir.st_uid, before_dir.st_uid)
            self.assertEqual(after_dir.st_gid, before_dir.st_gid)
            self.assertEqual((after_dir.st_dev, after_dir.st_ino), (before_dir.st_dev, before_dir.st_ino))
            self.assertEqual(before_files, after_files)
            self.assertEqual(result["private_file_metadata_unchanged"], "PASS")

    def test_is_idempotent_when_directory_already_has_exact_mode(self) -> None:
        with TemporaryDirectory() as temporary:
            state = self.make_state(Path(temporary), mode=0o700)
            result = MODULE.repair_private_state_directory(state, uid=os.getuid())
            self.assertEqual(result["action"], "ALREADY_EXACT")
            self.assertEqual(stat.S_IMODE(state.lstat().st_mode), 0o700)

    def test_refuses_to_change_directory_when_private_file_metadata_differs(self) -> None:
        with TemporaryDirectory() as temporary:
            state = self.make_state(Path(temporary))
            (state / "manifest.json").chmod(0o644)
            with self.assertRaises(MODULE.RepairRefused) as caught:
                MODULE.repair_private_state_directory(state, uid=os.getuid())
            self.assertEqual(str(caught.exception), "PRIVATE_FILE_METADATA_CHANGED")
            self.assertEqual(stat.S_IMODE(state.lstat().st_mode), 0o750)

    def test_refuses_shared_writable_ancestry_before_changing_mode(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            shared = root / "shared"
            shared.mkdir()
            shared.chmod(0o770)
            state = self.make_state(shared)
            with self.assertRaises(MODULE.RepairRefused) as caught:
                MODULE.repair_private_state_directory(state, uid=os.getuid())
            self.assertEqual(str(caught.exception), "UNSAFE_ANCESTRY")
            self.assertEqual(stat.S_IMODE(state.lstat().st_mode), 0o750)


if __name__ == "__main__":
    unittest.main()
