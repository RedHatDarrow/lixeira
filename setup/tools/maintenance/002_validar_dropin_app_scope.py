#!/usr/bin/env python3
"""Validate generic app-.scope drop-ins using four temporary user scopes.

This is a guarded temporary host mutation, not a read-only collector. It creates
two functional drop-ins plus exact-unit preservation guards, runs only its own
sleep scopes, checks effective systemd properties, and removes only objects
whose identities still match.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import shlex
import shutil
import stat
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
REPORT_DIR = PROJECT_ROOT / "log" / "info"
HOME = Path(os.environ.get("HOME", str(Path.home()))).expanduser()
SYSTEMD_DIR = HOME / ".config" / "systemd" / "user"
GENERIC_DIR = SYSTEMD_DIR / "app-.scope.d"
OVERRIDE_DIR = SYSTEMD_DIR / "app-scopeprobe-interactive-.scope.d"
GENERIC_FILE = "10-cachyos-app-defaults.conf"
OVERRIDE_FILE = "90-cachyos-app-policy.conf"
OOMD_SCOPE_FILE = "10-desktop-oomd-defaults.conf"
OOMD_SCOPE_CONTENT = """[Scope]
# App scopes remain eligible below the app.slice monitor, but are not monitored separately.
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=auto
"""
MAX_MANAGED_DROPIN_BYTES = 4096
MAX_GUARDED_APP_SCOPES = 64
APP_SCOPE_UNIT_PATTERN = re.compile(
    r"^app-(?:[A-Za-z0-9:_.@-]|\\x[0-9A-Fa-f]{2})+\.scope$"
)
SLICE_UNIT_PATTERN = re.compile(
    r"^(?:[A-Za-z0-9:_.@-]|\\x[0-9A-Fa-f]{2})+\.slice$"
)
VALID_OOM_PREFERENCES = {"none", "avoid", "omit"}
GUARD_DIAGNOSTIC_KEYS = (
    "existing_app_scope_guard_queries_passed_total",
    "existing_app_scope_guard_queries_failed_total",
    "existing_app_scope_guard_identity_mismatch_total",
    "existing_app_scope_guard_state_mismatch_total",
    "existing_app_scope_guard_slice_mismatch_total",
    "existing_app_scope_guard_oom_mismatch_total",
    "existing_app_scope_guard_dropinpaths_unavailable_total",
    "existing_app_scope_guard_dropinpaths_exact_path_present_total",
    "existing_app_scope_guard_dropinpaths_exact_path_absent_total",
    "existing_app_scope_guard_dropinpaths_filename_present_total",
    "existing_app_scope_guard_file_identity_match_total",
    "existing_app_scope_guard_file_identity_missing_total",
    "existing_app_scope_guard_file_identity_mismatch_total",
    "existing_app_scope_guard_unit_name_escaped_total",
    "existing_app_scope_guard_missing_unit_name_escaped_total",
    "existing_app_scope_guard_missing_unit_name_plain_total",
    "existing_app_scope_guard_missing_fragment_user_config_total",
    "existing_app_scope_guard_missing_fragment_user_transient_total",
    "existing_app_scope_guard_missing_fragment_other_total",
    "existing_app_scope_guard_missing_fragment_empty_total",
    "existing_app_scope_guard_missing_fragment_unavailable_total",
    "existing_app_scope_guard_missing_unit_file_state_transient_total",
    "existing_app_scope_guard_missing_unit_file_state_nontransient_total",
    "existing_app_scope_guard_missing_unit_file_state_unavailable_total",
    "existing_app_scope_guard_missing_need_daemon_reload_yes_total",
    "existing_app_scope_guard_missing_need_daemon_reload_no_total",
    "existing_app_scope_guard_missing_need_daemon_reload_unavailable_total",
    "existing_app_scope_guard_missing_unit_aliases_total",
    "existing_app_scope_guard_missing_unit_single_name_total",
    "existing_app_scope_guard_missing_names_unavailable_total",
    "existing_app_scope_guard_transient_dropin_location_total",
    "existing_app_scope_guard_user_runtime_control_dropin_location_total",
    "existing_app_scope_guard_user_config_dropin_location_total",
    "existing_app_scope_guard_unknown_dropin_location_total",
)
GUARD_FILE_PREFIX = "zzzzzzzzzzzzzzzz-app-scopeprobe-preserve-"
SYSTEMD_RUNTIME_DIR = "systemd"
SYSTEMD_TRANSIENT_DIR = "transient"
SYSTEMD_RUNTIME_CONTROL_DIR = "user.control"
SYSTEMD_PROPERTY_SEED_FILE = "50-ManagedOOMPreference.conf"

@dataclass(frozen=True)
class GenericScopeDirectorySnapshot:
    directory_state: str
    directory_identity: tuple[int, int] | None
    oomd_identity: tuple[int, int] | None
    oomd_metadata: tuple[int, int, int, int, int] | None
    oomd_sha256: str | None
MINIMUM_SYSTEMD_CLI_MAJOR = 248
SCOPE_SECONDS = "45"
PROPERTY_LIST = "Id,LoadState,ActiveState,Slice,ManagedOOMPreference,DropInPaths,FragmentPath,UnitFileState,NeedDaemonReload,Names"

GENERIC_KEYS = (
    "generic_scope_active",
    "generic_dropin_loaded",
    "generic_slice_graphical",
    "generic_oom_none",
)
OVERRIDE_KEYS = (
    "override_scope_active",
    "override_generic_dropin_loaded",
    "override_specific_dropin_loaded",
    "override_slice_interactive",
    "override_oom_avoid",
)
NEGATIVE_KEYS = (
    "non_app_scope_active",
    "non_app_excludes_generic_dropin",
    "non_app_excludes_override_dropin",
)
ESCAPED_KEYS = (
    "escaped_scope_active",
    "escaped_generic_dropin_loaded",
    "escaped_specific_dropin_loaded",
    "escaped_slice_preserved",
    "escaped_oom_preserved",
)


class ProbeFailure(RuntimeError):
    def __init__(self, code: str, *, systemd_cli_major: int | None = None):
        super().__init__(code)
        self.code = code
        self.systemd_cli_major = systemd_cli_major


def parse_properties(output: str) -> dict[str, str]:
    properties: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        properties[key.strip()] = value.strip()
    return properties


def _dropin_set(properties: dict[str, str]) -> set[str]:
    """Parse systemctl's shell-quoted string-array representation."""
    try:
        return set(
            shlex.split(properties.get("DropInPaths", ""), comments=False, posix=True)
        )
    except ValueError as exc:
        raise ProbeFailure("DROPIN_PATHS_PARSE_FAILED") from exc


def evaluate_generic_scope(properties: dict[str, str], generic_path: str) -> dict[str, str]:
    dropins = _dropin_set(properties)
    expected = {
        "generic_scope_active": properties.get("ActiveState") == "active",
        "generic_dropin_loaded": generic_path in dropins,
        "generic_slice_graphical": properties.get("Slice") == "app-graphical.slice",
        "generic_oom_none": properties.get("ManagedOOMPreference") == "none",
    }
    return {key: "PASS" if value else "FAIL" for key, value in expected.items()}


def evaluate_override_scope(
    properties: dict[str, str], generic_path: str, override_path: str
) -> dict[str, str]:
    dropins = _dropin_set(properties)
    expected = {
        "override_scope_active": properties.get("ActiveState") == "active",
        "override_generic_dropin_loaded": generic_path in dropins,
        "override_specific_dropin_loaded": override_path in dropins,
        "override_slice_interactive": properties.get("Slice") == "app-interactive.slice",
        "override_oom_avoid": properties.get("ManagedOOMPreference") == "avoid",
    }
    return {key: "PASS" if value else "FAIL" for key, value in expected.items()}


def evaluate_negative_control(
    properties: dict[str, str], generic_path: str, override_path: str
) -> dict[str, str]:
    dropins = _dropin_set(properties)
    expected = {
        "non_app_scope_active": properties.get("ActiveState") == "active",
        "non_app_excludes_generic_dropin": generic_path not in dropins,
        "non_app_excludes_override_dropin": override_path not in dropins,
    }
    return {key: "PASS" if value else "FAIL" for key, value in expected.items()}


def directory_state(path: Path) -> str:
    try:
        current = path.lstat()
    except FileNotFoundError:
        return "ABSENT"
    except OSError as exc:
        raise ProbeFailure("PROBE_DIRECTORY_INSPECTION_FAILED") from exc
    if stat.S_ISLNK(current.st_mode) or not stat.S_ISDIR(current.st_mode):
        raise ProbeFailure("UNSAFE_PROBE_DIRECTORY")
    try:
        if next(path.iterdir(), None) is not None:
            raise ProbeFailure("PROBE_DIRECTORY_NOT_EMPTY")
    except ProbeFailure:
        raise
    except OSError as exc:
        raise ProbeFailure("PROBE_DIRECTORY_INSPECTION_FAILED") from exc
    return "EMPTY"


def inspect_generic_scope_directory(
    path: Path = GENERIC_DIR, *, allow_probe_dropin: bool = False
) -> GenericScopeDirectorySnapshot:
    """Accept only an empty directory or the exact phase-06 OOMD drop-in.

    The OOMD file is never owned by this probe. Its bytes are checked against
    phase 06's SCOPE_CONTENT and its inode/metadata/hash are retained in memory
    so the probe can prove that it survived both daemon reloads and cleanup.
    """
    try:
        initial = path.lstat()
    except FileNotFoundError:
        return GenericScopeDirectorySnapshot("ABSENT", None, None, None, None)
    except OSError as exc:
        raise ProbeFailure("GENERIC_DIRECTORY_INSPECTION_FAILED") from exc
    if stat.S_ISLNK(initial.st_mode) or not stat.S_ISDIR(initial.st_mode):
        raise ProbeFailure("UNSAFE_PROBE_DIRECTORY")
    if initial.st_uid != os.geteuid():
        raise ProbeFailure("GENERIC_DIRECTORY_OWNER_UNEXPECTED")

    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    directory_flags |= getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    file_flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    directory_fd = -1
    file_fd = -1
    try:
        directory_fd = os.open(path, directory_flags)
        opened_directory = os.fstat(directory_fd)
        if (
            not stat.S_ISDIR(opened_directory.st_mode)
            or opened_directory.st_uid != os.geteuid()
            or (opened_directory.st_dev, opened_directory.st_ino)
            != (initial.st_dev, initial.st_ino)
        ):
            raise ProbeFailure("GENERIC_DIRECTORY_IDENTITY_CHANGED")

        entries = set(os.listdir(directory_fd))
        allowed = {OOMD_SCOPE_FILE}
        if allow_probe_dropin:
            allowed.add(GENERIC_FILE)
        if not entries.issubset(allowed):
            raise ProbeFailure("GENERIC_DIRECTORY_UNEXPECTED_ENTRIES")

        oomd_identity = None
        oomd_metadata = None
        oomd_digest = None
        if OOMD_SCOPE_FILE in entries:
            try:
                file_fd = os.open(OOMD_SCOPE_FILE, file_flags, dir_fd=directory_fd)
            except OSError as exc:
                raise ProbeFailure("MANAGED_OOMD_DROPIN_OPEN_FAILED") from exc
            before = os.fstat(file_fd)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.geteuid()
                or before.st_nlink != 1
                or before.st_size > MAX_MANAGED_DROPIN_BYTES
            ):
                raise ProbeFailure("MANAGED_OOMD_DROPIN_METADATA_UNSAFE")
            chunks = []
            total = 0
            while True:
                block = os.read(file_fd, min(1024, MAX_MANAGED_DROPIN_BYTES + 1 - total))
                if not block:
                    break
                chunks.append(block)
                total += len(block)
                if total > MAX_MANAGED_DROPIN_BYTES:
                    raise ProbeFailure("MANAGED_OOMD_DROPIN_SIZE_LIMIT")
            raw = b"".join(chunks)
            after = os.fstat(file_fd)
            try:
                current_path = os.stat(
                    OOMD_SCOPE_FILE, dir_fd=directory_fd, follow_symlinks=False
                )
            except OSError as exc:
                raise ProbeFailure("MANAGED_OOMD_DROPIN_IDENTITY_CHANGED") from exc
            identity = (before.st_dev, before.st_ino)
            if (
                (after.st_dev, after.st_ino) != identity
                or (current_path.st_dev, current_path.st_ino) != identity
                or not stat.S_ISREG(current_path.st_mode)
            ):
                raise ProbeFailure("MANAGED_OOMD_DROPIN_IDENTITY_CHANGED")
            if raw != OOMD_SCOPE_CONTENT.encode("utf-8"):
                raise ProbeFailure("MANAGED_OOMD_DROPIN_CONTENT_MISMATCH")
            oomd_identity = identity
            oomd_metadata = (
                before.st_uid,
                before.st_gid,
                stat.S_IMODE(before.st_mode),
                before.st_size,
                before.st_nlink,
            )
            oomd_digest = hashlib.sha256(raw).hexdigest()
        final_entries = set(os.listdir(directory_fd))
        final_directory = os.fstat(directory_fd)
        final_path = path.lstat()
        if (
            final_entries != entries
            or (final_directory.st_dev, final_directory.st_ino)
            != (opened_directory.st_dev, opened_directory.st_ino)
            or (final_path.st_dev, final_path.st_ino)
            != (opened_directory.st_dev, opened_directory.st_ino)
            or stat.S_ISLNK(final_path.st_mode)
            or not stat.S_ISDIR(final_path.st_mode)
        ):
            raise ProbeFailure("GENERIC_DIRECTORY_CHANGED_DURING_INSPECTION")
        state = "OOMD_ONLY" if oomd_identity is not None else "EMPTY"
        return GenericScopeDirectorySnapshot(
            state,
            (opened_directory.st_dev, opened_directory.st_ino),
            oomd_identity,
            oomd_metadata,
            oomd_digest,
        )
    except ProbeFailure:
        raise
    except OSError as exc:
        raise ProbeFailure("GENERIC_DIRECTORY_INSPECTION_FAILED") from exc
    finally:
        if file_fd >= 0:
            os.close(file_fd)
        if directory_fd >= 0:
            os.close(directory_fd)


def generic_scope_snapshot_matches(
    expected: GenericScopeDirectorySnapshot,
    *,
    path: Path = GENERIC_DIR,
    allow_probe_dropin: bool = False,
) -> bool:
    try:
        actual = inspect_generic_scope_directory(
            path, allow_probe_dropin=allow_probe_dropin
        )
    except ProbeFailure:
        return False
    if expected.directory_state == "ABSENT":
        if allow_probe_dropin:
            return actual.oomd_identity is None
        return actual.directory_state == "ABSENT"
    return (
        actual.directory_identity == expected.directory_identity
        and actual.oomd_identity == expected.oomd_identity
        and actual.oomd_metadata == expected.oomd_metadata
        and actual.oomd_sha256 == expected.oomd_sha256
    )


def create_exclusive_file(path: Path, content: str) -> tuple[int, int]:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o644)
    except FileExistsError as exc:
        raise ProbeFailure("DROPIN_COLLISION") from exc
    except OSError as exc:
        raise ProbeFailure("DROPIN_CREATE_FAILED") from exc
    identity: tuple[int, int] | None = None
    try:
        current = os.fstat(fd)
        if not stat.S_ISREG(current.st_mode):
            raise ProbeFailure("DROPIN_NOT_REGULAR")
        identity = (current.st_dev, current.st_ino)
        payload = content.encode("utf-8")
        offset = 0
        while offset < len(payload):
            written = os.write(fd, payload[offset:])
            if written <= 0:
                raise ProbeFailure("DROPIN_WRITE_FAILED")
            offset += written
        os.fsync(fd)
    except Exception:
        os.close(fd)
        if identity is not None:
            remove_file_if_identity(path, *identity)
        raise
    os.close(fd)
    return identity


def remove_file_if_identity(path: Path, device: int, inode: int) -> bool:
    try:
        current = path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if (
        stat.S_ISLNK(current.st_mode)
        or not stat.S_ISREG(current.st_mode)
        or current.st_dev != device
        or current.st_ino != inode
    ):
        return False
    try:
        path.unlink()
        return True
    except OSError:
        return False


def remove_directory_if_identity(path: Path, device: int, inode: int) -> bool:
    try:
        current = path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if (
        stat.S_ISLNK(current.st_mode)
        or not stat.S_ISDIR(current.st_mode)
        or current.st_dev != device
        or current.st_ino != inode
    ):
        return False
    try:
        path.rmdir()
        return True
    except OSError:
        return False


def command_environment() -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(HOME),
        "LANG": "C",
        "LC_ALL": "C",
        "SYSTEMD_PAGER": "",
        "SYSTEMD_COLORS": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "XDG_CONFIG_HOME"):
        value = os.environ.get(key)
        if value:
            env[key] = value
    return env


def run_command(
    argv: list[str], *, timeout: float = 10, allow_failure: bool = False
) -> tuple[int, str]:
    try:
        result = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=command_environment(),
            check=False,
        )
    except FileNotFoundError as exc:
        raise ProbeFailure("COMMAND_NOT_FOUND") from exc
    except subprocess.TimeoutExpired as exc:
        raise ProbeFailure("COMMAND_TIMEOUT") from exc
    except OSError as exc:
        raise ProbeFailure("COMMAND_EXECUTION_FAILED") from exc
    if result.returncode != 0 and not allow_failure:
        raise ProbeFailure("COMMAND_FAILED")
    return result.returncode, result.stdout


def require_real_directory(path: Path) -> None:
    try:
        current = path.lstat()
    except OSError as exc:
        raise ProbeFailure("REQUIRED_DIRECTORY_UNAVAILABLE") from exc
    if stat.S_ISLNK(current.st_mode) or not stat.S_ISDIR(current.st_mode):
        raise ProbeFailure("UNSAFE_REQUIRED_DIRECTORY")


def ensure_user_runtime_directory() -> None:
    raw = os.environ.get("XDG_RUNTIME_DIR")
    if not raw:
        raise ProbeFailure("USER_RUNTIME_DIRECTORY_MISSING")
    path = Path(raw)
    try:
        current = path.lstat()
    except OSError as exc:
        raise ProbeFailure("USER_RUNTIME_DIRECTORY_UNAVAILABLE") from exc
    if (
        stat.S_ISLNK(current.st_mode)
        or not stat.S_ISDIR(current.st_mode)
        or current.st_uid != os.geteuid()
        or stat.S_IMODE(current.st_mode) != 0o700
    ):
        raise ProbeFailure("USER_RUNTIME_DIRECTORY_UNSAFE")


def user_unit_path_present(output: str, expected: Path) -> bool:
    try:
        expected_real = expected.resolve(strict=True)
    except OSError:
        return False
    for line in output.splitlines():
        token = line.strip().strip('"')
        if not token or token.startswith("#"):
            continue
        try:
            candidate = Path(token).expanduser()
            if candidate.resolve(strict=False) == expected_real:
                return True
        except (OSError, RuntimeError):
            continue
    return False


def query_unit(systemctl: str, unit: str) -> dict[str, str]:
    _, output = run_command(
        [
            systemctl,
            "--user",
            "show",
            "--no-pager",
            f"--property={PROPERTY_LIST}",
            unit,
        ],
        timeout=8,
    )
    return parse_properties(output)


def capture_active_app_scope_state(
    systemctl: str, excluded_units: set[str] | None = None
) -> dict[str, tuple[str, str, str]]:
    """Snapshot active app scopes without treating non-default policy as a blocker."""
    excluded = excluded_units or set()
    _, output = run_command(
        [
            systemctl,
            "--user",
            "list-units",
            "--type=scope",
            "--state=active",
            "--full",
            "--no-pager",
            "--plain",
            "--no-legend",
        ],
        timeout=8,
    )
    snapshot: dict[str, tuple[str, str, str]] = {}
    for line in output.splitlines():
        fields = line.split()
        if not fields:
            continue
        unit = fields[0]
        if unit in excluded or not unit.startswith("app-") or not unit.endswith(".scope"):
            continue
        if len(snapshot) >= MAX_GUARDED_APP_SCOPES:
            raise ProbeFailure("EXISTING_APP_SCOPE_LIMIT_EXCEEDED")
        properties = query_unit(systemctl, unit)
        if properties.get("Id") != unit:
            raise ProbeFailure("EXISTING_APP_SCOPE_IDENTITY_UNAVAILABLE")
        if properties.get("ActiveState") != "active":
            raise ProbeFailure("EXISTING_APP_SCOPE_STATE_CHANGED")
        slice_name = properties.get("Slice", "")
        oom = properties.get("ManagedOOMPreference", "")
        if not slice_name or not oom:
            raise ProbeFailure("EXISTING_APP_SCOPE_PROPERTIES_UNAVAILABLE")
        snapshot[unit] = ("active", slice_name, oom)
    return snapshot


def ensure_scope_guard_directory(
    path: Path,
    created_directories: list[tuple[Path, int, int]],
) -> None:
    created = False
    try:
        current = path.lstat()
    except FileNotFoundError:
        try:
            path.mkdir(mode=0o755)
            current = path.lstat()
            created = True
        except OSError as exc:
            raise ProbeFailure("SCOPE_GUARD_DIRECTORY_CREATE_FAILED") from exc
    except OSError as exc:
        raise ProbeFailure("SCOPE_GUARD_DIRECTORY_INSPECTION_FAILED") from exc

    if (
        stat.S_ISLNK(current.st_mode)
        or not stat.S_ISDIR(current.st_mode)
        or current.st_uid != os.geteuid()
        or stat.S_IMODE(current.st_mode) & 0o022
    ):
        raise ProbeFailure("SCOPE_GUARD_DIRECTORY_UNSAFE")

    if created:
        created_directories.append((path, current.st_dev, current.st_ino))

    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    flags |= getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    fd = -1
    try:
        fd = os.open(path, flags)
        opened = os.fstat(fd)
        after = path.lstat()
        identity = (current.st_dev, current.st_ino)
        if (
            not stat.S_ISDIR(opened.st_mode)
            or opened.st_uid != os.geteuid()
            or (opened.st_dev, opened.st_ino) != identity
            or (after.st_dev, after.st_ino) != identity
            or stat.S_ISLNK(after.st_mode)
            or not stat.S_ISDIR(after.st_mode)
        ):
            raise ProbeFailure("SCOPE_GUARD_DIRECTORY_IDENTITY_CHANGED")
    except ProbeFailure:
        raise
    except OSError as exc:
        raise ProbeFailure("SCOPE_GUARD_DIRECTORY_OPEN_FAILED") from exc
    finally:
        if fd >= 0:
            os.close(fd)


def scope_guard_directory(unit: str, properties: dict[str, str]) -> Path:
    """Return the unit-specific runtime directory used by systemd set-property."""
    runtime_raw = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime_raw:
        raise ProbeFailure("USER_RUNTIME_DIRECTORY_MISSING")
    runtime_root = Path(runtime_raw)
    systemd_root = runtime_root / SYSTEMD_RUNTIME_DIR
    transient_root = systemd_root / SYSTEMD_TRANSIENT_DIR
    fragment_value = properties.get("FragmentPath", "")
    unit_file_state = properties.get("UnitFileState", "").casefold()
    fragment_path = Path(fragment_value) if fragment_value else None
    fragment_is_transient = bool(
        fragment_path is not None
        and fragment_path.is_absolute()
        and fragment_path.parent == transient_root
        and fragment_path.name == unit
    )
    if unit_file_state == "transient" or fragment_is_transient:
        if not fragment_is_transient:
            raise ProbeFailure("SCOPE_GUARD_TRANSIENT_FRAGMENT_PATH_UNEXPECTED")
        return transient_root / f"{unit}.d"

    # systemctl set-property --runtime writes non-transient user units under
    # XDG_RUNTIME_DIR/systemd/user.control, not ~/.config/systemd/user.
    return systemd_root / SYSTEMD_RUNTIME_CONTROL_DIR / f"{unit}.d"


def scope_guard_directory_chain(unit: str, directory: Path) -> tuple[Path, ...]:
    """Return the trusted runtime-to-unit directory chain in creation order."""
    runtime_raw = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime_raw:
        raise ProbeFailure("USER_RUNTIME_DIRECTORY_MISSING")
    runtime_root = Path(runtime_raw)
    systemd_root = runtime_root / SYSTEMD_RUNTIME_DIR
    transient_root = systemd_root / SYSTEMD_TRANSIENT_DIR
    control_root = systemd_root / SYSTEMD_RUNTIME_CONTROL_DIR
    if directory == transient_root / f"{unit}.d":
        base_root = transient_root
    elif directory == control_root / f"{unit}.d":
        base_root = control_root
    else:
        raise ProbeFailure("SCOPE_GUARD_DIRECTORY_PATH_UNEXPECTED")
    return runtime_root, systemd_root, base_root, directory


def safe_guard_directory_identity(
    path: Path, *, required: bool = False
) -> tuple[int, int] | None:
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        if required:
            raise ProbeFailure("SCOPE_GUARD_DIRECTORY_UNAVAILABLE")
        return None
    except OSError as exc:
        raise ProbeFailure("SCOPE_GUARD_DIRECTORY_INSPECTION_FAILED") from exc
    if (
        stat.S_ISLNK(metadata.st_mode)
        or not stat.S_ISDIR(metadata.st_mode)
        or metadata.st_uid != os.geteuid()
        or stat.S_IMODE(metadata.st_mode) & 0o022
    ):
        raise ProbeFailure("SCOPE_GUARD_DIRECTORY_UNSAFE")
    return metadata.st_dev, metadata.st_ino


def capture_guard_directory_creations(
    chain: tuple[Path, ...],
    before: dict[Path, tuple[int, int] | None],
    created_directories: list[tuple[Path, int, int]],
) -> None:
    """Track only directory inodes that appeared during set-property."""
    for directory in chain[1:]:
        previous = before[directory]
        current = safe_guard_directory_identity(directory)
        if previous is None:
            if current is not None and not any(
                item[0] == directory for item in created_directories
            ):
                created_directories.append((directory, *current))
        elif current != previous:
            raise ProbeFailure("SCOPE_GUARD_DIRECTORY_IDENTITY_CHANGED")


def register_scope_guard_directory(
    systemctl: str,
    unit: str,
    expected: tuple[str, str, str],
    properties: dict[str, str],
    directory: Path,
    created_files: list[tuple[Path, int, int]],
    created_directories: list[tuple[Path, int, int]],
) -> dict[str, str]:
    """Register a new unit drop-in directory in the manager's unit_path_cache.

    systemd filters unit-specific drop-in directories through a path cache.
    A directory created directly by this probe is not necessarily in that
    cache. Writing the already-effective ManagedOOMPreference through
    systemd registers the directory and creates a tracked seed drop-in; the
    higher-priority preservation guard is then written beside it.
    """
    active_state, slice_name, oom = expected
    chain = scope_guard_directory_chain(unit, directory)
    safe_guard_directory_identity(chain[0], required=True)
    transient = directory.parent.name == SYSTEMD_TRANSIENT_DIR
    before = {
        item: safe_guard_directory_identity(
            item,
            required=(item == chain[2] and transient),
        )
        for item in chain[1:]
    }

    dropins = _dropin_set(properties)
    if any(Path(item).parent == directory for item in dropins):
        return properties

    if before[directory] is not None:
        try:
            if next(directory.iterdir(), None) is not None:
                raise ProbeFailure("SCOPE_GUARD_UNREGISTERED_DIRECTORY_NOT_EMPTY")
        except ProbeFailure:
            raise
        except OSError as exc:
            raise ProbeFailure("SCOPE_GUARD_DIRECTORY_INSPECTION_FAILED") from exc

    seed_path = directory / SYSTEMD_PROPERTY_SEED_FILE
    try:
        seed_path.lstat()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise ProbeFailure("SCOPE_GUARD_SEED_FILE_INSPECTION_FAILED") from exc
    else:
        raise ProbeFailure("SCOPE_GUARD_SEED_FILE_COLLISION")

    try:
        run_command(
            [
                systemctl,
                "--user",
                "set-property",
                "--runtime",
                unit,
                f"ManagedOOMPreference={oom}",
            ],
            timeout=10,
        )
    except ProbeFailure:
        capture_guard_directory_creations(chain, before, created_directories)
        try:
            seed_metadata = seed_path.lstat()
        except FileNotFoundError:
            pass
        except OSError as exc:
            raise ProbeFailure("SCOPE_GUARD_SEED_FILE_INSPECTION_FAILED") from exc
        else:
            if (
                stat.S_ISREG(seed_metadata.st_mode)
                and seed_metadata.st_uid == os.geteuid()
                and seed_metadata.st_nlink == 1
            ):
                created_files.append(
                    (seed_path, seed_metadata.st_dev, seed_metadata.st_ino)
                )
            else:
                raise ProbeFailure("SCOPE_GUARD_SEED_FILE_UNSAFE")
        raise

    capture_guard_directory_creations(chain, before, created_directories)
    try:
        seed_metadata = seed_path.lstat()
    except OSError as exc:
        raise ProbeFailure("SCOPE_GUARD_SEED_FILE_MISSING") from exc
    if (
        stat.S_ISLNK(seed_metadata.st_mode)
        or not stat.S_ISREG(seed_metadata.st_mode)
        or seed_metadata.st_uid != os.geteuid()
        or seed_metadata.st_nlink != 1
    ):
        raise ProbeFailure("SCOPE_GUARD_SEED_FILE_UNSAFE")
    created_files.append((seed_path, seed_metadata.st_dev, seed_metadata.st_ino))

    updated = query_unit(systemctl, unit)
    if (
        updated.get("Id") != unit
        or updated.get("ActiveState") != active_state
        or updated.get("Slice") != slice_name
        or updated.get("ManagedOOMPreference") != oom
    ):
        raise ProbeFailure("SCOPE_GUARD_REGISTRATION_CHANGED_PROPERTIES")
    if str(seed_path) not in _dropin_set(updated):
        raise ProbeFailure("SCOPE_GUARD_REGISTRATION_NOT_LOADED")
    return updated


def create_scope_preservation_guards(
    systemctl: str,
    snapshot: dict[str, tuple[str, str, str]],
    token: str,
    created_files: list[tuple[Path, int, int]],
    created_directories: list[tuple[Path, int, int]],
) -> int:
    """Pin non-default active app scopes with temporary exact-unit drop-ins."""
    if len(snapshot) > MAX_GUARDED_APP_SCOPES:
        raise ProbeFailure("EXISTING_APP_SCOPE_LIMIT_EXCEEDED")

    guard_count = 0
    for unit, expected in sorted(snapshot.items()):
        active_state, slice_name, oom = expected
        if active_state != "active":
            raise ProbeFailure("EXISTING_APP_SCOPE_STATE_UNAVAILABLE")
        if (slice_name, oom) == ("app-graphical.slice", "none"):
            continue
        if not APP_SCOPE_UNIT_PATTERN.fullmatch(unit):
            raise ProbeFailure("SCOPE_GUARD_UNIT_NAME_UNSAFE")
        if not SLICE_UNIT_PATTERN.fullmatch(slice_name):
            raise ProbeFailure("SCOPE_GUARD_SLICE_VALUE_UNSAFE")
        if oom not in VALID_OOM_PREFERENCES:
            raise ProbeFailure("SCOPE_GUARD_OOM_VALUE_UNSAFE")

        current = query_unit(systemctl, unit)
        if (
            current.get("Id") != unit
            or current.get("ActiveState") != active_state
            or current.get("Slice") != slice_name
            or current.get("ManagedOOMPreference") != oom
        ):
            raise ProbeFailure("EXISTING_APP_SCOPE_CHANGED_BEFORE_GUARD")

        directory = scope_guard_directory(unit, current)
        current = register_scope_guard_directory(
            systemctl,
            unit,
            expected,
            current,
            directory,
            created_files,
            created_directories,
        )
        ensure_scope_guard_directory(directory, created_directories)
        path = directory / f"{GUARD_FILE_PREFIX}{token}.conf"
        content = (
            "[Scope]\n"
            f"Slice={slice_name}\n"
            f"ManagedOOMPreference={oom}\n"
        )
        created_files.append((path, *create_exclusive_file(path, content)))
        guard_count += 1

    return guard_count


def empty_guard_diagnostics() -> dict[str, int]:
    return {key: 0 for key in GUARD_DIAGNOSTIC_KEYS}


def fragment_path_bucket(value: str | None) -> str:
    """Classify a systemd FragmentPath without retaining its value."""
    if value is None:
        return "UNAVAILABLE"
    if not value:
        return "EMPTY"
    candidate = Path(value)
    if not candidate.is_absolute():
        return "OTHER"

    try:
        candidate.relative_to(SYSTEMD_DIR)
        return "USER_CONFIG"
    except ValueError:
        pass

    runtime_raw = os.environ.get("XDG_RUNTIME_DIR")
    if runtime_raw:
        transient_root = Path(runtime_raw) / "systemd" / "transient"
        try:
            candidate.relative_to(transient_root)
            return "USER_TRANSIENT"
        except ValueError:
            pass

    return "OTHER"


def guard_file_identity_state(
    expected_path: Path,
    created_files: list[tuple[Path, int, int]] | None,
) -> str:
    """Check the exact temporary file against the device/inode we created."""
    if created_files is None:
        return "NOT_CHECKED"
    identity = next(
        ((device, inode) for path, device, inode in created_files if path == expected_path),
        None,
    )
    if identity is None:
        return "NOT_TRACKED"
    try:
        current = expected_path.lstat()
    except FileNotFoundError:
        return "MISSING"
    except OSError:
        return "MISMATCH"
    if (
        stat.S_ISLNK(current.st_mode)
        or not stat.S_ISREG(current.st_mode)
        or current.st_uid != os.geteuid()
        or current.st_nlink != 1
        or (current.st_dev, current.st_ino) != identity
    ):
        return "MISMATCH"
    return "MATCH"


def expected_guard_file_path(
    unit: str,
    token: str,
    created_files: list[tuple[Path, int, int]] | None,
) -> Path | None:
    filename = f"{GUARD_FILE_PREFIX}{token}.conf"
    if created_files is None:
        return SYSTEMD_DIR / f"{unit}.d" / filename
    matches = [
        path
        for path, _device, _inode in created_files
        if path.name == filename and path.parent.name == f"{unit}.d"
    ]
    return matches[0] if len(matches) == 1 else None


def preservation_guards_diagnostics(
    systemctl: str,
    snapshot: dict[str, tuple[str, str, str]],
    token: str,
    *,
    should_be_loaded: bool,
    created_files: list[tuple[Path, int, int]] | None = None,
) -> tuple[bool, dict[str, int], str]:
    """Verify guards and retain only aggregate failure dimensions.

    Unit names, paths, property values and command output remain in memory;
    the returned diagnostics contain fixed counters only.
    """
    diagnostics = empty_guard_diagnostics()
    for unit, expected in snapshot.items():
        active_state, slice_name, oom = expected
        if (slice_name, oom) == ("app-graphical.slice", "none"):
            continue
        try:
            properties = query_unit(systemctl, unit)
        except ProbeFailure:
            diagnostics["existing_app_scope_guard_queries_failed_total"] += 1
            continue

        diagnostics["existing_app_scope_guard_queries_passed_total"] += 1
        if properties.get("Id") != unit:
            diagnostics["existing_app_scope_guard_identity_mismatch_total"] += 1
        if properties.get("ActiveState") != active_state:
            diagnostics["existing_app_scope_guard_state_mismatch_total"] += 1
        if properties.get("Slice") != slice_name:
            diagnostics["existing_app_scope_guard_slice_mismatch_total"] += 1
        if properties.get("ManagedOOMPreference") != oom:
            diagnostics["existing_app_scope_guard_oom_mismatch_total"] += 1

        escaped_name = re.search(r"\\x[0-9A-Fa-f]{2}", unit) is not None
        if escaped_name:
            diagnostics["existing_app_scope_guard_unit_name_escaped_total"] += 1

        expected_path = expected_guard_file_path(unit, token, created_files)
        if expected_path is None:
            diagnostics["existing_app_scope_guard_file_identity_mismatch_total"] += 1
            expected_filename = f"{GUARD_FILE_PREFIX}{token}.conf"
        else:
            expected_filename = expected_path.name
            runtime_raw = os.environ.get("XDG_RUNTIME_DIR")
            transient_root = (
                Path(runtime_raw) / SYSTEMD_RUNTIME_DIR / SYSTEMD_TRANSIENT_DIR
                if runtime_raw else None
            )
            runtime_control_root = (
                Path(runtime_raw) / SYSTEMD_RUNTIME_DIR / SYSTEMD_RUNTIME_CONTROL_DIR
                if runtime_raw else None
            )
            if transient_root is not None and expected_path.parent.parent == transient_root:
                diagnostics["existing_app_scope_guard_transient_dropin_location_total"] += 1
            elif (
                runtime_control_root is not None
                and expected_path.parent.parent == runtime_control_root
            ):
                diagnostics[
                    "existing_app_scope_guard_user_runtime_control_dropin_location_total"
                ] += 1
            elif expected_path.parent.parent == SYSTEMD_DIR:
                diagnostics["existing_app_scope_guard_user_config_dropin_location_total"] += 1
            else:
                diagnostics["existing_app_scope_guard_unknown_dropin_location_total"] += 1
        if created_files is not None and expected_path is not None:
            file_state = guard_file_identity_state(expected_path, created_files)
            if file_state == "MATCH":
                diagnostics["existing_app_scope_guard_file_identity_match_total"] += 1
            elif file_state == "MISSING":
                diagnostics["existing_app_scope_guard_file_identity_missing_total"] += 1
            elif file_state in {"MISMATCH", "NOT_TRACKED"}:
                diagnostics["existing_app_scope_guard_file_identity_mismatch_total"] += 1

        if "DropInPaths" not in properties:
            diagnostics["existing_app_scope_guard_dropinpaths_unavailable_total"] += 1
            continue

        dropins = _dropin_set(properties)
        path_present = expected_path is not None and str(expected_path) in dropins
        filename_present = any(Path(item).name == expected_filename for item in dropins)
        if path_present:
            diagnostics["existing_app_scope_guard_dropinpaths_exact_path_present_total"] += 1
        else:
            diagnostics["existing_app_scope_guard_dropinpaths_exact_path_absent_total"] += 1
        if filename_present:
            diagnostics["existing_app_scope_guard_dropinpaths_filename_present_total"] += 1

        if should_be_loaded and not path_present:
            diagnostics[
                "existing_app_scope_guard_missing_unit_name_escaped_total"
                if escaped_name
                else "existing_app_scope_guard_missing_unit_name_plain_total"
            ] += 1

            fragment_bucket = fragment_path_bucket(properties.get("FragmentPath"))
            fragment_key = {
                "USER_CONFIG": "existing_app_scope_guard_missing_fragment_user_config_total",
                "USER_TRANSIENT": "existing_app_scope_guard_missing_fragment_user_transient_total",
                "EMPTY": "existing_app_scope_guard_missing_fragment_empty_total",
                "UNAVAILABLE": "existing_app_scope_guard_missing_fragment_unavailable_total",
                "OTHER": "existing_app_scope_guard_missing_fragment_other_total",
            }[fragment_bucket]
            diagnostics[fragment_key] += 1

            unit_file_state = properties.get("UnitFileState", "").casefold()
            if not unit_file_state:
                diagnostics["existing_app_scope_guard_missing_unit_file_state_unavailable_total"] += 1
            elif unit_file_state == "transient":
                diagnostics["existing_app_scope_guard_missing_unit_file_state_transient_total"] += 1
            else:
                diagnostics["existing_app_scope_guard_missing_unit_file_state_nontransient_total"] += 1

            need_reload = properties.get("NeedDaemonReload", "").casefold()
            if need_reload in {"yes", "true", "1"}:
                diagnostics["existing_app_scope_guard_missing_need_daemon_reload_yes_total"] += 1
            elif need_reload in {"no", "false", "0"}:
                diagnostics["existing_app_scope_guard_missing_need_daemon_reload_no_total"] += 1
            else:
                diagnostics["existing_app_scope_guard_missing_need_daemon_reload_unavailable_total"] += 1

            names = properties.get("Names", "").split()
            if not names:
                diagnostics["existing_app_scope_guard_missing_names_unavailable_total"] += 1
            elif len(names) > 1:
                diagnostics["existing_app_scope_guard_missing_unit_aliases_total"] += 1
            else:
                diagnostics["existing_app_scope_guard_missing_unit_single_name_total"] += 1

    property_mismatch = any(
        diagnostics[key]
        for key in (
            "existing_app_scope_guard_identity_mismatch_total",
            "existing_app_scope_guard_state_mismatch_total",
            "existing_app_scope_guard_slice_mismatch_total",
            "existing_app_scope_guard_oom_mismatch_total",
        )
    )
    if diagnostics["existing_app_scope_guard_queries_failed_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_QUERY_FAILED"
    elif property_mismatch:
        error_code = "EXISTING_APP_SCOPE_GUARD_PROPERTIES_MISMATCH"
    elif diagnostics["existing_app_scope_guard_dropinpaths_unavailable_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_DROPINPATHS_UNAVAILABLE"
    elif should_be_loaded and diagnostics["existing_app_scope_guard_file_identity_missing_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_FILE_MISSING"
    elif should_be_loaded and diagnostics["existing_app_scope_guard_file_identity_mismatch_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_FILE_IDENTITY_MISMATCH"
    elif should_be_loaded and diagnostics["existing_app_scope_guard_dropinpaths_filename_present_total"] > diagnostics["existing_app_scope_guard_dropinpaths_exact_path_present_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_PATH_REPRESENTATION_MISMATCH"
    elif should_be_loaded and diagnostics["existing_app_scope_guard_dropinpaths_exact_path_absent_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_DROPIN_PATH_MISSING"
    elif not should_be_loaded and diagnostics["existing_app_scope_guard_dropinpaths_filename_present_total"]:
        error_code = "EXISTING_APP_SCOPE_GUARD_STILL_LOADED"
    else:
        error_code = "NONE"
    return error_code == "NONE", diagnostics, error_code

def preservation_guards_match(
    systemctl: str,
    snapshot: dict[str, tuple[str, str, str]],
    token: str,
    *,
    should_be_loaded: bool,
    created_files: list[tuple[Path, int, int]] | None = None,
) -> bool:
    matches, _diagnostics, _error_code = preservation_guards_diagnostics(
        systemctl, snapshot, token, should_be_loaded=should_be_loaded,
        created_files=created_files,
    )
    return matches

def snapshot_unchanged(
    systemctl: str,
    expected: dict[str, tuple[str, str, str]],
    excluded_units: set[str],
) -> bool:
    try:
        actual = capture_active_app_scope_state(systemctl, excluded_units)
    except ProbeFailure:
        return False
    return actual == expected


def wait_for_scope(
    systemctl: str, unit: str, process: subprocess.Popen[Any]
) -> dict[str, str]:
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise ProbeFailure("SCOPE_COMMAND_EXITED_EARLY")
        properties = query_unit(systemctl, unit)
        if (
            properties.get("Id") == unit
            and properties.get("LoadState") == "loaded"
            and properties.get("ActiveState") == "active"
        ):
            return properties
        time.sleep(0.1)
    raise ProbeFailure("SCOPE_START_TIMEOUT")


def scope_start_arguments(
    systemd_run: str,
    sleep_binary: str,
    unit: str,
    *,
    extra_args: tuple[str, ...] = (),
) -> list[str]:
    """Build the exact argv for a temporary scope without shell escaping."""
    return [
        systemd_run,
        "--user",
        "--scope",
        "--quiet",
        f"--unit={unit}",
        *extra_args,
        sleep_binary,
        SCOPE_SECONDS,
    ]


def start_scope(
    systemd_run: str,
    systemctl: str,
    sleep_binary: str,
    unit: str,
    processes: dict[str, subprocess.Popen[Any]],
    *,
    extra_args: tuple[str, ...] = (),
) -> dict[str, str]:
    try:
        process = subprocess.Popen(
            scope_start_arguments(
                systemd_run, sleep_binary, unit, extra_args=extra_args
            ),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=command_environment(),
            start_new_session=True,
            close_fds=True,
        )
    except OSError as exc:
        raise ProbeFailure("SCOPE_COMMAND_START_FAILED") from exc
    processes[unit] = process
    return wait_for_scope(systemctl, unit, process)


def unit_is_inactive(systemctl: str, unit: str) -> bool:
    try:
        properties = query_unit(systemctl, unit)
    except ProbeFailure:
        return False
    return (
        not properties.get("Id")
        or properties.get("LoadState") == "not-found"
        or properties.get("ActiveState") in {"inactive", "failed"}
    )


def stop_scope(
    systemctl: str, unit: str, process: subprocess.Popen[Any]
) -> bool:
    try:
        run_command(
            [systemctl, "--user", "stop", unit],
            timeout=10,
            allow_failure=True,
        )
    except ProbeFailure:
        return False
    deadline = time.monotonic() + 8.0
    while time.monotonic() < deadline:
        if unit_is_inactive(systemctl, unit):
            break
        time.sleep(0.1)
    if not unit_is_inactive(systemctl, unit):
        return False
    try:
        process.wait(timeout=4.0)
    except subprocess.TimeoutExpired:
        return False
    return process.returncode is not None



def resolve_required_commands() -> dict[str, str]:
    commands: dict[str, str] = {}
    for name in ("systemctl", "systemd-run", "systemd-analyze", "sleep"):
        path = shutil.which(name)
        if not path:
            code = name.upper().replace("-", "_") + "_NOT_FOUND"
            raise ProbeFailure(code)
        commands[name] = path
    return commands


def systemd_major_version(output: str) -> int | None:
    match = re.match(r"^systemd\s+(\d+)\b", output)
    return int(match.group(1)) if match is not None else None


def systemd_cli_version_supported(major: int | None) -> bool:
    return major is not None and major >= MINIMUM_SYSTEMD_CLI_MAJOR


def preflight() -> tuple[
    str, str, str, str, dict[str, tuple[str, str, str]], int,
    GenericScopeDirectorySnapshot,
]:
    if os.geteuid() == 0:
        raise ProbeFailure("ROOT_EXECUTION_REFUSED")
    if any(character.isspace() for character in str(SYSTEMD_DIR)):
        raise ProbeFailure("SYSTEMD_PATH_CONTAINS_WHITESPACE")
    for path in (
        HOME,
        HOME / ".config",
        HOME / ".config" / "systemd",
        SYSTEMD_DIR,
        REPORT_DIR,
    ):
        require_real_directory(path)
    ensure_user_runtime_directory()

    commands = resolve_required_commands()
    systemctl = commands["systemctl"]
    systemd_run = commands["systemd-run"]
    systemd_analyze = commands["systemd-analyze"]
    sleep_binary = commands["sleep"]

    # systemctl --version reports the installed client/toolchain version.
    # This is a minimum compatibility preflight only; the temporary scope
    # checks below verify behavior in the connected user manager itself.
    _, version_output = run_command([systemctl, "--version"])
    detected_cli_major = systemd_major_version(version_output)
    if detected_cli_major is None:
        raise ProbeFailure("SYSTEMD_CLI_VERSION_UNDETECTED")
    if not systemd_cli_version_supported(detected_cli_major):
        raise ProbeFailure(
            "SYSTEMD_CLI_VERSION_UNSUPPORTED",
            systemd_cli_major=detected_cli_major,
        )

    try:
        run_command([systemctl, "--user", "show-environment"], timeout=8)
        _, paths_output = run_command([systemd_analyze, "--user", "unit-paths"], timeout=8)
        if not user_unit_path_present(paths_output, SYSTEMD_DIR):
            raise ProbeFailure("USER_UNIT_PATH_NOT_ACTIVE")

        for slice_unit in ("app.slice", "app-graphical.slice", "app-interactive.slice"):
            properties = query_unit(systemctl, slice_unit)
            if properties.get("Id") != slice_unit or properties.get("LoadState") != "loaded":
                raise ProbeFailure("TARGET_SLICE_UNAVAILABLE")

        token = secrets.token_hex(6)
        units = (
            f"app-scopeprobe-generic-{token}.scope",
            f"app-scopeprobe-interactive-{token}.scope",
            f"scopeprobe-control-{token}.scope",
            f"app-scopeprobe-escaped\\x2d{token}.scope",
        )
        for unit in units:
            properties = query_unit(systemctl, unit)
            if properties.get("Id") == unit and properties.get("LoadState") != "not-found":
                raise ProbeFailure("PROBE_UNIT_NAME_COLLISION")

        generic_directory_snapshot = inspect_generic_scope_directory()
        directories = [
            SYSTEMD_DIR / "app-scopeprobe-.scope.d",
            SYSTEMD_DIR / "app-scopeprobe-generic-.scope.d",
            OVERRIDE_DIR,
            *(SYSTEMD_DIR / f"{unit}.d" for unit in units),
        ]
        runtime_raw = os.environ.get("XDG_RUNTIME_DIR")
        if runtime_raw:
            runtime_systemd = Path(runtime_raw) / SYSTEMD_RUNTIME_DIR
            for unit in units:
                directories.extend(
                    (
                        runtime_systemd / SYSTEMD_TRANSIENT_DIR / f"{unit}.d",
                        runtime_systemd / SYSTEMD_RUNTIME_CONTROL_DIR / f"{unit}.d",
                    )
                )
        for directory in directories:
            directory_state(directory)

        existing = capture_active_app_scope_state(systemctl, set(units))
        return (
            systemctl, systemd_run, sleep_binary, token, existing,
            detected_cli_major, generic_directory_snapshot,
        )
    except ProbeFailure as exc:
        if exc.systemd_cli_major is None:
            exc.systemd_cli_major = detected_cli_major
        raise


def ensure_probe_directory(
    path: Path, created_directories: list[tuple[Path, int, int]]
) -> None:
    state = (
        inspect_generic_scope_directory().directory_state
        if path == GENERIC_DIR
        else directory_state(path)
    )
    if state == "ABSENT":
        try:
            path.mkdir(mode=0o755)
            current = path.lstat()
        except OSError as exc:
            raise ProbeFailure("PROBE_DIRECTORY_CREATE_FAILED") from exc
        if stat.S_ISLNK(current.st_mode) or not stat.S_ISDIR(current.st_mode):
            raise ProbeFailure("PROBE_DIRECTORY_IDENTITY_INVALID")
        created_directories.append((path, current.st_dev, current.st_ino))


def write_sanitized_report(
    statuses: dict[str, str],
    error_code: str,
    result: str,
    systemd_cli_major: int | None,
    guard_count: int = 0,
    guard_diagnostics: dict[str, int] | None = None,
) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    name = f"028_validar_dropin_generico_app_scope_{stamp}.txt"
    path = REPORT_DIR / name
    lines = [
        "VALIDACAO TEMPORARIA — DROP-IN GENERICO DE SCOPES APP",
        f"coletado_utc: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"systemd_cli_major_minimum: {MINIMUM_SYSTEMD_CLI_MAJOR}",
        "systemd_cli_major_detected: "
        + (str(systemd_cli_major) if systemd_cli_major is not None else "UNKNOWN"),
    ]
    lines.extend(f"{key}={value}" for key, value in statuses.items())
    counters = empty_guard_diagnostics() if guard_diagnostics is None else guard_diagnostics
    lines.extend(
        [
            *(f"{key}: {counters.get(key, 0)}" for key in GUARD_DIAGNOSTIC_KEYS),
            f"existing_app_scope_guard_count: {guard_count}",
            f"error_code={error_code}",
            f"RESULTADO_GLOBAL={result}",
            "unit_names_written: NO",
            "process_ids_or_paths_written: NO",
            "command_output_written: NO",
            "environment_or_credentials_written: NO",
            "catalogue_or_persistent_policy_written: NO",
        ]
    )
    payload = ("\n".join(lines) + "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        raise ProbeFailure("SANITIZED_REPORT_WRITE_FAILED") from exc
    return name


def main() -> int:
    statuses = {
        "preflight": "NOT_RUN",
        "existing_app_scopes_snapshot": "NOT_RUN",
        "existing_app_scopes_protected": "NOT_RUN",
        "existing_app_scope_guards_loaded": "NOT_RUN",
        "existing_app_scope_guards_removed": "NOT_RUN",
        "existing_app_scopes_preserved_after_reload": "NOT_RUN",
        "managed_oomd_dropin_preflight": "NOT_RUN",
        "managed_oomd_dropin_preserved_after_reload": "NOT_RUN",
        "managed_oomd_dropin_preserved_after_cleanup": "NOT_RUN",
        "generic_scope_active": "NOT_RUN",
        "generic_dropin_loaded": "NOT_RUN",
        "generic_slice_graphical": "NOT_RUN",
        "generic_oom_none": "NOT_RUN",
        "override_scope_active": "NOT_RUN",
        "override_generic_dropin_loaded": "NOT_RUN",
        "override_specific_dropin_loaded": "NOT_RUN",
        "override_slice_interactive": "NOT_RUN",
        "override_oom_avoid": "NOT_RUN",
        "non_app_scope_active": "NOT_RUN",
        "non_app_excludes_generic_dropin": "NOT_RUN",
        "non_app_excludes_override_dropin": "NOT_RUN",
        "escaped_scope_active": "NOT_RUN",
        "escaped_generic_dropin_loaded": "NOT_RUN",
        "escaped_specific_dropin_loaded": "NOT_RUN",
        "escaped_slice_preserved": "NOT_RUN",
        "escaped_oom_preserved": "NOT_RUN",
        "probe_scopes_stopped": "NOT_REQUIRED",
        "temporary_dropins_removed": "NOT_REQUIRED",
        "probe_directories_removed": "NOT_REQUIRED",
        "daemon_reload_after_cleanup": "NOT_REQUIRED",
        "existing_app_scopes_preserved_after_cleanup": "NOT_RUN",
    }
    created_files: list[tuple[Path, int, int]] = []
    created_directories: list[tuple[Path, int, int]] = []
    processes: dict[str, subprocess.Popen[Any]] = {}
    units: tuple[str, ...] = ()
    systemctl = ""
    error_code = "NONE"
    existing_snapshot: dict[str, tuple[str, str, str]] = {}
    escaped_snapshot: dict[str, tuple[str, str, str]] = {}
    systemd_cli_major: int | None = None
    managed_oomd_snapshot: GenericScopeDirectorySnapshot | None = None
    guard_count = 0
    guard_diagnostics = empty_guard_diagnostics()

    try:
        try:
            (
                systemctl,
                systemd_run,
                sleep_binary,
                token,
                existing_snapshot,
                systemd_cli_major,
                managed_oomd_snapshot,
            ) = preflight()
        except ProbeFailure as exc:
            statuses["preflight"] = "BLOCKED"
            systemd_cli_major = exc.systemd_cli_major
            raise
        units = (
            f"app-scopeprobe-generic-{token}.scope",
            f"app-scopeprobe-interactive-{token}.scope",
            f"scopeprobe-control-{token}.scope",
            f"app-scopeprobe-escaped\\x2d{token}.scope",
        )
        statuses["preflight"] = "PASS"
        statuses["existing_app_scopes_snapshot"] = "PASS"
        statuses["managed_oomd_dropin_preflight"] = "PASS"

        print("A prova criará drop-ins temporários, executará quatro scopes sleep de curta duração e fará daemon-reload.")
        print("Scopes app-* ativos fora do padrão receberão guards temporários na unidade exata.")
        print("Um scope de controle com nome escapado valida a descoberta genérica e específica.")
        print("Os guards preservam Slice e ManagedOOMPreference atuais; nenhum aplicativo será encerrado.")
        print("Não abra nem feche aplicativos durante o teste.")

        guard_count = create_scope_preservation_guards(
            systemctl, existing_snapshot, token, created_files, created_directories
        )
        statuses["existing_app_scopes_protected"] = "PASS"
        print(
            f"Scopes app-* ativos: {len(existing_snapshot)}; "
            f"guards temporários exatos: {guard_count}."
        )

        escaped_properties = start_scope(
            systemd_run,
            systemctl,
            sleep_binary,
            units[3],
            processes,
            extra_args=(
                "--slice=app.slice",
                "--property=ManagedOOMPreference=avoid",
            ),
        )
        statuses["escaped_scope_active"] = (
            "PASS" if escaped_properties.get("ActiveState") == "active" else "FAIL"
        )
        if statuses["escaped_scope_active"] != "PASS":
            raise ProbeFailure("ESCAPED_SCOPE_NOT_ACTIVE")
        if escaped_properties.get("Slice") != "app.slice":
            statuses["escaped_slice_preserved"] = "FAIL"
            raise ProbeFailure("ESCAPED_SCOPE_BASELINE_SLICE_MISMATCH")
        if escaped_properties.get("ManagedOOMPreference") != "avoid":
            statuses["escaped_oom_preserved"] = "FAIL"
            raise ProbeFailure("ESCAPED_SCOPE_BASELINE_OOM_MISMATCH")

        escaped_snapshot = {units[3]: ("active", "app.slice", "avoid")}
        escaped_guard_count = create_scope_preservation_guards(
            systemctl, escaped_snapshot, token, created_files, created_directories
        )
        if escaped_guard_count != 1:
            raise ProbeFailure("ESCAPED_SCOPE_GUARD_NOT_CREATED")

        ensure_probe_directory(GENERIC_DIR, created_directories)
        ensure_probe_directory(OVERRIDE_DIR, created_directories)
        generic_path = GENERIC_DIR / GENERIC_FILE
        override_path = OVERRIDE_DIR / OVERRIDE_FILE

        created_files.append(
            (generic_path, *create_exclusive_file(
                generic_path,
                "[Scope]\nSlice=app-graphical.slice\nManagedOOMPreference=none\n",
            ))
        )
        created_files.append(
            (override_path, *create_exclusive_file(
                override_path,
                "[Scope]\nSlice=app-interactive.slice\nManagedOOMPreference=avoid\n",
            ))
        )
        if managed_oomd_snapshot is None or not generic_scope_snapshot_matches(
            managed_oomd_snapshot, allow_probe_dropin=True
        ):
            raise ProbeFailure("MANAGED_OOMD_DROPIN_CHANGED_BEFORE_RELOAD")
        if not snapshot_unchanged(systemctl, existing_snapshot, set(units)):
            statuses["existing_app_scopes_preserved_after_reload"] = "FAIL"
            raise ProbeFailure("EXISTING_APP_SCOPE_SNAPSHOT_CHANGED_BEFORE_RELOAD")
        run_command([systemctl, "--user", "daemon-reload"], timeout=12)
        if not generic_scope_snapshot_matches(
            managed_oomd_snapshot, allow_probe_dropin=True
        ):
            statuses["managed_oomd_dropin_preserved_after_reload"] = "FAIL"
            raise ProbeFailure("MANAGED_OOMD_DROPIN_CHANGED_AFTER_RELOAD")
        statuses["managed_oomd_dropin_preserved_after_reload"] = "PASS"

        escaped_error_code = "NONE"
        try:
            escaped_current = query_unit(systemctl, units[3])
            escaped_path = expected_guard_file_path(units[3], token, created_files)
            escaped_file_matches = (
                escaped_path is not None
                and guard_file_identity_state(escaped_path, created_files) == "MATCH"
            )
            escaped_dropins = _dropin_set(escaped_current)
            escaped_generic_loaded = str(generic_path) in escaped_dropins
            escaped_specific_loaded = (
                escaped_path is not None and str(escaped_path) in escaped_dropins
            )
            statuses["escaped_scope_active"] = (
                "PASS"
                if escaped_current.get("Id") == units[3]
                and escaped_current.get("ActiveState") == "active"
                else "FAIL"
            )
            statuses["escaped_generic_dropin_loaded"] = (
                "PASS" if escaped_generic_loaded else "FAIL"
            )
            statuses["escaped_specific_dropin_loaded"] = (
                "PASS" if escaped_file_matches and escaped_specific_loaded else "FAIL"
            )
            statuses["escaped_slice_preserved"] = (
                "PASS" if escaped_current.get("Slice") == "app.slice" else "FAIL"
            )
            statuses["escaped_oom_preserved"] = (
                "PASS"
                if escaped_current.get("ManagedOOMPreference") == "avoid"
                else "FAIL"
            )
            if statuses["escaped_generic_dropin_loaded"] != "PASS":
                escaped_error_code = "ESCAPED_SCOPE_GENERIC_DROPIN_MISSING"
            elif statuses["escaped_specific_dropin_loaded"] != "PASS":
                escaped_error_code = "ESCAPED_SCOPE_GUARD_DROPIN_PATH_MISSING"
            elif any(statuses[key] != "PASS" for key in ESCAPED_KEYS):
                escaped_error_code = "ESCAPED_SCOPE_PROPERTIES_CHANGED"
        except ProbeFailure:
            for key in ESCAPED_KEYS:
                statuses[key] = "FAIL"
            escaped_error_code = "ESCAPED_SCOPE_QUERY_FAILED"

        guards_match, guard_diagnostics, guard_error_code = preservation_guards_diagnostics(
            systemctl, existing_snapshot, token, should_be_loaded=True,
            created_files=created_files,
        )
        statuses["existing_app_scope_guards_loaded"] = (
            "PASS" if guards_match else "FAIL"
        )
        if escaped_error_code != "NONE":
            raise ProbeFailure(escaped_error_code)
        if not guards_match:
            raise ProbeFailure(guard_error_code)
        if not snapshot_unchanged(systemctl, existing_snapshot, set(units)):
            statuses["existing_app_scopes_preserved_after_reload"] = "FAIL"
            raise ProbeFailure("EXISTING_APP_SCOPE_PROPERTIES_CHANGED")
        statuses["existing_app_scopes_preserved_after_reload"] = "PASS"

        try:
            properties = start_scope(systemd_run, systemctl, sleep_binary, units[0], processes)
            statuses.update(evaluate_generic_scope(properties, str(generic_path)))
        except ProbeFailure as exc:
            error_code = error_code if error_code != "NONE" else exc.code
            for key in GENERIC_KEYS:
                statuses[key] = "FAIL"

        try:
            properties = start_scope(systemd_run, systemctl, sleep_binary, units[1], processes)
            statuses.update(
                evaluate_override_scope(properties, str(generic_path), str(override_path))
            )
        except ProbeFailure as exc:
            error_code = error_code if error_code != "NONE" else exc.code
            for key in OVERRIDE_KEYS:
                statuses[key] = "FAIL"

        try:
            properties = start_scope(systemd_run, systemctl, sleep_binary, units[2], processes)
            statuses.update(
                evaluate_negative_control(properties, str(generic_path), str(override_path))
            )
        except ProbeFailure as exc:
            error_code = error_code if error_code != "NONE" else exc.code
            for key in NEGATIVE_KEYS:
                statuses[key] = "FAIL"

    except ProbeFailure as exc:
        if error_code == "NONE":
            error_code = exc.code
    except KeyboardInterrupt:
        error_code = "INTERRUPTED"
    finally:
        cleanup_units_passed = True
        if processes:
            for unit, process in reversed(list(processes.items())):
                if not stop_scope(systemctl, unit, process):
                    cleanup_units_passed = False
            statuses["probe_scopes_stopped"] = (
                "PASS" if cleanup_units_passed else "FAIL"
            )
        else:
            statuses["probe_scopes_stopped"] = "NOT_REQUIRED"

        files_removed = True
        directories_removed = True
        reload_status = "NOT_REQUIRED"
        if cleanup_units_passed:
            for path, device, inode in reversed(created_files):
                if not remove_file_if_identity(path, device, inode):
                    files_removed = False
            if files_removed:
                for path, device, inode in reversed(created_directories):
                    if not remove_directory_if_identity(path, device, inode):
                        directories_removed = False
            elif created_directories:
                directories_removed = False
        else:
            files_removed = not bool(created_files)
            directories_removed = not bool(created_directories)

        statuses["temporary_dropins_removed"] = (
            ("PASS" if files_removed else "FAIL") if created_files else "NOT_REQUIRED"
        )
        statuses["probe_directories_removed"] = (
            ("PASS" if directories_removed else "FAIL")
            if created_directories else "NOT_REQUIRED"
        )

        if (created_files or created_directories) and cleanup_units_passed and files_removed:
            try:
                run_command([systemctl, "--user", "daemon-reload"], timeout=12)
                reload_status = "PASS"
            except ProbeFailure:
                reload_status = "FAIL"
        elif (created_files or created_directories) and not cleanup_units_passed:
            reload_status = "NOT_RUN"
        statuses["daemon_reload_after_cleanup"] = reload_status
        if reload_status == "PASS":
            guards_removed = preservation_guards_match(
                systemctl, existing_snapshot, token, should_be_loaded=False,
                created_files=created_files,
            )
            statuses["existing_app_scope_guards_removed"] = (
                "PASS" if guards_removed else "FAIL"
            )
            if not guards_removed and error_code == "NONE":
                error_code = "EXISTING_APP_SCOPE_GUARD_REMAINS_LOADED"
        elif guard_count:
            statuses["existing_app_scope_guards_removed"] = "NOT_VERIFIED"
        else:
            statuses["existing_app_scope_guards_removed"] = "PASS"

        if managed_oomd_snapshot is not None:
            statuses["managed_oomd_dropin_preserved_after_cleanup"] = (
                "PASS"
                if generic_scope_snapshot_matches(
                    managed_oomd_snapshot, allow_probe_dropin=False
                )
                else "FAIL"
            )
            if statuses["managed_oomd_dropin_preserved_after_cleanup"] == "FAIL":
                if error_code == "NONE":
                    error_code = "MANAGED_OOMD_DROPIN_CHANGED_DURING_CLEANUP"
        else:
            statuses["managed_oomd_dropin_preserved_after_cleanup"] = "NOT_REQUIRED"

        if systemctl and statuses["existing_app_scopes_snapshot"] == "PASS":
            if reload_status in {"PASS", "NOT_REQUIRED"}:
                preserved = snapshot_unchanged(systemctl, existing_snapshot, set(units))
                statuses["existing_app_scopes_preserved_after_cleanup"] = (
                    "PASS" if preserved else "FAIL"
                )
            else:
                statuses["existing_app_scopes_preserved_after_cleanup"] = "NOT_VERIFIED"

    required_keys = (
        "existing_app_scopes_snapshot",
        "existing_app_scopes_protected",
        "existing_app_scope_guards_loaded",
        "existing_app_scope_guards_removed",
        "existing_app_scopes_preserved_after_reload",
        "managed_oomd_dropin_preflight",
        "managed_oomd_dropin_preserved_after_reload",
        "managed_oomd_dropin_preserved_after_cleanup",
    ) + GENERIC_KEYS + OVERRIDE_KEYS + NEGATIVE_KEYS + ESCAPED_KEYS
    checks_passed = all(statuses[key] == "PASS" for key in required_keys)
    cleanup_passed = all(
        statuses[key] in {"PASS", "NOT_REQUIRED"}
        for key in (
            "probe_scopes_stopped",
            "temporary_dropins_removed",
            "probe_directories_removed",
            "existing_app_scopes_preserved_after_cleanup",
            "managed_oomd_dropin_preserved_after_cleanup",
        )
    ) and statuses["daemon_reload_after_cleanup"] in {"PASS", "NOT_REQUIRED"}

    if statuses["preflight"] != "PASS":
        result = "BLOCKED"
    elif checks_passed and cleanup_passed and error_code == "NONE":
        result = "PASS"
    else:
        result = "FAIL"

    try:
        report_name = write_sanitized_report(
            statuses,
            error_code,
            result,
            systemd_cli_major,
            guard_count,
            guard_diagnostics,
        )
    except ProbeFailure:
        report_name = "NOT_WRITTEN"
        if result == "PASS":
            result = "FAIL"

    print("Prova temporária de app-.scope — systemd CLI >=248")
    detected_label = (
        str(systemd_cli_major) if systemd_cli_major is not None else "desconhecida"
    )
    print(
        f"Versão do cliente systemd detectada: {detected_label} "
        f"(mínimo compatível: {MINIMUM_SYSTEMD_CLI_MAJOR})"
    )
    print(f"Motivo/estado: {error_code}")
    print(f"Regra genérica graphical: {statuses['generic_dropin_loaded']}")
    print(f"Slice graphical / OOM none: {statuses['generic_slice_graphical']} / {statuses['generic_oom_none']}")
    print(f"Override interactive: {statuses['override_slice_interactive']} / {statuses['override_oom_avoid']}")
    print(f"Controle fora de app-: {statuses['non_app_excludes_generic_dropin']}")
    print(f"Preservação dos scopes existentes: {statuses['existing_app_scopes_preserved_after_cleanup']}")
    print(f"Limpeza: scopes={statuses['probe_scopes_stopped']}, drop-ins={statuses['temporary_dropins_removed']}, reload={statuses['daemon_reload_after_cleanup']}")
    print(f"RESULTADO_GLOBAL: {result}")
    print(f"Relatório sanitizado: {report_name}")
    return 0 if result == "PASS" else (2 if result == "BLOCKED" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
