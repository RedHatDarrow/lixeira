"""The common command-line contract for every installer component."""

from __future__ import annotations

import argparse
from enum import StrEnum
from typing import Sequence


class Mode(StrEnum):
    DRY_RUN = "dry-run"
    STATUS = "status"
    INSTALL = "install"
    AUTO_INSTALL = "auto-install"
    ROLLBACK = "rollback"


def add_mode_arguments(
    parser: argparse.ArgumentParser,
    *,
    allow_rollback: bool = True,
    allow_auto_install: bool = True,
) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", dest="mode", action="store_const", const=Mode.DRY_RUN.value)
    group.add_argument("--status", dest="mode", action="store_const", const=Mode.STATUS.value)
    group.add_argument("--install", dest="mode", action="store_const", const=Mode.INSTALL.value)
    if allow_auto_install:
        group.add_argument(
            "--auto-install", dest="mode", action="store_const", const=Mode.AUTO_INSTALL.value
        )
    if allow_rollback:
        group.add_argument("--rollback", dest="mode", action="store_const", const=Mode.ROLLBACK.value)
    parser.set_defaults(mode=Mode.DRY_RUN.value)


def parse_mode(
    parser: argparse.ArgumentParser,
    argv: Sequence[str] | None = None,
) -> tuple[argparse.Namespace, Mode]:
    args = parser.parse_args(argv)
    return args, Mode(args.mode)
