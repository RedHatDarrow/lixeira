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


HELPER = load_module(
    "phase04_helper_under_test",
    SRC / "04_zram_memory_tuning_helper.py",
)
PHASE04 = load_module(
    "phase04_under_test",
    SRC / "04_zram_memory_tuning.py",
)


class Phase04PolicyTests(unittest.TestCase):
    def test_python_policy_matches_root_helper_payload_exactly(self) -> None:
        self.assertEqual(PHASE04.EXPECTED_BYTES, HELPER.CONTENT)
        self.assertEqual(
            PHASE04.EXPECTED_VALUES,
            {
                "zram-size": "min(ram / 2, 8192)",
                "compression-algorithm": "lzo-rle",
                "swap-priority": "100",
                "options": "discard=pages",
            },
        )

    def test_effective_config_parser_reads_only_zram0_values(self) -> None:
        sample = """[other]
value = ignored
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages
[other]
options = ignored
"""
        parsed = PHASE04._parse_effective_config(sample)
        self.assertEqual(parsed, PHASE04.EXPECTED_VALUES)


class RootTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.uid = os.getuid()
        self.gid = os.getgid()
        self.system_anchor = self.root / "etc/systemd"
        self.system_anchor.mkdir(parents=True)
        self.state_anchor = self.root / "var"
        self.state_anchor.mkdir()
        self.config_dir = self.system_anchor / "zram-generator.conf.d"
        self.target = self.config_dir / HELPER.TARGET.name
        self.state_dir = self.state_anchor / "hypr-setup/phase04"
        self.transaction = HELPER.Transaction(
            target=self.target,
            config_dir=self.config_dir,
            state_dir=self.state_dir,
            system_anchor=self.system_anchor,
            state_anchor=self.state_anchor,
            owner=(self.uid, self.gid),
            require_root=False,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_apply_creates_exact_file_and_committed_identity_journal(self) -> None:
        result = self.transaction.apply()
        self.assertEqual(result, "CREATED")
        self.assertEqual(self.target.read_bytes(), HELPER.CONTENT)
        info = self.target.stat()
        self.assertEqual((info.st_uid, info.st_gid), (self.uid, self.gid))
        self.assertEqual(info.st_mode & 0o777, 0o644)
        journal = HELPER.read_json(
            self.transaction.journal_path, self.target, (self.uid, self.gid)
        )
        self.assertEqual(journal["state"], "committed")
        self.assertIsNone(journal["stage_name"])
        self.assertEqual(journal["file_identity"]["ino"], info.st_ino)
        self.assertEqual(self.transaction.apply(), "ALREADY_COMMITTED")

    def test_rollback_removes_only_the_committed_owned_file(self) -> None:
        self.assertEqual(self.transaction.apply(), "CREATED")
        self.assertEqual(self.transaction.rollback(), "ROLLED_BACK")
        self.assertFalse(self.target.exists())
        self.assertFalse(self.transaction.journal_path.exists())

    def test_exact_preexisting_file_is_kept_without_claiming_ownership(self) -> None:
        self.config_dir.mkdir()
        self.target.write_bytes(HELPER.CONTENT)
        self.target.chmod(0o644)
        self.assertEqual(self.transaction.apply(), "KEEP")
        self.assertFalse(self.transaction.journal_path.exists())
        self.assertEqual(self.target.read_bytes(), HELPER.CONTENT)

    def test_different_preexisting_file_is_never_overwritten(self) -> None:
        self.config_dir.mkdir()
        original = b"[zram0]\nzram-size = 1234\n"
        self.target.write_bytes(original)
        self.target.chmod(0o644)
        with self.assertRaises(HELPER.HelperError):
            self.transaction.apply()
        self.assertEqual(self.target.read_bytes(), original)
        self.assertFalse(self.transaction.journal_path.exists())

    def test_rollback_preserves_same_content_replacement_with_new_inode(self) -> None:
        self.assertEqual(self.transaction.apply(), "CREATED")
        preserved_original = self.root / "pre-replacement-original"
        self.target.rename(preserved_original)
        self.target.write_bytes(HELPER.CONTENT)
        self.target.chmod(0o644)
        replacement_inode = self.target.stat().st_ino
        with self.assertRaises(HELPER.HelperError):
            self.transaction.rollback()
        self.assertTrue(self.target.is_file())
        self.assertEqual(self.target.read_bytes(), HELPER.CONTENT)
        self.assertEqual(self.target.stat().st_ino, replacement_inode)
        self.assertTrue(preserved_original.is_file())
        self.assertEqual(preserved_original.read_bytes(), HELPER.CONTENT)
        journal = HELPER.read_json(
            self.transaction.journal_path, self.target, (self.uid, self.gid)
        )
        self.assertEqual(journal["state"], "rollback_failed")
        with self.assertRaises(HELPER.HelperError):
            self.transaction.rollback()
        self.assertTrue(self.transaction.journal_path.is_file())
        self.assertEqual(self.target.read_bytes(), HELPER.CONTENT)

    def test_symlinked_config_directory_is_rejected(self) -> None:
        self.config_dir.parent.mkdir(parents=True, exist_ok=True)
        actual = self.root / "outside"
        actual.mkdir()
        self.config_dir.symlink_to(actual, target_is_directory=True)
        with self.assertRaises(HELPER.HelperError):
            self.transaction.apply()
        self.assertTrue(self.config_dir.is_symlink())

    def test_no_replace_race_preserves_external_file_and_recovers_stage(self) -> None:
        original_link = os.link
        external = b"external configuration\n"

        def racing_link(source, target, **kwargs):
            Path(target).write_bytes(external)
            Path(target).chmod(0o644)
            raise FileExistsError("simulated destination race")

        with patch.object(HELPER.os, "link", side_effect=racing_link):
            with self.assertRaises(FileExistsError):
                self.transaction.apply()

        self.assertEqual(self.target.read_bytes(), external)
        self.assertTrue(self.transaction.journal_path.is_file())
        self.assertEqual(self.transaction.rollback(), "ROLLED_BACK")
        self.assertEqual(self.target.read_bytes(), external)
        self.assertFalse(self.transaction.journal_path.exists())
        self.assertEqual(list(self.config_dir.glob(f".{self.target.name}.stage-*")), [])

    def test_failed_journal_creation_cleans_only_its_staging_file(self) -> None:
        def reject_journal(path, data, owner=HELPER.OWNER):
            raise OSError("simulated journal write failure")

        with patch.object(HELPER, "write_json", side_effect=reject_journal):
            with self.assertRaises(OSError):
                self.transaction.apply()

        self.assertFalse(self.transaction.journal_path.exists())
        self.assertEqual(list(self.config_dir.glob(f".{self.target.name}.stage-*")), [])
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
