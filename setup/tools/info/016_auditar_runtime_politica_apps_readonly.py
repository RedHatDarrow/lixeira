#!/usr/bin/env python3
"""Sanitized, read-only runtime audit of the installed application policy."""
from __future__ import annotations

import argparse
import importlib.util
import os
import pwd
import re
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
PHASE08 = SRC / "08_app_policy.py"
CATALOG = PROJECT_ROOT / "data" / "app-policy.toml"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "020_auditar_runtime_politica_apps"
CGROUP_ROOT = Path("/sys/fs/cgroup")
MINIMAL_PATH = "/usr/bin:/bin"
COMMAND_TIMEOUT = 20
MAX_OUTPUT_BYTES = 512 * 1024
MAX_CGROUP_FILE_BYTES = 16 * 1024
MAX_LIST_LINES = 4096
MAX_MATCHED_UNITS = 128
MIN_SAMPLE_TARGET_SECONDS = 60
DEFAULT_SAMPLE_TARGET_SECONDS = 300
MAX_SAMPLE_TARGET_SECONDS = 1800

UNIT_PROPERTIES = ("Id", "LoadState", "ActiveState", "Slice", "ManagedOOMPreference", "ControlGroup")
SLICE_PROPERTIES = (
    "Id", "LoadState", "ActiveState", "Slice", "ControlGroup", "MemoryLow",
    "CPUWeight", "IOWeight", "ManagedOOMSwap", "ManagedOOMMemoryPressure",
    "ManagedOOMMemoryPressureLimit", "ManagedOOMMemoryPressureDurationUSec",
)
CGROUP_FILES = frozenset({
    "memory.current", "memory.low", "memory.swap.current", "memory.events",
    "memory.events.local", "memory.stat", "memory.pressure", "cpu.weight", "cpu.stat",
    "cpu.pressure", "io.weight", "io.stat", "io.pressure",
})
DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
FILE_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)

SLICE_EXPECTATIONS: dict[str, dict[str, Any]] = {
    "ROOT": {"unit": "-.slice", "memory_low": None, "oom_swap": "auto", "oom_pressure": "auto"},
    "SESSION": {
        "unit": "session.slice", "memory_low": 1024**3, "parent": "-.slice",
        "oom_swap": "auto", "oom_pressure": "auto",
    },
    "APP": {
        "unit": "app.slice", "memory_low": 2 * 1024**3, "oom_swap": "auto",
        "oom_pressure": "kill", "oom_limit": 2576980377, "oom_duration": 10_000_000,
    },
    "APP_GRAPHICAL": {
        "unit": "app-graphical.slice", "memory_low": 1024**3, "parent": "app.slice",
        "oom_swap": "auto", "oom_pressure": "auto",
    },
    "APP_INTERACTIVE": {
        "unit": "app-interactive.slice", "memory_low": 1024**3, "parent": "app.slice",
        "cpu_weight": 300, "io_weight": 300, "oom_swap": "auto", "oom_pressure": "auto",
    },
    "SESSION_GRAPHICAL": {
        "unit": "session-graphical.slice", "memory_low": 1024**3, "parent": "session.slice",
        "oom_swap": "auto", "oom_pressure": "auto",
    },
}
CGROUP_SUFFIXES = {
    "ROOT": "",
    "SESSION": "/session.slice",
    "APP": "/app.slice",
    "APP_GRAPHICAL": "/app.slice/app-graphical.slice",
    "APP_INTERACTIVE": "/app.slice/app-interactive.slice",
    "SESSION_GRAPHICAL": "/session.slice/session-graphical.slice",
}
SLICE_CODES = {
    "app.slice": "APP",
    "app-graphical.slice": "APP_GRAPHICAL",
    "app-interactive.slice": "APP_INTERACTIVE",
    "session.slice": "SESSION",
    "session-graphical.slice": "SESSION_GRAPHICAL",
}
OOM_CODES = {"none": "NONE", "avoid": "AVOID", "omit": "OMIT"}
GROUP_CODES = {"graphical": "GRAPHICAL", "interactive": "INTERACTIVE", "session_graphical": "SESSION_GRAPHICAL"}
GROUP_BUCKETS = ("GRAPHICAL", "INTERACTIVE", "SESSION_GRAPHICAL", "OTHER")
SYSTEM_BUDGET_BYTES = 4 * 1024**3
SYSTEM_ANCESTOR_CODES = ("USER_SLICE", "USER_UID_SLICE", "USER_MANAGER_SERVICE")
EVENT_KEYS = ("low", "high", "max", "oom", "oom_kill")
CPU_KEYS = ("usage_usec", "user_usec", "system_usec", "nr_periods", "nr_throttled", "throttled_usec")
IO_KEYS = ("rbytes", "wbytes", "rios", "wios", "dbytes", "dios")
PSI_AVERAGES = ("avg10", "avg60", "avg300")
MEMORY_STAT_COUNTER_KEYS = (
    "pgscan", "pgsteal", "pgscan_kswapd", "pgscan_direct",
    "pgsteal_kswapd", "pgsteal_direct",
    "workingset_refault_anon", "workingset_refault_file",
)
UNIT_READ_METRICS = ("memory_current", "cpu_stat", "io_stat")
READ_STATE_BUCKETS = ("pass", "missing", "unavailable", "invalid", "unsafe", "other")
UNIT_READ_FIELDS = tuple(
    f"{metric}_read_{bucket}"
    for metric in UNIT_READ_METRICS
    for bucket in READ_STATE_BUCKETS
)
UNIT_IDENTITY_PROPERTIES = ("InvocationID",)
UNIT_INTERVAL_FIELDS = (
    "interval_units_before", "interval_units_after", "interval_units_matched",
    "interval_units_paired", "interval_units_new", "interval_units_ended",
    "interval_units_recreated", "interval_units_identity_unverified",
    "interval_group_changed", "interval_scan_unavailable",
    "memory_current_delta_bytes_total", "memory_current_delta_units",
    "memory_current_delta_unavailable",
    "cpu_usage_usec_delta_total", "cpu_usage_delta_units",
    "cpu_usage_delta_unavailable", "cpu_counter_reset",
    "cpu_nr_throttled_delta_total", "cpu_nr_throttled_delta_units",
    "cpu_nr_throttled_delta_unavailable",
    "cpu_throttled_usec_delta_total", "cpu_throttled_usec_delta_units",
    "cpu_throttled_usec_delta_unavailable",
    "io_read_bytes_delta_total", "io_write_bytes_delta_total",
    "io_read_ops_delta_total", "io_write_ops_delta_total",
    "io_delta_units", "io_delta_unavailable", "io_counter_reset",
)


def minimal_environment(home: Path) -> dict[str, str]:
    env = {
        "PATH": MINIMAL_PATH, "HOME": str(home), "LANG": "C", "LC_ALL": "C",
        "SYSTEMD_PAGER": "", "SYSTEMD_COLORS": "0", "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        value = os.environ.get(key, "")
        if value and len(value) <= 2048 and "\n" not in value and "\r" not in value:
            env[key] = value
    return env


def environment_state(env: dict[str, str]) -> str:
    runtime = env.get("XDG_RUNTIME_DIR", "")
    bus = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    if not runtime.startswith("/") or (bus and not bus.startswith(("unix:", "tcp:", "nonce-tcp:"))):
        return "INCOMPLETE"
    return "READY"


def load_catalogue() -> tuple[str, Any | None, dict[str, Any] | None, list[tuple[str, str, str]]]:
    if SRC.is_symlink() or not SRC.is_dir() or PHASE08.is_symlink() or not PHASE08.is_file():
        return "UNAVAILABLE", None, None, []
    if CATALOG.is_symlink() or not CATALOG.is_file():
        return "UNSAFE_PATH", None, None, []
    try:
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        spec = importlib.util.spec_from_file_location("runtime_phase08_policy", PHASE08)
        if spec is None or spec.loader is None:
            return "UNAVAILABLE", None, None, []
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        catalogue = module.load_catalog(CATALOG)
        patterns: list[tuple[str, str, str]] = []
        for app in catalogue.get("applications", []):
            for unit in app.get("service_units", []):
                patterns.append(("service", unit, app["group"]))
            for unit in app.get("scope_units", []):
                patterns.append(("scope", unit, app["group"]))
        return "PASS", module, catalogue, patterns
    except Exception:
        return "INVALID", None, None, []


def run_command(argv: list[str], *, env: dict[str, str], timeout: int = COMMAND_TIMEOUT) -> tuple[str, str]:
    try:
        result = subprocess.run(
            argv, cwd=PROJECT_ROOT, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, check=False, shell=False,
        )
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    except OSError:
        return "ERROR", ""
    output = result.stdout or ""
    if len(output.encode("utf-8", errors="replace")) > MAX_OUTPUT_BYTES:
        return "OUTPUT_LIMIT", ""
    return ("PASS" if result.returncode == 0 else "FAIL"), output


def show_argv(unit: str, properties: tuple[str, ...]) -> list[str]:
    if not re.fullmatch(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\.(?:slice|scope|service)", unit):
        raise ValueError("invalid unit")
    if not properties or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]+", key) for key in properties):
        raise ValueError("invalid property allowlist")
    argv = ["systemctl", "--user", "--no-pager", "show"]
    for key in properties:
        argv.extend(("-p", key))
    argv.extend(("--", unit))
    return argv


def list_argv(unit_type: str) -> list[str]:
    if unit_type not in {"scope", "service"}:
        raise ValueError("invalid unit type")
    return [
        "systemctl", "--user", "--no-pager", "list-units", "--all",
        f"--type={unit_type}", "--no-legend", "--plain",
    ]


def parse_unit_listing(output: str, suffix: str) -> list[str]:
    units: set[str] = set()
    for line in output.splitlines()[:MAX_LIST_LINES]:
        fields = line.split()
        if fields and fields[0].endswith(suffix):
            units.add(fields[0])
    return sorted(units)


def parse_properties(output: str, required: tuple[str, ...]) -> dict[str, str] | None:
    allowed = set(required)
    values: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key not in allowed:
            continue
        if key in values:
            return None
        values[key] = value
    return values if allowed.issubset(values) else None


def parse_uint(value: str) -> int | None:
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,19})", value):
        return None
    number = int(value)
    return number if number <= 2**64 - 1 else None


def safe_control_group(value: str, expected_root: str | None = None) -> tuple[str, ...] | None:
    if not isinstance(value, str) or not value.startswith("/") or len(value) > 2048:
        return None
    parts = PurePosixPath(value).parts[1:]
    if not parts or any(part in {"", ".", ".."} for part in parts):
        return None
    if any(not re.fullmatch(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+", part) for part in parts):
        return None
    if parts[0] != "user.slice":
        return None
    if expected_root is not None:
        root = safe_control_group(expected_root)
        if root is None or len(parts) < len(root) or parts[:len(root)] != root:
            return None
    return parts


def read_cgroup_file(control_group: str, filename: str, *, expected_root: str | None = None) -> tuple[str, str]:
    if filename not in CGROUP_FILES:
        raise ValueError("cgroup file not allowlisted")
    parts = safe_control_group(control_group, expected_root)
    if parts is None:
        return "UNSAFE_PATH", ""
    try:
        directory_fd = os.open(CGROUP_ROOT, DIR_FLAGS)
    except OSError:
        return "UNAVAILABLE", ""
    try:
        for part in parts:
            next_fd = os.open(part, DIR_FLAGS, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
        file_fd = os.open(filename, FILE_FLAGS, dir_fd=directory_fd)
        try:
            before = os.fstat(file_fd)
            if not stat.S_ISREG(before.st_mode):
                return "UNEXPECTED_TYPE", ""
            chunks: list[bytes] = []
            total = 0
            while True:
                block = os.read(file_fd, min(4096, MAX_CGROUP_FILE_BYTES + 1 - total))
                if not block:
                    break
                chunks.append(block)
                total += len(block)
                if total > MAX_CGROUP_FILE_BYTES:
                    return "OUTPUT_LIMIT", ""
            after = os.fstat(file_fd)
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                return "CHANGED_DURING_READ", ""
            try:
                return "PASS", b"".join(chunks).decode("ascii").strip()
            except UnicodeError:
                return "INVALID_ENCODING", ""
        finally:
            os.close(file_fd)
    except FileNotFoundError:
        return "MISSING", ""
    except OSError:
        return "UNAVAILABLE", ""
    finally:
        os.close(directory_fd)


def parse_event_counters(output: str) -> dict[str, int] | None:
    values: dict[str, int] = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 2:
            return None
        if fields[0] not in EVENT_KEYS:
            continue
        number = parse_uint(fields[1])
        if number is None or fields[0] in values:
            return None
        values[fields[0]] = number
    return values if set(EVENT_KEYS).issubset(values) else None


def parse_memory_stat(output: str) -> dict[str, int] | None:
    """Keep only allowlisted reclaim/refault counters from memory.stat."""
    values: dict[str, int] = {}
    allowed = set(MEMORY_STAT_COUNTER_KEYS)
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 2:
            return None
        key, raw = fields
        if key not in allowed:
            continue
        number = parse_uint(raw)
        if number is None or key in values:
            return None
        values[key] = number
    return values if values else None


def parse_cpu_stat(output: str) -> dict[str, int] | None:
    values: dict[str, int] = {}
    allowed = set(CPU_KEYS)
    for line in output.splitlines():
        fields = line.split()
        if len(fields) != 2:
            continue
        if fields[0] not in allowed:
            continue
        number = parse_uint(fields[1])
        if number is None or fields[0] in values:
            return None
        values[fields[0]] = number
    return values if "usage_usec" in values else None


def parse_io_stat(output: str) -> dict[str, int] | None:
    totals = {key: 0 for key in IO_KEYS}
    found_device = False
    for line in output.splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(r"[0-9]+:[0-9]+", fields[0]):
            return None
        found_device = True
        for item in fields[1:]:
            if "=" not in item:
                return None
            key, raw = item.split("=", 1)
            if key not in totals:
                continue
            number = parse_uint(raw)
            if number is None:
                return None
            totals[key] += number
    return totals if found_device or not output.strip() else None


def parse_psi(output: str) -> dict[str, dict[str, float | int]] | None:
    parsed: dict[str, dict[str, float | int]] = {}
    for line in output.splitlines():
        fields = line.split()
        if not fields or fields[0] not in {"some", "full"} or fields[0] in parsed:
            return None
        values: dict[str, float | int] = {}
        for item in fields[1:]:
            if "=" not in item:
                return None
            key, raw = item.split("=", 1)
            if key in {"avg10", "avg60", "avg300"}:
                try:
                    number = float(raw)
                except ValueError:
                    return None
                if not 0.0 <= number <= 100.0:
                    return None
                values[key] = number
            elif key == "total":
                number = parse_uint(raw)
                if number is None:
                    return None
                values[key] = number
        if not {"avg10", "avg60", "avg300", "total"}.issubset(values):
            return None
        parsed[fields[0]] = values
    return parsed if "some" in parsed else None


def parse_default_io_weight(output: str) -> int | None:
    matches = re.findall(r"(?m)^default\s+([0-9]+)\s*$", output)
    return parse_uint(matches[0]) if len(matches) == 1 else None


def cgroup_snapshot(control_group: str, *, expected_root: str | None) -> dict[str, Any]:
    parsers = {
        "memory.current": ("memory_current_bytes", parse_uint),
        "memory.low": ("memory_low_bytes", parse_uint),
        "memory.swap.current": ("memory_swap_current_bytes", parse_uint),
        "cpu.weight": ("cpu_weight", parse_uint),
        "io.weight": ("io_default_weight", parse_default_io_weight),
        "memory.events": ("memory_events", parse_event_counters),
        "memory.events.local": ("memory_events_local", parse_event_counters),
        "memory.stat": ("memory_stat", parse_memory_stat),
        "memory.pressure": ("memory_pressure", parse_psi),
        "cpu.stat": ("cpu_stat", parse_cpu_stat),
        "cpu.pressure": ("cpu_pressure", parse_psi),
        "io.stat": ("io_stat", parse_io_stat),
    }
    result: dict[str, Any] = {"read_states": {}}
    for filename, (key, parser) in parsers.items():
        state, raw = read_cgroup_file(control_group, filename, expected_root=expected_root)
        result["read_states"][key] = state
        if state != "PASS":
            result[key] = None
            continue
        value = parser(raw)
        if value is None:
            result["read_states"][key] = "INVALID"
        result[key] = value
    return result


def counter_delta(before: Any, after: Any, key: str) -> int | None:
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    start, end = before.get(key), after.get(key)
    if not isinstance(start, int) or not isinstance(end, int) or end < start:
        return None
    return end - start


def group_bucket(group_id: str | None) -> str:
    return GROUP_CODES.get(group_id or "", "OTHER")


def catalogue_group(
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
    unit: str,
    unit_type: str,
) -> tuple[str, str | None]:
    match = module.select_matching_pattern(unit, unit_type, patterns)
    if match is not None:
        return "EXPLICIT", match[1]
    if unit.startswith("app-") and unit_type in {"service", "scope"}:
        return ("DEFAULT_SERVICE" if unit_type == "service" else "DEFAULT_SCOPE"), catalogue.get("default_group")
    return "UNDECLARED", None

def unit_policy_alignment(
    props: dict[str, str],
    expected_group: dict[str, Any] | None,
) -> str:
    if expected_group is None:
        return "UNDECLARED"
    actual_slice = SLICE_CODES.get(props.get("Slice", ""), "OTHER")
    actual_oom = OOM_CODES.get(props.get("ManagedOOMPreference", ""), "OTHER")
    expected_slice = SLICE_CODES.get(expected_group.get("slice", ""), "OTHER")
    expected_oom = OOM_CODES.get(expected_group.get("oom_preference", ""), "OTHER")
    if "OTHER" in {actual_slice, actual_oom, expected_slice, expected_oom}:
        return "UNVERIFIED"
    return "ALIGNED" if (actual_slice, actual_oom) == (expected_slice, expected_oom) else "DIVERGENT"


def read_state_bucket(state: str) -> str:
    """Collapse low-level read outcomes into a fixed, privacy-safe vocabulary."""
    if state == "PASS":
        return "pass"
    if state == "MISSING":
        return "missing"
    if state == "UNAVAILABLE":
        return "unavailable"
    if state in {"INVALID", "INVALID_ENCODING"}:
        return "invalid"
    if state in {"UNSAFE_PATH", "UNEXPECTED_TYPE"}:
        return "unsafe"
    return "other"


def read_unit_metric(
    control_group: str,
    filename: str,
    parser: Any,
    *,
    expected_root: str,
) -> tuple[str, Any | None]:
    """Read one allowlisted per-unit metric and classify parser failures too."""
    state, raw = read_cgroup_file(control_group, filename, expected_root=expected_root)
    if state != "PASS":
        return state, None
    value = parser(raw)
    return ("PASS", value) if value is not None else ("INVALID", None)


def record_unit_metric_read(item: dict[str, int], metric: str, state: str) -> None:
    bucket = read_state_bucket(state)
    item[f"{metric}_read_{bucket}"] += 1
    if bucket != "pass":
        item["cgroup_read_failed"] += 1


def empty_unit_counts() -> dict[str, dict[str, int]]:
    keys = (
        "count", "active", "inactive", "failed", "query_failed",
        "policy_aligned", "policy_divergent", "policy_unverified",
        "memory_current_bytes_total", "memory_current_units",
        "cpu_usage_usec_cumulative_total", "io_read_bytes_cumulative_total",
        "io_write_bytes_cumulative_total", "cgroup_read_failed",
        *UNIT_READ_FIELDS, *UNIT_INTERVAL_FIELDS,
    )
    return {
        f"{unit_type}_{group}": {key: 0 for key in keys}
        for unit_type in ("scope", "service")
        for group in GROUP_BUCKETS
    }




def merge_unit_counts(
    target: dict[str, dict[str, int]],
    source: dict[str, dict[str, int]],
    unit_type: str,
) -> None:
    if unit_type not in {"scope", "service"}:
        raise ValueError("unsupported unit type")
    for group in GROUP_BUCKETS:
        key = f"{unit_type}_{group}"
        if key not in target or key not in source:
            raise ValueError("incomplete unit aggregation")
        target[key] = dict(source[key])


def scan_runtime_units(
    unit_type: str,
    *,
    env: dict[str, str],
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
    root_cgroup: str,
) -> tuple[str, dict[str, dict[str, int]], int, dict[str, dict[str, Any]]]:
    state, listing = run_command(list_argv(unit_type), env=env)
    counts = empty_unit_counts()
    samples: dict[str, dict[str, Any]] = {}
    if state != "PASS":
        return state, counts, 0, samples
    if len(listing.splitlines()) > MAX_LIST_LINES:
        return "OUTPUT_LIMIT", counts, 0, samples
    candidates: list[tuple[str, str, str, str | None]] = []
    unclassified_scopes = 0
    for unit in parse_unit_listing(listing, "." + unit_type):
        if unit_type == "service" and not unit.startswith("app-"):
            continue
        code, group_id = catalogue_group(module, catalogue, patterns, unit, unit_type)
        if group_id is None:
            if unit_type == "scope" and unit != "init.scope":
                unclassified_scopes += 1
            continue
        candidates.append((unit, code, group_bucket(group_id), group_id))
    if len(candidates) > MAX_MATCHED_UNITS:
        return "MATCH_LIMIT", counts, unclassified_scopes, samples

    groups = catalogue.get("groups", {})
    for unit, catalogue_code, bucket, group_id in candidates:
        item = counts[f"{unit_type}_{bucket}"]
        item["count"] += 1
        result_state, raw = run_command(
            show_argv(unit, (*UNIT_PROPERTIES, *UNIT_IDENTITY_PROPERTIES)), env=env
        )
        if result_state != "PASS":
            item["query_failed"] += 1
            continue
        props = parse_properties(raw, UNIT_PROPERTIES)
        identity_props = parse_properties(raw, UNIT_IDENTITY_PROPERTIES)
        if props is None or props.get("Id") != unit:
            item["query_failed"] += 1
            continue
        invocation_id = (
            identity_props.get("InvocationID")
            if identity_props is not None else None
        )
        if not isinstance(invocation_id, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", invocation_id):
            invocation_id = None
        active = props.get("ActiveState") == "active"
        item["active"] += int(active)
        item["inactive"] += int(props.get("ActiveState") == "inactive")
        item["failed"] += int(props.get("ActiveState") == "failed")
        expected = groups.get(group_id) if isinstance(groups, dict) else None
        alignment = unit_policy_alignment(props, expected)
        item["policy_aligned"] += int(alignment == "ALIGNED")
        item["policy_divergent"] += int(alignment == "DIVERGENT")
        item["policy_unverified"] += int(alignment == "UNVERIFIED")
        if active:
            cg = props.get("ControlGroup", "")
            memory_state, memory = read_unit_metric(
                cg, "memory.current", parse_uint, expected_root=root_cgroup
            )
            cpu_state, cpu = read_unit_metric(
                cg, "cpu.stat", parse_cpu_stat, expected_root=root_cgroup
            )
            io_state, io = read_unit_metric(
                cg, "io.stat", parse_io_stat, expected_root=root_cgroup
            )
            record_unit_metric_read(item, "memory_current", memory_state)
            record_unit_metric_read(item, "cpu_stat", cpu_state)
            record_unit_metric_read(item, "io_stat", io_state)
            if memory_state == "PASS":
                item["memory_current_bytes_total"] += memory
                item["memory_current_units"] += 1
            if cpu_state == "PASS":
                item["cpu_usage_usec_cumulative_total"] += cpu["usage_usec"]
            if io_state == "PASS":
                item["io_read_bytes_cumulative_total"] += io["rbytes"]
                item["io_write_bytes_cumulative_total"] += io["wbytes"]
            samples[unit] = {
                "group": bucket,
                "control_group": cg,
                "invocation_id": invocation_id,
                "memory_current": memory if memory_state == "PASS" else None,
                "cpu_stat": cpu if cpu_state == "PASS" else None,
                "io_stat": io if io_state == "PASS" else None,
            }
    return "PASS", counts, unclassified_scopes, samples






def _accumulate_interval_counter(
    item: dict[str, int],
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    key: str,
    *,
    total_field: str,
    units_field: str,
    unavailable_field: str,
    reset_field: str | None = None,
) -> None:
    start = before.get(key) if isinstance(before, dict) else None
    end = after.get(key) if isinstance(after, dict) else None
    if not isinstance(start, int) or not isinstance(end, int):
        item[unavailable_field] += 1
    elif end < start:
        if reset_field is not None:
            item[reset_field] += 1
    else:
        item[total_field] += end - start
        item[units_field] += 1


def apply_unit_interval_metrics(
    target: dict[str, dict[str, int]],
    before_samples: dict[str, dict[str, dict[str, Any]]],
    after_samples: dict[str, dict[str, dict[str, Any]]],
    baseline_scan_states: dict[str, str],
    final_scan_states: dict[str, str],
) -> None:
    """Aggregate only deltas from the same active unit invocation and cgroup."""
    for unit_type in ("scope", "service"):
        before_map = before_samples.get(unit_type, {})
        after_map = after_samples.get(unit_type, {})

        def counters(sample: dict[str, Any]) -> dict[str, int]:
            bucket = sample.get("group")
            if bucket not in GROUP_BUCKETS:
                bucket = "OTHER"
            return target[f"{unit_type}_{bucket}"]

        for sample in before_map.values():
            counters(sample)["interval_units_before"] += 1
        for sample in after_map.values():
            counters(sample)["interval_units_after"] += 1

        if (
            baseline_scan_states.get(unit_type) != "PASS"
            or final_scan_states.get(unit_type) != "PASS"
        ):
            affected = after_map if final_scan_states.get(unit_type) == "PASS" else before_map
            for sample in affected.values():
                counters(sample)["interval_scan_unavailable"] += 1
            continue

        before_names = set(before_map)
        after_names = set(after_map)
        for unit in before_names - after_names:
            counters(before_map[unit])["interval_units_ended"] += 1
        for unit in after_names - before_names:
            counters(after_map[unit])["interval_units_new"] += 1

        for unit in before_names & after_names:
            before = before_map[unit]
            after = after_map[unit]
            item = counters(after)
            item["interval_units_matched"] += 1

            before_group = before.get("group")
            after_group = after.get("group")
            if before_group != after_group:
                item["interval_group_changed"] += 1
                continue

            before_invocation = before.get("invocation_id")
            after_invocation = after.get("invocation_id")
            if (
                not isinstance(before_invocation, str)
                or not isinstance(after_invocation, str)
                or not re.fullmatch(r"[0-9a-fA-F]{32}", before_invocation)
                or not re.fullmatch(r"[0-9a-fA-F]{32}", after_invocation)
            ):
                item["interval_units_identity_unverified"] += 1
                continue
            if (
                before_invocation != after_invocation
                or before.get("control_group") != after.get("control_group")
            ):
                item["interval_units_recreated"] += 1
                continue

            item["interval_units_paired"] += 1
            memory_before = before.get("memory_current")
            memory_after = after.get("memory_current")
            if isinstance(memory_before, int) and isinstance(memory_after, int):
                item["memory_current_delta_bytes_total"] += memory_after - memory_before
                item["memory_current_delta_units"] += 1
            else:
                item["memory_current_delta_unavailable"] += 1

            before_cpu = before.get("cpu_stat")
            after_cpu = after.get("cpu_stat")
            _accumulate_interval_counter(
                item, before_cpu, after_cpu, "usage_usec",
                total_field="cpu_usage_usec_delta_total",
                units_field="cpu_usage_delta_units",
                unavailable_field="cpu_usage_delta_unavailable",
                reset_field="cpu_counter_reset",
            )
            _accumulate_interval_counter(
                item, before_cpu, after_cpu, "nr_throttled",
                total_field="cpu_nr_throttled_delta_total",
                units_field="cpu_nr_throttled_delta_units",
                unavailable_field="cpu_nr_throttled_delta_unavailable",
                reset_field="cpu_counter_reset",
            )
            _accumulate_interval_counter(
                item, before_cpu, after_cpu, "throttled_usec",
                total_field="cpu_throttled_usec_delta_total",
                units_field="cpu_throttled_usec_delta_units",
                unavailable_field="cpu_throttled_usec_delta_unavailable",
                reset_field="cpu_counter_reset",
            )

            before_io = before.get("io_stat")
            after_io = after.get("io_stat")
            io_keys = ("rbytes", "wbytes", "rios", "wios")
            io_values: dict[str, int] = {}
            if not isinstance(before_io, dict) or not isinstance(after_io, dict) or any(
                not isinstance(before_io.get(key), int) or not isinstance(after_io.get(key), int)
                for key in io_keys
            ):
                item["io_delta_unavailable"] += 1
            elif any(after_io[key] < before_io[key] for key in io_keys):
                item["io_counter_reset"] += 1
            else:
                io_values = {key: after_io[key] - before_io[key] for key in io_keys}
                item["io_read_bytes_delta_total"] += io_values["rbytes"]
                item["io_write_bytes_delta_total"] += io_values["wbytes"]
                item["io_read_ops_delta_total"] += io_values["rios"]
                item["io_write_ops_delta_total"] += io_values["wios"]
                item["io_delta_units"] += 1


def unit_interval_scan_state(
    baseline_scan_states: dict[str, str],
    final_scan_states: dict[str, str],
) -> str:
    states = [
        baseline_scan_states.get(unit_type, "NOT_RUN")
        for unit_type in ("scope", "service")
    ] + [
        final_scan_states.get(unit_type, "NOT_RUN")
        for unit_type in ("scope", "service")
    ]
    if all(state == "PASS" for state in states):
        return "PASS"
    if all(state == "NOT_RUN" for state in states):
        return "NOT_RUN"
    return "PARTIAL"


def system_ancestor_contract(code: str, uid: int) -> tuple[str, str]:
    user_slice = "user.slice"
    uid_slice = f"user-{uid}.slice"
    contracts = {
        "USER_SLICE": (user_slice, "/user.slice"),
        "USER_UID_SLICE": (uid_slice, f"/user.slice/{uid_slice}"),
        "USER_MANAGER_SERVICE": (
            f"user@{uid}.service",
            f"/user.slice/{uid_slice}/user@{uid}.service",
        ),
    }
    if code not in contracts or uid <= 0:
        raise ValueError("unsupported system ancestor")
    return contracts[code]


def system_show_argv(unit: str) -> list[str]:
    if not re.fullmatch(r"[A-Za-z0-9_.@-]+\.(?:slice|service)", unit):
        raise ValueError("invalid system unit")
    return [
        "systemctl", "--no-pager", "show",
        "-p", "Id", "-p", "ControlGroup", "-p", "MemoryLow",
        "--", unit,
    ]


def query_system_ancestors(uid: int, *, env: dict[str, str]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for code in SYSTEM_ANCESTOR_CODES:
        unit, expected_group = system_ancestor_contract(code, uid)
        state, raw = run_command(system_show_argv(unit), env=env)
        if state != "PASS":
            result[code] = {
                "query_state": state,
                "policy_state": "UNVERIFIED",
                "control_group": "",
                "memory_low_property": None,
            }
            continue
        props = parse_properties(raw, ("Id", "ControlGroup", "MemoryLow"))
        if props is None or props["Id"] != unit:
            result[code] = {
                "query_state": "INVALID_PROPERTIES",
                "policy_state": "UNVERIFIED",
                "control_group": "",
                "memory_low_property": None,
            }
            continue
        memory_low = parse_uint(props["MemoryLow"])
        path_aligned = props["ControlGroup"] == expected_group
        if memory_low is None:
            policy = "UNVERIFIED"
        elif memory_low == SYSTEM_BUDGET_BYTES and path_aligned:
            policy = "ALIGNED"
        else:
            policy = "DIVERGENT"
        result[code] = {
            "query_state": "PASS",
            "policy_state": policy,
            "control_group": props["ControlGroup"],
            "memory_low_property": memory_low,
        }
    return result


def expected_slice_state(code: str, props: dict[str, str]) -> str:
    expected = SLICE_EXPECTATIONS[code]
    checks: list[bool] = []
    if expected.get("memory_low") is not None:
        checks.append(props.get("MemoryLow") == str(expected["memory_low"]))
    if expected.get("parent") is not None:
        checks.append(props.get("Slice") == expected["parent"])
    checks.extend([
        props.get("ManagedOOMSwap") == expected["oom_swap"],
        props.get("ManagedOOMMemoryPressure") == expected["oom_pressure"],
    ])
    if "oom_limit" in expected:
        checks.append(props.get("ManagedOOMMemoryPressureLimit") == str(expected["oom_limit"]))
    if "oom_duration" in expected:
        checks.append(props.get("ManagedOOMMemoryPressureDurationUSec") in {str(expected["oom_duration"]), "10s"})
    if "cpu_weight" in expected:
        checks.append(props.get("CPUWeight") == str(expected["cpu_weight"]))
    if "io_weight" in expected:
        checks.append(props.get("IOWeight") == str(expected["io_weight"]))
    return "ALIGNED" if all(checks) else "DIVERGENT"


def query_slice(code: str, *, env: dict[str, str]) -> dict[str, Any]:
    unit = SLICE_EXPECTATIONS[code]["unit"]
    state, raw = run_command(show_argv(unit, SLICE_PROPERTIES), env=env)
    if state != "PASS":
        return {"query_state": state, "policy_state": "UNVERIFIED", "control_group": ""}
    props = parse_properties(raw, SLICE_PROPERTIES)
    if props is None or props.get("Id") != unit:
        return {"query_state": "INVALID_PROPERTIES", "policy_state": "UNVERIFIED", "control_group": ""}
    return {
        "query_state": "PASS",
        "policy_state": expected_slice_state(code, props),
        "control_group": props["ControlGroup"],
        "memory_low_property": parse_uint(props["MemoryLow"]),
        "cpu_weight_property": parse_uint(props["CPUWeight"]),
        "io_weight_property": parse_uint(props["IOWeight"]),
    }


def validate_slice_paths(slices: dict[str, dict[str, Any]], root_cgroup: str) -> None:
    for code, suffix in CGROUP_SUFFIXES.items():
        item = slices.get(code, {})
        expected = root_cgroup.rstrip("/") + suffix
        if item.get("query_state") == "PASS" and item.get("control_group") != expected:
            item["policy_state"] = "DIVERGENT"
            item["path_state"] = "DIVERGENT"
        elif item.get("query_state") == "PASS":
            item["path_state"] = "ALIGNED"
        else:
            item["path_state"] = "UNVERIFIED"


def cgroup_policy_state(code: str, metrics: dict[str, Any]) -> str:
    expected = SLICE_EXPECTATIONS[code]
    if expected.get("memory_low") is not None and metrics.get("memory_low_bytes") != expected["memory_low"]:
        return "UNVERIFIED" if metrics.get("memory_low_bytes") is None else "DIVERGENT"
    if "cpu_weight" in expected and metrics.get("cpu_weight") != expected["cpu_weight"]:
        return "UNVERIFIED" if metrics.get("cpu_weight") is None else "DIVERGENT"
    if "io_weight" in expected and metrics.get("io_default_weight") != expected["io_weight"]:
        return "UNVERIFIED" if metrics.get("io_default_weight") is None else "DIVERGENT"
    return "ALIGNED"


def read_slice_metrics(slices: dict[str, dict[str, Any]], root_cgroup: str) -> dict[str, dict[str, Any]]:
    metrics: dict[str, dict[str, Any]] = {}
    for code, observation in slices.items():
        if observation.get("query_state") != "PASS":
            metrics[code] = {"read_states": {}, "memory_current_bytes": None}
        else:
            metrics[code] = cgroup_snapshot(observation["control_group"], expected_root=root_cgroup)
    return metrics


def oomctl_paths(output: str) -> list[tuple[str, str]]:
    section = ""
    result: list[tuple[str, str]] = []
    for line in output.splitlines():
        if "Swap Monitored CGroups:" in line:
            section = "swap"
        elif "Memory Pressure Monitored CGroups:" in line:
            section = "memory"
        else:
            match = re.match(r"\s*Path:\s*(\S+)\s*$", line)
            if match and section:
                result.append((section, match.group(1)))
    return result


def query_oomd(env: dict[str, str], root_cgroup: str, app_cgroup: str) -> dict[str, Any]:
    state, raw = run_command(["oomctl", "dump"], env=env)
    if state != "PASS":
        return {"state": state, "topology": "UNVERIFIED", "memory_count": None, "swap_count": None}
    root = safe_control_group(root_cgroup)
    app = safe_control_group(app_cgroup, root_cgroup)
    if root is None or app is None:
        return {"state": "UNSAFE_PATH", "topology": "UNVERIFIED", "memory_count": None, "swap_count": None}
    memory: list[tuple[str, ...]] = []
    swap: list[tuple[str, ...]] = []
    for kind, path in oomctl_paths(raw):
        parts = safe_control_group(path)
        if parts is None or parts[:len(root)] != root:
            continue
        (memory if kind == "memory" else swap).append(parts)
    expected = memory == [app] and not swap
    return {
        "state": "PASS",
        "topology": "EXPECTED" if expected else "DIVERGENT",
        "memory_count": len(memory),
        "swap_count": len(swap),
    }


def render_group_counts(unit_counts: dict[str, dict[str, int]]) -> list[str]:
    lines: list[str] = []
    for unit_type in ("scope", "service"):
        for group in GROUP_BUCKETS:
            item = unit_counts[f"{unit_type}_{group}"]
            for field in (
                "count", "active", "inactive", "failed", "query_failed",
                "policy_aligned", "policy_divergent", "policy_unverified",
                "memory_current_bytes_total", "memory_current_units",
                "cpu_usage_usec_cumulative_total", "io_read_bytes_cumulative_total",
                "io_write_bytes_cumulative_total", "cgroup_read_failed",
                *UNIT_INTERVAL_FIELDS,
            ):
                lines.append(f"{unit_type}_{group.lower()}_{field}: {item[field]}")
            for metric in UNIT_READ_METRICS:
                for bucket in READ_STATE_BUCKETS:
                    field = f"{metric}_read_{bucket}"
                    lines.append(f"{unit_type}_{group.lower()}_{field}: {item[field]}")
    return lines


def counter_at(snapshot: dict[str, Any], parent: str, key: str) -> int | None:
    value = snapshot.get(parent)
    return value.get(key) if isinstance(value, dict) and isinstance(value.get(key), int) else None


def signed_gauge_delta(start: Any, end: Any) -> int | None:
    return end - start if isinstance(start, int) and isinstance(end, int) else None


def render_event_deltas(
    lines: list[str], prefix: str, before: dict[str, Any], after: dict[str, Any]
) -> None:
    for events_name in ("memory_events", "memory_events_local"):
        for event in EVENT_KEYS:
            delta = counter_delta(before.get(events_name), after.get(events_name), event)
            lines.append(
                f"{prefix}_{events_name}_{event}_delta: "
                f"{delta if delta is not None else 'UNAVAILABLE'}"
            )


def render_psi_metrics(
    lines: list[str],
    prefix: str,
    before: dict[str, Any],
    after: dict[str, Any],
    metric: str,
) -> None:
    before_psi = before.get(metric)
    after_psi = after.get(metric)
    for pressure_kind in ("some", "full"):
        before_kind = before_psi.get(pressure_kind) if isinstance(before_psi, dict) else None
        after_kind = after_psi.get(pressure_kind) if isinstance(after_psi, dict) else None
        for average in PSI_AVERAGES:
            value = after_kind.get(average) if isinstance(after_kind, dict) else None
            lines.append(
                f"{prefix}_{metric}_{pressure_kind}_{average}: "
                f"{value if value is not None else 'UNAVAILABLE'}"
            )
        total_delta = counter_delta(before_kind, after_kind, "total")
        lines.append(
            f"{prefix}_{metric}_{pressure_kind}_total_delta_usec: "
            f"{total_delta if total_delta is not None else 'UNAVAILABLE'}"
        )


def render_memory_stat_metrics(
    lines: list[str], prefix: str, before: dict[str, Any], after: dict[str, Any]
) -> None:
    for key in MEMORY_STAT_COUNTER_KEYS:
        start_value = counter_at(before, "memory_stat", key)
        end_value = counter_at(after, "memory_stat", key)
        delta = counter_delta(before.get("memory_stat"), after.get("memory_stat"), key)
        lines.extend([
            f"{prefix}_memory_stat_{key}_start_pages: "
            f"{start_value if start_value is not None else 'UNAVAILABLE'}",
            f"{prefix}_memory_stat_{key}_end_pages: "
            f"{end_value if end_value is not None else 'UNAVAILABLE'}",
            f"{prefix}_memory_stat_{key}_delta_pages: "
            f"{delta if delta is not None else 'UNAVAILABLE'}",
        ])


def render_report(
    *,
    collected_at: str,
    environment: str,
    catalogue_state: str,
    cgroup_state: str,
    root_state: str,
    slices: dict[str, dict[str, Any]],
    system_ancestors: dict[str, dict[str, Any]],
    before: dict[str, dict[str, Any]],
    after: dict[str, dict[str, Any]],
    sample_window_ms: int,
    sample_target_seconds: int,
    unit_sample_window_ms: int,
    oomd: dict[str, Any],
    unit_baseline_scan_states: dict[str, str],
    unit_scan_states: dict[str, str],
    unit_counts: dict[str, dict[str, int]],
    unclassified_scopes: int,
) -> str:
    lines = [
        "AUDITORIA SANITIZADA — RUNTIME DA POLÍTICA DE APLICATIVOS",
        f"Coletado em UTC: {collected_at}",
        "Escopo: systemd --user, cgroup v2 e systemd-oomd; consulta sem controle de unidades.",
        "",
        "PRÉ-CONDIÇÕES",
        f"user_manager_environment: {environment}",
        f"catalogue_validation: {catalogue_state}",
        f"cgroup_v2: {cgroup_state}",
        f"user_cgroup_root: {root_state}",
        f"sample_target_seconds: {sample_target_seconds}",
        f"sample_window_ms: {sample_window_ms}",
        f"unit_sample_window_ms: {unit_sample_window_ms}",
        "",
        "SLICE POLICY — PROPRIEDADES EFETIVAS",
    ]
    cgroup_policies: list[str] = []
    for code in SLICE_EXPECTATIONS:
        item = slices.get(code, {})
        start = before.get(code, {})
        end = after.get(code, {})
        c_policy = cgroup_policy_state(code, end)
        cgroup_policies.append(c_policy)
        lines.extend([
            f"slice_{code.lower()}_query: {item.get('query_state', 'NOT_RUN')}",
            f"slice_{code.lower()}_policy: {item.get('policy_state', 'UNVERIFIED')}",
            f"slice_{code.lower()}_path: {item.get('path_state', 'UNVERIFIED')}",
            f"slice_{code.lower()}_cgroup_policy: {c_policy}",
            f"slice_{code.lower()}_memory_low_property_bytes: {item.get('memory_low_property', 'UNAVAILABLE')}",
            f"slice_{code.lower()}_memory_low_cgroup_bytes: {end.get('memory_low_bytes', 'UNAVAILABLE')}",
            f"slice_{code.lower()}_memory_current_start_bytes: {start.get('memory_current_bytes', 'UNAVAILABLE')}",
            f"slice_{code.lower()}_memory_current_end_bytes: {end.get('memory_current_bytes', 'UNAVAILABLE')}",
            f"slice_{code.lower()}_memory_current_delta_bytes: {signed_gauge_delta(start.get('memory_current_bytes'), end.get('memory_current_bytes')) if signed_gauge_delta(start.get('memory_current_bytes'), end.get('memory_current_bytes')) is not None else 'UNAVAILABLE'}",
            f"slice_{code.lower()}_memory_swap_current_end_bytes: {end.get('memory_swap_current_bytes', 'UNAVAILABLE')}",
            f"slice_{code.lower()}_cpu_weight_cgroup: {end.get('cpu_weight', 'UNAVAILABLE')}",
            f"slice_{code.lower()}_io_default_weight_cgroup: {end.get('io_default_weight', 'UNAVAILABLE')}",
        ])
        render_event_deltas(lines, f"slice_{code.lower()}", start, end)
        cpu_delta = counter_delta(start.get("cpu_stat"), end.get("cpu_stat"), "usage_usec")
        throttle_delta = counter_delta(start.get("cpu_stat"), end.get("cpu_stat"), "nr_throttled")
        io_read_delta = counter_delta(start.get("io_stat"), end.get("io_stat"), "rbytes")
        io_write_delta = counter_delta(start.get("io_stat"), end.get("io_stat"), "wbytes")
        lines.extend([
            f"slice_{code.lower()}_cpu_usage_delta_usec: {cpu_delta if cpu_delta is not None else 'UNAVAILABLE'}",
            f"slice_{code.lower()}_cpu_throttled_periods_delta: {throttle_delta if throttle_delta is not None else 'UNAVAILABLE'}",
            f"slice_{code.lower()}_io_read_delta_bytes: {io_read_delta if io_read_delta is not None else 'UNAVAILABLE'}",
            f"slice_{code.lower()}_io_write_delta_bytes: {io_write_delta if io_write_delta is not None else 'UNAVAILABLE'}",
        ])
        render_psi_metrics(lines, f"slice_{code.lower()}", start, end, "memory_pressure")
        render_psi_metrics(lines, f"slice_{code.lower()}", start, end, "cpu_pressure")
        render_memory_stat_metrics(lines, f"slice_{code.lower()}", start, end)
        states = end.get("read_states", {})
        for metric in ("memory_events", "memory_events_local", "memory_stat", "cpu_pressure"):
            lines.append(
                f"slice_{code.lower()}_{metric}_read_state: "
                f"{states.get(metric, 'UNAVAILABLE')}"
            )
        lines.append(f"slice_{code.lower()}_metric_read_failures: {sum(value not in {'PASS', 'MISSING'} for value in states.values())}")
    lines.extend([
        "",
        "HIERARQUIA SYSTEM MANAGER — MEMORYLOW",
    ])
    system_policy_ok = True
    for code in SYSTEM_ANCESTOR_CODES:
        item = system_ancestors.get(code, {})
        snapshot = after.get(code, {})
        aligned = (
            item.get("query_state") == "PASS"
            and item.get("policy_state") == "ALIGNED"
            and snapshot.get("memory_low_bytes") == SYSTEM_BUDGET_BYTES
        )
        system_policy_ok = system_policy_ok and aligned
        lines.extend([
            f"system_{code.lower()}_query: {item.get('query_state', 'NOT_RUN')}",
            f"system_{code.lower()}_policy: {item.get('policy_state', 'UNVERIFIED')}",
            f"system_{code.lower()}_memory_low_property_bytes: {item.get('memory_low_property', 'UNAVAILABLE')}",
            f"system_{code.lower()}_memory_low_cgroup_bytes: {snapshot.get('memory_low_bytes', 'UNAVAILABLE')}",
            f"system_{code.lower()}_memory_current_start_bytes: {before.get(code, {}).get('memory_current_bytes', 'UNAVAILABLE')}",
            f"system_{code.lower()}_memory_current_end_bytes: {snapshot.get('memory_current_bytes', 'UNAVAILABLE')}",
            f"system_{code.lower()}_memory_current_delta_bytes: {signed_gauge_delta(before.get(code, {}).get('memory_current_bytes'), snapshot.get('memory_current_bytes')) if signed_gauge_delta(before.get(code, {}).get('memory_current_bytes'), snapshot.get('memory_current_bytes')) is not None else 'UNAVAILABLE'}",
        ])
        start_snapshot = before.get(code, {})
        prefix = f"system_{code.lower()}"
        render_event_deltas(lines, prefix, start_snapshot, snapshot)
        render_psi_metrics(lines, prefix, start_snapshot, snapshot, "memory_pressure")
        render_psi_metrics(lines, prefix, start_snapshot, snapshot, "cpu_pressure")
        render_memory_stat_metrics(lines, prefix, start_snapshot, snapshot)
        states = snapshot.get("read_states", {})
        for metric in ("memory_events", "memory_events_local", "memory_stat", "cpu_pressure", "memory_pressure"):
            lines.append(
                f"{prefix}_{metric}_read_state: "
                f"{states.get(metric, 'UNAVAILABLE')}"
            )
    lines.extend([
        "",
        "OOMD — TOPOLOGIA EFETIVA",
        f"oomd_dump: {oomd.get('state', 'NOT_RUN')}",
        f"oomd_user_memory_monitor_count: {oomd.get('memory_count', 'UNAVAILABLE')}",
        f"oomd_user_swap_monitor_count: {oomd.get('swap_count', 'UNAVAILABLE')}",
        f"oomd_topology: {oomd.get('topology', 'UNVERIFIED')}",
        "",
        "UNIDADES — AGRUPAMENTO PELO CATÁLOGO",
        f"scope_baseline_scan: {unit_baseline_scan_states.get('scope', 'NOT_RUN')}",
        f"service_baseline_scan: {unit_baseline_scan_states.get('service', 'NOT_RUN')}",
        f"scope_scan: {unit_scan_states.get('scope', 'NOT_RUN')}",
        f"service_scan: {unit_scan_states.get('service', 'NOT_RUN')}",
        f"unit_metric_interval_state: {unit_interval_scan_state(unit_baseline_scan_states, unit_scan_states)}",
        f"scope_unclassified_total: {unclassified_scopes}",
        "",
    ])
    lines.extend(render_group_counts(unit_counts))
    no_unit_drift = all(
        item["query_failed"] == 0 and item["policy_divergent"] == 0 and item["policy_unverified"] == 0
        for item in unit_counts.values()
    )
    slice_policy_ok = all(
        slices.get(code, {}).get("query_state") == "PASS"
        and slices.get(code, {}).get("policy_state") == "ALIGNED"
        and slices.get(code, {}).get("path_state") == "ALIGNED"
        for code in SLICE_EXPECTATIONS
    )
    cgroup_policy_ok = all(value == "ALIGNED" for value in cgroup_policies)
    overall = (
        environment == "READY" and catalogue_state == "PASS" and cgroup_state == "READY"
        and root_state == "READY" and slice_policy_ok and cgroup_policy_ok and system_policy_ok
        and oomd.get("topology") == "EXPECTED"
        and unit_scan_states.get("scope") == "PASS"
        and unit_scan_states.get("service") == "PASS"
        and no_unit_drift
    )
    lines.extend([
        "",
        "GARANTIAS DE PRIVACIDADE E ESCOPO",
        "unit_names_written: NO",
        "dynamic_unit_identifiers_or_pids_written: NO",
        "control_group_paths_or_user_ids_written: NO",
        "device_numbers_or_device_names_written: NO",
        "process_names_arguments_or_descriptions_written: NO",
        "raw_systemd_or_oomctl_output_written: NO",
        "raw_cgroup_file_contents_written: NO",
        "environment_values_written: NO",
        "root_or_system_manager_commands_invoked: NO",
        "install_rollback_recovery_or_daemon_reload_attempted: NO",
        "unit_start_stop_restart_or_property_set_attempted: NO",
        "persistent_configuration_changed: NO",
        "runtime_configuration_changed: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if overall else "REVIEW_REQUIRED"),
        "",
        "INTERPRETAÇÃO",
        "- memory.current, swap e médias PSI são fotografias; CPU/I/O, memory.events e memory.stat são contadores cumulativos amostrados na janela indicada.",
        "- O relatório separa PASS/MISSING/UNAVAILABLE/INVALID/UNSAFE/OTHER para memory.current, cpu.stat e io.stat em cada grupo de unidades, sem nomes dinâmicos.",
        "- Os campos cumulativos por unidade são fotografias finais; os campos *_delta_* comparam snapshots da mesma unidade ativa.",
        "- Um delta por unidade só é aceito quando nome interno, ControlGroup e InvocationID coincidem nas duas pontas; novas, encerradas, reiniciadas e identidades não verificadas são contadas separadamente.",
        "- unit_sample_window_ms é o envelope das duas varreduras de unidades e inclui o custo das consultas; não é uma janela individual perfeitamente sincronizada por unidade.",
        "- Deltas por unidade são contadores de cgroup e não devem ser somados aos deltas das slices/ancestrais, que podem incluir descendentes; pgscan/pgsteal e workingset_refault são contadores de páginas, não bytes.",
        "- Os totais por grupo agregam somente unidades que correspondem ao catálogo; identificadores são descartados.",
        "- Serviços/scopes app-* sem override explícito usam o grupo padrão do catálogo, classificados separadamente como DEFAULT_SERVICE/DEFAULT_SCOPE.",
        "- Unidades fora de app- sem regra declarada são omitidas individualmente; somente agregados são preservados.",
        "- Divergências entre valores efetivos e catálogo são evidências para revisão, não autorização para editar o TOML.",
        "- A coleta não prova que um aplicativo sem unidade systemd allowlisted não tenha processos/serviços auxiliares.",
        "- Nenhuma unidade, propriedade, cgroup ou configuração é alterada.",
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
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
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


def validate_sample_target_seconds(seconds: int) -> int:
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise ValueError("duration must be an integer number of seconds")
    if not MIN_SAMPLE_TARGET_SECONDS <= seconds <= MAX_SAMPLE_TARGET_SECONDS:
        raise ValueError(
            f"duration must be between {MIN_SAMPLE_TARGET_SECONDS} and "
            f"{MAX_SAMPLE_TARGET_SECONDS} seconds"
        )
    return seconds


def parse_sample_target_argument(value: str) -> int:
    try:
        seconds = int(value, 10)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("duration must be an integer number of seconds") from exc
    try:
        return validate_sample_target_seconds(seconds)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sanitized, read-only runtime audit of the installed application policy.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--duration-seconds",
        type=parse_sample_target_argument,
        default=DEFAULT_SAMPLE_TARGET_SECONDS,
        metavar="SECONDS",
        help=(
            "sampling window in seconds "
            f"({MIN_SAMPLE_TARGET_SECONDS}..{MAX_SAMPLE_TARGET_SECONDS}; "
            f"default {DEFAULT_SAMPLE_TARGET_SECONDS})"
        ),
    )
    return parser


def collect(*, sample_target_seconds: int = DEFAULT_SAMPLE_TARGET_SECONDS) -> str:
    target_seconds = validate_sample_target_seconds(sample_target_seconds)
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home) or "\r" in str(home):
        raise RuntimeError("unsafe home context")
    env = minimal_environment(home)
    environment = environment_state(env)
    catalogue_state, module, catalogue, patterns = load_catalogue()
    cgroup_state = "READY" if (CGROUP_ROOT / "cgroup.controllers").is_file() else "UNAVAILABLE"

    slices: dict[str, dict[str, Any]] = {}
    system_ancestors: dict[str, dict[str, Any]] = {}
    before: dict[str, dict[str, Any]] = {}
    after: dict[str, dict[str, Any]] = {}
    root_state = "NOT_RUN"
    oomd = {"state": "NOT_RUN", "topology": "UNVERIFIED", "memory_count": None, "swap_count": None}
    scan_states = {"scope": "NOT_RUN", "service": "NOT_RUN"}
    unit_counts = empty_unit_counts()
    unit_baseline_scan_states = {"scope": "NOT_RUN", "service": "NOT_RUN"}
    unit_baseline_samples: dict[str, dict[str, dict[str, Any]]] = {"scope": {}, "service": {}}
    unit_scan_states = {"scope": "NOT_RUN", "service": "NOT_RUN"}
    unit_final_samples: dict[str, dict[str, dict[str, Any]]] = {"scope": {}, "service": {}}
    unclassified_scopes = 0
    sample_window_ms = 0
    unit_sample_window_ms = 0
    sample_target_seconds = 0

    if environment == "READY" and catalogue_state == "PASS" and cgroup_state == "READY":
        system_ancestors = query_system_ancestors(os.getuid(), env=env)
        for code in SLICE_EXPECTATIONS:
            slices[code] = query_slice(code, env=env)
        root_cgroup = slices.get("ROOT", {}).get("control_group", "")
        if safe_control_group(root_cgroup) is not None:
            root_state = "READY"
            validate_slice_paths(slices, root_cgroup)
            sample_target_seconds = target_seconds
            unit_sample_started = time.monotonic()
            for unit_type in ("scope", "service"):
                (
                    unit_baseline_scan_states[unit_type],
                    _baseline_counts,
                    _baseline_unclassified,
                    unit_baseline_samples[unit_type],
                ) = scan_runtime_units(
                    unit_type, env=env, module=module, catalogue=catalogue,
                    patterns=patterns, root_cgroup=root_cgroup,
                )
            start = time.monotonic()
            sample_targets = {
                **system_ancestors,
                **slices,
            }
            before = {
                code: cgroup_snapshot(
                    item["control_group"],
                    expected_root=None if code in SYSTEM_ANCESTOR_CODES else root_cgroup,
                )
                for code, item in sample_targets.items()
                if item.get("query_state") == "PASS"
            }
            time.sleep(target_seconds)
            after = {
                code: cgroup_snapshot(
                    item["control_group"],
                    expected_root=None if code in SYSTEM_ANCESTOR_CODES else root_cgroup,
                )
                for code, item in sample_targets.items()
                if item.get("query_state") == "PASS"
            }
            sample_window_ms = max(0, round((time.monotonic() - start) * 1000))
            app_cgroup = slices.get("APP", {}).get("control_group", "")
            oomd = query_oomd(env, root_cgroup, app_cgroup)
            if module is not None and catalogue is not None:
                for unit_type in ("scope", "service"):
                    (
                        scan_states[unit_type],
                        scan_counts,
                        unknown,
                        unit_final_samples[unit_type],
                    ) = scan_runtime_units(
                        unit_type, env=env, module=module, catalogue=catalogue,
                        patterns=patterns, root_cgroup=root_cgroup,
                    )
                    merge_unit_counts(unit_counts, scan_counts, unit_type)
                    if unit_type == "scope":
                        unclassified_scopes = unknown
                apply_unit_interval_metrics(
                    unit_counts,
                    unit_baseline_samples,
                    unit_final_samples,
                    unit_baseline_scan_states,
                    scan_states,
                )
            unit_sample_window_ms = max(
                0, round((time.monotonic() - unit_sample_started) * 1000)
            )
        else:
            root_state = "UNAVAILABLE"

    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        environment=environment,
        catalogue_state=catalogue_state,
        cgroup_state=cgroup_state,
        root_state=root_state,
        slices=slices,
        system_ancestors=system_ancestors,
        before=before,
        after=after,
        sample_window_ms=sample_window_ms,
        sample_target_seconds=sample_target_seconds,
        unit_sample_window_ms=unit_sample_window_ms,
        oomd=oomd,
        unit_baseline_scan_states=unit_baseline_scan_states,
        unit_scan_states=scan_states,
        unit_counts=unit_counts,
        unclassified_scopes=unclassified_scopes,
    )


def main(argv: list[str] | None = None) -> int:
    parser = build_argument_parser()
    arguments = parser.parse_args(argv)
    try:
        report = collect(sample_target_seconds=arguments.duration_seconds)
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria runtime não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma unidade, propriedade, configuração ou cgroup foi alterado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
