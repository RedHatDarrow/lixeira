"""Explicit privilege policy for operations that require system-manager access."""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence

from .cli import Mode
from .errors import PreflightError
from .process import CommandRunner


class PrivilegeBroker:
    """Run a fixed privileged command interactively, or reject unattended elevation.

    Automatic mode deliberately never invokes pkexec: doing so can launch an
    authentication agent and violate the non-interactive installation contract.
    """

    def __init__(self, logger: logging.Logger, mode: Mode) -> None:
        self.logger = logger
        self.mode = mode
        self.runner = CommandRunner(logger, mode)

    def require_root(self, purpose: str) -> None:
        if os.geteuid() == 0:
            return
        if self.mode is Mode.AUTO_INSTALL:
            raise PreflightError(
                f"{purpose} requires administrative authorization. --auto-install will not request credentials; "
                "run this step with --install or provide an already-authorized execution context."
            )
        if self.mode in {Mode.DRY_RUN, Mode.STATUS}:
            return  # Read-only planning/status may proceed without elevation.
        if self.mode in {Mode.INSTALL, Mode.ROLLBACK}:
            return  # The caller must use run_pkexec for the actual privileged operation.
        raise PreflightError(f"{purpose} requires administrative authorization.")

    def run_pkexec(self, argv: Sequence[str]) -> None:
        if self.mode in {Mode.DRY_RUN, Mode.STATUS}:
            raise PreflightError("Read-only modes cannot execute privileged commands.")
        if os.geteuid() == 0:
            self.runner.run(argv)
            return
        if self.mode is Mode.AUTO_INSTALL:
            raise PreflightError(
                "--auto-install cannot elevate through pkexec because it may request credentials or confirmation."
            )
        if self.mode not in {Mode.INSTALL, Mode.ROLLBACK}:
            raise PreflightError("Privileged commands are unavailable in this execution mode.")
        self.runner.run(["pkexec", *argv])
