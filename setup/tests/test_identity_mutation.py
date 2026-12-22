from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from setup_core.errors import ConflictError
from setup_core.identity_mutation import (
    DirectoryChain,
    MutationObjectIdentity,
    capture_object_at,
    create_staged_file_at,
    link_no_replace_at,
    rename_exchange_at,
    rename_no_replace_at,
    validate_entry_name,
)


class IdentityMutationPrimitiveTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_capture_records_inode_metadata_and_content(self) -> None:
        target = self.root / "target.conf"
        target.write_bytes(b"policy\n")
        target.chmod(0o644)
        with DirectoryChain(self.root) as directory:
            identity = capture_object_at(directory.fd, target.name)
            self.assertEqual(identity.size, 7)
            self.assertEqual(identity.mode, 0o644)
            self.assertTrue(identity.matches_at(directory.fd, target.name))

    def test_same_content_replacement_with_new_inode_does_not_match(self) -> None:
        target = self.root / "target.conf"
        replacement = self.root / "replacement"
        target.write_bytes(b"same bytes\n")
        old_fd = os.open(target, os.O_RDONLY)
        try:
            with DirectoryChain(self.root) as directory:
                identity = capture_object_at(directory.fd, target.name)
                replacement.write_bytes(b"same bytes\n")
                os.replace(replacement, target)
                self.assertFalse(identity.matches_at(directory.fd, target.name))
        finally:
            os.close(old_fd)

    def test_capture_rejects_symlink_target(self) -> None:
        target = self.root / "target.conf"
        real = self.root / "real"
        real.write_bytes(b"policy\n")
        target.symlink_to(real)
        with DirectoryChain(self.root) as directory:
            with self.assertRaises(ConflictError):
                capture_object_at(directory.fd, target.name)

    def test_capture_rejects_unexpected_hardlinks(self) -> None:
        target = self.root / "target.conf"
        alias = self.root / "alias"
        target.write_bytes(b"policy\n")
        os.link(target, alias)
        with DirectoryChain(self.root) as directory:
            with self.assertRaises(ConflictError):
                capture_object_at(directory.fd, target.name)

    def test_directory_chain_rejects_symlink_ancestor(self) -> None:
        real = self.root / "real"
        real.mkdir()
        link = self.root / "link"
        link.symlink_to(real, target_is_directory=True)
        with self.assertRaises(ConflictError):
            with DirectoryChain(link):
                self.fail("A symlinked directory must not be followed.")

    def test_directory_chain_detects_replaced_component(self) -> None:
        target = self.root / "managed"
        target.mkdir()
        directory = DirectoryChain(target)
        directory.__enter__()
        try:
            target.rename(self.root / "moved")
            target.mkdir()
            with self.assertRaises(ConflictError):
                directory.verify()
        finally:
            directory.close()

    def test_staged_file_is_written_with_requested_mode(self) -> None:
        with DirectoryChain(self.root) as directory:
            identity = create_staged_file_at(
                directory.fd,
                ".stage",
                b"staged policy\n",
                mode=0o640,
            )
            self.assertEqual(identity.mode, 0o640)
            self.assertTrue(identity.matches_at(directory.fd, ".stage"))

    def test_link_no_replace_creates_a_second_name_for_the_same_inode(self) -> None:
        with DirectoryChain(self.root) as directory:
            identity = create_staged_file_at(directory.fd, ".stage", b"policy\n")
            link_no_replace_at(directory.fd, ".stage", "target.conf")
            self.assertTrue(identity.matches_at(directory.fd, "target.conf", expected_nlink=2))
            self.assertTrue(identity.matches_at(directory.fd, ".stage", expected_nlink=2))

    def test_link_no_replace_refuses_an_existing_destination(self) -> None:
        with DirectoryChain(self.root) as directory:
            create_staged_file_at(directory.fd, ".stage", b"source")
            create_staged_file_at(directory.fd, "target", b"existing")
            with self.assertRaises(FileExistsError):
                link_no_replace_at(directory.fd, ".stage", "target")
            self.assertEqual((self.root / ".stage").read_bytes(), b"source")
            self.assertEqual((self.root / "target").read_bytes(), b"existing")

    def test_rename_exchange_swaps_exact_file_objects(self) -> None:
        with DirectoryChain(self.root) as directory:
            first = create_staged_file_at(directory.fd, "first", b"first")
            second = create_staged_file_at(directory.fd, "second", b"second")
            rename_exchange_at(directory.fd, "first", "second")
            self.assertTrue(second.matches_at(directory.fd, "first"))
            self.assertTrue(first.matches_at(directory.fd, "second"))

    def test_rename_no_replace_moves_source_when_destination_is_absent(self) -> None:
        with DirectoryChain(self.root) as directory:
            identity = create_staged_file_at(directory.fd, "source", b"source")
            rename_no_replace_at(directory.fd, "source", "destination")
            self.assertFalse((self.root / "source").exists())
            self.assertTrue(identity.matches_at(directory.fd, "destination"))

    def test_rename_no_replace_refuses_an_existing_destination(self) -> None:
        with DirectoryChain(self.root) as directory:
            create_staged_file_at(directory.fd, "source", b"source")
            create_staged_file_at(directory.fd, "destination", b"destination")
            with self.assertRaises(FileExistsError):
                rename_no_replace_at(directory.fd, "source", "destination")
            self.assertEqual((self.root / "source").read_bytes(), b"source")
            self.assertEqual((self.root / "destination").read_bytes(), b"destination")

    def test_identity_json_parser_rejects_malformed_numeric_fields(self) -> None:
        with DirectoryChain(self.root) as directory:
            identity = create_staged_file_at(directory.fd, "target", b"payload")
        value = identity.to_json()
        value["inode"] = True
        with self.assertRaises(ConflictError):
            MutationObjectIdentity.from_json(value)

    def test_entry_name_rejects_paths_and_parent_traversal(self) -> None:
        for name in ("", ".", "..", "../outside", "subdir/file", "bad\x00name"):
            with self.subTest(name=name):
                with self.assertRaises(ConflictError):
                    validate_entry_name(name)


if __name__ == "__main__":
    unittest.main()
