from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]


class RunnerCliTests(unittest.TestCase):
    def run_runner(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(PROJECT / "src" / "setup.py"), *arguments],
            cwd=PROJECT / "src",
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_runner_does_not_expose_global_rollback_cli(self) -> None:
        result = self.run_runner("--rollback")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --rollback", result.stderr)

    def test_runner_does_not_expose_unattended_install(self) -> None:
        result = self.run_runner("--auto-install")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --auto-install", result.stderr)

    def test_manual_install_requires_interactive_terminal(self) -> None:
        result = self.run_runner("--install")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--install must be launched manually", result.stderr)

    def test_legacy_shell_runner_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(PROJECT / "src" / "setup.sh")],
            cwd=PROJECT / "src",
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("no longer executes setup steps", result.stdout)


if __name__ == "__main__":
    unittest.main()
