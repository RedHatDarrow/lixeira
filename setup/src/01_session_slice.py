#!/usr/bin/env python3
"""Transactional responsiveness policy for the user's session.slice."""
from __future__ import annotations

import logging
import os
import pwd
import shutil
import stat
from pathlib import Path

from setup_core.app import run_installer
from setup_core.cli import Mode
from setup_core.errors import ConflictError, PreflightError, TransactionError
from setup_core.filesystem import FileSnapshot, ensure_no_symlink_parents
from setup_core.locking import FileLock
from setup_core.systemd import SystemdClient, cgroup_file
from setup_core.transaction import FileChange, FileTransaction

COMPONENT = "01_session_slice"
UID = os.getuid()
GID = os.getgid()
HOME = Path.home()
SYSTEMD_USER_DIR = HOME / ".config/systemd/user"
STATE_DIR = HOME / ".local/state/hypr-setup"
MANIFEST = STATE_DIR / "transactions" / f"{COMPONENT}.json"
LOCK_PATH = STATE_DIR / "locks" / f"{COMPONENT}.lock"

DROPIN_DIR = SYSTEMD_USER_DIR / "session.slice.d"
DROPIN_PATH = DROPIN_DIR / "10-desktop-responsiveness.conf"
DROPIN_CONTENT = """[Slice]
# Keep the desktop session out of swap.
MemorySwapMax=0

# Prioritize desktop responsiveness under CPU contention.
CPUWeight=500
"""

EXPECTED_PROPERTIES = {
    "MemorySwapMax": "0",
    "CPUWeight": "500",
}
CGROUP_PROPERTIES = {
    "MemorySwapMax": "memory.swap.max",
    "CPUWeight": "cpu.weight",
}


def transaction(logger: logging.Logger) -> FileTransaction:
    return FileTransaction(
        COMPONENT,
        MANIFEST,
        logger,
        allowed_roots=[SYSTEMD_USER_DIR],
    )


def changes() -> list[FileChange]:
    return [FileChange.text(DROPIN_PATH, DROPIN_CONTENT, 0o644)]


def client(logger: logging.Logger, mode: Mode) -> SystemdClient:
    return SystemdClient(logger, mode, user=True)


def _check_owned_directory(path: Path, label: str) -> None:
    ensure_no_symlink_parents(path)
    try:
        info = path.lstat()
    except OSError as exc:
        raise PreflightError(f"{label} is missing or cannot be inspected: {path}") from exc
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != UID
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise PreflightError(f"{label} has an unexpected type, owner or permissions: {path}")


def check_directories() -> None:
    for path, label in (
        (HOME, "Home directory"),
        (HOME / ".config", "User configuration directory"),
        (HOME / ".config/systemd", "User systemd configuration directory"),
        (SYSTEMD_USER_DIR, "User systemd directory"),
    ):
        _check_owned_directory(path, label)

    ensure_no_symlink_parents(DROPIN_DIR)
    try:
        info = DROPIN_DIR.lstat()
    except FileNotFoundError:
        return
    except OSError as exc:
        raise PreflightError("Could not inspect the session.slice drop-in directory.") from exc
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != UID
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise PreflightError(
            f"The session.slice drop-in directory has an unexpected type, owner or permissions: {DROPIN_DIR}"
        )


def check_target_metadata() -> None:
    snapshot = FileSnapshot.capture(DROPIN_PATH)
    if not snapshot.exists:
        return
    if snapshot.content != DROPIN_CONTENT.encode("utf-8"):
        raise ConflictError(
            f"Refusing to overwrite a different session.slice drop-in: {DROPIN_PATH}"
        )
    if (snapshot.uid, snapshot.gid, snapshot.mode) != (UID, GID, 0o644):
        raise ConflictError(
            f"The exact session.slice drop-in has unexpected ownership or mode: {DROPIN_PATH}"
        )


def _session_properties(user: SystemdClient) -> dict[str, str]:
    root = user.show("-.slice", "ControlGroup").get("ControlGroup", "")
    if (
        not root.startswith("/user.slice/")
        or ".." in Path(root).parts
        or "\x00" in root
    ):
        raise PreflightError(
            "The systemd user manager is unavailable or its root ControlGroup is invalid."
        )

    properties = user.show(
        "session.slice",
        "MemorySwapMax",
        "CPUWeight",
        "ControlGroup",
    )
    expected_group = f"{root.rstrip('/')}/session.slice"
    if properties.get("ControlGroup") != expected_group:
        raise PreflightError(
            "session.slice is not active in the expected user-manager cgroup."
        )
    return properties


def check_static_prerequisites(user: SystemdClient) -> None:
    if os.geteuid() == 0:
        raise PreflightError("Run this phase as the regular desktop user, not as root.")
    if UID <= 0:
        raise PreflightError("The current account must have a non-root UID.")

    try:
        account_home = Path(pwd.getpwuid(UID).pw_dir)
    except KeyError as exc:
        raise PreflightError("The current UID has no passwd entry.") from exc
    if account_home.absolute() != HOME.absolute():
        raise PreflightError("HOME does not match the home directory recorded for the current UID.")

    if shutil.which("systemctl") is None:
        raise PreflightError("systemctl is required.")
    if not Path("/sys/fs/cgroup/cgroup.controllers").is_file():
        raise PreflightError("Unified cgroup v2 is not mounted at /sys/fs/cgroup.")

    check_directories()
    properties = _session_properties(user)
    for filename in CGROUP_PROPERTIES.values():
        path = cgroup_file(properties, filename)
        ensure_no_symlink_parents(path)
        if not path.is_file():
            raise PreflightError(
                f"The effective cgroup control file is unavailable: {filename}"
            )


def _read_cgroup_value(properties: dict[str, str], filename: str) -> str:
    path = cgroup_file(properties, filename)
    ensure_no_symlink_parents(path)
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError) as exc:
        raise PreflightError(
            f"Could not read the effective cgroup control file: {filename}"
        ) from exc


def verify_effective(user: SystemdClient, logger: logging.Logger) -> None:
    properties = _session_properties(user)
    for property_name, expected in EXPECTED_PROPERTIES.items():
        actual = properties.get(property_name, "")
        cgroup_value = _read_cgroup_value(
            properties,
            CGROUP_PROPERTIES[property_name],
        )
        if actual != expected or cgroup_value != expected:
            raise PreflightError(
                f"session.slice {property_name} mismatch: "
                f"systemd={actual!r}, cgroup={cgroup_value!r}, expected={expected!r}."
            )
        logger.info(
            "session.slice %-14s systemd=%s cgroup=%s",
            property_name,
            actual,
            cgroup_value,
        )


def verify_restored_state(user: SystemdClient, logger: logging.Logger) -> None:
    """Verify that systemd and cgroup agree after restoring the prior file state."""
    properties = _session_properties(user)
    for property_name, filename in CGROUP_PROPERTIES.items():
        configured = properties.get(property_name, "")
        if not configured:
            raise PreflightError(
                f"Could not read session.slice {property_name} after rollback."
            )
        expected_cgroup = configured
        if property_name == "MemorySwapMax" and configured in {
            "infinity",
            "18446744073709551615",
        }:
            expected_cgroup = "max"
        cgroup_value = _read_cgroup_value(properties, filename)
        if cgroup_value != expected_cgroup:
            raise TransactionError(
                f"session.slice {property_name} was not restored consistently: "
                f"systemd={configured!r}, cgroup={cgroup_value!r}."
            )
        logger.info(
            "Rollback verified session.slice %-14s systemd=%s cgroup=%s",
            property_name,
            configured,
            cgroup_value,
        )


def _check_manifest_state(component: FileTransaction) -> dict | None:
    manifest = component.status()
    if manifest is not None and manifest["state"] != "committed":
        raise TransactionError(
            "An interrupted phase-01 transaction exists. Inspect its manifest and use --rollback before retrying."
        )
    return manifest


def run(mode: Mode, logger: logging.Logger) -> None:
    user = client(logger, mode)
    component = transaction(logger)

    with FileLock(LOCK_PATH):
        manifest = component.status()
        if mode is Mode.ROLLBACK and manifest is None:
            logger.info(
                "No Python-owned phase-01 transaction exists; preserving any legacy pre-existing configuration."
            )
            return

        check_static_prerequisites(user)

        if mode is Mode.STATUS:
            _check_manifest_state(component)
            check_target_metadata()
            snapshot = FileSnapshot.capture(DROPIN_PATH)
            if not snapshot.exists:
                raise PreflightError(f"The managed session.slice drop-in is missing: {DROPIN_PATH}")
            verify_effective(user, logger)
            logger.info(
                "SUCCESS: session.slice responsiveness policy is exact and effective."
            )
            if manifest is None:
                logger.info(
                    "No Python transaction manifest exists; the exact file is treated as pre-existing legacy state."
                )
            return

        if mode is Mode.DRY_RUN:
            _check_manifest_state(component)
            check_target_metadata()
            for path, action in component.dry_run(changes()):
                logger.info("[%s] %s", action, path)
            logger.info(
                "DRY-RUN: no configuration, runtime property or systemd manager state was changed."
            )
            return

        if mode in {Mode.INSTALL, Mode.AUTO_INSTALL}:
            _check_manifest_state(component)
            check_target_metadata()
            for path, action in component.dry_run(changes()):
                logger.info("[%s] %s", action, path)
            component.install(
                changes(),
                activate=user.daemon_reload,
                validate=lambda: verify_effective(user, logger),
            )
            logger.info("SUCCESS: session.slice responsiveness policy committed and verified.")
            return

        if mode is Mode.ROLLBACK:
            if manifest is not None and manifest["state"] == "committed":
                verify_effective(user, logger)
            check_target_metadata()
            component.rollback(
                activate=user.daemon_reload,
                validate=lambda: verify_restored_state(user, logger),
            )
            return

        raise PreflightError(f"Unsupported phase-01 mode: {mode.value}")


def main(argv: list[str] | None = None) -> int:
    return run_installer(
        COMPONENT,
        "Configure MemorySwapMax and CPUWeight for the user session.slice.",
        argv,
        dry_run=run,
        status=run,
        install=run,
        rollback=run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
