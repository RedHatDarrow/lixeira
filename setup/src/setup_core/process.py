"""Safe subprocess execution. Commands are always argument vectors, never shell strings."""

from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .cli import Mode
from .errors import CommandError


class CommandRunner:
    def __init__(self, logger: logging.Logger, mode: Mode) -> None:
        self.logger = logger
        self.mode = mode

    def run(
        self,
        argv: Sequence[str | os.PathLike[str]],
        *,
        env: Mapping[str, str] | None = None,
        cwd: Path | None = None,
        timeout: float = 30,
        check: bool = True,
        input_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        if not argv:
            raise ValueError("argv must not be empty")
        if self.mode in {Mode.AUTO_INSTALL, Mode.DRY_RUN, Mode.STATUS} and input_text is not None:
            raise CommandError(f"Standard input is disabled in --{self.mode.value} mode.")
        command = [os.fspath(item) for item in argv]
        child_env = os.environ.copy()
        child_env.update({"SYSTEMD_PAGER": "cat", "SYSTEMD_COLORS": "0", "LC_ALL": "C"})
        if env:
            child_env.update(env)
        self.logger.debug("Running command: %r", command)
        try:
            process_options: dict[str, Any] = {
                "text": True,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.STDOUT,
                "env": child_env,
                "cwd": cwd,
                "timeout": timeout,
                "check": False,
                "shell": False,
            }
            if input_text is not None:
                process_options["input"] = input_text
            elif self.mode in {Mode.AUTO_INSTALL, Mode.DRY_RUN, Mode.STATUS}:
                process_options["stdin"] = subprocess.DEVNULL
            result = subprocess.run(command, **process_options)
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.logger.error("Command could not complete: %s", exc)
            raise CommandError(f"Could not execute {command[0]}: {exc}") from exc

        output = result.stdout or ""
        if output:
            for line in output.rstrip().splitlines():
                self.logger.info("[%s] %s", command[0], line)
        if check and result.returncode != 0:
            raise CommandError(
                f"Command exited with status {result.returncode}: {' '.join(command)}"
                + (f"\n{output.rstrip()}" if output.strip() else "")
            )
        return result
