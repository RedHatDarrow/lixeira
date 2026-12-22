from __future__ import annotations

import os
import stat
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from setup_core.identity_mutation import DirectoryChain, MutationObjectIdentity, capture_object_at
from setup_core.identity_mutation_transaction import (
    IdentityMutationRequest,
    IdentityMutationTransaction,
)
from setup_core.errors import ConflictError, TransactionError


class IdentityMutationTransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.state = self.root / ".state"
        self.state.mkdir(mode=0o700)
        os.chmod(self.state, 0o700)
        self.journal = self.state / "transaction.json"
        self.tx = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def identity(self, path: Path) -> MutationObjectIdentity:
        with DirectoryChain(path.parent) as directory:
            return capture_object_at(directory.fd, path.name)

    def request(self, path: Path, operation: str, before=None, content=None, mode=0o644):
        return IdentityMutationRequest(path, operation, before, content, mode)

    def test_create_commit_and_rollback(self) -> None:
        target = self.root / "created.conf"
        self.assertTrue(self.tx.apply([self.request(target, "CREATE", content=b"new\n")]))
        created = self.identity(target)
        self.assertEqual(self.tx.status()["state"], "committed")
        self.assertTrue(self.tx.rollback())
        self.assertFalse(target.exists())
        self.assertIsNone(self.tx.status())
        self.assertNotEqual(created.inode, 0)

    def test_update_keeps_old_inode_as_backup_and_rollback_restores_it(self) -> None:
        target = self.root / "updated.conf"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", before, b"new\n")])
        journal = self.tx.status()
        stage = journal["operations"][0]["stage_name"]
        self.assertTrue((self.root / stage).exists())
        self.assertEqual(target.read_bytes(), b"new\n")
        self.assertNotEqual(self.identity(target).inode, before.inode)
        self.assertTrue(self.tx.rollback())
        self.assertEqual(self.identity(target), before)

    def test_remove_retains_backup_and_rollback_restores_object(self) -> None:
        target = self.root / "removed.conf"
        target.write_bytes(b"keep me\n")
        target.chmod(0o644)
        before = self.identity(target)
        self.tx.apply([self.request(target, "REMOVE", before)])
        journal = self.tx.status()
        backup = journal["operations"][0]["backup_name"]
        self.assertFalse(target.exists())
        self.assertEqual(self.identity(self.root / backup), before)
        self.tx.rollback()
        self.assertEqual(self.identity(target), before)

    def test_keep_is_verified_and_never_removed_by_rollback(self) -> None:
        target = self.root / "keep.conf"
        target.write_bytes(b"external exact file\n")
        target.chmod(0o644)
        before = self.identity(target)
        self.tx.apply([self.request(target, "KEEP", before)])
        self.tx.rollback()
        self.assertEqual(self.identity(target), before)

    def test_rollback_preserves_external_same_bytes_replacement(self) -> None:
        target = self.root / "updated.conf"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", before, b"new\n")])
        replacement = self.root / "replacement"
        replacement.write_bytes(b"new\n")
        replacement.chmod(0o644)
        os.replace(replacement, target)
        external = self.identity(target)
        with self.assertRaises(TransactionError):
            self.tx.rollback()
        self.assertEqual(self.identity(target), external)
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_create_rollback_preserves_external_replacement(self) -> None:
        target = self.root / "created.conf"
        self.tx.apply([self.request(target, "CREATE", content=b"managed\n")])
        replacement = self.root / "replacement"
        replacement.write_bytes(b"managed\n")
        replacement.chmod(0o644)
        os.replace(replacement, target)
        external = self.identity(target)
        with self.assertRaises(TransactionError):
            self.tx.rollback()
        self.assertEqual(self.identity(target), external)

    def test_dry_run_is_read_only(self) -> None:
        target = self.root / "new.conf"
        output = self.tx.dry_run([self.request(target, "CREATE", content=b"new")])
        self.assertEqual(output, [(target, "CREATE")])
        self.assertFalse(self.journal.exists())
        self.assertEqual(list(self.root.glob(".*identity-*")), [])

    def test_dry_run_rejects_unexpected_existing_create_target(self) -> None:
        target = self.root / "new.conf"
        target.write_bytes(b"external")
        target.chmod(0o644)
        with self.assertRaises(ConflictError):
            self.tx.dry_run([self.request(target, "CREATE", content=b"managed")])

    def test_create_refuses_target_that_appeared_after_preflight(self) -> None:
        target = self.root / "new.conf"
        self.tx.dry_run([self.request(target, "CREATE", content=b"managed")])
        target.write_bytes(b"external")
        target.chmod(0o644)
        with self.assertRaises(ConflictError):
            self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        self.assertEqual(target.read_bytes(), b"external")
        self.assertFalse(self.journal.exists())

    def test_create_race_during_promotion_preserves_external_target(self) -> None:
        target = self.root / "created.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_link = mutation.link_no_replace_at
        def race_before_create_link(fd, source, destination):
            if destination == target.name:
                target.write_bytes(b"external object")
                target.chmod(0o644)
            real_link(fd, source, destination)
        with patch.object(mutation, "link_no_replace_at", side_effect=race_before_create_link):
            with self.assertRaises(TransactionError):
                self.tx.apply([self.request(target, "CREATE", content=b"managed object")])
        self.assertEqual(target.read_bytes(), b"external object")
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_duplicate_targets_are_rejected(self) -> None:
        target = self.root / "duplicate.conf"
        request = self.request(target, "CREATE", content=b"x")
        with self.assertRaises(ConflictError):
            self.tx.dry_run([request, request])

    def test_dry_run_plans_missing_parent_without_creating_it(self) -> None:
        target = self.root / "missing" / "nested" / "target.conf"
        output = self.tx.dry_run([self.request(target, "CREATE", content=b"x")])
        self.assertEqual(output, [(target, "CREATE")])
        self.assertFalse(target.parent.exists())
        self.assertFalse(self.journal.exists())

    def test_create_creates_and_rollback_removes_nested_parent_directories(self) -> None:
        target = self.root / "new-parent" / "nested" / "target.conf"
        self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        journal = self.tx.status()
        self.assertEqual(len(journal["directories"]), 2)
        self.assertTrue(target.parent.is_dir())
        self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o755)
        self.assertEqual(target.read_bytes(), b"managed")
        self.tx.rollback()
        self.assertFalse(target.exists())
        self.assertFalse((self.root / "new-parent").exists())

    def test_multiple_creates_share_one_planned_parent_directory(self) -> None:
        parent = self.root / "shared" / "nested"
        first = parent / "first.conf"
        second = parent / "second.conf"
        self.tx.apply([
            self.request(first, "CREATE", content=b"first"),
            self.request(second, "CREATE", content=b"second"),
        ])
        journal = self.tx.status()
        self.assertEqual(len(journal["directories"]), 2)
        self.assertEqual(first.read_bytes(), b"first")
        self.assertEqual(second.read_bytes(), b"second")
        self.tx.rollback()
        self.assertFalse((self.root / "shared").exists())

    def test_directory_race_after_preflight_is_not_adopted(self) -> None:
        target = self.root / "raced-parent" / "target.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_rename = mutation.rename_no_replace_at
        def race_final_directory(fd, source, destination):
            if source.startswith(".identity-dir-") and destination == "raced-parent":
                os.mkdir(destination, 0o755, dir_fd=fd)
            real_rename(fd, source, destination)
        with patch.object(mutation, "rename_no_replace_at", side_effect=race_final_directory):
            with self.assertRaises(TransactionError):
                self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        self.assertTrue(target.parent.is_dir())
        self.assertIsNone(self.tx.status())
        self.assertFalse(target.exists())
        self.assertFalse(list(self.root.glob(".identity-dir-*")))

    def test_existing_parent_directories_are_never_removed(self) -> None:
        parent = self.root / "existing-parent"
        parent.mkdir()
        target = parent / "target.conf"
        self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        self.assertEqual(self.tx.status()["directories"], [])
        self.tx.rollback()
        self.assertTrue(parent.is_dir())
        self.assertFalse(target.exists())

    def test_missing_parent_is_rejected_for_keep_and_update(self) -> None:
        target = self.root / "missing" / "target.conf"
        bogus = MutationObjectIdentity(1, 2, os.getuid(), os.getgid(), 0o644, 1, "0" * 64)
        for operation in ("KEEP", "UPDATE", "REMOVE"):
            with self.subTest(operation=operation):
                request = self.request(target, operation, bogus, b"new" if operation == "UPDATE" else None)
                with self.assertRaises(ConflictError):
                    self.tx.dry_run([request])
        self.assertFalse(target.parent.exists())

    def test_file_component_in_target_parent_path_is_rejected(self) -> None:
        parent = self.root / "not-a-directory"
        parent.write_text("file")
        target = parent / "target.conf"
        with self.assertRaises(ConflictError):
            self.tx.dry_run([self.request(target, "CREATE", content=b"x")])

    def test_crash_after_mkdir_before_identity_journal_fails_closed(self) -> None:
        target = self.root / "new-parent" / "target.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_mkdir = mutation.os.mkdir
        def crash_after_mkdir(name, mode=0o777, *, dir_fd=None):
            real_mkdir(name, mode, dir_fd=dir_fd)
            if name.startswith(".identity-dir-"):
                raise KeyboardInterrupt("simulated crash after mkdir before identity persistence")
        with patch.object(mutation.os, "mkdir", side_effect=crash_after_mkdir):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        recovered = IdentityMutationTransaction("phase08-test", self.journal, allowed_roots=(self.root,))
        with self.assertRaises(TransactionError):
            recovered.recover()
        self.assertFalse(target.parent.exists())
        self.assertTrue(list(self.root.glob(".identity-dir-*")))
        self.assertEqual(recovered.status()["state"], "rollback_failed")

    def test_crash_before_first_mkdir_leaves_no_directory_and_recovers_cleanly(self) -> None:
        target = self.root / "new-parent" / "nested" / "target.conf"
        import setup_core.identity_mutation_transaction as mutation
        def crash_before_any_directory(name, mode=0o777, *, dir_fd=None):
            raise KeyboardInterrupt("simulated crash before first mkdir")
        with patch.object(mutation.os, "mkdir", side_effect=crash_before_any_directory):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        recovered = IdentityMutationTransaction("phase08-test", self.journal, allowed_roots=(self.root,))
        self.assertTrue(recovered.recover())
        self.assertFalse((self.root / "new-parent").exists())
        self.assertIsNone(recovered.status())

    def test_crash_after_staged_directory_identity_is_journaled_recovers_cleanly(self) -> None:
        target = self.root / "new-parent" / "target.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_rename = mutation.rename_no_replace_at
        def crash_before_directory_promotion(fd, source, destination):
            if source.startswith(".identity-dir-") and destination == "new-parent":
                raise KeyboardInterrupt("simulated crash after stage identity persistence")
            real_rename(fd, source, destination)
        with patch.object(mutation, "rename_no_replace_at", side_effect=crash_before_directory_promotion):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        self.assertTrue(list(self.root.glob(".identity-dir-*")))
        recovered = IdentityMutationTransaction("phase08-test", self.journal, allowed_roots=(self.root,))
        self.assertTrue(recovered.recover())
        self.assertFalse(target.parent.exists())
        self.assertFalse(list(self.root.glob(".identity-dir-*")))
        self.assertIsNone(recovered.status())

    def test_crash_before_nested_mkdir_removes_verified_parent_on_recovery(self) -> None:
        target = self.root / "new-parent" / "nested" / "target.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_mkdir = mutation.os.mkdir
        calls = 0
        def crash_before_nested(name, mode=0o777, *, dir_fd=None):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise KeyboardInterrupt("simulated crash before nested mkdir")
            real_mkdir(name, mode, dir_fd=dir_fd)
        with patch.object(mutation.os, "mkdir", side_effect=crash_before_nested):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        recovered = IdentityMutationTransaction("phase08-test", self.journal, allowed_roots=(self.root,))
        self.assertTrue(recovered.recover())
        self.assertFalse((self.root / "new-parent").exists())

    def test_validation_detects_created_parent_replacement_before_commit(self) -> None:
        target = self.root / "new-parent" / "target.conf"
        moved = self.root / "original-parent"
        def replace_parent():
            target.parent.rename(moved)
            target.parent.mkdir()
        with self.assertRaises(TransactionError):
            self.tx.apply(
                [self.request(target, "CREATE", content=b"managed")],
                validate=replace_parent,
            )
        self.assertTrue(target.parent.is_dir())
        self.assertTrue(moved.is_dir())
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_rollback_preserves_replaced_created_parent_directory(self) -> None:
        target = self.root / "new-parent" / "target.conf"
        self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        parent = target.parent
        moved = self.root / "original-parent"
        parent.rename(moved)
        parent.mkdir()
        with self.assertRaises(TransactionError):
            self.tx.rollback()
        self.assertTrue(parent.is_dir())
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_rollback_keeps_created_directory_if_external_file_appears(self) -> None:
        target = self.root / "new-parent" / "target.conf"
        self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        (target.parent / "external.txt").write_text("external")
        with self.assertRaises(TransactionError):
            self.tx.rollback()
        self.assertTrue((target.parent / "external.txt").exists())
        self.assertTrue(target.parent.is_dir())

    def test_symlinked_target_parent_is_rejected(self) -> None:
        real = self.root / "real"
        real.mkdir()
        link = self.root / "link"
        link.symlink_to(real, target_is_directory=True)
        target = link / "target.conf"
        with self.assertRaises(ConflictError):
            self.tx.dry_run([self.request(target, "CREATE", content=b"x")])

    def test_apply_requires_previous_identity_for_update(self) -> None:
        target = self.root / "missing.conf"
        with self.assertRaises(ValueError):
            self.tx.dry_run([self.request(target, "UPDATE", content=b"x")])

    def test_keep_detects_external_modification_before_apply(self) -> None:
        target = self.root / "keep.conf"
        target.write_bytes(b"before")
        target.chmod(0o644)
        before = self.identity(target)
        target.write_bytes(b"after!")
        target.chmod(0o644)
        with self.assertRaises(ConflictError):
            self.tx.apply([self.request(target, "KEEP", before)])

    def test_activation_failure_rolls_back_and_retries_activation(self) -> None:
        target = self.root / "created.conf"
        calls = []
        def activate():
            calls.append("activate")
            if len(calls) == 1:
                raise RuntimeError("simulated reload error")
        with self.assertRaises(TransactionError):
            self.tx.apply(
                [self.request(target, "CREATE", content=b"created")],
                activate=activate,
            )
        self.assertEqual(calls, ["activate", "activate"])
        self.assertFalse(target.exists())
        self.assertIsNone(self.tx.status())

    def test_committed_journal_allows_next_generation_and_rollback_restores_prior_files(self) -> None:
        target = self.root / "created.conf"
        self.tx.apply([self.request(target, "CREATE", content=b"first")])
        first_generation_id = self.tx.status()["generation_id"]
        second = self.root / "second.conf"
        self.tx.apply([self.request(second, "CREATE", content=b"second")])
        second_generation = self.tx.status()
        self.assertNotEqual(second_generation["generation_id"], first_generation_id)
        self.assertIsNone(second_generation["previous_generation"])
        self.assertTrue(target.exists())
        self.assertTrue(second.exists())
        self.tx.rollback()
        self.assertTrue(target.exists())
        self.assertFalse(second.exists())
        self.assertIsNone(self.tx.status())


    def test_recover_after_crash_before_update_stage_creation(self) -> None:
        target = self.root / "updated.conf"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        import setup_core.identity_mutation_transaction as mutation
        real_create = mutation.create_staged_file_at
        def crash_before_target_stage(fd, name, content, *, mode=0o644):
            if ".identity-" in name:
                raise KeyboardInterrupt("simulated crash before UPDATE stage creation")
            return real_create(fd, name, content, mode=mode)
        with patch.object(
            mutation,
            "create_staged_file_at",
            side_effect=crash_before_target_stage,
        ):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "UPDATE", before, b"new\n")])
        recovered = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        self.assertTrue(recovered.recover())
        self.assertEqual(self.identity(target), before)
        self.assertIsNone(recovered.status())

    def test_recover_after_crash_immediately_after_update_exchange(self) -> None:
        target = self.root / "updated.conf"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        import setup_core.identity_mutation_transaction as mutation
        real_exchange = mutation.rename_exchange_at
        def crash_after_exchange(fd, first, second):
            real_exchange(fd, first, second)
            if first.startswith(f".{target.name}.identity-") or second == target.name:
                raise KeyboardInterrupt("simulated process crash")
        with patch.object(mutation, "rename_exchange_at", side_effect=crash_after_exchange):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "UPDATE", before, b"new\n")])
        self.assertEqual(self.tx.status()["state"], "prepared")
        recovered = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        self.assertTrue(recovered.recover())
        self.assertEqual(self.identity(target), before)
        self.assertIsNone(recovered.status())

    def test_recover_after_crash_immediately_after_remove_rename(self) -> None:
        target = self.root / "removed.conf"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        import setup_core.identity_mutation_transaction as mutation
        real_rename = mutation.rename_no_replace_at
        def crash_after_target_move(fd, source, destination):
            real_rename(fd, source, destination)
            if source == target.name and destination.startswith(f".{target.name}.identity-backup-"):
                raise KeyboardInterrupt("simulated process crash")
        with patch.object(mutation, "rename_no_replace_at", side_effect=crash_after_target_move):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "REMOVE", before)])
        recovered = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        self.assertTrue(recovered.recover())
        self.assertEqual(self.identity(target), before)
        self.assertIsNone(recovered.status())

    def test_journal_parent_requires_owner_write_and_execute(self) -> None:
        readonly = self.root / "readonly-state"
        readonly.mkdir(mode=0o700)
        os.chmod(readonly, 0o500)
        with self.assertRaises(ConflictError):
            IdentityMutationTransaction(
                "phase08-test", readonly / "transaction.json", allowed_roots=(self.root,)
            )

    def test_journal_path_cannot_also_be_a_mutation_target(self) -> None:
        with self.assertRaises(ConflictError):
            self.tx.dry_run([self.request(self.journal, "CREATE", content=b"overwrite journal")])

    def test_parent_traversal_is_rejected_before_normalization(self) -> None:
        target = self.root / "sub" / ".." / "outside.conf"
        with self.assertRaises(ConflictError):
            self.tx.dry_run([self.request(target, "CREATE", content=b"x")])


    def test_recover_after_crash_immediately_after_create_link(self) -> None:
        target = self.root / "created.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_link = mutation.link_no_replace_at
        def crash_after_create_link(fd, source, destination):
            real_link(fd, source, destination)
            if destination == target.name:
                raise KeyboardInterrupt("simulated process crash")
        with patch.object(mutation, "link_no_replace_at", side_effect=crash_after_create_link):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"new\n")])
        recovered = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        self.assertTrue(recovered.recover())
        self.assertFalse(target.exists())
        self.assertIsNone(recovered.status())

    def test_rollback_rejects_unexpected_hardlink_and_preserves_both_names(self) -> None:
        target = self.root / "updated.conf"
        alias = self.root / "external-alias"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", before, b"new\n")])
        os.link(target, alias)
        with self.assertRaises(TransactionError):
            self.tx.rollback()
        self.assertEqual(target.read_bytes(), b"new\n")
        self.assertEqual(alias.read_bytes(), b"new\n")
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_directory_lock_refuses_concurrent_mutation(self) -> None:
        target = self.root / "created.conf"
        second = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        with self.tx._locked(exclusive=True):
            with self.assertRaises(TransactionError):
                second.apply([self.request(target, "CREATE", content=b"x")])
        self.assertFalse(target.exists())

    def test_journal_parent_must_be_private(self) -> None:
        shared = self.root / "shared-state"
        shared.mkdir(mode=0o755)
        os.chmod(shared, 0o755)
        with self.assertRaises(ConflictError):
            IdentityMutationTransaction(
                "phase08-test", shared / "transaction.json", allowed_roots=(self.root,)
            )


    def test_multi_operation_commit_and_full_rollback(self) -> None:
        created = self.root / "created.conf"
        updated = self.root / "updated.conf"
        removed = self.root / "removed.conf"
        kept = self.root / "kept.conf"
        updated.write_bytes(b"old-update")
        removed.write_bytes(b"old-remove")
        kept.write_bytes(b"external-keep")
        for path in (updated, removed, kept):
            path.chmod(0o644)
        updated_before = self.identity(updated)
        removed_before = self.identity(removed)
        kept_before = self.identity(kept)
        self.tx.apply([
            self.request(created, "CREATE", content=b"new-create"),
            self.request(updated, "UPDATE", updated_before, b"new-update"),
            self.request(removed, "REMOVE", removed_before),
            self.request(kept, "KEEP", kept_before),
        ])
        self.assertTrue(created.exists())
        self.assertEqual(updated.read_bytes(), b"new-update")
        self.assertFalse(removed.exists())
        self.tx.rollback()
        self.assertFalse(created.exists())
        self.assertEqual(self.identity(updated), updated_before)
        self.assertEqual(self.identity(removed), removed_before)
        self.assertEqual(self.identity(kept), kept_before)

    def test_crash_before_stage_identity_is_journaled_fails_closed(self) -> None:
        target = self.root / "created.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_create = mutation.create_staged_file_at
        def crash_after_target_stage(fd, name, content, *, mode=0o644):
            result = real_create(fd, name, content, mode=mode)
            if ".identity-" in name:
                raise KeyboardInterrupt("simulated process crash before identity journal update")
            return result
        with patch.object(mutation, "create_staged_file_at", side_effect=crash_after_target_stage):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"uncommitted")])
        journal = self.tx.status()
        stage_name = journal["operations"][0]["stage_name"]
        self.assertTrue((self.root / stage_name).exists())
        with self.assertRaises(TransactionError):
            self.tx.recover()
        self.assertTrue((self.root / stage_name).exists())
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_crash_during_activation_leaves_retryable_activation_pending(self) -> None:
        target = self.root / "created.conf"
        calls = []
        def activate():
            calls.append("reload")
            if len(calls) == 1:
                raise KeyboardInterrupt("simulated crash after external activation attempt")
        with self.assertRaises(KeyboardInterrupt):
            self.tx.apply([self.request(target, "CREATE", content=b"managed")], activate=activate)
        self.assertTrue(self.tx.status()["activation_pending"])
        recovered = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        self.assertTrue(recovered.recover(activate=activate))
        self.assertEqual(calls, ["reload", "reload"])
        self.assertFalse(target.exists())
        self.assertIsNone(recovered.status())


    def test_update_exchange_compensates_if_target_races_after_preflight(self) -> None:
        target = self.root / "updated.conf"
        target.write_bytes(b"old\n")
        target.chmod(0o644)
        before = self.identity(target)
        import setup_core.identity_mutation_transaction as mutation
        real_exchange = mutation.rename_exchange_at
        external_path = self.root / "old-displaced-by-external-writer"
        def race_before_target_exchange(fd, first, second):
            if first.startswith(f".{target.name}.identity-") and second == target.name:
                os.rename(target, external_path)
                target.write_bytes(b"external replacement\n")
                target.chmod(0o644)
                real_exchange(fd, first, second)
            else:
                real_exchange(fd, first, second)
        with patch.object(mutation, "rename_exchange_at", side_effect=race_before_target_exchange):
            with self.assertRaises(TransactionError):
                self.tx.apply([self.request(target, "UPDATE", before, b"managed new\n")])
        self.assertEqual(target.read_bytes(), b"external replacement\n")
        self.assertTrue(external_path.exists())
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_remove_restores_object_moved_by_external_race(self) -> None:
        target = self.root / "removed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        before = self.identity(target)
        import setup_core.identity_mutation_transaction as mutation
        real_rename = mutation.rename_no_replace_at
        displaced = self.root / "original-displaced-by-external-writer"
        def race_before_remove(fd, source, destination):
            if source == target.name and destination.startswith(f".{target.name}.identity-backup-"):
                os.rename(target, displaced)
                target.write_bytes(b"external replacement\n")
                target.chmod(0o644)
            real_rename(fd, source, destination)
        with patch.object(mutation, "rename_no_replace_at", side_effect=race_before_remove):
            with self.assertRaises(TransactionError):
                self.tx.apply([self.request(target, "REMOVE", before)])
        self.assertEqual(target.read_bytes(), b"external replacement\n")
        self.assertTrue(displaced.exists())
        self.assertEqual(self.tx.status()["state"], "rollback_failed")

    def test_recovery_refuses_replaced_target_parent_directory(self) -> None:
        parent = self.root / "target-dir"
        parent.mkdir()
        moved = self.root / "target-dir-moved"
        target = parent / "created.conf"
        import setup_core.identity_mutation_transaction as mutation
        real_link = mutation.link_no_replace_at
        def crash_before_link(fd, source, destination):
            if destination == target.name:
                raise KeyboardInterrupt("simulated crash before create promotion")
            real_link(fd, source, destination)
        with patch.object(mutation, "link_no_replace_at", side_effect=crash_before_link):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "CREATE", content=b"managed")])
        parent.rename(moved)
        parent.mkdir()
        recovered = IdentityMutationTransaction(
            "phase08-test", self.journal, allowed_roots=(self.root,)
        )
        with self.assertRaises(TransactionError):
            recovered.recover()
        self.assertEqual(recovered.status()["state"], "rollback_failed")
        self.assertTrue(list(moved.glob(".*identity-*")))


    def test_post_validation_rechecks_object_identity_before_commit(self) -> None:
        target = self.root / "created.conf"
        def replace_managed_output():
            replacement = self.root / "replacement"
            replacement.write_bytes(b"managed payload")
            replacement.chmod(0o644)
            os.replace(replacement, target)
        with self.assertRaises(TransactionError):
            self.tx.apply(
                [self.request(target, "CREATE", content=b"managed payload")],
                validate=replace_managed_output,
            )
        self.assertEqual(target.read_bytes(), b"managed payload")
        self.assertEqual(self.tx.status()["state"], "rollback_failed")


    def test_generation_handoff_keeps_only_latest_rollback_point(self) -> None:
        target = self.root / "managed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        original = self.identity(target)

        self.tx.apply([self.request(target, "UPDATE", original, b"generation-one\n")])
        first = self.tx.status()
        first_backup = first["operations"][0]["stage_name"]
        first_generation_id = first["generation_id"]
        self.assertTrue((self.root / first_backup).exists())

        generation_one = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", generation_one, b"generation-two\n")])
        second = self.tx.status()
        second_backup = second["operations"][0]["stage_name"]
        self.assertNotEqual(second["generation_id"], first_generation_id)
        self.assertIsNone(second["previous_generation"])
        self.assertFalse((self.root / first_backup).exists())
        self.assertTrue((self.root / second_backup).exists())
        generation_two = self.identity(target)

        self.tx.apply([self.request(target, "UPDATE", generation_two, b"generation-three\n")])
        third = self.tx.status()
        self.assertFalse((self.root / second_backup).exists())
        self.assertEqual(target.read_bytes(), b"generation-three\n")
        self.tx.rollback()
        self.assertEqual(self.identity(target), generation_two)
        self.assertIsNone(self.tx.status())

    def test_failed_new_generation_restores_previous_committed_journal(self) -> None:
        target = self.root / "managed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        original = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", original, b"generation-one\n")])
        first = self.tx.status()
        first_generation_id = first["generation_id"]
        generation_one = self.identity(target)

        calls = []
        def activate():
            calls.append("activate")
            if len(calls) == 1:
                raise RuntimeError("simulated activation failure")
        with self.assertRaises(TransactionError):
            self.tx.apply(
                [self.request(target, "UPDATE", generation_one, b"generation-two\n")],
                activate=activate,
            )

        self.assertEqual(calls, ["activate", "activate"])
        self.assertEqual(target.read_bytes(), b"generation-one\n")
        restored = self.tx.status()
        self.assertEqual(restored["generation_id"], first_generation_id)
        self.assertEqual(restored["state"], "committed")
        self.assertIsNone(restored["previous_generation"])
        self.tx.rollback()
        self.assertEqual(target.read_bytes(), b"original\n")
        self.assertIsNone(self.tx.status())

    def test_recovery_of_prepared_next_generation_restores_previous_journal(self) -> None:
        target = self.root / "managed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        original = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", original, b"generation-one\n")])
        first = self.tx.status()
        first_generation_id = first["generation_id"]
        generation_one = self.identity(target)

        import setup_core.identity_mutation_transaction as mutation
        real_exchange = mutation.rename_exchange_at
        def crash_after_second_generation_exchange(fd, first_name, second_name):
            real_exchange(fd, first_name, second_name)
            if first_name.startswith(f".{target.name}.identity-") and second_name == target.name:
                raise KeyboardInterrupt("simulated crash during next generation")
        with patch.object(mutation, "rename_exchange_at", side_effect=crash_after_second_generation_exchange):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "UPDATE", generation_one, b"generation-two\n")])

        recovered = IdentityMutationTransaction("phase08-test", self.journal, allowed_roots=(self.root,))
        self.assertTrue(recovered.recover())
        self.assertEqual(target.read_bytes(), b"generation-one\n")
        restored = recovered.status()
        self.assertEqual(restored["generation_id"], first_generation_id)
        self.assertEqual(restored["state"], "committed")
        self.tx = recovered
        self.tx.rollback()
        self.assertEqual(target.read_bytes(), b"original\n")
        self.assertIsNone(self.tx.status())

    def test_interrupted_previous_backup_cleanup_is_retryable(self) -> None:
        target = self.root / "managed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        original = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", original, b"generation-one\n")])
        first_backup = self.tx.status()["operations"][0]["stage_name"]
        generation_one = self.identity(target)

        import setup_core.identity_mutation_transaction as mutation
        real_unlink = mutation.IdentityMutationTransaction._unlink_verified
        def interrupt_previous_backup_cleanup(dir_fd, name, identity, *, expected_nlink=1):
            if name == first_backup:
                raise KeyboardInterrupt("simulated crash while cleaning prior generation")
            return real_unlink(dir_fd, name, identity, expected_nlink=expected_nlink)
        with patch.object(
            mutation.IdentityMutationTransaction,
            "_unlink_verified",
            side_effect=interrupt_previous_backup_cleanup,
        ):
            with self.assertRaises(KeyboardInterrupt):
                self.tx.apply([self.request(target, "UPDATE", generation_one, b"generation-two\n")])

        pending = self.tx.status()
        self.assertEqual(pending["state"], "committed")
        self.assertIsNotNone(pending["previous_generation"])
        self.assertTrue((self.root / first_backup).exists())
        recovered = IdentityMutationTransaction("phase08-test", self.journal, allowed_roots=(self.root,))
        self.assertTrue(recovered.recover())
        complete = recovered.status()
        self.assertEqual(complete["state"], "committed")
        self.assertIsNone(complete["previous_generation"])
        self.assertFalse((self.root / first_backup).exists())
        self.assertEqual(target.read_bytes(), b"generation-two\n")

    def test_previous_backup_cleanup_refuses_same_bytes_new_inode(self) -> None:
        target = self.root / "managed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        original = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", original, b"generation-one\n")])
        first_backup = self.tx.status()["operations"][0]["stage_name"]
        external_path = self.root / "external-replacement"
        external_path.write_bytes(b"original\n")
        external_path.chmod(0o644)
        os.replace(external_path, self.root / first_backup)
        external_identity = self.identity(self.root / first_backup)
        generation_one = self.identity(target)

        with self.assertRaises(TransactionError):
            self.tx.apply([self.request(target, "UPDATE", generation_one, b"generation-two\n")])

        pending = self.tx.status()
        self.assertEqual(pending["state"], "committed")
        self.assertIsNotNone(pending["previous_generation"])
        self.assertEqual(self.identity(self.root / first_backup), external_identity)
        self.assertEqual(target.read_bytes(), b"generation-two\n")

    def test_dry_run_accepts_latest_committed_generation(self) -> None:
        target = self.root / "managed.conf"
        target.write_bytes(b"original\n")
        target.chmod(0o644)
        original = self.identity(target)
        self.tx.apply([self.request(target, "UPDATE", original, b"generation-one\n")])
        current = self.identity(target)
        result = self.tx.dry_run([self.request(target, "UPDATE", current, b"generation-two\n")])
        self.assertEqual(result, [(target, "UPDATE")])
        self.assertEqual(target.read_bytes(), b"generation-one\n")

if __name__ == "__main__":
    unittest.main()
