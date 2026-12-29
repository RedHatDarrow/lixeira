#!/usr/bin/env python3
"""Validate generic app-.scope drop-ins using three temporary user scopes.

This is a guarded temporary host mutation, not a read-only collector. It creates
two short-lived drop-ins, runs only its own sleep scopes, checks effective
systemd properties, and removes only objects whose identities still match.
"""
from __future__ import annotations

import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).absolute().parents[2]
REPORT_DIR = PROJECT_ROOT / "log" / "info"
HOME = Path(os.environ.get("HOME", str(Path.home()))).expanduser()
SYSTEMD_DIR = HOME / ".config" / "systemd" / "user"
GENERIC_DIR = SYSTEMD_DIR / "app-.scope.d"
OVERRIDE_DIR = SYSTEMD_DIR / "app-scopeprobe-interactive-.scope.d"
GENERIC_FILE = "10-cachyos-app-defaults.conf"
OVERRIDE_FILE = "90-cachyos-app-policy.conf"
MINIMUM_SYSTEMD_CLI_MAJOR = 248
SCOPE_SECONDS = "45"
PROPERTY_LIST = "Id,LoadState,ActiveState,Slice,ManagedOOMPreference,DropInPaths"
CONFIRMATION = "TESTAR SCOPES APP"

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
    return set(properties.get("DropInPaths", "").split())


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


def has_specific_scope_dropin(properties: dict[str, str]) -> bool:
    for raw_path in properties.get("DropInPaths", "").split():
        parent = Path(raw_path).parent.name
        if (
            parent.startswith("app-")
            and parent.endswith(".scope.d")
            and parent != "app-.scope.d"
        ):
            return True
    return False


def capture_active_app_scope_state(
    systemctl: str, excluded_units: set[str] | None = None
) -> dict[str, tuple[str, str, str]]:
    excluded = excluded_units or set()
    _, output = run_command(
        [
            systemctl,
            "--user",
            "list-units",
            "--type=scope",
            "--state=active",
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
        properties = query_unit(systemctl, unit)
        if properties.get("ActiveState") != "active":
            continue
        slice_name = properties.get("Slice", "")
        oom = properties.get("ManagedOOMPreference", "")
        if not slice_name or not oom:
            raise ProbeFailure("EXISTING_APP_SCOPE_PROPERTIES_UNAVAILABLE")
        if (slice_name, oom) != ("app-graphical.slice", "none"):
            if not has_specific_scope_dropin(properties):
                raise ProbeFailure("EXISTING_APP_SCOPE_WOULD_CHANGE")
        snapshot[unit] = (properties.get("ActiveState", ""), slice_name, oom)
    return snapshot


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


def start_scope(
    systemd_run: str,
    systemctl: str,
    sleep_binary: str,
    unit: str,
    processes: dict[str, subprocess.Popen[Any]],
) -> dict[str, str]:
    try:
        process = subprocess.Popen(
            [
                systemd_run,
                "--user",
                "--scope",
                "--quiet",
                f"--unit={unit}",
                sleep_binary,
                SCOPE_SECONDS,
            ],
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


def open_controlling_tty() -> TextIO:
    flags = os.O_RDWR | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open("/dev/tty", flags)
    except OSError as exc:
        raise ProbeFailure("CONTROLLING_TTY_REQUIRED") from exc

    try:
        if not os.isatty(fd):
            raise ProbeFailure("CONTROLLING_TTY_REQUIRED")
        return os.fdopen(fd, "r+", encoding="utf-8", errors="replace", buffering=1)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def require_interactive_tty(stdout_is_tty: bool | None = None) -> None:
    stdout_ready = sys.stdout.isatty() if stdout_is_tty is None else stdout_is_tty
    if not stdout_ready:
        raise ProbeFailure("INTERACTIVE_STDOUT_REQUIRED")
    with open_controlling_tty():
        pass


def read_confirmation(prompt: str) -> str:
    try:
        with open_controlling_tty() as terminal:
            terminal.write(prompt)
            terminal.flush()
            answer = terminal.readline()
    except ProbeFailure:
        raise
    except OSError as exc:
        raise ProbeFailure("CONTROLLING_TTY_IO_FAILED") from exc
    if not answer:
        raise ProbeFailure("CONFIRMATION_INPUT_UNAVAILABLE")
    return answer.strip()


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
    str, str, str, str, dict[str, tuple[str, str, str]], int
]:
    if os.geteuid() == 0:
        raise ProbeFailure("ROOT_EXECUTION_REFUSED")
    require_interactive_tty()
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

    run_command([systemctl, "--user", "show-environment"], timeout=8)
    _, paths_output = run_command([systemd_analyze, "--user", "unit-paths"], timeout=8)
    if not user_unit_path_present(paths_output, SYSTEMD_DIR):
        raise ProbeFailure("USER_UNIT_PATH_NOT_ACTIVE")

    for slice_unit in ("app-graphical.slice", "app-interactive.slice"):
        properties = query_unit(systemctl, slice_unit)
        if properties.get("Id") != slice_unit or properties.get("LoadState") != "loaded":
            raise ProbeFailure("TARGET_SLICE_UNAVAILABLE")

    token = secrets.token_hex(6)
    units = (
        f"app-scopeprobe-generic-{token}.scope",
        f"app-scopeprobe-interactive-{token}.scope",
        f"scopeprobe-control-{token}.scope",
    )
    for unit in units:
        properties = query_unit(systemctl, unit)
        if properties.get("Id") == unit and properties.get("LoadState") != "not-found":
            raise ProbeFailure("PROBE_UNIT_NAME_COLLISION")

    directories = (
        GENERIC_DIR,
        SYSTEMD_DIR / "app-scopeprobe-.scope.d",
        SYSTEMD_DIR / "app-scopeprobe-generic-.scope.d",
        OVERRIDE_DIR,
        *(SYSTEMD_DIR / f"{unit}.d" for unit in units),
    )
    for directory in directories:
        directory_state(directory)

    existing = capture_active_app_scope_state(systemctl, set(units))
    return systemctl, systemd_run, sleep_binary, token, existing, detected_cli_major


def ensure_probe_directory(
    path: Path, created_directories: list[tuple[Path, int, int]]
) -> None:
    state = directory_state(path)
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
    lines.extend(
        [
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
        "existing_app_scopes_preserved_after_reload": "NOT_RUN",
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
    systemd_cli_major: int | None = None

    try:
        try:
            (
                systemctl,
                systemd_run,
                sleep_binary,
                token,
                existing_snapshot,
                systemd_cli_major,
            ) = preflight()
        except ProbeFailure as exc:
            statuses["preflight"] = "BLOCKED"
            systemd_cli_major = exc.systemd_cli_major
            raise
        units = (
            f"app-scopeprobe-generic-{token}.scope",
            f"app-scopeprobe-interactive-{token}.scope",
            f"scopeprobe-control-{token}.scope",
        )
        statuses["preflight"] = "PASS"
        statuses["existing_app_scopes_snapshot"] = "PASS"

        print("A prova criará dois drop-ins temporários no user manager, executará três scopes sleep de curta duração e fará daemon-reload.")
        print("Scopes app-* já ativos serão preservados; se não houver garantia, a prova será bloqueada.")
        print("Não abra nem feche aplicativos durante o teste.")
        answer = read_confirmation(
            f"Para autorizar esta prova temporária, digite {CONFIRMATION}: "
        )
        if answer != CONFIRMATION:
            raise ProbeFailure("OPERATION_NOT_CONFIRMED")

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
        run_command([systemctl, "--user", "daemon-reload"], timeout=12)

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
        if created_files and cleanup_units_passed:
            for path, device, inode in reversed(created_files):
                if not remove_file_if_identity(path, device, inode):
                    files_removed = False
            if files_removed:
                for path, device, inode in reversed(created_directories):
                    if not remove_directory_if_identity(path, device, inode):
                        directories_removed = False
            elif created_directories:
                directories_removed = False
        elif created_files and not cleanup_units_passed:
            files_removed = False
            directories_removed = not bool(created_directories)

        statuses["temporary_dropins_removed"] = (
            ("PASS" if files_removed else "FAIL") if created_files else "NOT_REQUIRED"
        )
        statuses["probe_directories_removed"] = (
            ("PASS" if directories_removed else "FAIL")
            if created_directories else "NOT_REQUIRED"
        )

        if created_files and cleanup_units_passed and files_removed:
            try:
                run_command([systemctl, "--user", "daemon-reload"], timeout=12)
                reload_status = "PASS"
            except ProbeFailure:
                reload_status = "FAIL"
        elif created_files and not cleanup_units_passed:
            reload_status = "NOT_RUN"
        statuses["daemon_reload_after_cleanup"] = reload_status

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
        "existing_app_scopes_preserved_after_reload",
    ) + GENERIC_KEYS + OVERRIDE_KEYS + NEGATIVE_KEYS
    checks_passed = all(statuses[key] == "PASS" for key in required_keys)
    cleanup_passed = all(
        statuses[key] in {"PASS", "NOT_REQUIRED"}
        for key in (
            "probe_scopes_stopped",
            "temporary_dropins_removed",
            "probe_directories_removed",
            "existing_app_scopes_preserved_after_cleanup",
        )
    ) and statuses["daemon_reload_after_cleanup"] in {"PASS", "NOT_REQUIRED"}

    if statuses["preflight"] != "PASS" or error_code in {
        "OPERATION_NOT_CONFIRMED",
        "CONFIRMATION_INPUT_UNAVAILABLE",
        "CONTROLLING_TTY_IO_FAILED",
    }:
        result = "BLOCKED"
    elif checks_passed and cleanup_passed and error_code == "NONE":
        result = "PASS"
    else:
        result = "FAIL"

    try:
        report_name = write_sanitized_report(
            statuses, error_code, result, systemd_cli_major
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
