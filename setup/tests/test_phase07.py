from __future__ import annotations

import importlib.util
import logging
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

from setup_core.errors import ConflictError, PreflightError, TransactionError
from setup_core.transaction import FileChange

SPEC = importlib.util.spec_from_file_location("phase07_under_test", SRC / "07_app_memory_slices.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Could not load phase-07 implementation.")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def legacy_manifest(state: str = "COMMITTED") -> bytes:
    values = [
        "FORMAT=2",
        f"STATE={state}",
        "APP_ACTION=CREATE",
        "GRAPHICAL_ACTION=KEEP",
        "INTERACTIVE_ACTION=CREATE",
        f"APP_SHA256={MODULE.LEGACY_HASHES['APP_SHA256']}",
        f"GRAPHICAL_SHA256={MODULE.LEGACY_HASHES['GRAPHICAL_SHA256']}",
        f"INTERACTIVE_SHA256={MODULE.LEGACY_HASHES['INTERACTIVE_SHA256']}",
    ]
    return ("\n".join(values) + "\n").encode("ascii")


class Phase07Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.systemd_dir = self.home / ".config/systemd/user"
        self.systemd_dir.mkdir(parents=True)
        self.state = self.root / "state"
        self.legacy = self.state / "07_app_memory_slices_4g.manifest"
        self.manifest = self.state / "transactions/07_app_memory_slices.json"
        self.lock = self.state / "locks/07_app_memory_slices.lock"
        self.files = (
            self.systemd_dir / "app.slice.d" / MODULE.DROPIN_NAME,
            self.systemd_dir / "app-graphical.slice.d" / MODULE.DROPIN_NAME,
            self.systemd_dir / "app-interactive.slice.d" / MODULE.DROPIN_NAME,
        )
        self.contents = (MODULE.APP_CONTENT, MODULE.GRAPHICAL_CONTENT, MODULE.INTERACTIVE_CONTENT)
        self.changes = tuple(zip(self.files, self.contents, strict=True))
        self.logger = logging.getLogger(f"phase07-test-{id(self)}")
        self.logger.handlers.clear()
        self.logger.addHandler(logging.NullHandler())

    def tearDown(self) -> None:
        self.temp.cleanup()

    def patch_paths(self):
        return patch.dict(MODULE.__dict__, {
            "HOME": self.home,
            "SYSTEMD_USER_DIR": self.systemd_dir,
            "STATE_DIR": self.state,
            "LEGACY_MANIFEST": self.legacy,
            "MANIFEST": self.manifest,
            "LOCK_PATH": self.lock,
            "APP_FILE": self.files[0],
            "GRAPHICAL_FILE": self.files[1],
            "INTERACTIVE_FILE": self.files[2],
            "CHANGES": tuple(FileChange.text(path, content, 0o644) for path, content in self.changes),
        })

    def readonly_patches(self):
        fake = object()
        return (
            patch.object(MODULE, "clients", return_value=(fake, fake, fake)),
            patch.object(MODULE, "_preflight"),
            patch.object(MODULE, "check_property_conflicts"),
        )

    def test_approved_policy_payloads_remain_unchanged(self) -> None:
        self.assertIn("MemoryLow=2G", MODULE.APP_CONTENT)
        self.assertIn("MemoryLow=1G", MODULE.GRAPHICAL_CONTENT)
        self.assertIn("MemoryLow=1G", MODULE.INTERACTIVE_CONTENT)
        self.assertIn("CPUWeight=300", MODULE.INTERACTIVE_CONTENT)
        self.assertIn("IOWeight=300", MODULE.INTERACTIVE_CONTENT)
        self.assertEqual(len(MODULE.CHANGES), 3)

    def test_legacy_parser_accepts_exact_committed_manifest(self) -> None:
        result = MODULE.parse_legacy_manifest(legacy_manifest())
        self.assertEqual(result.state, "COMMITTED")
        self.assertEqual(result.actions, ("CREATE", "KEEP", "CREATE"))

    def test_legacy_prepared_manifest_is_not_installable(self) -> None:
        result = MODULE.parse_legacy_manifest(legacy_manifest("PREPARED"))
        with self.assertRaises(TransactionError):
            MODULE._verify_legacy_noop(result, object(), object(), object(), self.logger)

    def test_legacy_parser_rejects_unknown_duplicate_reordered_hash_and_crlf(self) -> None:
        valid = legacy_manifest().decode("ascii")
        cases = (
            valid + "FORMAT=2\n",
            valid.replace("APP_ACTION=CREATE", "UNKNOWN=CREATE"),
            valid.replace("FORMAT=2\nSTATE=COMMITTED\n", "STATE=COMMITTED\nFORMAT=2\n"),
            valid.replace(MODULE.LEGACY_HASHES["APP_SHA256"], "0" * 64),
            valid.replace("\n", "\r\n"),
        )
        for value in cases:
            with self.subTest(value=value[:24]), self.assertRaises(ConflictError):
                MODULE.parse_legacy_manifest(value.encode("ascii"))

    def test_legacy_manifest_requires_private_regular_file_and_single_link(self) -> None:
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_bytes(legacy_manifest())
        self.legacy.chmod(0o600)
        with self.patch_paths():
            self.assertIsNotNone(MODULE.load_legacy_manifest())
            os.link(self.legacy, self.root / "external-manifest-link")
            with self.assertRaises(ConflictError):
                MODULE.load_legacy_manifest()

    def test_dry_run_does_not_create_state_logs_locks_or_dropin_directories(self) -> None:
        patches = self.readonly_patches()
        with self.patch_paths(), patches[0], patches[1], patches[2]:
            self.assertEqual(MODULE.main(["--dry-run"]), 0)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.files[0].parent.exists())
        self.assertFalse(self.files[1].parent.exists())
        self.assertFalse(self.files[2].parent.exists())

    def test_status_rejects_missing_dropins_without_creating_private_state(self) -> None:
        patches = self.readonly_patches()
        with self.patch_paths(), patches[0], patches[1], patches[2]:
            self.assertEqual(MODULE.main(["--status"]), 1)
        self.assertFalse(self.state.exists())

    def test_status_accepts_exact_preexisting_dropins_without_claiming_them(self) -> None:
        for path, content in self.changes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            path.chmod(0o644)
        patches = self.readonly_patches()
        with (
            self.patch_paths(),
            patches[0], patches[1], patches[2],
            patch.object(MODULE, "verify_kept_effective"),
            patch.object(MODULE, "verify_effective"),
        ):
            self.assertEqual(MODULE.main(["--status"]), 0)
        self.assertFalse(self.state.exists())

    def test_mixed_keep_requires_preexisting_policy_to_be_effective(self) -> None:
        path, content = self.changes[0]
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
        path.chmod(0o644)
        fake = object()
        with (
            self.patch_paths(),
            patch.object(MODULE, "clients", return_value=(fake, fake, fake)),
            patch.object(MODULE, "_preflight"),
            patch.object(MODULE, "check_property_conflicts"),
            patch.object(MODULE, "verify_kept_effective", side_effect=PreflightError("not effective")),
        ):
            self.assertEqual(MODULE.main(["--install"]), 1)
        self.assertEqual(path.read_text(encoding="utf-8"), content)
        self.assertFalse(self.manifest.exists())
        self.assertFalse(self.files[1].exists())
        self.assertFalse(self.files[2].exists())

    def test_all_preexisting_files_remain_keep_without_manifest(self) -> None:
        for path, content in self.changes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            path.chmod(0o644)
        fake = object()
        with (
            self.patch_paths(),
            patch.object(MODULE, "clients", return_value=(fake, fake, fake)),
            patch.object(MODULE, "_preflight"),
            patch.object(MODULE, "check_property_conflicts"),
            patch.object(MODULE, "verify_policy_files"),
            patch.object(MODULE, "verify_effective"),
        ):
            self.assertEqual(MODULE.main(["--install"]), 0)
        self.assertFalse(self.manifest.exists())
        self.assertTrue(all(path.is_file() for path, _content in self.changes))

    def test_legacy_committed_install_is_noop_and_never_rewrites_manifest(self) -> None:
        self.state.mkdir()
        original = legacy_manifest()
        self.legacy.write_bytes(original)
        self.legacy.chmod(0o600)
        for path, content in self.changes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            path.chmod(0o644)
        fake = object()
        with (
            self.patch_paths(),
            patch.object(MODULE, "clients", return_value=(fake, fake, fake)),
            patch.object(MODULE, "_verify_legacy_noop"),
        ):
            self.assertEqual(MODULE.main(["--install"]), 0)
        self.assertEqual(self.legacy.read_bytes(), original)
        self.assertFalse(self.manifest.exists())

    def test_legacy_rollback_is_refused_without_touching_policy_files(self) -> None:
        self.state.mkdir()
        self.legacy.write_bytes(legacy_manifest())
        self.legacy.chmod(0o600)
        for path, content in self.changes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            path.chmod(0o644)
        originals = [path.read_bytes() for path in self.files]
        with self.patch_paths():
            self.assertEqual(MODULE.main(["--rollback"]), 1)
        self.assertEqual([path.read_bytes() for path in self.files], originals)
        self.assertEqual(self.legacy.read_bytes(), legacy_manifest())

    def test_auto_install_mode_is_not_exposed(self) -> None:
        with self.assertRaises(SystemExit) as caught:
            MODULE.main(["--auto-install"])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
