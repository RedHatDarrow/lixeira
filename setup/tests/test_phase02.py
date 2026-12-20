from __future__ import annotations

import importlib.util
import json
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

from setup_core.errors import PreflightError

PHASE02_SPEC = importlib.util.spec_from_file_location(
    "phase02_under_test",
    SRC / "02_session_memory_low.py",
)
if PHASE02_SPEC is None or PHASE02_SPEC.loader is None:
    raise RuntimeError("Could not load phase-02 implementation for tests.")
PHASE02_MODULE = importlib.util.module_from_spec(PHASE02_SPEC)
sys.modules[PHASE02_SPEC.name] = PHASE02_MODULE
PHASE02_SPEC.loader.exec_module(PHASE02_MODULE)
PHASE02 = vars(PHASE02_MODULE)
HELPER = PHASE02["ROOT_HELPER_MODULE"]


class Phase02CoordinatorTests(unittest.TestCase):
    def test_retry_skips_a_manager_rollback_that_already_succeeded(self) -> None:
        class FakeComponent:
            def __init__(self) -> None:
                self.manifest = {"state": "committed"}
                self.rollback_calls = 0

            def status(self):
                return self.manifest

            def rollback(self, *, activate=None) -> None:
                self.rollback_calls += 1
                self.manifest = None

        class FakeUser:
            @staticmethod
            def daemon_reload() -> None:
                return None

        component = FakeComponent()
        helper_calls: list[str] = []
        coordinator_writes: list[dict] = []
        removed: list[bool] = []

        def helper(action, _mode, _logger) -> None:
            helper_calls.append(action)
            if len(helper_calls) == 1:
                raise RuntimeError("simulated system-manager rollback failure")

        data = {
            "state": "committed",
            "system_started": True,
            "system_rollback_completed": False,
            "user_started": True,
            "user_rollback_completed": False,
            "user_reload_required": False,
        }

        with patch.dict(
            PHASE02,
            {
                "run_privileged_helper": helper,
                "_write_coordinator": lambda value: coordinator_writes.append(dict(value)),
                "_remove_coordinator": lambda: removed.append(True),
            },
        ):
            with self.assertRaises(PHASE02["TransactionError"]):
                PHASE02["_rollback_coordinator"](
                    data,
                    component,
                    FakeUser(),
                    PHASE02["Mode"].ROLLBACK,
                    logging.getLogger("phase02-coordinator-test"),
                )

            self.assertTrue(data["user_rollback_completed"])
            self.assertFalse(data["system_rollback_completed"])
            self.assertIsNone(component.manifest)
            self.assertEqual(component.rollback_calls, 1)

            PHASE02["_rollback_coordinator"](
                data,
                component,
                FakeUser(),
                PHASE02["Mode"].ROLLBACK,
                logging.getLogger("phase02-coordinator-test"),
            )

        self.assertEqual(helper_calls, ["rollback", "rollback"])
        self.assertEqual(component.rollback_calls, 1)
        self.assertTrue(data["system_rollback_completed"])
        self.assertEqual(removed, [True])
        self.assertGreaterEqual(len(coordinator_writes), 3)


class Phase02HelperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.uid = os.getuid()
        self.gid = os.getgid()
        self.system_root = self.root / "etc" / "systemd" / "system"
        self.system_root.mkdir(parents=True, mode=0o755)
        self.system_root.chmod(0o755)
        self.state_root = self.root / "var" / "lib" / "hypr-setup" / "phase02"
        self.reloads = 0

        def reload() -> None:
            self.reloads += 1

        self.transaction = HELPER["SystemDropinTransaction"](
            self.uid,
            system_root=self.system_root,
            state_root=self.state_root,
            owner=(self.uid, self.gid),
            reload_callback=reload,
            require_root=False,
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_preflight_is_read_only_and_reports_three_creates(self) -> None:
        plan = self.transaction.preflight()
        self.assertEqual([action for _path, action in plan], ["CREATE", "CREATE", "CREATE"])
        self.assertEqual(list(self.system_root.iterdir()), [])
        self.assertFalse(self.state_root.exists())
        self.assertEqual(self.reloads, 0)

    def test_apply_and_rollback_cover_only_three_fixed_dropins(self) -> None:
        self.assertTrue(self.transaction.apply())
        plan = self.transaction.preflight()
        self.assertEqual([action for _path, action in plan], ["KEEP", "KEEP", "KEEP"])
        for path, _content in self.transaction.targets:
            target = self.system_root / path
            self.assertTrue(target.is_file())
            self.assertEqual(target.stat().st_mode & 0o777, 0o644)
            self.assertEqual((target.stat().st_uid, target.stat().st_gid), (self.uid, self.gid))
        self.assertEqual(self.reloads, 1)

        self.assertTrue(self.transaction.rollback())
        for path, _content in self.transaction.targets:
            self.assertFalse((self.system_root / path).exists())
        self.assertFalse(self.state_root.joinpath(f"{self.uid}.json").exists())
        self.assertEqual(self.reloads, 2)

    def test_committed_apply_refuses_to_recreate_a_removed_target(self) -> None:
        self.assertTrue(self.transaction.apply())
        target_relative, _content = self.transaction.targets[0]
        target = self.system_root / target_relative
        target.unlink()

        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.apply()

        self.assertFalse(target.exists())
        self.assertEqual(self.reloads, 1)

    def test_exact_preexisting_files_are_kept_and_not_claimed(self) -> None:
        for relative, content in self.transaction.targets:
            target = self.system_root / relative
            target.parent.mkdir(mode=0o755)
            target.write_bytes(content)
            target.chmod(0o644)

        self.assertEqual(
            [action for _path, action in self.transaction.preflight()],
            ["KEEP", "KEEP", "KEEP"],
        )
        self.assertFalse(self.transaction.apply())
        self.assertFalse(self.transaction.rollback())
        for relative, content in self.transaction.targets:
            self.assertEqual((self.system_root / relative).read_bytes(), content)
        self.assertEqual(self.reloads, 0)

    def test_conflicting_file_aborts_before_any_system_write(self) -> None:
        relative, _content = self.transaction.targets[1]
        target = self.system_root / relative
        target.parent.mkdir(mode=0o755)
        target.write_text("unmanaged configuration\n", encoding="utf-8")

        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.apply()

        self.assertEqual(target.read_text(encoding="utf-8"), "unmanaged configuration\n")
        first_path, _ = self.transaction.targets[0]
        self.assertFalse((self.system_root / first_path).exists())
        self.assertEqual(self.reloads, 0)

    def test_symlinked_dropin_parent_is_rejected(self) -> None:
        relative, _content = self.transaction.targets[0]
        parent = self.system_root / relative.parent
        outside = self.root / "outside"
        outside.mkdir()
        parent.symlink_to(outside, target_is_directory=True)

        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.preflight()

        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(self.reloads, 0)

    def test_rollback_preserves_an_external_edit_and_retains_recovery_journal(self) -> None:
        self.assertTrue(self.transaction.apply())
        target_relative, _content = self.transaction.targets[0]
        target = self.system_root / target_relative
        target.write_text("external edit\n", encoding="utf-8")

        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.rollback()

        self.assertEqual(target.read_text(encoding="utf-8"), "external edit\n")
        manifest = json.loads(self.state_root.joinpath(f"{self.uid}.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["state"], "rollback_failed")
        self.assertEqual(self.reloads, 2)

    def test_privileged_helper_rejects_world_writable_parent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            helper_path = Path(directory) / "helper.py"
            with patch.object(PHASE02_MODULE, "ROOT_HELPER", helper_path):
                with self.assertRaises(PreflightError):
                    PHASE02_MODULE._verify_root_helper_parent()

    def test_auto_install_refuses_any_create_without_privilege(self) -> None:
        with self.assertRaises(PreflightError):
            PHASE02["enforce_auto_install_read_only"](
                [(Path("/user/session.slice.d/policy.conf"), "KEEP")],
                [(Path("/system/user.slice.d/policy.conf"), "CREATE")],
            )


if __name__ == "__main__":
    unittest.main()
