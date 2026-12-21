from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


HELPER = load_module("phase05_helper_under_test", SRC / "05_memory_sysctl_helper.py")
PHASE05 = load_module("phase05_under_test", SRC / "05_memory_sysctl.py")


class Phase05PolicyTests(unittest.TestCase):
    def test_main_policy_bytes_match_helper_and_seven_keys(self) -> None:
        self.assertEqual(PHASE05.SYSCTL_BYTES, HELPER.SYSCTL_BYTES)
        self.assertEqual(PHASE05.UDEV_BYTES, HELPER.UDEV_BYTES)
        self.assertEqual(
            PHASE05.TARGET_VALUES,
            {
                "vm.swappiness": 1,
                "vm.page-cluster": 0,
                "vm.watermark_boost_factor": 0,
                "vm.watermark_scale_factor": 125,
                "vm.dirty_background_bytes": 67108864,
                "vm.dirty_bytes": 268435456,
                "vm.dirty_writeback_centisecs": 1500,
            },
        )
        active_directives = [
            line.strip()
            for line in PHASE05.SYSCTL_BYTES.decode("utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        self.assertFalse(
            any(
                "=" in line and line.split("=", 1)[0].strip() == "vm.vfs_cache_pressure"
                for line in active_directives
            )
        )
        self.assertIn(b'SYSCTL{vm.swappiness}="1"', PHASE05.UDEV_BYTES)

    def test_merged_sysctl_parser_normalizes_slash_names_and_final_values(self) -> None:
        parsed = PHASE05._parse_merged_sysctl(
            """
# /usr/lib/sysctl.d/50-vendor.conf
vm/swappiness = 150
vm.dirty_bytes = 12345
# /etc/sysctl.d/zz-cachyos-hypr-memory.conf
vm.swappiness = 1
vm.dirty_bytes = 268435456
kernel.pid_max = 4194304
"""
        )
        self.assertEqual(parsed["vm.swappiness"], "1")
        self.assertEqual(parsed["vm.dirty_bytes"], "268435456")
        self.assertNotIn("kernel.pid_max", parsed)


class SystemPolicyTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.uid = os.getuid()
        self.gid = os.getgid()

        self.system_root = self.root / "etc"
        self.system_root.mkdir(mode=0o700)
        self.sysctl_dir = self.system_root / "sysctl.d"
        self.udev_dir = self.system_root / "udev/rules.d"
        self.sysctl_dir.mkdir(mode=0o755)
        self.udev_dir.mkdir(parents=True, mode=0o755)

        self.state_anchor = self.root / "var/lib"
        self.state_anchor.mkdir(parents=True, mode=0o755)
        self.state_dir = self.state_anchor / "cachyos-hypr-setup"
        self.manifest = self.state_dir / "05-memory-sysctl.manifest"
        self.lock = self.state_dir / "transaction.lock"
        self.sysctl_file = self.sysctl_dir / HELPER.SYSCTL_FILE.name
        self.udev_file = self.udev_dir / HELPER.UDEV_FILE.name

        self.runtime = {
            key: 700 + index
            for index, key in enumerate(HELPER.KEYS)
        }
        self.reloads = []
        self.zram_identity = ("lzo-rle", 8589934592, 100)
        self.transaction = self.make_transaction()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def make_transaction(self, *, validate_host=False):
        return HELPER.SystemPolicyTransaction(
            sysctl_file=self.sysctl_file,
            udev_file=self.udev_file,
            manifest=self.manifest,
            state_dir=self.state_dir,
            system_anchor=self.root,
            state_anchor=self.state_anchor,
            lock_file=self.lock,
            owner=(self.uid, self.gid),
            require_root=False,
            sysctl_reader=lambda key: self.runtime[key],
            sysctl_writer=lambda key, value: self.runtime.__setitem__(key, value),
            zram_reader=lambda: self.zram_identity,
            udev_reloader=lambda: self.reloads.append("reload"),
            validate_host=validate_host,
        )

    def apply(self, transaction=None):
        stage = self.root / "staging-token"
        with patch.object(HELPER, "verify_user_stage", return_value=None), patch.object(
            HELPER, "_check_user_path", return_value=None
        ):
            return (transaction or self.transaction).apply(stage, self.uid, self.gid)

    def read_journal(self):
        return HELPER.json.loads(self.manifest.read_text(encoding="utf-8"))

    def test_apply_creates_two_exact_files_and_committed_inode_journal(self) -> None:
        self.assertEqual(self.apply(), "CREATED")
        self.assertEqual(self.sysctl_file.read_bytes(), HELPER.SYSCTL_BYTES)
        self.assertEqual(self.udev_file.read_bytes(), HELPER.UDEV_BYTES)
        for path in (self.sysctl_file, self.udev_file):
            info = path.stat()
            self.assertEqual((info.st_uid, info.st_gid), (self.uid, self.gid))
            self.assertEqual(info.st_mode & 0o777, 0o644)
        journal = self.read_journal()
        self.assertEqual(journal["state"], "COMMITTED")
        self.assertEqual(journal["entries"]["sysctl"]["disposition"], "CREATE")
        self.assertEqual(journal["entries"]["udev"]["disposition"], "CREATE")
        self.assertEqual(journal["entries"]["sysctl"]["identity"]["ino"], self.sysctl_file.stat().st_ino)
        self.assertEqual(journal["entries"]["udev"]["identity"]["ino"], self.udev_file.stat().st_ino)
        self.assertEqual(journal["entries"]["sysctl"]["stage_name"], None)
        self.assertEqual(self.reloads, ["reload"])
        self.assertEqual(self.runtime, {key: 700 + index for index, key in enumerate(HELPER.KEYS)})
        self.assertEqual(self.apply(), "ALREADY_COMMITTED")

    def test_exact_preexisting_files_are_keep_and_never_claimed(self) -> None:
        self.sysctl_file.write_bytes(HELPER.SYSCTL_BYTES)
        self.sysctl_file.chmod(0o644)
        self.udev_file.write_bytes(HELPER.UDEV_BYTES)
        self.udev_file.chmod(0o644)
        before = (self.sysctl_file.stat().st_ino, self.udev_file.stat().st_ino)
        self.assertEqual(self.apply(), "KEEP")
        self.assertFalse(self.manifest.exists())
        self.assertEqual(before, (self.sysctl_file.stat().st_ino, self.udev_file.stat().st_ino))
        self.assertEqual(self.reloads, [])

    def test_one_exact_preexisting_file_is_keep_while_other_is_created(self) -> None:
        self.sysctl_file.write_bytes(HELPER.SYSCTL_BYTES)
        self.sysctl_file.chmod(0o644)
        original_inode = self.sysctl_file.stat().st_ino
        self.assertEqual(self.apply(), "CREATED")
        journal = self.read_journal()
        self.assertEqual(journal["entries"]["sysctl"]["disposition"], "KEEP")
        self.assertEqual(journal["entries"]["udev"]["disposition"], "CREATE")
        self.assertEqual(self.sysctl_file.stat().st_ino, original_inode)
        self.assertTrue(self.udev_file.is_file())
        self.assertEqual(self.transaction.rollback(), "ROLLED_BACK")
        self.assertTrue(self.sysctl_file.is_file())
        self.assertFalse(self.udev_file.exists())

    def test_different_preexisting_file_is_never_overwritten(self) -> None:
        original = b"# external sysctl policy\nvm.swappiness=30\n"
        self.sysctl_file.write_bytes(original)
        self.sysctl_file.chmod(0o644)
        with self.assertRaises(HELPER.HelperError):
            self.apply()
        self.assertEqual(self.sysctl_file.read_bytes(), original)
        self.assertFalse(self.udev_file.exists())
        self.assertFalse(self.manifest.exists())

    def test_rollback_removes_only_files_created_by_transaction(self) -> None:
        self.assertEqual(self.apply(), "CREATED")
        self.assertEqual(self.transaction.rollback(), "ROLLED_BACK")
        self.assertFalse(self.sysctl_file.exists())
        self.assertFalse(self.udev_file.exists())
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.reloads, ["reload", "reload"])

    def test_same_content_inode_replacement_is_preserved_and_journal_retained(self) -> None:
        self.assertEqual(self.apply(), "CREATED")
        preserved = self.root / "original-created-sysctl"
        self.sysctl_file.rename(preserved)
        self.sysctl_file.write_bytes(HELPER.SYSCTL_BYTES)
        self.sysctl_file.chmod(0o644)
        replacement_inode = self.sysctl_file.stat().st_ino
        with self.assertRaises(HELPER.HelperError):
            self.transaction.rollback()
        self.assertEqual(self.sysctl_file.stat().st_ino, replacement_inode)
        self.assertEqual(self.sysctl_file.read_bytes(), HELPER.SYSCTL_BYTES)
        self.assertTrue(preserved.is_file())
        self.assertTrue(self.manifest.is_file())
        self.assertEqual(self.reloads, ["reload", "reload"])
        with self.assertRaises(HELPER.HelperError):
            self.transaction.rollback()
        self.assertTrue(self.manifest.is_file())

    def test_symlinked_configuration_directory_is_rejected(self) -> None:
        actual = self.root / "outside"
        actual.mkdir()
        self.sysctl_dir.rmdir()
        self.sysctl_dir.symlink_to(actual, target_is_directory=True)
        with self.assertRaises(HELPER.HelperError):
            self.apply()
        self.assertTrue(self.sysctl_dir.is_symlink())
        self.assertFalse(self.udev_file.exists())

    def test_no_replace_race_preserves_external_target(self) -> None:
        external = b"# created by another administrator\n"

        def race(stage, target, **kwargs):
            Path(target).write_bytes(external)
            Path(target).chmod(0o644)
            raise FileExistsError("simulated EEXIST")

        with patch.object(HELPER.os, "link", side_effect=race):
            with self.assertRaises(HELPER.HelperError):
                self.apply()
        self.assertEqual(self.sysctl_file.read_bytes(), external)
        self.assertTrue(self.manifest.is_file())
        with self.assertRaises(HELPER.HelperError):
            self.transaction.rollback()
        self.assertEqual(self.sysctl_file.read_bytes(), external)
        self.assertTrue(self.manifest.is_file())

    def test_prepared_transaction_recovers_after_link_before_identity_update(self) -> None:
        def link_then_interrupt(name, entry):
            target = self.sysctl_file if name == "sysctl" else self.udev_file
            stage = target.parent / entry["stage_name"]
            os.link(stage, target, follow_symlinks=False)
            raise OSError("simulated interruption after hard-link")

        with patch.object(self.transaction, "_create_from_stage", side_effect=link_then_interrupt):
            with self.assertRaises(OSError):
                self.apply()
        journal = self.read_journal()
        self.assertEqual(journal["state"], "PREPARED")
        self.assertIsNone(journal["entries"]["sysctl"]["identity"])
        self.assertIsNotNone(journal["entries"]["sysctl"]["stage_identity"])
        self.assertEqual(self.transaction.rollback(), "ROLLED_BACK")
        self.assertFalse(self.sysctl_file.exists())
        self.assertFalse(self.manifest.exists())

    def test_runtime_restoration_is_conditional_and_preserves_external_changes(self) -> None:
        zram = ("lzo-rle", 8589934592, 100)
        with patch.object(HELPER, "verify_host_preconditions", return_value=zram), patch.object(
            HELPER, "read_sysctl", side_effect=lambda key: 50 if key == "vm.vfs_cache_pressure" else self.runtime[key]
        ):
            transaction = self.make_transaction(validate_host=True)
            self.assertEqual(self.apply(transaction), "CREATED")
            baseline = dict(self.runtime)
            self.runtime["vm.swappiness"] = HELPER.TARGET_VALUES["vm.swappiness"]
            self.runtime["vm.page-cluster"] = HELPER.TARGET_VALUES["vm.page-cluster"]
            self.runtime["vm.dirty_bytes"] = 777777
            self.assertEqual(transaction.rollback(), "ROLLED_BACK")
        self.assertEqual(self.runtime["vm.swappiness"], baseline["vm.swappiness"])
        self.assertEqual(self.runtime["vm.page-cluster"], baseline["vm.page-cluster"])
        self.assertEqual(self.runtime["vm.dirty_bytes"], 777777)
        self.assertEqual(self.reloads, ["reload", "reload"])

    def test_keep_udev_does_not_reload_when_sysctl_is_created(self) -> None:
        self.udev_file.write_bytes(HELPER.UDEV_BYTES)
        self.udev_file.chmod(0o644)
        self.assertEqual(self.apply(), "CREATED")
        self.assertEqual(self.reloads, [])
        journal = self.read_journal()
        self.assertEqual(journal["entries"]["udev"]["disposition"], "KEEP")
        self.assertEqual(self.transaction.rollback(), "ROLLED_BACK")
        self.assertTrue(self.udev_file.is_file())
        self.assertEqual(self.reloads, [])


if __name__ == "__main__":
    unittest.main()
