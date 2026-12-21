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
HELPER = vars(PHASE02["ROOT_HELPER_MODULE"])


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

        class FakeSystem:
            pass

        component = FakeComponent()
        system = FakeSystem()
        effective_verifications: list[dict] = []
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
            "effective_before": {"snapshot": "pre-install"},
        }

        with patch.dict(
            PHASE02,
            {
                "run_privileged_helper": helper,
                "verify_effective_state": lambda _user, _system, expected, _logger: effective_verifications.append(expected),
                "_write_coordinator": lambda value: coordinator_writes.append(dict(value)),
                "_remove_coordinator": lambda: removed.append(True),
            },
        ):
            with self.assertRaises(PHASE02["TransactionError"]):
                PHASE02["_rollback_coordinator"](
                    data,
                    component,
                    FakeUser(),
                    system,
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
                system,
                PHASE02["Mode"].ROLLBACK,
                logging.getLogger("phase02-coordinator-test"),
            )

        self.assertEqual(helper_calls, ["rollback", "rollback"])
        self.assertEqual(component.rollback_calls, 1)
        self.assertTrue(data["system_rollback_completed"])
        self.assertEqual(removed, [True])
        self.assertEqual(effective_verifications, [{"snapshot": "pre-install"}])
        self.assertGreaterEqual(len(coordinator_writes), 3)


class Phase02EffectiveRollbackTests(unittest.TestCase):
    def test_rollback_effective_state_is_compared_with_the_preinstall_baseline(self) -> None:
        uid = PHASE02["UID"]
        expected = {
            "system:user.slice": {"configured": 0, "effective": 0},
            f"system:user-{uid}.slice": {"configured": 0, "effective": 0},
            f"system:user@{uid}.service": {"configured": 0, "effective": 0},
            "user:session.slice": {"configured": 0, "effective": 0},
            "user:session-graphical.slice": {"configured": 0, "effective": 0},
        }
        seen: list[tuple[str, str]] = []

        def read_effective(_client, manager, unit):
            seen.append((manager, unit))
            return 0, 0, "/sys/fs/cgroup/test/memory.low"

        class FakeClient:
            pass

        with patch.dict(PHASE02, {"_read_effective": read_effective}):
            PHASE02["verify_effective_state"](
                FakeClient(), FakeClient(), expected,
                logging.getLogger("phase02-effective-rollback-test"),
            )
            self.assertCountEqual(
                seen,
                [
                    ("system", "user.slice"),
                    ("system", f"user-{uid}.slice"),
                    ("system", f"user@{uid}.service"),
                    ("user", "session.slice"),
                    ("user", "session-graphical.slice"),
                ],
            )
            mismatched = {key: dict(value) for key, value in expected.items()}
            mismatched["system:user.slice"]["effective"] = 1
            with self.assertRaises(PHASE02["TransactionError"]):
                PHASE02["verify_effective_state"](
                    FakeClient(), FakeClient(), mismatched,
                    logging.getLogger("phase02-effective-rollback-test"),
                )

        with self.assertRaises(PHASE02["TransactionError"]):
            PHASE02["verify_effective_state"](
                FakeClient(), FakeClient(), {},
                logging.getLogger("phase02-effective-rollback-test"),
            )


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
        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.rollback()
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

    def test_rollback_retries_daemon_reload_after_files_were_removed(self) -> None:
        calls = 0

        def reload_with_one_failure() -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("simulated daemon-reload failure")

        self.transaction.reload_callback = reload_with_one_failure
        self.assertTrue(self.transaction.apply())
        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.rollback()

        manifest_path = self.state_root / f"{self.uid}.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["state"], "rollback_failed")
        self.assertTrue(manifest["reload_pending"])
        for relative, _content in self.transaction.targets:
            self.assertFalse((self.system_root / relative).exists())

        self.assertTrue(self.transaction.rollback())
        self.assertEqual(calls, 3)
        self.assertFalse(manifest_path.exists())

    def test_missing_journal_with_remaining_dropins_is_not_rollback_success(self) -> None:
        self.assertTrue(self.transaction.apply())
        (self.state_root / f"{self.uid}.json").unlink()
        with self.assertRaises(HELPER["HelperError"]):
            self.transaction.rollback()
        for relative, content in self.transaction.targets:
            self.assertEqual((self.system_root / relative).read_bytes(), content)

    def test_system_transaction_lock_and_ownership_are_global_across_uids(self) -> None:
        other = HELPER["SystemDropinTransaction"](
            self.uid + 1, system_root=self.system_root, state_root=self.state_root,
            owner=(self.uid, self.gid), reload_callback=lambda: None, require_root=False,
        )
        self.assertEqual(self.transaction.lock_path, other.lock_path)
        self.assertTrue(self.transaction.apply())
        with self.assertRaises(HELPER["HelperError"]):
            other.apply()

    def test_root_helper_bootstrap_uses_a_verified_staging_payload(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.home()) as directory:
            source = Path(directory) / "02_session_memory_low_helper.py"
            payload = b"print('verified helper payload')\n"
            source.write_bytes(payload)
            source.chmod(0o644)
            calls: list[list[str]] = []

            class FakeBroker:
                def __init__(self, _logger, _mode) -> None:
                    pass
                def run_pkexec(self, argv) -> None:
                    calls.append(list(argv))

            with patch.dict(PHASE02, {
                "HELPER_SOURCE": source,
                "ROOT_HELPER": Path(directory) / "root-helper.py",
                "_verify_root_helper_parent": lambda: None,
                "_verify_root_helper": lambda _source=None: None,
                "PrivilegeBroker": FakeBroker,
            }):
                PHASE02["ensure_root_helper_installed"](
                    PHASE02["Mode"].INSTALL,
                    logging.getLogger("phase02-helper-bootstrap-test"),
                )

            self.assertEqual(len(calls), 1)
            argv = calls[0]
            self.assertEqual(argv[:2], ["/usr/bin/python3", "-c"])
            self.assertNotIn(str(source), argv)
            self.assertEqual(PHASE02_MODULE.base64.b64decode(argv[3]), payload)
            self.assertEqual(argv[4], PHASE02_MODULE.hashlib.sha256(payload).hexdigest())
            self.assertIn("os.link(stage, target", argv[2])
            self.assertIn("read_verified(stage, {0o600})", argv[2])
            self.assertLess(
                argv[2].index("os.fchmod(fd, 0o600)"),
                argv[2].rindex("os.fchmod(fd, 0o755)"),
            )

    def test_helper_source_rejects_group_or_world_writable_source(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.home()) as directory:
            source = Path(directory) / "helper.py"
            source.write_text("print('unsafe')\n", encoding="utf-8")
            source.chmod(0o664)
            with patch.dict(PHASE02, {"HELPER_SOURCE": source}):
                with self.assertRaises(PreflightError):
                    PHASE02["_helper_source_bytes"]()

    def test_rollback_without_journal_and_without_targets_still_reloads(self) -> None:
        self.assertFalse(self.transaction.rollback())
        self.assertEqual(self.reloads, 1)

    def test_nested_user_dropin_directory_rejects_group_writable_mode(self) -> None:
        with tempfile.TemporaryDirectory(dir=Path.home()) as directory:
            base = Path(directory) / ".config" / "systemd" / "user"
            (base / "session.slice.d").mkdir(parents=True)
            (base / "session.slice.d").chmod(0o775)
            (base / "session-graphical.slice.d").mkdir()
            targets = (
                (base / "session.slice.d" / "policy.conf", "expected"),
                (base / "session-graphical.slice.d" / "policy.conf", "expected"),
            )
            with patch.dict(PHASE02, {"SYSTEMD_USER_DIR": base, "USER_TARGETS": targets}):
                with self.assertRaises(PreflightError):
                    PHASE02["check_user_dropin_directories"]()

    def test_privileged_helper_rejects_untrusted_parent(self) -> None:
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
