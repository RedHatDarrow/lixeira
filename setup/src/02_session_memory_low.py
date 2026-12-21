#!/usr/bin/env python3
"""Transactional MemoryLow hierarchy for the user's system and user managers."""
from __future__ import annotations

import base64
import hashlib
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

ROOT_HELPER_INSTALL_SCRIPT = r"""
import base64
import hashlib
import os
import stat
import sys
from pathlib import Path

def fail(message):
    raise SystemExit("phase-02 helper bootstrap: " + message)

if len(sys.argv) != 3:
    fail("invalid internal invocation")
try:
    payload = base64.b64decode(sys.argv[1], validate=True)
except Exception:
    fail("invalid helper payload")
expected = sys.argv[2]
if hashlib.sha256(payload).hexdigest() != expected:
    fail("source payload hash mismatch")

target = Path("/usr/libexec/hypr-setup/02_session_memory_low_helper.py")
stage = target.with_name("." + target.name + ".stage")

def lstat_or_none(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None

def fsync_directory(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def read_verified(path, allowed_modes):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or stat.S_IMODE(info.st_mode) not in allowed_modes
            or info.st_nlink != 1
        ):
            fail("staging or destination file has unsafe metadata: " + str(path))
        chunks = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        content = b"".join(chunks)
        if hashlib.sha256(content).hexdigest() != expected:
            fail("staging or destination file content does not match the verified source: " + str(path))
        return info
    finally:
        os.close(fd)

for directory in reversed(target.parents):
    if directory == Path("/"):
        continue
    info = lstat_or_none(directory)
    created_directory = False
    if info is None:
        try:
            os.mkdir(directory, 0o755)
            created_directory = True
        except FileExistsError:
            pass
        info = lstat_or_none(directory)
    if (
        info is None
        or not stat.S_ISDIR(info.st_mode)
        or stat.S_ISLNK(info.st_mode)
        or (info.st_uid, info.st_gid) != (0, 0)
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        fail("destination directory is not root-owned and protected: " + str(directory))
    if created_directory:
        os.chmod(directory, 0o755)
        fsync_directory(directory.parent)
    elif stat.S_IMODE(info.st_mode) != 0o755 and directory == target.parent:
        os.chmod(directory, 0o755)
        fsync_directory(directory.parent)

target_info = lstat_or_none(target)
if target_info is not None:
    info = read_verified(target, {0o600, 0o755})
    if stat.S_IMODE(info.st_mode) == 0o600:
        fd = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            os.fchmod(fd, 0o755)
            os.fsync(fd)
        finally:
            os.close(fd)
        fsync_directory(target.parent)
    print("Verified existing staged helper.")
    raise SystemExit(0)

stage_created = False
stage_identity = None
try:
    stage_info = lstat_or_none(stage)
    if stage_info is None:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(stage, flags, 0o600)
        stage_created = True
        try:
            os.fchown(fd, 0, 0)
            os.fchmod(fd, 0o600)
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                view = view[written:]
            os.fsync(fd)
            stage_identity = os.fstat(fd)
        finally:
            os.close(fd)
        fsync_directory(stage.parent)
    else:
        read_verified(stage, {0o600})

    read_verified(stage, {0o600})
    try:
        os.link(stage, target, follow_symlinks=False)
        stage.unlink()
        fsync_directory(target.parent)
    except FileExistsError:
        read_verified(target, {0o600, 0o755})
        if lstat_or_none(stage) is not None:
            read_verified(stage, {0o600})
            stage.unlink()
            fsync_directory(stage.parent)

    fd = os.open(target, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (0, 0)
            or info.st_nlink != 1
        ):
            fail("promoted helper has unsafe metadata")
        chunks = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        if hashlib.sha256(b"".join(chunks)).hexdigest() != expected:
            fail("promoted helper failed post-copy hash verification")
        os.fchmod(fd, 0o755)
        os.fsync(fd)
    finally:
        os.close(fd)
    fsync_directory(target.parent)
    read_verified(target, {0o755})
    print("Installed verified helper.")
except Exception:
    if stage_created and stage_identity is not None:
        current = lstat_or_none(stage)
        if current is not None and (current.st_dev, current.st_ino) == (
            stage_identity.st_dev,
            stage_identity.st_ino,
        ):
            stage.unlink()
            fsync_directory(stage.parent)
    raise
"""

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


def check_user_dropin_directories() -> None:
    managed_directories: set[Path] = set()
    for target, _content in USER_TARGETS:
        parent = target.parent
        while parent != SYSTEMD_USER_DIR:
            managed_directories.add(parent)
            parent = parent.parent
    for directory in sorted(managed_directories, key=lambda item: (len(item.parts), str(item))):
        ensure_no_symlink_parents(directory)
        try:
            info = directory.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise PreflightError(
                "Could not inspect a managed user-manager drop-in directory."
            ) from exc
        if (
            not stat.S_ISDIR(info.st_mode)
            or info.st_uid != UID
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(
                f"Managed user-manager drop-in directory has unexpected type, owner or permissions: {directory}"
            )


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
    check_user_dropin_directories()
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


def capture_effective_state(
    user: SystemdClient,
    system: SystemdClient,
) -> dict[str, dict[str, int]]:
    checks = (
        (system, "system", "user.slice"),
        (system, "system", f"user-{UID}.slice"),
        (system, "system", f"user@{UID}.service"),
        (user, "user", "session.slice"),
        (user, "user", "session-graphical.slice"),
    )
    snapshot: dict[str, dict[str, int]] = {}
    for client, manager, unit in checks:
        configured, effective, _path = _read_effective(client, manager, unit)
        snapshot[f"{manager}:{unit}"] = {
            "configured": configured,
            "effective": effective,
        }
    return snapshot


def verify_effective_state(
    user: SystemdClient,
    system: SystemdClient,
    expected: dict[str, dict[str, int]],
    logger: logging.Logger,
) -> None:
    clients = {"system": system, "user": user}
    required = {
        "system:user.slice",
        f"system:user-{UID}.slice",
        f"system:user@{UID}.service",
        "user:session.slice",
        "user:session-graphical.slice",
    }
    if not isinstance(expected, dict) or set(expected) != required:
        raise TransactionError(
            "The phase-02 coordinator does not contain a complete pre-install effective-state baseline."
        )
    for key in sorted(required):
        manager, unit = key.split(":", 1)
        values = expected[key]
        if (
            not isinstance(values, dict)
            or type(values.get("configured")) is not int
            or type(values.get("effective")) is not int
        ):
            raise TransactionError(f"Malformed pre-install effective-state baseline for {key}.")
        configured, effective, _path = _read_effective(clients[manager], manager, unit)
        if configured != values["configured"] or effective != values["effective"]:
            raise TransactionError(
                f"Post-rollback effective state mismatch for {key}: "
                f"systemd={configured}, cgroup={effective}; "
                f"expected systemd={values['configured']}, cgroup={values['effective']}."
            )
        logger.info(
            "Rollback verified %s %-28s MemoryLow=%s bytes; memory.low=%s bytes",
            manager,
            unit,
            configured,
            effective,
        )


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
        for directory in reversed(HELPER_SOURCE.parents):
            if directory == Path("/"):
                continue
            info = directory.lstat()
            if (
                not stat.S_ISDIR(info.st_mode)
                or info.st_uid not in {0, UID}
                or stat.S_IMODE(info.st_mode) & 0o022
            ):
                raise PreflightError(
                    f"The privileged helper source directory is not trusted: {directory}"
                )
        fd = os.open(
            HELPER_SOURCE,
            os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0),
        )
        try:
            info = os.fstat(fd)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != UID
                or stat.S_IMODE(info.st_mode) & 0o022
                or info.st_nlink != 1
            ):
                raise PreflightError(
                    "The privileged helper source must be a user-owned, non-writable regular file without hardlinks."
                )
            with os.fdopen(fd, "rb", closefd=False) as stream:
                return stream.read()
        finally:
            os.close(fd)
    except OSError as exc:
        raise PreflightError("Could not read or validate the privileged helper source.") from exc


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
            or info.st_nlink != 1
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

    encoded_source = base64.b64encode(source_bytes).decode("ascii")
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    broker.run_pkexec([
        "/usr/bin/python3",
        "-c",
        ROOT_HELPER_INSTALL_SCRIPT,
        encoded_source,
        source_hash,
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
    system: SystemdClient,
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

    if not failures:
        try:
            effective_before = data.get("effective_before")
            if not isinstance(effective_before, dict):
                raise TransactionError(
                    "The coordinator has no pre-install effective-state baseline; "
                    "the rollback cannot be certified."
                )
            verify_effective_state(user, system, effective_before, logger)
        except Exception as exc:
            failures.append(f"post-rollback effective-state verification: {exc}")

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
            _rollback_coordinator(coordinator, component, user, system, mode, logger)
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
        effective_before = capture_effective_state(user, system)
        if system_required:
            ensure_root_helper_installed(Mode.INSTALL, logger)
        coordinator = {
            "schema": 1,
            "component": COMPONENT,
            "state": "prepared",
            "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "effective_before": effective_before,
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
                _rollback_coordinator(coordinator, component, user, system, Mode.ROLLBACK, logger)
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
