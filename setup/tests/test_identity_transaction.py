from __future__ import annotations

import logging
import os
import tempfile
import unittest
from pathlib import Path

from setup_core.errors import ConflictError
from setup_core.identity_transaction import IdentityFileTransaction, ObjectIdentity
from setup_core.transaction import FileChange


class IdentityFileTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.allowed = self.root / "systemd"
        self.allowed.mkdir()
        self.target = self.allowed / "slice.d" / "policy.conf"
        self.manifest = self.root / "state" / "transactions" / "phase.json"
        self.logger = logging.getLogger(f"identity-transaction-{id(self)}")
        self.logger.handlers.clear()
        self.logger.addHandler(logging.NullHandler())
        self.tx = IdentityFileTransaction(
            "identity-test",
            self.manifest,
            self.logger,
            allowed_roots=[self.allowed],
        )
        self.content = "[Slice]\nMemoryLow=1G\n"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_dry_run_and_status_do_not_create_paths_or_manifest(self) -> None:
        self.assertEqual(
            self.tx.dry_run([FileChange.text(self.target, self.content)]),
            [(self.target, "CREATE")],
        )
        self.assertIsNone(self.tx.status())
        self.assertFalse(self.target.parent.exists())
        self.assertFalse(self.manifest.parent.exists())

    def test_create_commit_records_identity_and_rollback_removes_same_object(self) -> None:
        self.assertTrue(self.tx.install([FileChange.text(self.target, self.content)]))
        self.assertEqual(self.target.read_text(encoding="utf-8"), self.content)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o644)
        data = self.tx.status()
        self.assertIsNotNone(data)
        self.assertEqual(data["state"], "committed")
        expected = ObjectIdentity.from_json(data["files"][str(self.target)]["identity"])
        self.assertEqual(expected, ObjectIdentity.capture(self.target))
        self.assertTrue(self.tx.rollback())
        self.assertFalse(self.target.exists())
        self.assertFalse(self.manifest.exists())

    def test_exact_preexisting_file_is_keep_and_never_claimed(self) -> None:
        self.target.parent.mkdir(parents=True)
        self.target.write_text(self.content, encoding="utf-8")
        self.target.chmod(0o644)
        self.assertFalse(self.tx.install([FileChange.text(self.target, self.content)]))
        self.assertFalse(self.manifest.exists())
        self.assertFalse(self.tx.rollback())
        self.assertEqual(self.target.read_text(encoding="utf-8"), self.content)

    def test_committed_transaction_rejects_a_changed_desired_payload(self) -> None:
        self.tx.install([FileChange.text(self.target, self.content)])
        with self.assertRaises(ConflictError):
            self.tx.install([FileChange.text(self.target, "[Slice]\nMemoryLow=2G\n")])
        self.assertEqual(self.target.read_text(encoding="utf-8"), self.content)
        self.assertTrue(self.manifest.exists())

    def test_directory_creation_respects_restrictive_umask_and_is_journaled(self) -> None:
        previous_umask = os.umask(0o077)
        try:
            self.tx.install([FileChange.text(self.target, self.content)])
        finally:
            os.umask(previous_umask)
        directory_info = self.target.parent.stat()
        manifest = self.tx.status()
        self.assertEqual(directory_info.st_mode & 0o777, 0o700)
        self.assertEqual(
            manifest["managed_directory_identities"][str(self.target.parent)]["mode"],
            0o700,
        )
        self.assertTrue(self.tx.rollback())
        self.assertFalse(self.target.parent.exists())

    def test_validation_failure_activates_rollback_only_after_a_file_is_created(self) -> None:
        calls: list[str] = []

        def reject() -> None:
            raise RuntimeError("simulated validation failure")

        with self.assertRaises(Exception):
            self.tx.install(
                [FileChange.text(self.target, self.content)],
                activate=lambda: calls.append("activate"),
                validate=reject,
                rollback_validate=lambda: calls.append("rollback-validate"),
            )
        self.assertEqual(calls, ["activate", "activate", "rollback-validate"])
        self.assertFalse(self.target.exists())
        self.assertFalse(self.manifest.exists())

    def test_identical_external_replacement_is_not_removed_by_rollback(self) -> None:
        self.tx.install([FileChange.text(self.target, self.content)])
        held = self.target.with_name("held-original")
        self.target.rename(held)
        self.target.write_text(self.content, encoding="utf-8")
        self.target.chmod(0o644)
        with self.assertRaises(ConflictError):
            self.tx.rollback()
        self.assertEqual(self.target.read_text(encoding="utf-8"), self.content)
        self.assertTrue(held.is_file())
        self.assertTrue(self.manifest.exists())

    def test_prepared_recovery_removes_only_recorded_staging_inode(self) -> None:
        self.target.parent.mkdir(parents=True)
        staged = self.target.with_name(".policy.conf.setup-stage-test")
        staged.write_text(self.content, encoding="utf-8")
        staged.chmod(0o644)
        identity = ObjectIdentity.capture(staged)
        os.link(staged, self.target)
        self.tx._write({
            "schema": 1,
            "component": "identity-test",
            "state": "prepared",
            "transaction_kind": "identity-create-only-v1",
            "metadata": {},
            "files": {
                str(self.target): {
                    "identity": identity.to_json(),
                    "staged_path": str(staged),
                }
            },
            "kept_files": {},
            "managed_directories": [],
            "managed_directory_identities": {},
        })
        self.assertTrue(self.tx.rollback())
        self.assertFalse(self.target.exists())
        self.assertFalse(staged.exists())

    def test_prepared_object_without_identity_is_preserved(self) -> None:
        self.target.parent.mkdir(parents=True)
        self.target.write_text(self.content, encoding="utf-8")
        self.tx._write({
            "schema": 1,
            "component": "identity-test",
            "state": "prepared",
            "transaction_kind": "identity-create-only-v1",
            "metadata": {},
            "files": {
                str(self.target): {
                    "identity": None,
                    "staged_path": str(self.target.with_name(".stage-unknown")),
                }
            },
            "kept_files": {},
            "managed_directories": [],
            "managed_directory_identities": {},
        })
        with self.assertRaises(ConflictError):
            self.tx.rollback()
        self.assertEqual(self.target.read_text(encoding="utf-8"), self.content)
        self.assertTrue(self.manifest.exists())

    def test_failed_rollback_activation_is_retried_from_manifest(self) -> None:
        rollback_calls: list[int] = []

        def reject_apply() -> None:
            raise RuntimeError("simulated apply activation failure")

        def fail_first_rollback() -> None:
            rollback_calls.append(1)
            if len(rollback_calls) == 1:
                raise RuntimeError("simulated rollback activation failure")

        with self.assertRaises(Exception):
            self.tx.install(
                [FileChange.text(self.target, self.content)],
                metadata={"activation_required": True},
                activate=reject_apply,
                rollback_activate=fail_first_rollback,
            )

        pending = self.tx.status()
        self.assertIsNotNone(pending)
        self.assertTrue(pending["activation_pending"])
        self.assertFalse(self.target.exists())

        self.assertTrue(self.tx.rollback(activate=fail_first_rollback))
        self.assertEqual(len(rollback_calls), 2)
        self.assertFalse(self.manifest.exists())

    def test_symlinked_target_is_rejected_without_following_it(self) -> None:
        self.target.parent.mkdir(parents=True)
        outside = self.root / "outside"
        outside.write_text("preserve", encoding="utf-8")
        self.target.symlink_to(outside)
        with self.assertRaises(ConflictError):
            self.tx.dry_run([FileChange.text(self.target, self.content)])
        self.assertEqual(outside.read_text(encoding="utf-8"), "preserve")

    def test_manifest_rejects_an_external_hardlink(self) -> None:
        self.tx.install([FileChange.text(self.target, self.content)])
        manifest_link = self.root / "manifest-hardlink.json"
        os.link(self.manifest, manifest_link)
        with self.assertRaises(ConflictError):
            self.tx.status()
        self.assertTrue(self.target.is_file())
        self.assertTrue(self.manifest.is_file())

    def test_managed_file_with_an_external_hardlink_is_not_rolled_back(self) -> None:
        self.tx.install([FileChange.text(self.target, self.content)])
        outside = self.root / "external-hardlink.conf"
        os.link(self.target, outside)
        with self.assertRaises(ConflictError):
            self.tx.rollback()
        self.assertTrue(self.target.is_file())
        self.assertTrue(outside.is_file())
        self.assertTrue(self.manifest.is_file())

    def test_target_outside_allowed_root_is_rejected(self) -> None:
        outside = self.root / "outside.conf"
        with self.assertRaises(ConflictError):
            self.tx.dry_run([FileChange.text(outside, self.content)])


if __name__ == "__main__":
    unittest.main()
