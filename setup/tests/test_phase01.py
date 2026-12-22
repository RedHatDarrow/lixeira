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

PHASE01_SPEC = importlib.util.spec_from_file_location(
    "phase01_under_test",
    SRC / "01_session_slice.py",
)
if PHASE01_SPEC is None or PHASE01_SPEC.loader is None:
    raise RuntimeError("Could not load phase-01 implementation for tests.")
PHASE01_MODULE = importlib.util.module_from_spec(PHASE01_SPEC)
sys.modules[PHASE01_SPEC.name] = PHASE01_MODULE
PHASE01_SPEC.loader.exec_module(PHASE01_MODULE)
PHASE01 = vars(PHASE01_MODULE)


class FakeSystemd:
    def __init__(self, dropin: Path, cgroup_dir: Path) -> None:
        self.dropin = dropin
        self.cgroup_dir = cgroup_dir
        self.reload_calls = 0
        self.control_group = (
            "/user.slice/user-1000.slice/user@1000.service/session.slice"
        )
        self._write_cgroup_state()

    def _write_cgroup_state(self) -> None:
        active = self.dropin.exists()
        values = {
            "memory.swap.max": "0" if active else "max",
            "cpu.weight": "500" if active else "100",
        }
        self.cgroup_dir.mkdir(parents=True, exist_ok=True)
        for filename, value in values.items():
            (self.cgroup_dir / filename).write_text(value + "\n", encoding="ascii")

    def show(self, unit: str, *properties: str) -> dict[str, str]:
        active = self.dropin.exists()
        values = {
            "MemorySwapMax": "0" if active else "infinity",
            "CPUWeight": "500" if active else "100",
            "ControlGroup": self.control_group if unit == "session.slice" else (
                "/user.slice/user-1000.slice/user@1000.service"
            ),
        }
        if unit == "-.slice":
            return {"ControlGroup": values["ControlGroup"]}
        return {key: values[key] for key in properties if key in values}

    def daemon_reload(self) -> None:
        self.reload_calls += 1
        self._write_cgroup_state()


class Phase01Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.home = self.root / "home"
        self.systemd_user = self.home / ".config/systemd/user"
        self.systemd_user.mkdir(parents=True)
        self.dropin_dir = self.systemd_user / "session.slice.d"
        self.dropin = self.dropin_dir / "10-desktop-responsiveness.conf"
        self.state = self.root / "state"
        self.manifest = self.state / "transactions/01_session_slice.json"
        self.lock = self.state / "locks/01_session_slice.lock"
        self.cgroup_dir = self.root / "cgroup"
        self.fake_user = FakeSystemd(self.dropin, self.cgroup_dir)
        self.logger = logging.getLogger(f"phase01-test-{id(self)}")
        self.logger.handlers.clear()
        self.logger.addHandler(logging.NullHandler())

        self.patcher = patch.dict(
            PHASE01,
            {
                "HOME": self.home,
                "SYSTEMD_USER_DIR": self.systemd_user,
                "STATE_DIR": self.state,
                "MANIFEST": self.manifest,
                "LOCK_PATH": self.lock,
                "DROPIN_DIR": self.dropin_dir,
                "DROPIN_PATH": self.dropin,
                "UID": os.getuid(),
                "GID": os.getgid(),
                "client": lambda _logger, _mode: self.fake_user,
                "check_static_prerequisites": lambda _user: None,
                "cgroup_file": lambda _properties, filename: self.cgroup_dir / filename,
            },
        )
        self.patcher.start()

    def tearDown(self) -> None:
        self.patcher.stop()
        self.temp.cleanup()

    def run_phase(self, mode) -> None:
        PHASE01["run"](mode, self.logger)

    def test_dry_run_does_not_write_configuration_or_manifest(self) -> None:
        self.run_phase(PHASE01["Mode"].DRY_RUN)
        self.assertFalse(self.dropin.exists())
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.fake_user.reload_calls, 0)

    def test_install_writes_exact_policy_and_commits_manifest(self) -> None:
        self.run_phase(PHASE01["Mode"].INSTALL)
        self.assertEqual(
            self.dropin.read_text(encoding="utf-8"),
            PHASE01["DROPIN_CONTENT"],
        )
        self.assertTrue(self.manifest.is_file())
        self.assertEqual(self.fake_user.reload_calls, 1)

    def test_auto_install_uses_no_privileged_helper(self) -> None:
        self.run_phase(PHASE01["Mode"].AUTO_INSTALL)
        self.assertTrue(self.dropin.is_file())
        self.assertEqual(self.fake_user.reload_calls, 1)

    def test_rollback_removes_only_the_python_owned_file(self) -> None:
        self.run_phase(PHASE01["Mode"].INSTALL)
        self.run_phase(PHASE01["Mode"].ROLLBACK)
        self.assertFalse(self.dropin.exists())
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.fake_user.reload_calls, 2)

    def test_existing_exact_legacy_file_is_kept_by_rollback(self) -> None:
        self.dropin_dir.mkdir()
        self.dropin.write_text(PHASE01["DROPIN_CONTENT"], encoding="utf-8")
        self.dropin.chmod(0o644)
        self.run_phase(PHASE01["Mode"].INSTALL)
        self.run_phase(PHASE01["Mode"].ROLLBACK)
        self.assertTrue(self.dropin.is_file())
        self.assertEqual(
            self.dropin.read_text(encoding="utf-8"),
            PHASE01["DROPIN_CONTENT"],
        )

    def test_rollback_without_manifest_preserves_legacy_file(self) -> None:
        self.dropin_dir.mkdir()
        self.dropin.write_text(PHASE01["DROPIN_CONTENT"], encoding="utf-8")
        self.dropin.chmod(0o644)
        self.run_phase(PHASE01["Mode"].ROLLBACK)
        self.assertTrue(self.dropin.is_file())
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.fake_user.reload_calls, 0)

    def test_status_accepts_exact_legacy_file_without_claiming_ownership(self) -> None:
        self.dropin_dir.mkdir()
        self.dropin.write_text(PHASE01["DROPIN_CONTENT"], encoding="utf-8")
        self.dropin.chmod(0o644)
        self.fake_user.daemon_reload()
        self.run_phase(PHASE01["Mode"].STATUS)
        self.assertFalse(self.manifest.exists())

    def test_status_rejects_effective_cgroup_mismatch(self) -> None:
        self.dropin_dir.mkdir()
        self.dropin.write_text(PHASE01["DROPIN_CONTENT"], encoding="utf-8")
        self.dropin.chmod(0o644)
        self.fake_user.daemon_reload()
        (self.cgroup_dir / "cpu.weight").write_text("100\n", encoding="ascii")
        with self.assertRaises(PreflightError):
            self.run_phase(PHASE01["Mode"].STATUS)

    def test_different_existing_file_is_never_overwritten(self) -> None:
        self.dropin_dir.mkdir()
        original = "[Slice]\nCPUWeight=250\n"
        self.dropin.write_text(original, encoding="utf-8")
        with self.assertRaises(ConflictError):
            self.run_phase(PHASE01["Mode"].INSTALL)
        self.assertEqual(self.dropin.read_text(encoding="utf-8"), original)
        self.assertFalse(self.manifest.exists())

    def test_wrong_metadata_on_exact_file_is_a_conflict(self) -> None:
        self.dropin_dir.mkdir()
        self.dropin.write_text(PHASE01["DROPIN_CONTENT"], encoding="utf-8")
        self.dropin.chmod(0o600)
        with self.assertRaises(ConflictError):
            self.run_phase(PHASE01["Mode"].INSTALL)
        self.assertFalse(self.manifest.exists())

    def test_failed_effective_validation_restores_preinstall_file_state(self) -> None:
        def reject(_user, _logger) -> None:
            raise PreflightError("simulated effective-state mismatch")

        with patch.dict(PHASE01, {"verify_effective": reject}):
            with self.assertRaises(TransactionError):
                self.run_phase(PHASE01["Mode"].INSTALL)
        self.assertFalse(self.dropin.exists())
        self.assertFalse(self.manifest.exists())
        self.assertEqual(self.fake_user.reload_calls, 2)

    def test_rollback_refuses_an_external_file_edit(self) -> None:
        self.run_phase(PHASE01["Mode"].INSTALL)
        self.dropin.write_text("[Slice]\nCPUWeight=250\n", encoding="utf-8")
        with self.assertRaises(ConflictError):
            self.run_phase(PHASE01["Mode"].ROLLBACK)
        self.assertEqual(
            self.dropin.read_text(encoding="utf-8"),
            "[Slice]\nCPUWeight=250\n",
        )
        self.assertTrue(self.manifest.exists())


if __name__ == "__main__":
    unittest.main()
