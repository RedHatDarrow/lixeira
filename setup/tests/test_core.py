from __future__ import annotations

import argparse
import io
import logging
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from setup_core.cli import Mode, add_mode_arguments, parse_mode
from setup_core.app import run_installer
from setup_core.errors import ConflictError, LockBusyError, PreflightError, TransactionError
from setup_core.filesystem import FileSnapshot, desired_snapshot
from setup_core.manifest import write_manifest
from setup_core.logging_config import configure_logging
from setup_core.locking import FileLock
from setup_core.privilege import PrivilegeBroker
from setup_core.systemd import SystemdClient
from setup_core.transaction import FileChange, FileTransaction


class CliTests(unittest.TestCase):
    def test_no_arguments_defaults_to_dry_run(self) -> None:
        parser = argparse.ArgumentParser()
        add_mode_arguments(parser)
        _args, mode = parse_mode(parser, [])
        self.assertIs(mode, Mode.DRY_RUN)

    def test_modes_are_mutually_exclusive(self) -> None:
        parser = argparse.ArgumentParser()
        add_mode_arguments(parser)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse_mode(parser, ["--install", "--auto-install"])


class TransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.target = self.root / "systemd" / "unit.d" / "policy.conf"
        self.manifest = self.root / "state" / "component.json"
        self.logger = logging.getLogger(f"test.transaction.{id(self)}")
        self.logger.handlers.clear()
        self.logger.addHandler(logging.NullHandler())
        self.tx = FileTransaction("test-component", self.manifest, self.logger, allowed_roots=[self.root])

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_create_and_rollback_restores_missing_state(self) -> None:
        self.tx.install([FileChange.text(self.target, "[Slice]\nCPUWeight=300\n")])
        self.assertEqual(self.target.read_text(), "[Slice]\nCPUWeight=300\n")
        self.assertTrue(self.manifest.exists())
        self.assertTrue(self.tx.rollback())
        self.assertFalse(self.target.exists())
        self.assertFalse(self.target.parent.exists())
        self.assertFalse(self.target.parent.parent.exists())
        self.assertFalse(self.manifest.exists())

    def test_update_preserves_original_state_for_user_rollback(self) -> None:
        self.tx.install([FileChange.text(self.target, "version-one\n")])
        self.tx.install([FileChange.text(self.target, "version-two\n")])
        self.assertEqual(self.target.read_text(), "version-two\n")
        self.tx.rollback()
        self.assertFalse(self.target.exists())

    def test_existing_unknown_file_is_not_overwritten(self) -> None:
        self.target.parent.mkdir(parents=True)
        self.target.write_text("user configuration\n")
        with self.assertRaises(ConflictError):
            self.tx.install([FileChange.text(self.target, "installer configuration\n")])
        self.assertEqual(self.target.read_text(), "user configuration\n")
        self.assertFalse(self.manifest.exists())

    def test_identical_preexisting_file_is_kept_and_not_removed_by_rollback(self) -> None:
        self.target.parent.mkdir(parents=True)
        self.target.write_text("[Slice]\nCPUWeight=300\n")
        self.tx.install([FileChange.text(self.target, "[Slice]\nCPUWeight=300\n")])
        self.tx.rollback()
        self.assertEqual(self.target.read_text(), "[Slice]\nCPUWeight=300\n")

    def test_validation_failure_rolls_back_files_and_manifest(self) -> None:
        def reject() -> None:
            raise RuntimeError("simulated effective-state mismatch")

        with self.assertRaises(TransactionError):
            self.tx.install(
                [FileChange.text(self.target, "new config\n")],
                validate=reject,
            )
        self.assertFalse(self.target.exists())
        self.assertFalse(self.target.parent.exists())
        self.assertFalse(self.manifest.exists())

    def test_automatic_rollback_preserves_external_edit_made_during_validation(self) -> None:
        def edit_then_reject() -> None:
            self.target.write_text("external edit during install\n")
            raise RuntimeError("simulated effective-state mismatch")

        with self.assertRaises(TransactionError):
            self.tx.install(
                [FileChange.text(self.target, "installer content\n")],
                validate=edit_then_reject,
            )
        self.assertEqual(self.target.read_text(), "external edit during install\n")
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_external_edit_blocks_rollback_without_deleting_user_data(self) -> None:
        self.tx.install([FileChange.text(self.target, "managed\n")])
        self.target.write_text("external edit\n")
        with self.assertRaises(ConflictError):
            self.tx.rollback()
        self.assertEqual(self.target.read_text(), "external edit\n")
        self.assertTrue(self.manifest.exists())

    def test_dry_run_does_not_create_files_or_manifest(self) -> None:
        plan = self.tx.dry_run([FileChange.text(self.target, "planned\n")])
        self.assertEqual(plan, [(self.target, "CREATE")])
        self.assertFalse(self.target.exists())
        self.assertFalse(self.manifest.exists())


    def test_failed_update_restores_previous_managed_generation(self) -> None:
        self.tx.install([FileChange.text(self.target, "generation-one\n")])

        def reject() -> None:
            raise RuntimeError("simulated verification failure")

        with self.assertRaises(TransactionError):
            self.tx.install([FileChange.text(self.target, "generation-two\n")], validate=reject)
        self.assertEqual(self.target.read_text(), "generation-one\n")
        self.assertEqual(self.tx.status()["state"], "committed")
        self.tx.rollback()
        self.assertFalse(self.target.exists())

    def test_prepared_transaction_can_be_recovered_after_interruption(self) -> None:
        after = desired_snapshot(self.target, b"partially installed\n")
        self.manifest.parent.mkdir(parents=True)
        write_manifest(self.manifest, {
            "schema": 1,
            "component": "test-component",
            "state": "prepared",
            "files": {
                str(self.target): {
                    "operation_before": FileSnapshot(False).to_json(),
                    "managed_before": FileSnapshot(False).to_json(),
                    "after": after.to_json(),
                }
            },
            "previous_manifest": None,
        })
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"partially installed\n")
        self.target.chmod(0o644)
        self.assertTrue(self.tx.rollback())
        self.assertFalse(self.target.exists())
        self.assertFalse(self.manifest.exists())

    def test_allowed_root_must_already_exist(self) -> None:
        missing_root = self.root / "not-created-yet"
        with self.assertRaises(ConflictError):
            FileTransaction("missing-root", self.manifest, self.logger, allowed_roots=[missing_root])

    def test_manifest_cannot_escape_allowed_roots(self) -> None:
        outside = self.root.parent / f"outside-{self.root.name}.conf"
        owned_root = self.root / "owned"
        owned_root.mkdir()
        other_tx = FileTransaction("restricted", self.manifest, self.logger, allowed_roots=[owned_root])
        with self.assertRaises(ConflictError):
            other_tx.dry_run([FileChange.text(outside, "forbidden\n")])


    def test_rollback_preserves_external_content_in_created_directory_and_can_retry(self) -> None:
        self.tx.install([FileChange.text(self.target, "owned\n")])
        external = self.target.parent / "external.txt"
        external.write_text("external data\n")
        with self.assertRaises(TransactionError):
            self.tx.rollback()
        self.assertEqual(external.read_text(), "external data\n")
        self.assertTrue(self.manifest.exists())
        external.unlink()
        self.assertTrue(self.tx.rollback())
        self.assertFalse(self.target.parent.exists())

    def test_rollback_does_not_remove_a_recreated_managed_directory(self) -> None:
        managed = self.root / "managed"
        held_original = self.root / "held-original"
        managed.mkdir(mode=0o755)
        original = managed.lstat()
        identity = {
            "dev": original.st_dev,
            "ino": original.st_ino,
            "uid": original.st_uid,
            "gid": original.st_gid,
            "mode": original.st_mode & 0o777,
        }

        managed.rename(held_original)
        managed.mkdir(mode=0o755)
        managed.chmod(0o755)

        failures = FileTransaction._remove_empty_directories(
            [managed],
            {str(managed): identity},
        )

        self.assertTrue(failures)
        self.assertIn("identity or metadata changed", failures[0])
        self.assertTrue(managed.is_dir())
        self.assertTrue(held_original.is_dir())

    def test_snapshot_round_trip_and_metadata(self) -> None:
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"binary\x00data")
        snapshot = FileSnapshot.capture(self.target)
        restored = FileSnapshot.from_json(snapshot.to_json())
        self.assertEqual(snapshot, restored)



class RuntimeContractTests(unittest.TestCase):
    def test_auto_install_logger_has_no_console_handler(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            logger = configure_logging("auto-mode-test", Mode.AUTO_INSTALL, Path(tmp))
            self.assertFalse(any(type(handler) is logging.StreamHandler for handler in logger.handlers))
            self.assertTrue((Path(tmp) / "auto-mode-test.log").exists())

    def test_unprivileged_auto_install_refuses_pkexec(self) -> None:
        logger = logging.getLogger(f"test.privilege.{id(self)}")
        logger.handlers.clear()
        logger.addHandler(logging.NullHandler())
        broker = PrivilegeBroker(logger, Mode.AUTO_INSTALL)
        with patch("setup_core.privilege.os.geteuid", return_value=1000):
            with self.assertRaises(PreflightError):
                broker.run_pkexec(["/usr/bin/install", "-D", "source", "target"])


    def test_read_only_modes_do_not_read_terminal_stdin(self) -> None:
        for mode_arg in ("--dry-run", "--status"):
            with self.subTest(mode=mode_arg), tempfile.TemporaryDirectory() as tmp:
                def read_stdin(mode, logger):
                    self.assertEqual(sys.stdin.read(), "")

                result = run_installer(
                    "test-readonly-stdin",
                    "test read-only stdin",
                    [mode_arg],
                    dry_run=read_stdin,
                    status=read_stdin,
                    install=lambda mode, logger: None,
                    rollback=lambda mode, logger: None,
                    state_dir=Path(tmp),
                )
                self.assertEqual(result, 0)

    def test_read_only_no_state_mode_does_not_create_logging_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "private-state"
            result = run_installer(
                "readonly-no-state",
                "read-only operation without persistent state",
                ["--dry-run"],
                dry_run=lambda mode, logger: None,
                status=lambda mode, logger: None,
                install=lambda mode, logger: None,
                rollback=lambda mode, logger: None,
                state_dir=state_dir,
                read_only_no_state=True,
            )
            self.assertEqual(result, 0)
            self.assertFalse(state_dir.exists())

    def test_auto_install_suppresses_stdout_stderr_and_stdin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            def install(mode, logger):
                self.assertIs(mode, Mode.AUTO_INSTALL)
                self.assertEqual(sys.stdin.read(), "")
                print("must not reach the terminal")
                print("must not reach stderr", file=sys.stderr)

            with tempfile.TemporaryFile(mode="w+t") as capture_out, tempfile.TemporaryFile(mode="w+t") as capture_err:
                with redirect_stdout(capture_out), redirect_stderr(capture_err):
                    result = run_installer(
                        "test-auto-install",
                        "test unattended mode",
                        ["--auto-install"],
                        dry_run=lambda mode, logger: None,
                        status=lambda mode, logger: None,
                        install=install,
                        rollback=lambda mode, logger: None,
                        state_dir=Path(tmp),
                    )
                capture_out.seek(0)
                capture_err.seek(0)
                self.assertEqual(result, 0)
                self.assertEqual(capture_out.read(), "")
                self.assertEqual(capture_err.read(), "")

    def test_file_lock_rejects_concurrent_instance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lock_path = Path(tmp) / "state" / "step.lock"
            with FileLock(lock_path):
                with self.assertRaises(LockBusyError):
                    with FileLock(lock_path):
                        pass

    def test_systemctl_user_calls_always_include_no_pager(self) -> None:
        logger = logging.getLogger(f"test.systemd.{id(self)}")
        logger.handlers.clear()
        logger.addHandler(logging.NullHandler())
        client = SystemdClient(logger, Mode.STATUS, user=True)
        completed = subprocess.CompletedProcess([], 0, stdout="Slice=app.slice\n")
        with patch.object(client.runner, "run", return_value=completed) as mocked:
            result = client.show("app-interactive.slice", "Slice")
        self.assertEqual(result["Slice"], "app.slice")
        self.assertEqual(
            mocked.call_args.args[0],
            ["systemctl", "--user", "--no-pager", "show", "-p", "Slice", "--", "app-interactive.slice"],
        )


if __name__ == "__main__":
    unittest.main()
