#!/usr/bin/env python3
"""Sanitized, read-only correlation of unknown user-systemd scopes with /proc."""
from __future__ import annotations

import importlib.util
import os
import pwd
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
INFO_DIR = PROJECT_ROOT / "tools" / "info"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "027_auditar_scopes_process_cgroups"
PROC_ROOT = Path("/proc")
MINIMAL_PATH = "/usr/bin:/bin"
COMMAND_TIMEOUT = 20
MAX_OUTPUT_BYTES = 512 * 1024
MAX_SCOPE_CANDIDATES = 128
MAX_PROC_ENTRIES = 32768
MAX_PROC_FILE_BYTES = 8192
MAX_EXECUTABLE_LINK_BYTES = 8192
MAX_COMMAND_LINE_ARG0_BYTES = 8192
BACKGROUND_UPDATE_FLAG = b"--background-update"

DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
UNIT_COMPONENT_RE = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\.scope\Z")

SCOPE_PROPERTIES = ("Id", "ActiveState", "ControlGroup", "Slice", "ManagedOOMPreference")
REQUIRED_SCOPE_PROPERTIES = ("Id", "ActiveState", "ControlGroup")
SLICE_CODES = {
    "app.slice": "APP",
    "app-graphical.slice": "APP_GRAPHICAL",
    "app-interactive.slice": "APP_INTERACTIVE",
    "session.slice": "SESSION",
    "session-graphical.slice": "SESSION_GRAPHICAL",
}
SLICE_BUCKETS = (*SLICE_CODES.values(), "UNSET", "OTHER", "UNAVAILABLE")
OOM_CODES = {"none": "NONE", "avoid": "AVOID", "omit": "OMIT"}
OOM_BUCKETS = (*OOM_CODES.values(), "UNSET", "OTHER", "UNAVAILABLE")
SLICE_COMPONENT_RE = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\.slice\Z")
QUERY_FAILURE_STATS = {
    "INVALID_UNIT_NAME": "scope_query_invalid_unit_name_total",
    "COMMAND_TIMEOUT": "scope_query_command_timeout_total",
    "COMMAND_SPAWN_ERROR": "scope_query_command_spawn_error_total",
    "COMMAND_OUTPUT_LIMIT": "scope_query_command_output_limit_total",
    "COMMAND_NONZERO_EXIT": "scope_query_command_nonzero_exit_total",
    "PROPERTIES_INVALID": "scope_query_properties_invalid_total",
    "ID_MISMATCH": "scope_query_id_mismatch_total",
    "NOT_ACTIVE": "scope_query_not_active_total",
}
POLICY_QUERY_STATES = {"READY", "AMBIGUOUS", "CONTROL_GROUP_INVALID"}
UNIT_FAMILY_PREFIXES = (
    ("APP_MANAGER_FUSE_RUNTIME", ("uruntime-fuse-AppManager-",)),
    ("APP_MANAGER_RUNTIME", ("uruntime-AppManager-",)),
    ("DESKTOP_PLUS", (r"app-desktop\x2dplus-", "app-desktop-plus-")),
    ("TMUX_SPAWN", ("tmux-spawn-",)),
)
ASSOCIATION_BUCKETS = ("WITH_PROCESS", "WITHOUT_PROCESS", "AMBIGUOUS", "UNVERIFIED")
EXECUTABLE_BUCKETS = (
    "APPIMAGE_UPDATE_TOOL",
    "APPMANAGER_APPIMAGE_MOUNT",
    "APPIMAGE_MOUNT",
    "APPIMAGE_FILE",
    "OTHER",
    "UNAVAILABLE",
    "UNVERIFIED",
    "INVALID",
)
BACKGROUND_UPDATE_BUCKETS = ("YES", "NO", "UNAVAILABLE", "UNVERIFIED", "INVALID")
APPIMAGE_UPDATE_EXECUTABLES = frozenset({"appimageupdate", "appimageupdatetool"})


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False
    output_limit: bool = False


@dataclass(frozen=True)
class ScopeCandidate:
    unit: str
    control_group: tuple[str, ...] | None
    query_state: str
    slice_code: str = "UNAVAILABLE"
    oom_code: str = "UNAVAILABLE"
    slice_label: str = "UNAVAILABLE"


@dataclass(frozen=True)
class ProcessAssociation:
    pid: int
    starttime: int
    unit: str
    executable_code: str = "UNAVAILABLE"
    background_update_code: str = "UNAVAILABLE"


def load_collector(path: Path, module_name: str) -> Any:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("collector dependency unavailable")
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("collector dependency unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


SCOPE_AUDIT = load_collector(
    INFO_DIR / "012_auditar_scopes_transitorios_readonly.py",
    "scope_process_audit_scope_patterns",
)
PROC_AUDIT = load_collector(
    INFO_DIR / "022_auditar_firefox_proc_cgroups_readonly.py",
    "scope_process_audit_proc_helpers",
)


def minimal_environment(home: Path) -> dict[str, str]:
    env = {
        "PATH": MINIMAL_PATH,
        "HOME": str(home),
        "LANG": "C",
        "LC_ALL": "C",
        "SYSTEMD_PAGER": "",
        "SYSTEMD_COLORS": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        value = os.environ.get(key, "")
        if value and len(value) <= 2048 and "\n" not in value and "\r" not in value:
            env[key] = value
    return env


def environment_state(env: dict[str, str]) -> str:
    runtime = env.get("XDG_RUNTIME_DIR", "")
    bus = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    if not runtime.startswith("/"):
        return "INCOMPLETE"
    if bus and not bus.startswith(("unix:", "tcp:", "nonce-tcp:")):
        return "INCOMPLETE"
    return "READY"


def run_command(argv: list[str], *, env: dict[str, str]) -> CommandResult:
    try:
        result = subprocess.run(
            argv,
            cwd=PROJECT_ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(None, timed_out=True)
    except OSError:
        return CommandResult(None, spawn_error=True)
    output = result.stdout or ""
    if len(output.encode("utf-8", errors="replace")) > MAX_OUTPUT_BYTES:
        return CommandResult(result.returncode, output_limit=True)
    return CommandResult(result.returncode, output)


def command_state(result: CommandResult) -> str:
    if result.timed_out:
        return "TIMEOUT"
    if result.spawn_error:
        return "ERROR"
    if result.output_limit:
        return "OUTPUT_LIMIT"
    return "PASS" if result.returncode == 0 else "FAIL"


def list_scopes_command() -> list[str]:
    return [
        "systemctl", "--user", "--no-pager", "list-units",
        "--type=scope", "--no-legend", "--plain",
    ]


def show_scope_command(unit: str) -> list[str]:
    if not isinstance(unit, str) or not UNIT_COMPONENT_RE.fullmatch(unit):
        raise ValueError("invalid scope identifier")
    argv = ["systemctl", "--user", "--no-pager", "show"]
    for prop in SCOPE_PROPERTIES:
        argv.extend(("-p", prop))
    argv.extend(("--", unit))
    return argv


def parse_scope_properties(output: str) -> dict[str, str] | None:
    """Parse required identity/cgroup fields and optional effective policy fields."""
    values: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in SCOPE_PROPERTIES:
            if key in values:
                return None
            values[key] = value
    if not set(REQUIRED_SCOPE_PROPERTIES).issubset(values):
        return None
    return values


def slice_code(value: str | None) -> str:
    if value is None:
        return "UNAVAILABLE"
    if value == "":
        return "UNSET"
    return SLICE_CODES.get(value, "OTHER")


def oom_code(value: str | None) -> str:
    if value is None:
        return "UNAVAILABLE"
    if value == "":
        return "UNSET"
    return OOM_CODES.get(value, "OTHER")


def safe_slice_label(value: str | None) -> str:
    """Keep a syntactically safe slice name for the local terminal only."""
    if value is None:
        return "UNAVAILABLE"
    if value == "":
        return "UNSET"
    return value if SLICE_COMPONENT_RE.fullmatch(value) else "OTHER"


def oom_label(code: str) -> str:
    reverse = {value: key for key, value in OOM_CODES.items()}
    return reverse.get(code, code)


def unit_family_code(unit: str) -> str:
    """Map dynamic unit identifiers to fixed, non-identifying family labels."""
    for code, prefixes in UNIT_FAMILY_PREFIXES:
        if unit.startswith(prefixes):
            return code
    if unit.startswith("app-"):
        return "APP_OTHER"
    if unit.startswith("uruntime-"):
        return "URUNTIME_OTHER"
    if unit.startswith("tmux-"):
        return "TMUX_OTHER"
    return "OTHER"


def unit_prefix_code(unit: str) -> str:
    if unit.startswith("app-"):
        return "APP"
    if unit.startswith("uruntime-"):
        return "URUNTIME"
    if unit.startswith("tmux-"):
        return "TMUX"
    return "OTHER"


def parse_control_group(value: str, uid: int, unit: str) -> tuple[str, ...] | None:
    if (
        not isinstance(value, str)
        or not value.startswith("/")
        or len(value) > 4096
        or "\n" in value
        or "\r" in value
        or value.endswith("/")
    ):
        return None
    parts = value.split("/")[1:]
    if (
        not parts
        or any(not part or part in {".", ".."} or not PROC_AUDIT.CGROUP_COMPONENT_RE.fullmatch(part) for part in parts)
        or tuple(parts[:3]) != PROC_AUDIT.user_cgroup_root(uid)
        or parts[-1] != unit
        or len(parts) <= 3
    ):
        return None
    return tuple(parts)


def read_proc_executable_target(pid_fd: int) -> tuple[str, str]:
    """Read /proc/PID/exe as a symlink target, without opening the executable."""
    try:
        target = os.readlink("exe", dir_fd=pid_fd)
    except FileNotFoundError:
        return "MISSING", ""
    except PermissionError:
        return "PERMISSION_DENIED", ""
    except OSError:
        return "UNAVAILABLE", ""
    if (
        not isinstance(target, str)
        or len(target.encode("utf-8", errors="replace")) > MAX_EXECUTABLE_LINK_BYTES
        or not target.startswith("/")
        or any(ord(character) < 32 or ord(character) == 127 for character in target)
    ):
        return "INVALID", ""
    return "PASS", target


def read_proc_background_update_mode(pid_fd: int) -> tuple[str, bool]:
    """Check only AppManager's exact two-argument daemon signature; never retain argv."""
    flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open("cmdline", flags, dir_fd=pid_fd)
    except FileNotFoundError:
        return "MISSING", False
    except PermissionError:
        return "PERMISSION_DENIED", False
    except OSError:
        return "UNAVAILABLE", False

    try:
        # Skip argv[0] byte-by-byte: its path may contain private information.
        argv0_length = 0
        while argv0_length <= MAX_COMMAND_LINE_ARG0_BYTES:
            chunk = os.read(fd, 1)
            if chunk == b"":
                return "INVALID", False
            if chunk == b"\0":
                break
            argv0_length += 1
        if chunk != b"\0" or argv0_length == 0 or argv0_length > MAX_COMMAND_LINE_ARG0_BYTES:
            return "INVALID", False

        # A process with only argv[0] has a valid cmdline and is not the daemon.
        chunk = os.read(fd, 1)
        if chunk == b"":
            return "PASS", False

        # Read only argv[1], bounded by the allowlisted flag length.
        second_argument = bytearray()
        while chunk != b"\0":
            if len(second_argument) >= len(BACKGROUND_UPDATE_FLAG):
                return "PASS", False
            second_argument.extend(chunk)
            chunk = os.read(fd, 1)
            if chunk == b"":
                return "INVALID", False

        if bytes(second_argument) != BACKGROUND_UPDATE_FLAG:
            return "PASS", False

        # AppManager's daemon command has exactly two arguments. Peek one byte
        # only; do not read or retain any subsequent argument.
        return "PASS", os.read(fd, 1) == b""
    except OSError:
        return "UNAVAILABLE", False
    finally:
        os.close(fd)

def background_update_mode_code(
    before_state: str, before_match: bool, after_state: str, after_match: bool
) -> str:
    if "INVALID" in {before_state, after_state}:
        return "INVALID"
    if before_state != "PASS" or after_state != "PASS":
        return "UNAVAILABLE"
    if before_match != after_match:
        return "UNVERIFIED"
    return "YES" if before_match else "NO"


def executable_origin_code(state: str, target: str) -> str:
    """Reduce an executable symlink to a fixed origin category; never return its name/path."""
    if state in {"MISSING", "PERMISSION_DENIED", "UNAVAILABLE"}:
        return "UNAVAILABLE"
    if state != "PASS" or not isinstance(target, str):
        return "INVALID"
    if (
        not target.startswith("/")
        or len(target.encode("utf-8", errors="replace")) > MAX_EXECUTABLE_LINK_BYTES
        or any(ord(character) < 32 or ord(character) == 127 for character in target)
    ):
        return "INVALID"

    normalized = target.removesuffix(" (deleted)")
    components = [part for part in normalized.split("/") if part]
    if not components:
        return "INVALID"
    basename = components[-1].casefold()
    if basename in APPIMAGE_UPDATE_EXECUTABLES:
        return "APPIMAGE_UPDATE_TOOL"
    mount_components = [part for part in components if part.startswith(".mount_")]
    if mount_components:
        if any("appmanager" in part.casefold() for part in mount_components):
            return "APPMANAGER_APPIMAGE_MOUNT"
        return "APPIMAGE_MOUNT"
    if basename.endswith(".appimage"):
        return "APPIMAGE_FILE"
    return "OTHER"


def record_scope_query_failure(
    unit: str,
    reason: str,
    stats: dict[str, int],
    candidates: list[ScopeCandidate],
) -> None:
    """Keep failure reasons fixed; keep a valid unit name only for local TTY output."""
    stats["scope_query_failed_total"] += 1
    stats[QUERY_FAILURE_STATS[reason]] += 1
    if UNIT_COMPONENT_RE.fullmatch(unit):
        candidates.append(ScopeCandidate(unit, None, reason))


def scope_query_command_failure(result: CommandResult) -> str:
    if result.timed_out:
        return "COMMAND_TIMEOUT"
    if result.spawn_error:
        return "COMMAND_SPAWN_ERROR"
    if result.output_limit:
        return "COMMAND_OUTPUT_LIMIT"
    return "COMMAND_NONZERO_EXIT"


def resolve_unknown_scopes(
    *, env: dict[str, str], uid: int
) -> tuple[str, list[ScopeCandidate], dict[str, int]]:
    stats = {
        "scope_units_listed_total": 0,
        "scope_known_allowlist_total": 0,
        "scope_unknown_candidates_total": 0,
        "scope_query_passed_total": 0,
        "scope_query_failed_total": 0,
        **{key: 0 for key in QUERY_FAILURE_STATS.values()},
        "scope_policy_slice_unavailable_total": 0,
        "scope_policy_oom_unavailable_total": 0,
        "scope_control_group_invalid_total": 0,
        "scope_outside_user_tree_total": 0,
        "scope_duplicate_control_group_total": 0,
        "scope_candidate_limit_exceeded_total": 0,
    }
    listed = run_command(list_scopes_command(), env=env)
    state = command_state(listed)
    if state != "PASS":
        return state, [], stats
    lines = listed.output.splitlines()
    if len(lines) > SCOPE_AUDIT.MAX_LIST_LINES:
        return "OUTPUT_LIMIT", [], stats
    units = SCOPE_AUDIT.parse_unit_listing(listed.output, ".scope")
    stats["scope_units_listed_total"] = len(units)
    unknown: list[str] = []
    for unit in units:
        if unit == "init.scope":
            continue
        family = SCOPE_AUDIT.identify_family(unit, "scope")
        # generic_scope is a policy family, not an application identity.
        # Keep it eligible for this separate process/cgroup investigation.
        if family is None or family == "generic_scope":
            if not UNIT_COMPONENT_RE.fullmatch(unit):
                record_scope_query_failure(unit, "INVALID_UNIT_NAME", stats, [])
                continue
            unknown.append(unit)
        else:
            stats["scope_known_allowlist_total"] += 1
    stats["scope_unknown_candidates_total"] = len(unknown)
    if len(unknown) > MAX_SCOPE_CANDIDATES:
        stats["scope_candidate_limit_exceeded_total"] = len(unknown) - MAX_SCOPE_CANDIDATES
        return "MATCH_LIMIT", [], stats

    candidates: list[ScopeCandidate] = []
    for unit in unknown:
        try:
            result = run_command(show_scope_command(unit), env=env)
        except ValueError:
            record_scope_query_failure(unit, "INVALID_UNIT_NAME", stats, candidates)
            continue
        if command_state(result) != "PASS":
            record_scope_query_failure(
                unit, scope_query_command_failure(result), stats, candidates
            )
            continue
        values = parse_scope_properties(result.output)
        if values is None:
            record_scope_query_failure(unit, "PROPERTIES_INVALID", stats, candidates)
            continue
        if values["Id"] != unit:
            record_scope_query_failure(unit, "ID_MISMATCH", stats, candidates)
            continue
        if values["ActiveState"] != "active":
            record_scope_query_failure(unit, "NOT_ACTIVE", stats, candidates)
            continue
        control_group = parse_control_group(values["ControlGroup"], uid, unit)
        if control_group is None:
            stats["scope_control_group_invalid_total"] += 1
            if values["ControlGroup"].startswith("/"):
                parts = values["ControlGroup"].split("/")[1:]
                if tuple(parts[:3]) != PROC_AUDIT.user_cgroup_root(uid):
                    stats["scope_outside_user_tree_total"] += 1
            candidates.append(
                ScopeCandidate(
                    unit=unit,
                    control_group=None,
                    query_state="CONTROL_GROUP_INVALID",
                    slice_code=slice_code(values.get("Slice")),
                    oom_code=oom_code(values.get("ManagedOOMPreference")),
                    slice_label=safe_slice_label(values.get("Slice")),
                )
            )
            continue
        stats["scope_query_passed_total"] += 1
        if "Slice" not in values:
            stats["scope_policy_slice_unavailable_total"] += 1
        if "ManagedOOMPreference" not in values:
            stats["scope_policy_oom_unavailable_total"] += 1
        candidates.append(
            ScopeCandidate(
                unit=unit,
                control_group=control_group,
                query_state="READY",
                slice_code=slice_code(values.get("Slice")),
                oom_code=oom_code(values.get("ManagedOOMPreference")),
                slice_label=safe_slice_label(values.get("Slice")),
            )
        )

    path_counts: dict[tuple[str, ...], int] = {}
    for item in candidates:
        if item.control_group is None:
            continue
        path_counts[item.control_group] = path_counts.get(item.control_group, 0) + 1
    duplicated = {path for path, count in path_counts.items() if count > 1}
    if duplicated:
        stats["scope_duplicate_control_group_total"] = sum(path_counts[path] for path in duplicated)
        candidates = [
            ScopeCandidate(
                item.unit, None, "AMBIGUOUS",
                item.slice_code, item.oom_code, item.slice_label,
            )
            if item.control_group in duplicated else item
            for item in candidates
        ]
    return "PASS", candidates, stats


def empty_proc_stats() -> dict[str, int]:
    keys = (
        "proc_root_read_failed_total",
        "proc_entries_seen_total",
        "proc_entry_limit_exceeded_total",
        "proc_process_directory_open_failed_total",
        "proc_process_directory_vanished_total",
        "proc_current_uid_cgroup_read_failed_total",
        "proc_current_uid_cgroup_invalid_total",
        "proc_matching_processes_total",
        "proc_matching_process_stat_read_failed_total",
        "proc_matching_process_stat_invalid_total",
        "proc_matching_process_identity_changed_total",
        "proc_matching_process_cgroup_changed_total",
        "proc_matching_process_ambiguous_total",
    )
    return {key: 0 for key in keys}


def path_matches_scope(process_path: tuple[str, ...], scope_path: tuple[str, ...]) -> bool:
    return len(process_path) >= len(scope_path) and process_path[:len(scope_path)] == scope_path


def scan_proc_once(
    candidates: list[ScopeCandidate],
    proc_root: Path = PROC_ROOT,
    uid: int | None = None,
) -> tuple[dict[str, int], list[ProcessAssociation], str]:
    effective_uid = os.getuid() if uid is None else uid
    stats = empty_proc_stats()
    observations: list[ProcessAssociation] = []
    by_path: dict[tuple[str, ...], list[ScopeCandidate]] = {}
    for item in candidates:
        if item.query_state == "READY" and item.control_group is not None:
            by_path.setdefault(item.control_group, []).append(item)
    try:
        root_fd = os.open(proc_root, DIR_FLAGS)
    except OSError:
        stats["proc_root_read_failed_total"] += 1
        return stats, observations, "UNAVAILABLE"
    try:
        if not stat.S_ISDIR(os.fstat(root_fd).st_mode):
            stats["proc_root_read_failed_total"] += 1
            return stats, observations, "UNSAFE"
        try:
            entries = sorted(name for name in os.listdir(root_fd) if name.isdigit())
        except OSError:
            stats["proc_root_read_failed_total"] += 1
            return stats, observations, "UNAVAILABLE"
        if len(entries) > MAX_PROC_ENTRIES:
            stats["proc_entry_limit_exceeded_total"] += 1
            entries = entries[:MAX_PROC_ENTRIES]
        stats["proc_entries_seen_total"] += len(entries)

        for entry in entries:
            try:
                pid = int(entry)
                pid_fd = os.open(entry, DIR_FLAGS, dir_fd=root_fd)
            except FileNotFoundError:
                stats["proc_process_directory_vanished_total"] += 1
                continue
            except (ValueError, OSError):
                stats["proc_process_directory_open_failed_total"] += 1
                continue
            try:
                info = os.fstat(pid_fd)
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != effective_uid:
                    continue
                cgroup_state, cgroup_text = PROC_AUDIT.read_proc_file(pid_fd, "cgroup")
                parts = PROC_AUDIT.parse_proc_cgroup(cgroup_text) if cgroup_state == "PASS" else None
                if cgroup_state != "PASS":
                    if cgroup_state != "MISSING":
                        stats["proc_current_uid_cgroup_read_failed_total"] += 1
                    continue
                if parts is None:
                    stats["proc_current_uid_cgroup_invalid_total"] += 1
                    continue
                matches = [
                    item for scope_path, items in by_path.items()
                    if path_matches_scope(parts, scope_path)
                    for item in items
                ]
                if not matches:
                    continue
                if len(matches) != 1:
                    stats["proc_matching_process_ambiguous_total"] += 1
                    continue

                before_state, before_text = PROC_AUDIT.read_proc_file(pid_fd, "stat")
                before = PROC_AUDIT.parse_proc_stat(before_text, pid) if before_state == "PASS" else None
                if before is None:
                    if before_state != "MISSING":
                        stats["proc_matching_process_stat_read_failed_total"] += 1
                    else:
                        stats["proc_matching_process_stat_invalid_total"] += 1
                    continue
                background_before_state, background_before_match = read_proc_background_update_mode(pid_fd)
                executable_before_state, executable_before_target = read_proc_executable_target(pid_fd)
                after_cgroup_state, after_cgroup_text = PROC_AUDIT.read_proc_file(pid_fd, "cgroup")
                after_parts = PROC_AUDIT.parse_proc_cgroup(after_cgroup_text) if after_cgroup_state == "PASS" else None
                after_state, after_text = PROC_AUDIT.read_proc_file(pid_fd, "stat")
                after = PROC_AUDIT.parse_proc_stat(after_text, pid) if after_state == "PASS" else None
                executable_after_state, executable_after_target = read_proc_executable_target(pid_fd)
                background_after_state, background_after_match = read_proc_background_update_mode(pid_fd)
                if after is None or after["starttime"] != before["starttime"]:
                    stats["proc_matching_process_identity_changed_total"] += 1
                    continue
                if after_cgroup_state != "PASS" or after_parts != parts:
                    stats["proc_matching_process_cgroup_changed_total"] += 1
                    continue
                if executable_before_state != "PASS" or executable_after_state != "PASS":
                    executable_code = "UNAVAILABLE"
                elif executable_before_target != executable_after_target:
                    executable_code = "UNVERIFIED"
                else:
                    executable_code = executable_origin_code(
                        executable_before_state, executable_before_target
                    )
                item = matches[0]
                observations.append(
                    ProcessAssociation(
                        pid=pid,
                        starttime=int(before["starttime"]),
                        unit=item.unit,
                        executable_code=executable_code,
                        background_update_code=background_update_mode_code(
                            background_before_state, background_before_match,
                            background_after_state, background_after_match,
                        ),
                    )
                )
                stats["proc_matching_processes_total"] += 1
            except OSError:
                stats["proc_process_directory_open_failed_total"] += 1
            finally:
                os.close(pid_fd)
        state = "PARTIAL" if stats["proc_entry_limit_exceeded_total"] else "PASS"
        return stats, observations, state
    finally:
        os.close(root_fd)


def association_summary(
    candidates: list[ScopeCandidate],
    observations: list[ProcessAssociation],
) -> dict[str, int]:
    process_counts: dict[str, set[tuple[int, int]]] = {}
    for item in observations:
        process_counts.setdefault(item.unit, set()).add((item.pid, item.starttime))
    ready = [item for item in candidates if item.query_state == "READY"]
    with_process = sum(bool(process_counts.get(item.unit)) for item in ready)
    return {
        "scope_candidates_ready_total": len(ready),
        "scope_candidates_with_process_total": with_process,
        "scope_candidates_without_process_total": len(ready) - with_process,
        "scope_process_association_total": sum(len(value) for value in process_counts.values()),
    }


def scope_policy_summary(candidates: list[ScopeCandidate]) -> dict[str, Any]:
    """Aggregate effective policy without persisting arbitrary unit/slice names."""
    slice_counts = {bucket: 0 for bucket in SLICE_BUCKETS}
    oom_counts = {bucket: 0 for bucket in OOM_BUCKETS}
    app_prefix_total = 0
    app_prefix_graphical_none = 0
    app_prefix_other_policy = 0
    app_prefix_policy_unavailable = 0
    for item in candidates:
        if item.query_state not in POLICY_QUERY_STATES:
            continue
        slice_counts[item.slice_code] += 1
        oom_counts[item.oom_code] += 1
        if item.unit.startswith("app-"):
            app_prefix_total += 1
            if "UNAVAILABLE" in {item.slice_code, item.oom_code}:
                app_prefix_policy_unavailable += 1
            elif (item.slice_code, item.oom_code) == ("APP_GRAPHICAL", "NONE"):
                app_prefix_graphical_none += 1
            else:
                app_prefix_other_policy += 1
    return {
        "slice_counts": slice_counts,
        "oom_counts": oom_counts,
        "slice_unavailable_total": slice_counts["UNAVAILABLE"],
        "oom_unavailable_total": oom_counts["UNAVAILABLE"],
        "app_prefix_total": app_prefix_total,
        "app_prefix_graphical_none_total": app_prefix_graphical_none,
        "app_prefix_other_policy_total": app_prefix_other_policy,
        "app_prefix_policy_unavailable_total": app_prefix_policy_unavailable,
    }


def render_candidate_details(
    candidates: list[ScopeCandidate],
    observations: list[ProcessAssociation],
) -> list[str]:
    """Link anonymous candidate ordinals to fixed family/policy/process buckets."""
    process_counts: dict[str, set[tuple[int, int]]] = {}
    executable_counts: dict[str, dict[str, int]] = {}
    background_update_counts: dict[str, dict[str, int]] = {}
    for item in observations:
        process_counts.setdefault(item.unit, set()).add((item.pid, item.starttime))
        counts = executable_counts.setdefault(item.unit, {bucket: 0 for bucket in EXECUTABLE_BUCKETS})
        counts[item.executable_code] += 1
        mode_counts = background_update_counts.setdefault(
            item.unit, {bucket: 0 for bucket in BACKGROUND_UPDATE_BUCKETS}
        )
        mode_counts[item.background_update_code] += 1
    lines = [f"scope_candidate_details_total: {len(candidates)}"]
    for index, item in enumerate(candidates, start=1):
        has_policy = item.query_state in POLICY_QUERY_STATES
        slice_value = item.slice_code if has_policy else "UNAVAILABLE"
        oom_value = item.oom_code if has_policy else "UNAVAILABLE"
        lines.append(
            f"scope_candidate_{index:02d}: "
            f"family={unit_family_code(item.unit)},"
            f"prefix={unit_prefix_code(item.unit)},"
            f"query={item.query_state},slice={slice_value},oom={oom_value},"
            f"processes={len(process_counts.get(item.unit, set()))},"
            "executables=" + ",".join(
                f"{bucket}:{executable_counts.get(item.unit, {}).get(bucket, 0)}"
                for bucket in EXECUTABLE_BUCKETS
            )
            + ",appmanager_background_update_mode="
            + ",".join(
                f"{bucket}:{background_update_counts.get(item.unit, {}).get(bucket, 0)}"
                for bucket in BACKGROUND_UPDATE_BUCKETS
            )
        )
    return lines


def render_report(
    *,
    collected_at: str,
    environment_state_value: str,
    scope_list_state: str,
    scope_stats: dict[str, int],
    candidates: list[ScopeCandidate],
    proc_scan_state: str,
    proc_stats: dict[str, int],
    observations: list[ProcessAssociation],
) -> str:
    association = association_summary(candidates, observations)
    policy = scope_policy_summary(candidates)
    executable_distribution = {bucket: 0 for bucket in EXECUTABLE_BUCKETS}
    background_update_distribution = {bucket: 0 for bucket in BACKGROUND_UPDATE_BUCKETS}
    for observation in observations:
        executable_distribution[observation.executable_code] += 1
        background_update_distribution[observation.background_update_code] += 1
    complete = (
        environment_state_value == "READY"
        and scope_list_state == "PASS"
        and proc_scan_state == "PASS"
        and all(value == 0 for key, value in scope_stats.items() if key.endswith(("failed_total", "invalid_total", "outside_user_tree_total", "duplicate_control_group_total", "limit_exceeded_total")))
        and all(value == 0 for key, value in proc_stats.items() if key.endswith(("failed_total", "invalid_total", "changed_total", "ambiguous_total", "limit_exceeded_total")))
        and policy["slice_unavailable_total"] == 0
        and policy["oom_unavailable_total"] == 0
    )
    lines = [
        "AUDITORIA SANITIZADA — SCOPES NÃO CLASSIFICADOS, POLÍTICA EFETIVA E PROCESSOS CGROUP V2",
        f"Coletado em UTC: {collected_at}",
        "Escopo: scopes ativos não reconhecidos pela allowlist atual; propriedades efetivas do systemd e associação pontual por ControlGroup e /proc do usuário efetivo.",
        "",
        "PRÉ-CONDIÇÕES E ENUMERAÇÃO",
        f"user_manager_environment: {environment_state_value}",
        f"scope_list_state: {scope_list_state}",
    ]
    for key, value in scope_stats.items():
        lines.append(f"{key}: {value}")
    lines.extend([
        "",
        "DETALHES ANÔNIMOS POR CANDIDATO",
        *render_candidate_details(candidates, observations),
        "",
        "POLÍTICA EFETIVA DOS SCOPES — SOMENTE BUCKETS FIXOS",
        "scope_policy_slice_distribution: " + ",".join(
            f"{bucket}={policy['slice_counts'][bucket]}" for bucket in SLICE_BUCKETS
        ),
        "scope_policy_oom_distribution: " + ",".join(
            f"{bucket}={policy['oom_counts'][bucket]}" for bucket in OOM_BUCKETS
        ),
        f"scope_app_prefix_total: {policy['app_prefix_total']}",
        f"scope_app_prefix_graphical_none_total: {policy['app_prefix_graphical_none_total']}",
        f"scope_app_prefix_other_policy_total: {policy['app_prefix_other_policy_total']}",
        f"scope_app_prefix_policy_unavailable_total: {policy['app_prefix_policy_unavailable_total']}",
        "",
        "CORRELAÇÃO COM PROCESSOS",
        f"proc_scan_state: {proc_scan_state}",
    ])
    for key, value in proc_stats.items():
        lines.append(f"{key}: {value}")
    lines.extend([
        f"scope_candidates_ready_total: {association['scope_candidates_ready_total']}",
        f"scope_candidates_with_process_total: {association['scope_candidates_with_process_total']}",
        f"scope_candidates_without_process_total: {association['scope_candidates_without_process_total']}",
        f"scope_process_association_total: {association['scope_process_association_total']}",
        "proc_executable_origin_distribution: " + ",".join(
            f"{bucket}={executable_distribution[bucket]}" for bucket in EXECUTABLE_BUCKETS
        ),
        "proc_appmanager_background_update_mode_distribution: " + ",".join(
            f"{bucket}={background_update_distribution[bucket]}" for bucket in BACKGROUND_UPDATE_BUCKETS
        ),
        "",
        "PRIVACIDADE E ESCOPO",
        "unit_names_written: NO",
        "unit_family_codes_persisted_as_fixed_categories: YES",
        "per_report_candidate_ordinals_written: YES",
        "process_comm_labels_written: NO",
        "process_executable_paths_or_names_written: NO",
        "process_executable_origins_persisted_as_fixed_buckets: YES",
        "pids_ppids_or_starttimes_written: NO",
        "control_group_paths_or_user_ids_written: NO",
        "command_lines_or_environment_written: NO",
        "raw_command_line_contents_written: NO",
        "appmanager_background_update_mode_persisted_as_fixed_buckets: YES",
        "raw_systemctl_or_proc_contents_written: NO",
        "raw_slice_names_or_oom_values_written: NO",
        "effective_policy_values_persisted_as_fixed_buckets: YES",
        "configuration_or_runtime_state_changed: NO",
        "processes_or_units_started_stopped_or_controlled: NO",
        f"RESULTADO_GLOBAL: {'PASS' if complete else 'REVIEW_REQUIRED'}",
        "",
        "INTERPRETAÇÃO",
        "- Slice e ManagedOOMPreference são consultados diretamente no user manager para cada scope desconhecido; o relatório registra somente buckets fixos.",
        "- Para unidades app-*, a linha app_prefix compara a política efetiva observada com graphical/none, sem presumir que a regra genérica de scopes já esteja instalada.",
        "- A correlação exige correspondência por componentes do ControlGroup; não usa nomes parecidos nem prefixos heurísticos.",
        "- Uma associação comprova apenas a localização do processo no cgroup observado nesta fotografia.",
        "- O alvo de /proc/PID/exe é lido duas vezes somente para classificar a origem executável em categorias fixas; caminho e basename nunca são persistidos.",
        "- /proc/PID/cmdline é inspecionado duas vezes com leitura limitada: argv[0] é descartado byte a byte, argv[1] é comparado com uma opção fixa da allowlist e só um byte adicional é consultado para rejeitar argumentos extras; nenhum argumento bruto é guardado.",
        "- appmanager_background_update_mode=YES identifica a assinatura de execução do daemon AppManager na fotografia, não uma atualização ativa. O daemon pode estar aguardando o próximo intervalo ou operando em modo apenas de notificação.",
        "- APPIMAGE_MOUNT/APPMANAGER_APPIMAGE_MOUNT identificam execução sob um mountpoint AppImage; APPIMAGE_UPDATE_TOOL exige basename presente na allowlist. Nenhuma categoria prova que uma atualização estava em andamento.",
        "- Cada candidato é identificado no relatório por ordinal local à coleta e família/prefixo allowlisted, sem nome dinâmico.",
        "- Família, estado da consulta, Slice/OOM categorizados e quantidade de processos ficam vinculados ao mesmo ordinal.",
        "- O relatório é suficiente para revisão remota; não é necessário transcrever saída do terminal e nenhuma saída bruta é persistida.",
        "- OTHER significa que o link observado não correspondeu a um padrão AppImage conhecido; não prova ausência de qualquer mecanismo AppImage.",
        "- Scopes sem processo associado, caminhos duplicados ou falhas permanecem sem atribuição.",
        "- Nenhuma associação autoriza automaticamente mudança em data/app-policy.toml.",
        "",
    ])
    return "\n".join(lines)


def write_report(content: str) -> Path:
    absolute = Path(os.path.abspath(REPORT_DIR))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise OSError("unsafe report path")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = REPORT_DIR.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o022:
        raise OSError("unsafe report directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    return path


def collect(proc_root: Path = PROC_ROOT) -> tuple[str, list[ScopeCandidate], list[ProcessAssociation]]:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home):
        raise RuntimeError("unsafe home context")
    env = minimal_environment(home)
    env_state = environment_state(env)
    scope_stats = {
        "scope_units_listed_total": 0,
        "scope_known_allowlist_total": 0,
        "scope_unknown_candidates_total": 0,
        "scope_query_passed_total": 0,
        "scope_query_failed_total": 0,
        **{key: 0 for key in QUERY_FAILURE_STATS.values()},
        "scope_policy_slice_unavailable_total": 0,
        "scope_policy_oom_unavailable_total": 0,
        "scope_control_group_invalid_total": 0,
        "scope_outside_user_tree_total": 0,
        "scope_duplicate_control_group_total": 0,
        "scope_candidate_limit_exceeded_total": 0,
    }
    proc_stats = empty_proc_stats()
    candidates: list[ScopeCandidate] = []
    observations: list[ProcessAssociation] = []
    scope_state = "NOT_RUN"
    proc_state = "NOT_RUN"
    if env_state == "READY":
        scope_state, candidates, scope_stats = resolve_unknown_scopes(env=env, uid=os.getuid())
        if scope_state == "PASS":
            proc_stats, observations, proc_state = scan_proc_once(candidates, proc_root, os.getuid())
    report = render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        environment_state_value=env_state,
        scope_list_state=scope_state,
        scope_stats=scope_stats,
        candidates=candidates,
        proc_scan_state=proc_state,
        proc_stats=proc_stats,
        observations=observations,
    )
    return report, candidates, observations


def main() -> int:
    try:
        report, candidates, observations = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria de scopes não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhum processo, unidade, cgroup, catálogo ou configuração foi controlado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
