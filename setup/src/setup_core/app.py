"""Shared lifecycle for one installer command."""

from __future__ import annotations

import argparse
import contextlib
import logging
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from .cli import Mode, add_mode_arguments, parse_mode
from .errors import InstallerError
from .logging_config import configure_logging


def run_installer(
    component: str,
    description: str,
    argv: Sequence[str] | None,
    *,
    dry_run: Callable[[Mode, logging.Logger], Any],
    status: Callable[[Mode, logging.Logger], Any],
    install: Callable[[Mode, logging.Logger], Any],
    rollback: Callable[[Mode, logging.Logger], Any],
    state_dir: Path | None = None,
    read_only_no_state: bool = False,
    allow_auto_install: bool = True,
) -> int:
    parser = argparse.ArgumentParser(description=description)
    add_mode_arguments(parser, allow_auto_install=allow_auto_install)
    _args, mode = parse_mode(parser, argv)
    persistent_logging = not (read_only_no_state and mode in {Mode.DRY_RUN, Mode.STATUS})
    try:
        logger = configure_logging(
            component,
            mode,
            state_dir or Path.home() / ".local/state/hypr-setup",
            persistent=persistent_logging,
        )
    except (InstallerError, OSError) as exc:
        if mode is not Mode.AUTO_INSTALL:
            print(f"ERROR: logging initialization failed: {exc}", file=sys.stderr)
        return 1
    logger.info("Starting %s (mode=%s)", component, mode.value)

    def dispatch() -> None:
        if mode is Mode.DRY_RUN:
            dry_run(mode, logger)
        elif mode is Mode.STATUS:
            status(mode, logger)
        elif mode in {Mode.INSTALL, Mode.AUTO_INSTALL}:
            install(mode, logger)
        else:
            rollback(mode, logger)

    try:
        # Dry-run/status are read-only and must not wait for input. Auto-install
        # additionally suppresses every Python-level terminal write.
        previous_stdin = sys.stdin
        with contextlib.ExitStack() as stack:
            if mode in {Mode.DRY_RUN, Mode.STATUS, Mode.AUTO_INSTALL}:
                null_stdin = stack.enter_context(open(os.devnull, "r", encoding="utf-8"))
                sys.stdin = null_stdin
            if mode is Mode.AUTO_INSTALL:
                null_output = stack.enter_context(open(os.devnull, "w", encoding="utf-8"))
                stack.enter_context(contextlib.redirect_stdout(null_output))
                stack.enter_context(contextlib.redirect_stderr(null_output))
            try:
                dispatch()
            finally:
                sys.stdin = previous_stdin
        logger.info("Completed %s (mode=%s)", component, mode.value)
        return 0
    except InstallerError as exc:
        logger.error("%s", exc)
        return 1
    except KeyboardInterrupt:
        logger.warning("Interrupted by user.")
        return 130
    except Exception:
        logger.exception("Unexpected failure.")
        return 1
