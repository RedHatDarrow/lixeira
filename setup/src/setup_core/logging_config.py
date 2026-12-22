"""Predictable file/console logging for interactive and unattended runs."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from .cli import Mode
from .errors import InstallerError
from .filesystem import ensure_no_symlink_parents

DEFAULT_STATE_DIR = Path.home() / ".local/state/hypr-setup"


def configure_logging(
    component: str,
    mode: Mode,
    state_dir: Path = DEFAULT_STATE_DIR,
    *,
    persistent: bool = True,
) -> logging.Logger:
    if not component or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in component
    ):
        raise InstallerError(f"Invalid log component name: {component!r}")

    logger = logging.getLogger(f"hypr_setup.{component}")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    if persistent:
        ensure_no_symlink_parents(state_dir / ".log-path-check")
        state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(state_dir, 0o700)
        component_log = state_dir / f"{component}.log"
        setup_log = state_dir / "setup.log"
        for path in (component_log, setup_log):
            if path.is_symlink():
                raise InstallerError(f"Refusing a symlinked log file: {path}")
            if path.exists() and not path.is_file():
                raise InstallerError(f"Log path is not a regular file: {path}")
        file_handler = logging.FileHandler(component_log, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        os.chmod(component_log, 0o600)
        logger.addHandler(file_handler)
        setup_handler = logging.FileHandler(setup_log, encoding="utf-8")
        setup_handler.setLevel(logging.INFO)
        setup_handler.setFormatter(formatter)
        os.chmod(setup_log, 0o600)
        logger.addHandler(setup_handler)

    if mode is not Mode.AUTO_INSTALL:
        console = logging.StreamHandler()
        console.setLevel(logging.INFO)
        console.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(console)
    return logger
