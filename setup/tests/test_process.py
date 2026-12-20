from __future__ import annotations

import logging
import unittest
from unittest.mock import patch
import subprocess
from subprocess import CompletedProcess

from setup_core.cli import Mode
from setup_core.process import CommandRunner
from setup_core.errors import CommandError


class ProcessTests(unittest.TestCase):
    def test_runner_invokes_argument_vector_without_shell(self) -> None:
        logger = logging.getLogger(f"test.process.{id(self)}")
        logger.handlers.clear()
        logger.addHandler(logging.NullHandler())
        runner = CommandRunner(logger, Mode.DRY_RUN)
        fake = CompletedProcess(["printf", "%s", "hello"], 0, stdout="hello")
        with patch("setup_core.process.subprocess.run", return_value=fake) as mocked:
            result = runner.run(["printf", "%s", "hello"])
        self.assertEqual(result.stdout, "hello")
        self.assertFalse(mocked.call_args.kwargs["shell"])
        self.assertEqual(mocked.call_args.args[0], ["printf", "%s", "hello"])


    def test_unattended_and_readonly_subprocesses_have_no_terminal_stdin(self) -> None:
        fake = CompletedProcess(["true"], 0, stdout="")
        for mode in (Mode.AUTO_INSTALL, Mode.DRY_RUN, Mode.STATUS):
            with self.subTest(mode=mode):
                logger = logging.getLogger(f"test.process.{mode}.{id(self)}")
                logger.handlers.clear()
                logger.addHandler(logging.NullHandler())
                runner = CommandRunner(logger, mode)
                with patch("setup_core.process.subprocess.run", return_value=fake) as mocked:
                    runner.run(["true"])
                self.assertIs(mocked.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_unattended_and_readonly_modes_reject_explicit_stdin(self) -> None:
        for mode in (Mode.AUTO_INSTALL, Mode.DRY_RUN, Mode.STATUS):
            with self.subTest(mode=mode):
                logger = logging.getLogger(f"test.process.input.{mode}.{id(self)}")
                logger.handlers.clear()
                logger.addHandler(logging.NullHandler())
                runner = CommandRunner(logger, mode)
                with self.assertRaises(CommandError):
                    runner.run(["cat"], input_text="not allowed")


if __name__ == "__main__":
    unittest.main()
