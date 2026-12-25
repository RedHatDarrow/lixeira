#!/usr/bin/env python3
"""Read-only, privacy-preserving localization of sustained I/O PSI."""
from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import os
import pwd
import select
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).absolute().parents[2]
OBSERVER_PATH = PROJECT_ROOT / "tools" / "info" / "020_observar_responsividade_readonly.py"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "025_diagnosticar_psi_io_unidades"
PROC_PRESSURE_ROOT = Path("/proc/pressure")

GROUP_CODES = ("ROOT", "SESSION", "APP", "APP_GRAPHICAL", "APP_INTERACTIVE", "SESSION_GRAPHICAL")
UNIT_TYPES = ("SERVICE", "SCOPE")
UNIT_GROUPS = ("GRAPHICAL", "INTERACTIVE", "SESSION_GRAPHICAL", "OTHER")
GLOBAL_RESOURCES = ("CPU", "MEMORY", "IO")
DEFAULT_DURATION_SECONDS = 600
MIN_DURATION_SECONDS = 300
MAX_DURATION_SECONDS = 900
DEFAULT_INTERVAL_SECONDS = 10
MIN_INTERVAL_SECONDS = 5
MAX_INTERVAL_SECONDS = 30
MAX_PROC_FILE_BYTES = 8192

GLOBAL_COLUMNS = (
    "sample_index", "elapsed_ms", "resource", "read_state",
    "some_avg10", "some_avg300", "full_avg10", "full_avg300",
    "some_delta_usec", "full_delta_usec",
)
SLICE_COLUMNS = (
    "sample_index", "elapsed_ms", "group", "read_state",
    "some_avg10", "some_avg300", "full_avg10", "full_avg300",
    "some_delta_usec", "full_delta_usec",
)
UNIT_COLUMNS = (
    "sample_index", "elapsed_ms", "unit_type", "group",
    "baseline_unique_cgroups", "duplicate_cgroup_aliases", "ambiguous_cgroup_group",
    "io_pressure_pass", "missing", "unavailable", "invalid", "unsafe", "other",
    "some_avg10_median", "some_avg10_p95", "some_avg10_max",
    "full_avg10_median", "full_avg10_p95", "full_avg10_max",
    "some_avg300_p95", "some_avg300_max",
    "full_avg300_p95", "full_avg300_max",
    "full_avg10_ge50_units", "full_avg10_ge90_units",
    "max_some_delta_usec", "max_full_delta_usec",
    "counter_reset_units", "counter_unavailable_units",
)
MARKER_LABELS = {
    0: "NORMAL",
    1: "MINOR_DELAY",
    2: "NOTICEABLE_LAG",
    3: "SEVERE_STALL",
}


def validate_duration_seconds(seconds: int) -> int:
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise ValueError("duration must be an integer")
    if not MIN_DURATION_SECONDS <= seconds <= MAX_DURATION_SECONDS:
        raise ValueError("duration outside allowed range")
    return seconds


def validate_interval_seconds(seconds: int) -> int:
    if isinstance(seconds, bool) or not isinstance(seconds, int):
        raise ValueError("interval must be an integer")
    if not MIN_INTERVAL_SECONDS <= seconds <= MAX_INTERVAL_SECONDS:
        raise ValueError("interval outside allowed range")
    return seconds


def parse_marker_line(line: str) -> int | str | None:
    if not isinstance(line, str):
        return None
    value = line.strip()
    if value in {"0", "1", "2", "3"}:
        return int(value)
    if value.casefold() == "q":
        return "QUIT"
    return None


def parse_bounded_integer(value: str, *, label: str, minimum: int, maximum: int) -> int:
    try:
        number = int(value, 10)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError(label + " must be an integer") from exc
    if not minimum <= number <= maximum:
        raise argparse.ArgumentTypeError(
            label + " must be between " + str(minimum) + " and " + str(maximum)
        )
    return number


def load_observer() -> Any:
    if OBSERVER_PATH.is_symlink() or not OBSERVER_PATH.is_file():
        raise RuntimeError("base observer unavailable")
    spec = importlib.util.spec_from_file_location("io_psi_unit_observer_base", OBSERVER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("base observer unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def read_proc_pressure(base: Any, resource: str) -> tuple[str, dict[str, Any] | None]:
    if resource.lower() not in {"cpu", "memory", "io"}:
        raise ValueError("resource not allowlisted")
    directory_fd = -1
    file_fd = -1
    try:
        directory_fd = os.open(PROC_PRESSURE_ROOT, base.DIR_FLAGS)
        if not stat.S_ISDIR(os.fstat(directory_fd).st_mode):
            return "UNSAFE_PATH", None
        file_fd = os.open(resource.lower(), base.FILE_FLAGS, dir_fd=directory_fd)
        before = os.fstat(file_fd)
        if not stat.S_ISREG(before.st_mode):
            return "UNEXPECTED_TYPE", None
        chunks: list[bytes] = []
        total = 0
        while True:
            block = os.read(file_fd, min(4096, MAX_PROC_FILE_BYTES + 1 - total))
            if not block:
                break
            chunks.append(block)
            total += len(block)
            if total > MAX_PROC_FILE_BYTES:
                return "OUTPUT_LIMIT", None
        after = os.fstat(file_fd)
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            return "CHANGED_DURING_READ", None
        try:
            raw = b"".join(chunks).decode("ascii").strip()
        except UnicodeError:
            return "INVALID_ENCODING", None
        parsed = base.parse_psi(raw)
        return ("PASS", parsed) if parsed is not None else ("INVALID", None)
    except FileNotFoundError:
        return "MISSING", None
    except PermissionError:
        return "PERMISSION_DENIED", None
    except OSError:
        return "UNAVAILABLE", None
    finally:
        if file_fd >= 0:
            os.close(file_fd)
        if directory_fd >= 0:
            os.close(directory_fd)


def read_io_pressure(base: Any, control_group: str, expected_root: str) -> tuple[str, dict[str, Any] | None]:
    state, raw = base.read_cgroup_file(
        control_group, "io.pressure", expected_root=expected_root
    )
    if state != "PASS":
        return state, None
    parsed = base.parse_psi(raw)
    return ("PASS", parsed) if parsed is not None else ("INVALID", None)


def state_bucket(state: str) -> str:
    if state == "PASS":
        return "pass"
    if state == "MISSING":
        return "missing"
    if state in {"UNAVAILABLE", "PERMISSION_DENIED"}:
        return "unavailable"
    if state in {"INVALID", "INVALID_ENCODING"}:
        return "invalid"
    if state in {"UNSAFE_PATH", "UNEXPECTED_TYPE"}:
        return "unsafe"
    return "other"


def psi_value(snapshot: dict[str, Any] | None, kind: str, key: str) -> float | int | None:
    if not isinstance(snapshot, dict):
        return None
    line = snapshot.get(kind)
    if not isinstance(line, dict):
        return None
    value = line.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    return value


def counter_delta(
    previous: dict[str, Any] | None,
    current: dict[str, Any] | None,
    kind: str,
) -> str:
    if previous is None or current is None:
        return "BASELINE"
    before = psi_value(previous, kind, "total")
    after = psi_value(current, kind, "total")
    if not isinstance(before, int) or not isinstance(after, int):
        return "UNAVAILABLE"
    if after < before:
        return "RESET"
    return str(after - before)


def percentile(values: list[float], fraction: float) -> str:
    if not values:
        return "UNAVAILABLE"
    ordered = sorted(values)
    index = int((len(ordered) - 1) * fraction + 0.999999)
    index = min(max(index, 0), len(ordered) - 1)
    return "{:.3f}".format(ordered[index])


def average_text(snapshot: dict[str, Any] | None, kind: str, key: str) -> str:
    value = psi_value(snapshot, kind, key)
    return "{:.3f}".format(value) if value is not None else "UNAVAILABLE"


def scan_active_units(
    base: Any,
    *,
    env: dict[str, str],
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
    root_cgroup: str,
) -> tuple[dict[str, str], dict[str, dict[str, dict[str, Any]]], dict[str, int]]:
    states: dict[str, str] = {}
    samples: dict[str, dict[str, dict[str, Any]]] = {"service": {}, "scope": {}}
    summary = {
        "unclassified_scopes": 0,
        "service_query_failed": 0,
        "scope_query_failed": 0,
        "matched_units_total": 0,
        "active_units_total": 0,
    }
    for unit_type in ("scope", "service"):
        state, counts, unknown, current = base.scan_runtime_units(
            unit_type,
            env=env,
            module=module,
            catalogue=catalogue,
            patterns=patterns,
            root_cgroup=root_cgroup,
        )
        states[unit_type] = state
        if unit_type == "scope":
            summary["unclassified_scopes"] = unknown
        summary[unit_type + "_query_failed"] = sum(
            item.get("query_failed", 0) for item in counts.values()
        )
        summary["matched_units_total"] += sum(
            item.get("count", 0) for item in counts.values()
        )
        summary["active_units_total"] += len(current)
        samples[unit_type] = current
    return states, samples, summary


def unit_identity_summary(
    before: dict[str, dict[str, dict[str, Any]]],
    after: dict[str, dict[str, dict[str, Any]]],
    before_states: dict[str, str],
    after_states: dict[str, str],
) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for unit_type in ("service", "scope"):
        for group in UNIT_GROUPS:
            result[unit_type + "_" + group] = {
                "baseline": 0, "final": 0, "paired": 0, "new": 0, "ended": 0,
                "recreated": 0, "group_changed": 0, "identity_unverified": 0,
            }
        if before_states.get(unit_type) != "PASS" or after_states.get(unit_type) != "PASS":
            continue
        old = before.get(unit_type, {})
        new = after.get(unit_type, {})
        for sample in old.values():
            group = sample.get("group", "OTHER")
            if group not in UNIT_GROUPS:
                group = "OTHER"
            result[unit_type + "_" + group]["baseline"] += 1
        for sample in new.values():
            group = sample.get("group", "OTHER")
            if group not in UNIT_GROUPS:
                group = "OTHER"
            result[unit_type + "_" + group]["final"] += 1
        for name in old.keys() - new.keys():
            group = old[name].get("group", "OTHER")
            result[unit_type + "_" + (group if group in UNIT_GROUPS else "OTHER")]["ended"] += 1
        for name in new.keys() - old.keys():
            group = new[name].get("group", "OTHER")
            result[unit_type + "_" + (group if group in UNIT_GROUPS else "OTHER")]["new"] += 1
        for name in old.keys() & new.keys():
            first = old[name]
            last = new[name]
            old_group = first.get("group", "OTHER")
            new_group = last.get("group", "OTHER")
            bucket = new_group if new_group in UNIT_GROUPS else "OTHER"
            item = result[unit_type + "_" + bucket]
            if old_group != new_group:
                item["group_changed"] += 1
                continue
            first_id = first.get("invocation_id")
            last_id = last.get("invocation_id")
            if (
                not isinstance(first_id, str)
                or not isinstance(last_id, str)
                or len(first_id) != 32
                or len(last_id) != 32
            ):
                item["identity_unverified"] += 1
            elif (
                first_id != last_id
                or first.get("control_group") != last.get("control_group")
            ):
                item["recreated"] += 1
            else:
                item["paired"] += 1
    return result


def make_unit_targets(
    samples: dict[str, dict[str, dict[str, Any]]],
    expected_root: str,
    base: Any,
) -> list[dict[str, Any]]:
    targets: list[dict[str, Any]] = []
    by_cgroup: dict[tuple[str, str], dict[str, Any]] = {}
    unsafe_index = 0
    for unit_type in ("service", "scope"):
        for _name, sample in samples.get(unit_type, {}).items():
            group = sample.get("group", "OTHER")
            if group not in UNIT_GROUPS:
                group = "OTHER"
            control_group = sample.get("control_group", "")
            safe = base.safe_control_group(control_group, expected_root)
            if safe is None:
                unsafe_index += 1
                targets.append({
                    "unit_type": unit_type.upper(),
                    "group": group,
                    "control_group": "",
                    "safe": False,
                    "ambiguous": False,
                    "alias_count": 0,
                    "unit_key": (unit_type, "UNSAFE_" + str(unsafe_index)),
                })
                continue
            identity = (unit_type, control_group)
            previous = by_cgroup.get(identity)
            if previous is not None:
                previous["alias_count"] += 1
                if previous["group"] != group:
                    previous["group"] = "OTHER"
                    previous["ambiguous"] = True
                continue
            target = {
                "unit_type": unit_type.upper(),
                "group": group,
                "control_group": control_group,
                "safe": True,
                "ambiguous": False,
                "alias_count": 0,
                "unit_key": identity,
            }
            by_cgroup[identity] = target
            targets.append(target)
    return targets

def aggregate_unit_sample(
    targets: list[dict[str, Any]],
    base: Any,
    root_cgroup: str,
    previous_totals: dict[tuple[str, str], tuple[int, int]],
) -> list[dict[str, str]]:
    buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for unit_type in UNIT_TYPES:
        for group in UNIT_GROUPS:
            buckets[(unit_type, group)] = {
                "target": 0,
                "duplicate_aliases": 0,
                "ambiguous_targets": 0,
                "states": {key: 0 for key in ("pass", "missing", "unavailable", "invalid", "unsafe", "other")},
                "some10": [], "full10": [], "some300": [], "full300": [],
                "some_ge50": 0, "full_ge50": 0, "full_ge90": 0,
                "max_some_delta": None, "max_full_delta": None,
                "resets": 0, "delta_unavailable": 0,
            }
    for target in targets:
        bucket = buckets[(target["unit_type"], target["group"])]
        bucket["target"] += 1
        bucket["duplicate_aliases"] += int(target.get("alias_count", 0))
        bucket["ambiguous_targets"] += int(bool(target.get("ambiguous")))
        if target.get("ambiguous"):
            state, parsed = "OTHER", None
        elif not target["safe"]:
            state, parsed = "UNSAFE_PATH", None
        else:
            state, parsed = read_io_pressure(base, target["control_group"], root_cgroup)
        bucket["states"][state_bucket(state)] += 1
        if state != "PASS" or parsed is None:
            if state_bucket(state) != "missing":
                bucket["delta_unavailable"] += 1
            continue
        some10 = psi_value(parsed, "some", "avg10")
        full10 = psi_value(parsed, "full", "avg10")
        some300 = psi_value(parsed, "some", "avg300")
        full300 = psi_value(parsed, "full", "avg300")
        if some10 is not None:
            bucket["some10"].append(float(some10))
            if some10 >= 50:
                bucket["some_ge50"] += 1
        if full10 is not None:
            bucket["full10"].append(float(full10))
            if full10 >= 50:
                bucket["full_ge50"] += 1
            if full10 >= 90:
                bucket["full_ge90"] += 1
        if some300 is not None:
            bucket["some300"].append(float(some300))
        if full300 is not None:
            bucket["full300"].append(float(full300))
        key = target["unit_key"]
        previous = previous_totals.get(key)
        current_some = psi_value(parsed, "some", "total")
        current_full = psi_value(parsed, "full", "total")
        if previous is None or not isinstance(current_some, int) or not isinstance(current_full, int):
            bucket["delta_unavailable"] += 1
        elif current_some < previous[0] or current_full < previous[1]:
            bucket["resets"] += 1
        else:
            ds = current_some - previous[0]
            df = current_full - previous[1]
            bucket["max_some_delta"] = ds if bucket["max_some_delta"] is None else max(bucket["max_some_delta"], ds)
            bucket["max_full_delta"] = df if bucket["max_full_delta"] is None else max(bucket["max_full_delta"], df)
        if isinstance(current_some, int) and isinstance(current_full, int):
            previous_totals[key] = (current_some, current_full)

    rows: list[dict[str, str]] = []
    for (unit_type, group), bucket in buckets.items():
        states = bucket["states"]
        rows.append({
            "unit_type": unit_type,
            "group": group,
            "baseline_unique_cgroups": str(bucket["target"]),
            "duplicate_cgroup_aliases": str(bucket["duplicate_aliases"]),
            "ambiguous_cgroup_group": str(bucket["ambiguous_targets"]),
            "io_pressure_pass": str(states["pass"]),
            "missing": str(states["missing"]),
            "unavailable": str(states["unavailable"]),
            "invalid": str(states["invalid"]),
            "unsafe": str(states["unsafe"]),
            "other": str(states["other"]),
            "some_avg10_median": percentile(bucket["some10"], 0.50),
            "some_avg10_p95": percentile(bucket["some10"], 0.95),
            "some_avg10_max": percentile(bucket["some10"], 1.0),
            "full_avg10_median": percentile(bucket["full10"], 0.50),
            "full_avg10_p95": percentile(bucket["full10"], 0.95),
            "full_avg10_max": percentile(bucket["full10"], 1.0),
            "some_avg300_p95": percentile(bucket["some300"], 0.95),
            "some_avg300_max": percentile(bucket["some300"], 1.0),
            "full_avg300_p95": percentile(bucket["full300"], 0.95),
            "full_avg300_max": percentile(bucket["full300"], 1.0),
            "some_avg10_ge50_units": str(bucket["some_ge50"]),
            "full_avg10_ge50_units": str(bucket["full_ge50"]),
            "full_avg10_ge90_units": str(bucket["full_ge90"]),
            "max_some_delta_usec": str(bucket["max_some_delta"]) if bucket["max_some_delta"] is not None else "UNAVAILABLE",
            "max_full_delta_usec": str(bucket["max_full_delta"]) if bucket["max_full_delta"] is not None else "UNAVAILABLE",
            "counter_reset_units": str(bucket["resets"]),
            "counter_unavailable_units": str(bucket["delta_unavailable"]),
        })
    return rows


def build_global_row(index: int, elapsed: int, resource: str, state: str,
                     parsed: dict[str, Any] | None,
                     previous: dict[str, Any] | None) -> dict[str, str]:
    return {
        "sample_index": str(index), "elapsed_ms": str(elapsed), "resource": resource,
        "read_state": state,
        "some_avg10": average_text(parsed, "some", "avg10"),
        "some_avg300": average_text(parsed, "some", "avg300"),
        "full_avg10": "NOT_APPLICABLE" if resource == "CPU" else average_text(parsed, "full", "avg10"),
        "full_avg300": "NOT_APPLICABLE" if resource == "CPU" else average_text(parsed, "full", "avg300"),
        "some_delta_usec": counter_delta(previous, parsed, "some"),
        "full_delta_usec": counter_delta(previous, parsed, "full") if resource != "CPU" else "NOT_APPLICABLE",
    }


def build_slice_row(index: int, elapsed: int, group: str, state: str,
                    parsed: dict[str, Any] | None,
                    previous: dict[str, Any] | None) -> dict[str, str]:
    return {
        "sample_index": str(index), "elapsed_ms": str(elapsed), "group": group,
        "read_state": state,
        "some_avg10": average_text(parsed, "some", "avg10"),
        "some_avg300": average_text(parsed, "some", "avg300"),
        "full_avg10": average_text(parsed, "full", "avg10"),
        "full_avg300": average_text(parsed, "full", "avg300"),
        "some_delta_usec": counter_delta(previous, parsed, "some"),
        "full_delta_usec": counter_delta(previous, parsed, "full"),
    }


def collect_window(
    *,
    sample_once: Callable[[int, int], dict[str, list[dict[str, str]]]],
    duration_seconds: int,
    interval_seconds: int,
    input_stream: Any = None,
    clock: Callable[[], float] = time.monotonic,
    waiter: Callable[[Any, float], str | None] | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    duration = validate_duration_seconds(duration_seconds)
    interval = validate_interval_seconds(interval_seconds)
    if waiter is None:
        waiter = load_observer().wait_for_input
    started = clock()
    deadline = started + duration
    series = {"global": [], "slices": [], "units": []}
    markers: list[dict[str, int]] = []
    sample_cycles = 0
    skipped = 0
    invalid_markers = 0
    input_open = input_stream is not None
    input_state = "OPEN" if input_open else "NOT_USED"
    stop_reason = "DURATION_REACHED"

    def capture() -> None:
        nonlocal sample_cycles
        index = sample_cycles + 1
        elapsed = max(0, round((clock() - started) * 1000))
        result = sample_once(index, elapsed)
        for key in series:
            series[key].extend(result.get(key, []))
        sample_cycles += 1
        if progress is not None:
            progress(sample_cycles, max(0, round((clock() - started) * 1000)))

    try:
        capture()
        next_due = min(started + interval, deadline)
        while True:
            now = clock()
            if now < next_due:
                try:
                    line = waiter(input_stream if input_open else None, next_due - now)
                except KeyboardInterrupt:
                    stop_reason = "INTERRUPTED"
                    break
                if line == "":
                    input_open = False
                    input_state = "CLOSED"
                    continue
                if line is None:
                    continue
                marker = parse_marker_line(line)
                if marker == "QUIT":
                    stop_reason = "USER_STOP"
                    break
                if marker is None:
                    invalid_markers += 1
                else:
                    markers.append({
                        "elapsed_ms": max(0, round((clock() - started) * 1000)),
                        "after_sample_index": sample_cycles,
                        "severity": marker,
                    })
                continue
            capture()
            now = clock()
            if now >= deadline:
                break
            next_due += interval
            while next_due < now and next_due < deadline:
                next_due += interval
                skipped += 1
            if next_due > deadline:
                next_due = deadline
    except KeyboardInterrupt:
        stop_reason = "INTERRUPTED"
    ended = clock()
    return {
        "sample_cycles": sample_cycles,
        "series": series,
        "sample_window_ms": max(0, round((ended - started) * 1000)),
        "sample_skipped_intervals": skipped,
        "markers": markers,
        "invalid_marker_total": invalid_markers,
        "input_state": input_state,
        "stop_reason": stop_reason,
        "sample_target_seconds": duration,
        "sample_interval_seconds": interval,
    }


def table_text(columns: tuple[str, ...], rows: list[dict[str, str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([row.get(column, "UNAVAILABLE") for column in columns])
    return buffer.getvalue().rstrip("\n")


def policy_lines(prefix: str, snapshot: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for code in GROUP_CODES:
        item = snapshot.get("slices", {}).get(code, {})
        lines.extend([
            prefix + "_slice_" + code.lower() + "_query: " + str(item.get("query_state", "NOT_RUN")),
            prefix + "_slice_" + code.lower() + "_policy: " + str(item.get("policy_state", "UNVERIFIED")),
            prefix + "_slice_" + code.lower() + "_path: " + str(item.get("path_state", "UNVERIFIED")),
        ])
    for code in ("USER_SLICE", "USER_UID_SLICE", "USER_MANAGER_SERVICE"):
        item = snapshot.get("system_ancestors", {}).get(code, {})
        lines.extend([
            prefix + "_system_" + code.lower() + "_query: " + str(item.get("query_state", "NOT_RUN")),
            prefix + "_system_" + code.lower() + "_policy: " + str(item.get("policy_state", "UNVERIFIED")),
        ])
    oomd = snapshot.get("oomd", {})
    lines.extend([
        prefix + "_oomd_state: " + str(oomd.get("state", "NOT_RUN")),
        prefix + "_oomd_topology: " + str(oomd.get("topology", "UNVERIFIED")),
        prefix + "_oomd_memory_monitor_count: " + str(oomd.get("memory_count", "UNAVAILABLE")),
        prefix + "_oomd_swap_monitor_count: " + str(oomd.get("swap_count", "UNAVAILABLE")),
    ])
    return lines


def render_report(
    *,
    collected_at: str,
    environment: str,
    catalogue_state: str,
    cgroup_state: str,
    preflight_state: str,
    postflight_state: str,
    root_stable: str,
    preflight: dict[str, Any],
    postflight: dict[str, Any],
    baseline_scan_states: dict[str, str],
    final_scan_states: dict[str, str],
    baseline_summary: dict[str, int],
    final_summary: dict[str, int],
    identities: dict[str, dict[str, int]],
    window: dict[str, Any],
    result_state: str,
) -> str:
    markers = window["markers"]
    counts = {severity: sum(1 for marker in markers if marker["severity"] == severity) for severity in MARKER_LABELS}
    series = window["series"]
    lines = [
        "DIAGNÓSTICO SANITIZADO — PRESSÃO DE I/O GLOBAL E POR UNIDADE",
        "Coletado em UTC: " + collected_at,
        "Escopo: PSI global, seis slices do user manager e unidades ativas allowlisted.",
        "",
        "PRÉ-CONDIÇÕES E POLÍTICA",
        "user_manager_environment: " + environment,
        "catalogue_validation: " + catalogue_state,
        "cgroup_v2: " + cgroup_state,
        "policy_preflight: " + preflight_state,
        "policy_postflight: " + postflight_state,
        "root_cgroup_path_stable: " + root_stable,
    ]
    lines.extend(policy_lines("preflight", preflight))
    lines.extend(policy_lines("postflight", postflight))
    lines.extend([
        "",
        "VARREDURA DE UNIDADES — SOMENTE CONTAGENS",
        "baseline_scope_scan: " + baseline_scan_states.get("scope", "NOT_RUN"),
        "baseline_service_scan: " + baseline_scan_states.get("service", "NOT_RUN"),
        "final_scope_scan: " + final_scan_states.get("scope", "NOT_RUN"),
        "final_service_scan: " + final_scan_states.get("service", "NOT_RUN"),
    ])
    for prefix, summary in (("baseline", baseline_summary), ("final", final_summary)):
        for key, value in summary.items():
            lines.append(prefix + "_" + key + ": " + str(value))
    for key, values in identities.items():
        lines.append("identity_" + key.lower() + ": " + ",".join(
            name + "=" + str(values[name]) for name in (
                "baseline", "final", "paired", "new", "ended",
                "recreated", "group_changed", "identity_unverified",
            )
        ))
    lines.extend([
        "",
        "JANELA",
        "sample_target_seconds: " + str(window["sample_target_seconds"]),
        "sample_interval_seconds: " + str(window["sample_interval_seconds"]),
        "sample_window_ms: " + str(window["sample_window_ms"]),
        "sample_cycles: " + str(window["sample_cycles"]),
        "sample_skipped_intervals: " + str(window["sample_skipped_intervals"]),
        "sampling_stop_reason: " + window["stop_reason"],
        "marker_input_state: " + window["input_state"],
        "invalid_marker_total: " + str(window["invalid_marker_total"]),
        "user_markers_total: " + str(len(markers)),
    ])
    for severity, label in MARKER_LABELS.items():
        lines.append("user_marker_" + str(severity) + "_" + label.lower() + "_total: " + str(counts[severity]))
    for index, marker in enumerate(markers, 1):
        lines.append(
            "marker_{:04d}: elapsed_ms={} after_sample_index={} severity={}:{}".format(
                index, marker["elapsed_ms"], marker["after_sample_index"],
                marker["severity"], MARKER_LABELS[marker["severity"]],
            )
        )
    lines.extend([
        "",
        "PSI GLOBAL — /proc/pressure",
        "Médias em porcentagem do tempo; full de CPU não se aplica.",
        table_text(GLOBAL_COLUMNS, series["global"]),
        "",
        "PSI POR SLICE — io.pressure",
        table_text(SLICE_COLUMNS, series["slices"]),
        "",
        "PSI POR TIPO/GRUPO DE UNIDADE — ESTATÍSTICAS, SEM NOMES",
        "Máximos/percentis são distribuições entre cgroups; não somar valores.",
        table_text(UNIT_COLUMNS, series["units"]),
        "",
        "PRIVACIDADE E ESCOPO",
        "processes_enumerated: NO",
        "pids_or_process_names_read_or_written: NO",
        "command_lines_or_process_environment_read_or_written: NO",
        "unit_names_or_dynamic_identifiers_written: NO",
        "cgroup_paths_or_user_ids_written: NO",
        "device_numbers_or_device_names_written: NO",
        "raw_systemd_or_cgroup_contents_written: NO",
        "user_free_text_written: NO",
        "global_keyboard_events_captured: NO",
        "only_fixed_numeric_user_markers_recorded: YES",
        "install_rollback_recovery_or_daemon_reload_attempted: NO",
        "unit_start_stop_restart_or_property_set_attempted: NO",
        "persistent_configuration_changed: NO",
        "runtime_configuration_changed: NO",
        "",
        "RESULTADO_COLETA: " + result_state,
        "",
        "INTERPRETAÇÃO E LIMITES",
        "- PSI some representa o tempo com pelo menos uma tarefa parada; full representa o tempo em que todas as tarefas não ociosas do escopo estavam paradas simultaneamente.",
        "- PSI global descreve o sistema inteiro; PSI de cgroup descreve somente aquele cgroup e descendentes.",
        "- Pais/filhos e unidades com hierarquias sobrepostas não são amostras independentes; não somar nem tratar percentis como throughput.",
        "- Os nomes de unidade são usados apenas em memória para pareamento; o relatório conserva apenas tipo, grupo, contagens, máximos e percentis.",
        "- A amostragem por unidade usa o conjunto ativo da varredura inicial; entradas/saídas/recriações são verificadas no snapshot final.",
        "- io.pressure indica tempo parado por I/O, não bytes transferidos nem o dispositivo responsável.",
        "- O relatório não identifica operações ou processos e não prova que um atraso de interface ocorreu.",
        "- Marcadores 0–3 são subjetivos; ausência de marcador não significa ausência de lentidão.",
        "- MISSING/UNAVAILABLE/INVALID/UNSAFE não são convertidos em zero.",
        "- A coleta ocorre sem carga artificial e não altera políticas, unidades, cgroups, pesos, controladores ou configuração.",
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
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise OSError("unsafe report directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / (REPORT_PREFIX + "_" + stamp + ".txt")
    fd = os.open(
        path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600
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


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Localize I/O PSI between the system, slices and catalogued units.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--duration-seconds",
        type=lambda value: parse_bounded_integer(
            value, label="duration", minimum=MIN_DURATION_SECONDS, maximum=MAX_DURATION_SECONDS
        ),
        default=DEFAULT_DURATION_SECONDS,
    )
    parser.add_argument(
        "--interval-seconds",
        type=lambda value: parse_bounded_integer(
            value, label="interval", minimum=MIN_INTERVAL_SECONDS, maximum=MAX_INTERVAL_SECONDS
        ),
        default=DEFAULT_INTERVAL_SECONDS,
    )
    return parser


def collect_observation(
    *,
    duration_seconds: int = DEFAULT_DURATION_SECONDS,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
    input_stream: Any = None,
    output_stream: Any = None,
) -> tuple[str, str]:
    duration = validate_duration_seconds(duration_seconds)
    interval = validate_interval_seconds(interval_seconds)
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    stream = sys.stdin if input_stream is None else input_stream
    output = sys.stdout if output_stream is None else output_stream
    if not callable(getattr(stream, "isatty", None)) or not stream.isatty():
        raise RuntimeError("interactive terminal required")
    if not callable(getattr(output, "isatty", None)) or not output.isatty():
        raise RuntimeError("interactive terminal required")

    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home) or "\r" in str(home):
        raise RuntimeError("unsafe home context")
    observer = load_observer()
    base = observer.load_base_collector()
    base.CGROUP_FILES = frozenset((*base.CGROUP_FILES, "io.pressure"))
    env = base.minimal_environment(home)
    environment = base.environment_state(env)
    catalogue_state, module, catalogue, patterns = base.load_catalogue()
    cgroup_state = "READY" if (base.CGROUP_ROOT / "cgroup.controllers").is_file() else "UNAVAILABLE"

    preflight: dict[str, Any] = {}
    postflight: dict[str, Any] = {}
    preflight_state = "NOT_RUN"
    postflight_state = "NOT_RUN"
    root_stable = "UNAVAILABLE"
    baseline_states = {"scope": "NOT_RUN", "service": "NOT_RUN"}
    final_states = {"scope": "NOT_RUN", "service": "NOT_RUN"}
    baseline_samples = {"scope": {}, "service": {}}
    final_samples = {"scope": {}, "service": {}}
    baseline_summary = {"unclassified_scopes": 0, "service_query_failed": 0, "scope_query_failed": 0, "matched_units_total": 0, "active_units_total": 0}
    final_summary = dict(baseline_summary)
    identities: dict[str, dict[str, int]] = {}
    window: dict[str, Any] = {
        "sample_cycles": 0,
        "series": {"global": [], "slices": [], "units": []},
        "sample_window_ms": 0,
        "sample_skipped_intervals": 0,
        "markers": [],
        "invalid_marker_total": 0,
        "input_state": "NOT_OPENED",
        "stop_reason": "NOT_STARTED",
        "sample_target_seconds": duration,
        "sample_interval_seconds": interval,
    }

    prerequisites = environment == "READY" and catalogue_state == "PASS" and cgroup_state == "READY"
    if prerequisites:
        preflight = observer.query_policy_snapshot(base, os.getuid(), env)
        preflight_state = observer.policy_snapshot_state(base, preflight)
    if prerequisites and preflight_state == "ALIGNED":
        root_cgroup = preflight["root_cgroup"]
        control_groups = {
            code: preflight["slices"][code]["control_group"] for code in GROUP_CODES
        }
        baseline_states, baseline_samples, baseline_summary = scan_active_units(
            base, env=env, module=module, catalogue=catalogue, patterns=patterns,
            root_cgroup=root_cgroup,
        )
        targets = make_unit_targets(baseline_samples, root_cgroup, base)
        print(
            "Diagnóstico de PSI global e por unidade: duração padrão de 10 minutos, "
            "amostragem a cada 10 segundos. Use o desktop normalmente; não gere carga artificial.",
            file=output, flush=True,
        )
        print(
            "Marcadores opcionais: 0 normal, 1 pequeno atraso, 2 lentidão perceptível, "
            "3 travamento severo; q encerra. Digite o código e Enter. Texto livre não é salvo.",
            file=output, flush=True,
        )
        previous_global: dict[str, dict[str, Any] | None] = {resource: None for resource in GLOBAL_RESOURCES}
        previous_slices: dict[str, dict[str, Any] | None] = {group: None for group in GROUP_CODES}
        previous_unit_totals: dict[tuple[str, str], tuple[int, int]] = {}

        def sample_once(index: int, elapsed: int) -> dict[str, list[dict[str, str]]]:
            global_rows: list[dict[str, str]] = []
            slice_rows: list[dict[str, str]] = []
            unit_rows: list[dict[str, str]] = []
            for resource in GLOBAL_RESOURCES:
                state, parsed = read_proc_pressure(base, resource)
                global_rows.append(build_global_row(
                    index, elapsed, resource, state, parsed, previous_global[resource]
                ))
                previous_global[resource] = parsed
            for group in GROUP_CODES:
                state, parsed = read_io_pressure(base, control_groups.get(group, ""), root_cgroup)
                slice_rows.append(build_slice_row(
                    index, elapsed, group, state, parsed, previous_slices[group]
                ))
                previous_slices[group] = parsed
            unit_rows.extend(aggregate_unit_sample(
                targets, base, root_cgroup, previous_unit_totals
            ))
            for row in unit_rows:
                row["sample_index"] = str(index)
                row["elapsed_ms"] = str(elapsed)
            return {"global": global_rows, "slices": slice_rows, "units": unit_rows}

        def progress(cycles: int, elapsed: int) -> None:
            if cycles % 6 == 0:
                print(
                    "Amostras concluídas: " + str(cycles) + "; tempo: " + str(elapsed // 1000) + "s.",
                    file=output, flush=True,
                )

        window = collect_window(
            sample_once=sample_once,
            duration_seconds=duration,
            interval_seconds=interval,
            input_stream=stream,
            progress=progress,
        )
        postflight = observer.query_policy_snapshot(base, os.getuid(), env)
        postflight_state = observer.policy_snapshot_state(base, postflight)
        root_stable = "YES" if postflight.get("root_cgroup") == root_cgroup else "NO"
        final_states, final_samples, final_summary = scan_active_units(
            base, env=env, module=module, catalogue=catalogue, patterns=patterns,
            root_cgroup=root_cgroup,
        )
        identities = unit_identity_summary(
            baseline_samples, final_samples, baseline_states, final_states
        )
        if postflight_state != "ALIGNED" or root_stable != "YES":
            result_state = "REVIEW_REQUIRED"
        elif any(value != "PASS" for value in baseline_states.values()) or any(
            value != "PASS" for value in final_states.values()
        ):
            result_state = "REVIEW_REQUIRED"
        elif window["stop_reason"] in {"USER_STOP", "INTERRUPTED"}:
            result_state = "STOPPED_EARLY"
        elif window["sample_cycles"] >= 2 and window["stop_reason"] == "DURATION_REACHED":
            result_state = "COMPLETE"
        else:
            result_state = "REVIEW_REQUIRED"
    else:
        result_state = "NOT_STARTED" if not prerequisites else "REVIEW_REQUIRED"

    report = render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        environment=environment,
        catalogue_state=catalogue_state,
        cgroup_state=cgroup_state,
        preflight_state=preflight_state,
        postflight_state=postflight_state,
        root_stable=root_stable,
        preflight=preflight,
        postflight=postflight,
        baseline_scan_states=baseline_states,
        final_scan_states=final_states,
        baseline_summary=baseline_summary,
        final_summary=final_summary,
        identities=identities,
        window=window,
        result_state=result_state,
    )
    return report, result_state


def main(argv: list[str] | None = None) -> int:
    args = build_argument_parser().parse_args(argv)
    try:
        report, result = collect_observation(
            duration_seconds=args.duration_seconds,
            interval_seconds=args.interval_seconds,
        )
        path = write_report(report)
    except Exception as exc:
        print(
            "ERRO: diagnóstico de PSI I/O não concluído (" + type(exc).__name__ + ").",
            file=sys.stderr,
        )
        return 1
    print("Relatório sanitizado criado: " + path.relative_to(PROJECT_ROOT).as_posix())
    print("Resultado da coleta: " + result)
    print("Nenhuma unidade, propriedade, configuração ou cgroup foi alterado.")
    return 0 if result in {"COMPLETE", "STOPPED_EARLY"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
