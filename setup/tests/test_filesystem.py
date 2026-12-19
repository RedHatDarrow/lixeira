from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from setup_core.errors import ConflictError
from setup_core.filesystem import FileSnapshot, restore_snapshot


class FilesystemTests(unittest.TestCase):
    def test_restore_previous_contents_and_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.conf"
            path.write_text("before\n")
            path.chmod(0o640)
            before = FileSnapshot.capture(path)
            path.write_text("after\n")
            restore_snapshot(path, before)
            self.assertEqual(path.read_text(), "before\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)

    def test_refuses_symlink_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real.conf"
            link = root / "link.conf"
            real.write_text("safe\n")
            link.symlink_to(real)
            with self.assertRaises(ConflictError):
                FileSnapshot.capture(link)


if __name__ == "__main__":
    unittest.main()
