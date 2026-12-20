from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]


class RunnerCliTests(unittest.TestCase):
    def test_runner_does_not_expose_global_rollback_cli(self) -> None:
        result = subprocess.run(
            [sys.executable, str(PROJECT / "src" / "setup.py"), "--rollback"],
            cwd=PROJECT / "src",
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --rollback", result.stderr)


if __name__ == "__main__":
    unittest.main()
