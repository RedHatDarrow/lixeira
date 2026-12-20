#!/usr/bin/env python3
"""Transactional MemoryLow hierarchy for the user's system and user managers."""
from __future__ import annotations

import importlib.util
import logging
import os
import datetime
import pwd
import shutil
import stat
import sys
from pathlib import Path
from typing import Any

from setup_core.app import run_installer
from setup_core.cli import Mode
from setup_core.errors import ConflictError, PreflightError, TransactionError
from setup_core.filesystem import FileSnapshot, ensure_no_symlink_parents, fsync_directory
from setup_core.locking import FileLock
from setup_core.manifest import load_manifest, write_manifest
from setup_core.privilege import PrivilegeBroker
from setup_core.systemd import SystemdClient, cgroup_file
from setup_core.transaction import FileChange, FileTransaction

COMPONENT = "02_session_memory_low"
UID = os.getuid()
GID = os.getgid()
HOME = Path.home()
SYSTEMD_USER_DIR = HOME / ".config/systemd/user"
STATE_DIR = HOME / ".local/state/hypr-setup"
TRANSACTION_DIR = STATE_DIR / "transactions"
USER_MANIFEST = TRANSACTION_DIR / f"{COMPONENT}_user.json"
COORDINATOR_MANIFEST = TRANSACTION_DIR / f"{COMPONENT}_coordinator.json"
LOCK_PATH = STATE_DIR / "locks" / f"{COMPONENT}.lock"

ROOT = Path(__file__).resolve().parent
HELPER_SOURCE = ROOT / "02_session_memory_low_helper.py"
ROOT_HELPER = Path("/usr/libexec/hypr-setup/02_session_memory_low_helper.py")

SYSTEM_FILE_NAME = "30-desktop-memory-low-4g-test.conf"
USER_FILE_NAME = SYSTEM_FILE_NAME
FOUR_GIB = 4 * 1024**3
ONE_GIB = 1024**3

USER_SESSION_CONTENT = (
    "[Slice]\n"
    "# Experimental protection target for the complete graphical session subtree.\n"
    "MemoryLow=1G\n"
)
USER_GRAPHICAL_CONTENT = (
    "[Slice]\n"
    "# Experimental protection target for the graphical shell subtree.\n"
    "MemoryLow=1G\n"
)

USER_TARGETS = (
    (
        SYSTEMD_USER_DIR / "session.slice.d" / USER_FILE_NAME,
        USER_SESSION_CONTENT,
    ),
    (
        SYSTEMD_USER_DIR / "session-graphical.slice.d" / USER_FILE_NAME,
        USER_GRAPHICAL_CONTENT,
    ),
)


def _load_root_helper_module():
    ensure_no_symlink_parents(HELPER_SOURCE)
    if HELPER_SOURCE.is_symlink() or not HELPER_SOURCE.is_file():
        raise PreflightError("The fixed phase-02 privileged helper is missing or unsafe.")
    spec = importlib.util.spec_from_file_location("phase02_privileged_helper", HELPER_SOURCE)
    if spec is None or spec.loader is None:
        raise PreflightError("Could not load the phase-02 privileged helper.")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ROOT_HELPER_MODULE = _load_root_helper_module()


def user_changes() -> list[FileChange]:
    return [FileChange.text(path, content, 0o644) for path, content in USER_TARGETS]


def user_transaction(logger: logging.Logger) -> FileTransaction:
    return FileTransaction(
        f"{COMPONENT}_user",
        USER_MANIFEST,
        logger,
        allowed_roots=[SYSTEMD_USER_DIR],
    )


def check_user_target_metadata() -> None:
    for path, content in USER_TARGETS:
        snapshot = FileSnapshot.capture(path)
        if not snapshot.exists:
            continue
        if snapshot.content != content.encode("utf-8"):
            raise ConflictError(f"Refusing to overwrite a different user-manager drop-in: {path}")
        if (snapshot.uid, snapshot.gid, snapshot.mode) != (UID, GID, 0o644):
            raise ConflictError(f"Exact user-manager drop-in has unexpected ownership or mode: {path}")


def check_static_prerequisites(user: SystemdClient, system: SystemdClient) -> None:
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
    for directory in (
        HOME,
        HOME / ".config",
        HOME / ".config/systemd",
        SYSTEMD_USER_DIR,
    ):
        ensure_no_symlink_parents(directory)
        try:
            info = directory.lstat()
        except OSError as exc:
            raise PreflightError(
                "The systemd user configuration directory tree is incomplete or unreadable."
            ) from exc
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != UID
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(
                f"User configuration directory has unexpected type, owner or permissions: {directory}"
            )
    user_root = user.show("-.slice", "ControlGroup").get("ControlGroup", "")
    if not user_root.startswith("/"):
        raise PreflightError("The systemd user manager is unavailable or its root cgroup cannot be resolved.")
    system_root = system.show("user.slice", "ControlGroup").get("ControlGroup", "")
    if not system_root.startswith("/"):
        raise PreflightError("The system manager is unavailable or user.slice has no ControlGroup.")


def inspect_plan(
    component: FileTransaction,
    system_component: Any,
) -> tuple[list[tuple[Path, str]], list[tuple[Path, str]]]:
    check_user_target_metadata()
    user_plan = component.dry_run(user_changes())
    system_plan = system_component.preflight()
    return user_plan, system_plan


def enforce_auto_install_read_only(
    user_plan: list[tuple[Path, str]],
    system_plan: list[tuple[Path, str]],
) -> None:
    pending = [
        path
        for path, action in (*user_plan, *system_plan)
        if action != "KEEP"
    ]
    if pending:
        raise PreflightError(
            "--auto-install is read-only for phase 02 and will not request Polkit authorization. "
            "Run --install interactively to create missing drop-ins."
        )


def log_plan(
    logger: logging.Logger,
    user_plan: list[tuple[Path, str]],
    system_plan: list[tuple[Path, str]],
) -> None:
    for path, action in system_plan:
        logger.info("[SYSTEM %s] %s", action, path)
    for path, action in user_plan:
        logger.info("[USER   %s] %s", action, path)


def _read_effective(
    client: SystemdClient,
    manager: str,
    unit: str,
) -> tuple[int, int, str]:
    properties = client.show(unit, "MemoryLow", "ControlGroup")
    try:
        configured = int(properties.get("MemoryLow", ""))
    except ValueError as exc:
        raise PreflightError(f"{manager} {unit} has no readable MemoryLow property.") from exc
    control_group = properties.get("ControlGroup", "")
    if not control_group.startswith("/") or ".." in Path(control_group).parts:
        raise PreflightError(f"{manager} {unit} has an invalid ControlGroup path.")
    memory_low_path = cgroup_file(properties, "memory.low")
    try:
        effective = int(memory_low_path.read_text(encoding="ascii").strip())
    except (OSError, ValueError) as exc:
        raise PreflightError(f"Could not read the effective memory.low value for {manager} {unit}.") from exc
    return configured, effective, str(memory_low_path)


def verify_effective(
    user: SystemdClient,
    system: SystemdClient,
    logger: logging.Logger,
) -> None:
    checks = (
        (system, "system", "user.slice", FOUR_GIB),
        (system, "system", f"user-{UID}.slice", FOUR_GIB),
        (system, "system", f"user@{UID}.service", FOUR_GIB),
        (user, "user", "session.slice", ONE_GIB),
        (user, "user", "session-graphical.slice", ONE_GIB),
    )
    for client, manager, unit, expected in checks:
        configured, effective, path = _read_effective(client, manager, unit)
        if configured != expected or effective != expected:
            raise PreflightError(
                f"{manager} {unit} MemoryLow mismatch: "
                f"systemd={configured} bytes, cgroup={effective} bytes, expected={expected} bytes."
            )
        logger.info("%s %-28s MemoryLow=%s bytes; memory.low=%s", manager, unit, effective, path)


def log_current_values(
    user: SystemdClient,
    system: SystemdClient,
    logger: logging.Logger,
) -> None:
    checks = (
        (system, "system", "user.slice"),
        (system, "system", f"user-{UID}.slice"),
        (system, "system", f"user@{UID}.service"),
        (user, "user", "session.slice"),
        (user, "user", "session-graphical.slice"),
    )
    for client, manager, unit in checks:
        try:
            configured, effective, _path = _read_effective(client, manager, unit)
            logger.info(
                "%s %-28s MemoryLow=%s bytes; cgroup memory.low=%s bytes",
                manager,
                unit,
                configured,
                effective,
            )
        except Exception as exc:
            logger.info("%s %-28s current value unavailable: %s", manager, unit, exc)


def _coordinator_data() -> dict[str, Any] | None:
    return load_manifest(COORDINATOR_MANIFEST, COMPONENT)


def _write_coordinator(data: dict[str, Any]) -> None:
    write_manifest(COORDINATOR_MANIFEST, data)


def _remove_coordinator() -> None:
    ensure_no_symlink_parents(COORDINATOR_MANIFEST)
    COORDINATOR_MANIFEST.unlink(missing_ok=True)
    if TRANSACTION_DIR.exists():
        fsync_directory(TRANSACTION_DIR)


def _helper_source_bytes() -> bytes:
    ensure_no_symlink_parents(HELPER_SOURCE)
    try:
        info = HELPER_SOURCE.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise PreflightError("The privileged helper source is not a regular file.")
        return HELPER_SOURCE.read_bytes()
    except OSError as exc:
        raise PreflightError("Could not read the privileged helper source.") from exc


def _verify_root_helper_parent() -> None:
    ensure_no_symlink_parents(ROOT_HELPER)
    for directory in reversed(ROOT_HELPER.parents):
        if directory == Path("/"):
            continue
        try:
            info = directory.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise PreflightError("Could not verify the privileged helper directory.") from exc
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_gid != 0
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(
                f"The privileged helper directory is not root-owned and protected: {directory}"
            )


def _verify_root_helper(source_bytes: bytes | None = None) -> None:
    _verify_root_helper_parent()
    try:
        info = ROOT_HELPER.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_gid != 0
            or stat.S_IMODE(info.st_mode) != 0o755
        ):
            raise PreflightError(
                "The installed phase-02 helper is not a root-owned executable with mode 0755."
            )
        if source_bytes is not None and ROOT_HELPER.read_bytes() != source_bytes:
            raise PreflightError(
                "The installed privileged helper differs from the repository version. "
                "It will not be replaced while a system transaction may depend on it."
            )
    except OSError as exc:
        raise PreflightError("Could not verify the installed privileged helper.") from exc


def ensure_root_helper_installed(mode: Mode, logger: logging.Logger) -> None:
    if mode is not Mode.INSTALL:
        raise PreflightError("Installing the privileged helper is allowed only during an interactive install.")
    source_bytes = _helper_source_bytes()
    _verify_root_helper_parent()
    broker = PrivilegeBroker(logger, mode)
    if ROOT_HELPER.exists() or ROOT_HELPER.is_symlink():
        _verify_root_helper(source_bytes)
        return

    broker.run_pkexec([
        "/usr/bin/install",
        "-D",
        "-o",
        "root",
        "-g",
        "root",
        "-m",
        "0755",
        "--",
        str(HELPER_SOURCE),
        str(ROOT_HELPER),
    ])
    _verify_root_helper(source_bytes)


def run_privileged_helper(
    action: str,
    mode: Mode,
    logger: logging.Logger,
) -> None:
    if action not in {"apply", "rollback"}:
        raise ValueError("Unsupported privileged helper action.")
    if mode not in {Mode.INSTALL, Mode.ROLLBACK}:
        raise PreflightError("Read-only and unattended modes cannot invoke the privileged helper.")
    if action == "apply":
        _verify_root_helper(_helper_source_bytes())
    else:
        # Rollback must remain possible with the root-owned helper version that
        # created the journal, even if the repository helper was later updated.
        _verify_root_helper()
    broker = PrivilegeBroker(logger, mode)
    broker.run_pkexec([str(ROOT_HELPER), action])


def _rollback_coordinator(
    data: dict[str, Any],
    component: FileTransaction,
    user: SystemdClient,
    mode: Mode,
    logger: logging.Logger,
) -> None:
    data["state"] = "rollback_failed"
    data["rollback_started_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    data.pop("recovery_errors", None)
    _write_coordinator(data)
    failures: list[str] = []

    # Reverse the install order: system manager first, then the user manager.
    if (
        data.get("system_started") is True
        and data.get("system_rollback_completed") is not True
    ):
        try:
            run_privileged_helper("rollback", mode, logger)
            data["system_rollback_completed"] = True
            _write_coordinator(data)
        except Exception as exc:
            failures.append(f"system-manager rollback: {exc}")
    if (
        data.get("user_started") is True
        and data.get("user_rollback_completed") is not True
    ):
        try:
            user_manifest = component.status()
            if user_manifest is None:
                if data.get("system_started") is True:
                    raise TransactionError(
                        "The system-manager transaction started but the user-manager manifest is missing."
                    )
            else:
                activate = user.daemon_reload if data.get("user_reload_required") is True else None
                component.rollback(activate=activate)
            data["user_rollback_completed"] = True
            _write_coordinator(data)
        except Exception as exc:
            failures.append(f"user-manager rollback: {exc}")

    if failures:
        data["recovery_errors"] = failures
        _write_coordinator(data)
        raise TransactionError(
            "Phase-02 rollback is incomplete; the coordinator journal was retained: "
            + "; ".join(failures)
        )
    _remove_coordinator()
    logger.info("Phase-02 coordinated rollback completed; pre-install state was restored.")


def _require_interactive() -> None:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PreflightError("Phase-02 install/rollback requires an interactive terminal.")


def run(mode: Mode, logger: logging.Logger) -> None:
    user = SystemdClient(logger, mode, user=True)
    system = SystemdClient(logger, mode, user=False)
    check_static_prerequisites(user, system)

    component = user_transaction(logger)
    system_component = ROOT_HELPER_MODULE.SystemDropinTransaction(UID)
    lock = FileLock(LOCK_PATH)

    with lock:
        coordinator = _coordinator_data()
        if coordinator and coordinator["state"] in {"prepared", "rollback_failed"} and mode is not Mode.ROLLBACK:
            raise TransactionError(
                "An interrupted phase-02 transaction exists. Run --rollback before another install."
            )

        if mode is Mode.ROLLBACK:
            if coordinator is None:
                if component.status() is not None:
                    raise TransactionError(
                        "A phase-02 user manifest exists without its coordinator journal; "
                        "refusing to guess how to roll back the files."
                    )
                logger.info(
                    "No coordinated phase-02 transaction exists; preserving existing drop-ins "
                    "that may have been created by the legacy installer."
                )
                return
            user_manifest = component.status()
            if coordinator["state"] == "committed" and (
                user_manifest is None or user_manifest["state"] != "committed"
            ):
                raise TransactionError(
                    "A committed phase-02 coordinator has no matching committed user manifest; "
                    "refusing an incomplete rollback."
                )
            _require_interactive()
            _rollback_coordinator(coordinator, component, user, mode, logger)
            return

        user_plan, system_plan = inspect_plan(component, system_component)
        log_plan(logger, user_plan, system_plan)

        if mode is Mode.STATUS:
            if any(action != "KEEP" for _path, action in (*user_plan, *system_plan)):
                raise PreflightError("One or more phase-02 drop-ins are missing or not exact.")
            user_manifest = component.status()
            if (user_manifest is None) != (coordinator is None):
                raise TransactionError(
                    "The phase-02 user manifest and coordinator journal are inconsistent."
                )
            if user_manifest is not None and user_manifest["state"] != "committed":
                raise TransactionError("The user-manager phase-02 transaction is not committed.")
            if coordinator is not None and coordinator["state"] != "committed":
                raise TransactionError("The phase-02 coordinator transaction is not committed.")
            verify_effective(user, system, logger)
            logger.info("SUCCESS: all five phase-02 drop-ins and effective MemoryLow values are exact.")
            return

        if mode is Mode.DRY_RUN:
            logger.info("DRY-RUN: no files, manifests, helpers, or systemd manager state were changed.")
            log_current_values(user, system, logger)
            return

        if mode is Mode.AUTO_INSTALL:
            enforce_auto_install_read_only(user_plan, system_plan)
            verify_effective(user, system, logger)
            logger.info("AUTO-INSTALL: the existing phase-02 policy is already exact; validation only.")
            return

        if mode is not Mode.INSTALL:
            raise PreflightError(f"Unsupported phase-02 mode: {mode.value}")

        _require_interactive()
        user_manifest = component.status()
        if (user_manifest is None) != (coordinator is None):
            raise TransactionError(
                "The phase-02 user manifest and coordinator journal are inconsistent. "
                "Inspect both manifests before continuing."
            )
        if coordinator is not None:
            if coordinator["state"] == "committed":
                if user_manifest is None or user_manifest["state"] != "committed":
                    raise TransactionError(
                        "A committed phase-02 coordinator has no matching committed user manifest."
                    )
                if any(action != "KEEP" for _path, action in (*user_plan, *system_plan)):
                    raise TransactionError(
                        "A committed phase-02 transaction no longer matches the filesystem; "
                        "inspect --status and resolve the external change before reinstalling."
                    )
                verify_effective(user, system, logger)
                logger.info("Phase 02 is already committed and verified; no files were changed.")
                return
            raise TransactionError("An existing phase-02 coordinator journal must be resolved first.")

        user_reload_required = any(action == "CREATE" for _path, action in user_plan)
        system_required = any(action == "CREATE" for _path, action in system_plan)
        if system_required:
            ensure_root_helper_installed(Mode.INSTALL, logger)
        coordinator = {
            "schema": 1,
            "component": COMPONENT,
            "state": "prepared",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "files": {},
            "user_started": True,
            "user_rollback_completed": False,
            "user_reload_required": user_reload_required,
            "system_started": False,
            "system_rollback_completed": False,
        }
        _write_coordinator(coordinator)

        try:
            component.install(
                user_changes(),
                activate=user.daemon_reload if user_reload_required else None,
            )
            if system_required:
                coordinator["system_started"] = True
                _write_coordinator(coordinator)
                run_privileged_helper("apply", mode, logger)
            verify_effective(user, system, logger)
            coordinator["state"] = "committed"
            coordinator["committed_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
            _write_coordinator(coordinator)
            logger.info("SUCCESS: phase-02 MemoryLow hierarchy installed and verified.")
        except Exception as exc:
            logger.exception("Phase-02 installation failed; rolling back both managers.")
            try:
                _rollback_coordinator(coordinator, component, user, Mode.ROLLBACK, logger)
            except Exception as rollback_exc:
                raise TransactionError(
                    f"Phase-02 installation failed ({exc}); coordinated rollback also failed ({rollback_exc})."
                ) from exc
            raise TransactionError(f"Phase-02 installation failed; previous state was restored: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    return run_installer(
        COMPONENT,
        "Configure the current user's 4 GiB/1 GiB MemoryLow hierarchy.",
        argv,
        dry_run=run,
        status=run,
        install=run,
        rollback=run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
