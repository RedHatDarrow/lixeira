#!/usr/bin/env python3
"""Sanitized, read-only host audit for the legacy phase-07 app-slice script."""
from __future__ import annotations

import hashlib
import os
import pwd
import re
import stat
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
TESTS = PROJECT_ROOT / "tests"
TOOLS = PROJECT_ROOT / "tools"
PHASE07 = SRC / "07_app_memory_slices.sh"
CATALOG = PROJECT_ROOT / "data" / "app-policy.toml"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "007_fase07_auditoria_somente_leitura"
TEST_TIMEOUT = 300
COMMAND_TIMEOUT = 180
MAX_FILE_BYTES = 64 * 1024
CGROUP_ROOT = Path("/sys/fs/cgroup")

APP_CONTENT = (
    "[Slice]\n"
    "# Parent budget for app-graphical.slice and app-interactive.slice (1 GiB each).\n"
    "MemoryLow=2G\n"
)
GRAPHICAL_CONTENT = (
    "[Slice]\n"
    "# Experimental best-effort protection target for ordinary graphical apps.\n"
    "MemoryLow=1G\n"
)
INTERACTIVE_CONTENT = (
    "[Slice]\n"
    "# Experimental best-effort protection target for interactive apps.\n"
    "MemoryLow=1G\n"
    "# Relative CPU priority against app.slice siblings (systemd default is 100).\n"
    "CPUWeight=300\n"
    "# Proportional I/O weight; enforcement depends on BFQ or enabled IOCost.\n"
    "IOWeight=300\n"
)
PHASE07_FILES = {
    "app_parent": (Path("app.slice.d/30-desktop-memory-low-4g-test.conf"), APP_CONTENT),
    "app_graphical": (Path("app-graphical.slice.d/30-desktop-memory-low-4g-test.conf"), GRAPHICAL_CONTENT),
    "app_interactive": (Path("app-interactive.slice.d/30-desktop-memory-low-4g-test.conf"), INTERACTIVE_CONTENT),
}
KANDO_SERVICE_CONTENT = (
    "# Managed by setup/app-policy.py. Do not edit this generated file.\n"
    "[Service]\nSlice=app-interactive.slice\nManagedOOMPreference=avoid\n"
)
KANDO_SCOPE_CONTENT = (
    "# Managed by setup/app-policy.py. Do not edit this generated file.\n"
    "[Scope]\nSlice=app-interactive.slice\nManagedOOMPreference=avoid\n"
)
KANDO_LEGACY_CONTENT = "[Scope]\nSlice=session-graphical.slice\n"
MANIFEST_FIELDS = {
    "FORMAT", "STATE", "APP_ACTION", "GRAPHICAL_ACTION", "INTERACTIVE_ACTION",
    "APP_SHA256", "GRAPHICAL_SHA256", "INTERACTIVE_SHA256",
}
MANIFEST_HASHES = {
    "APP_SHA256": hashlib.sha256(APP_CONTENT.encode()).hexdigest(),
    "GRAPHICAL_SHA256": hashlib.sha256(GRAPHICAL_CONTENT.encode()).hexdigest(),
    "INTERACTIVE_SHA256": hashlib.sha256(INTERACTIVE_CONTENT.encode()).hexdigest(),
}
PHASE07_REASON_PATTERNS = (
    ("LOCAL_STATE_UNSAFE", "LOCAL_STATE_UNSAFE"),
    ("REQUIRED_COMMAND_MISSING", "Required command not found:"),
    ("CGROUP_V2_UNAVAILABLE", "Unified cgroup v2 is not active."),
    ("SYSTEMD_TOO_OLD", "systemd >= 240 is required"),
    ("USER_MANAGER_UNAVAILABLE", "The systemd user manager is unavailable."),
    ("USER_ROOT_CGROUP_UNAVAILABLE", "Cannot resolve user-manager root cgroup"),
    ("CGROUP_CONTROLLER_MISSING", "Required controller '"),
    ("PHASE02_ANCESTOR_MISMATCH", "Expected 4 GiB (4294967296 bytes)"),
    ("PHASE02_PRECONDITION_FAILED", "The 4 GiB ancestors and 1 GiB session branch must be installed first."),
    ("PHASE06_NOT_READY", "Phase 06 OOMD is not in the expected installed state"),
    ("MANAGED_DROPIN_CONFLICT", "Refusing unexpected drop-in"),
    ("MANIFEST_INVALID", "Existing manifest is invalid or belongs to another version."),
    ("EXTERNAL_APP_MEMORY_LOW_CONFLICT", "External app.slice MemoryLow="),
    ("EXTERNAL_GRAPHICAL_MEMORY_LOW_CONFLICT", "External app-graphical.slice MemoryLow="),
    ("EXTERNAL_INTERACTIVE_MEMORY_LOW_CONFLICT", "External app-interactive.slice MemoryLow="),
    ("EXTERNAL_CPU_WEIGHT_CONFLICT", "External app-interactive.slice CPUWeight="),
    ("EXTERNAL_IO_WEIGHT_CONFLICT", "External app-interactive.slice IOWeight="),
)

@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False


@dataclass(frozen=True)
class TestIssue:
    kind: str
    identifier: str
    exception_type: str


MAX_TEST_IDENTIFIERS = 12
TEST_HEADER_RE = re.compile(r"(?m)^(FAIL|ERROR): (.+)$")
SAFE_TEST_HEADER_RE = re.compile(
    r"(FAIL|ERROR): (test_[A-Za-z0-9_]+) \(([A-Za-z0-9_.]+)\)"
)
SAFE_EXCEPTION_RE = re.compile(
    r"(?m)^[ \\t]*(?:[A-Za-z_][A-Za-z0-9_]*\\.)*"
    r"([A-Z][A-Za-z0-9_]*(?:Error|Exception|Failure|Exit|Interrupt|Group|Iteration|Warning))(?::|$)"
)


def has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return True
        if stat.S_ISLNK(info.st_mode):
            return True
    return False


def inspect_phase07_private_state(home: Path, *, uid: int, gid: int) -> str:
    """Ensure the legacy dry-run cannot follow or mutate an unsafe private path."""
    state_dir = home / ".local" / "state" / "hypr-setup"
    log_file = state_dir / "07_app_memory_slices_4g.log"
    lock_file = state_dir / "07_app_memory_slices_4g.lock"

    if has_symlink_component(state_dir):
        return "UNSAFE_SYMLINK"

    for parent in (home / ".local", home / ".local" / "state"):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return "UNREADABLE_ANCESTOR"
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or stat.S_IMODE(info.st_mode) & 0o022:
            return "UNSAFE_ANCESTOR"

    try:
        state_info = state_dir.lstat()
    except FileNotFoundError:
        state_info = None
    except OSError:
        return "UNREADABLE_STATE_DIRECTORY"
    if state_info is not None:
        if not stat.S_ISDIR(state_info.st_mode) or state_info.st_uid != uid:
            return "UNSAFE_STATE_DIRECTORY"
        # The Bash script unconditionally chmods this directory to 0700.
        # Refuse to run the dry-run if that would change existing metadata.
        if stat.S_IMODE(state_info.st_mode) != 0o700:
            return "STATE_DIRECTORY_MODE_WOULD_CHANGE"

    for path in (log_file, lock_file):
        if has_symlink_component(path):
            return "UNSAFE_SYMLINK"
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return "UNREADABLE_PRIVATE_FILE"
        if (
            not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != (uid, gid)
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
        ):
            return "UNSAFE_PRIVATE_FILE"

    return "PASS"


def run_command(argv: list[str], *, env: dict[str, str], timeout: int) -> CommandResult:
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
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(None, timed_out=True)
    except OSError:
        return CommandResult(None, spawn_error=True)
    return CommandResult(result.returncode, result.stdout or "")


def result_state(result: CommandResult) -> str:
    if result.timed_out:
        return "TIMEOUT"
    if result.spawn_error:
        return "ERROR"
    return "PASS" if result.returncode == 0 else "FAIL"



def parse_test_issues(output: str) -> list[TestIssue]:
    """Extract only static unittest identifiers and exception class names."""
    headers = list(TEST_HEADER_RE.finditer(output))
    issues: list[TestIssue] = []
    for index, header in enumerate(headers):
        safe_header = SAFE_TEST_HEADER_RE.fullmatch(header.group(0))
        if safe_header is None:
            continue
        end = headers[index + 1].start() if index + 1 < len(headers) else len(output)
        block = output[header.start():end]
        exceptions = SAFE_EXCEPTION_RE.findall(block)
        issues.append(
            TestIssue(
                kind=safe_header.group(1),
                identifier=safe_header.group(3),
                exception_type=exceptions[-1] if exceptions else "UNKNOWN",
            )
        )
    return issues


def classify_dry_run(result: CommandResult) -> tuple[str, str]:
    if result.timed_out:
        return "TIMEOUT", "TIME_LIMIT"
    if result.spawn_error:
        return "ERROR", "PROCESS_START_FAILED"
    if result.returncode == 0:
        return "PASS", "NONE"
    for code, needle in PHASE07_REASON_PATTERNS:
        if needle in result.output:
            return "FAIL", code
    if "Could not verify required cpu/io/memory controllers" in result.output:
        return "FAIL", "CGROUP_CONTROLLER_CHECK_FAILED"
    if "Could not verify" in result.output:
        return "FAIL", "PRECONDITION_CHECK_FAILED"
    if "not found" in result.output.lower():
        return "FAIL", "REQUIRED_RESOURCE_NOT_FOUND"
    return "FAIL", "UNCLASSIFIED_FAILURE"


def compile_python_sources() -> tuple[str, int, int]:
    count = 0
    failures = 0
    for root in (SRC, TESTS, TOOLS):
        if root.is_symlink() or not root.is_dir():
            return "FAIL", count, failures + 1
        for directory, dirs, names in os.walk(root, followlinks=False):
            dirs[:] = [name for name in dirs if not (Path(directory) / name).is_symlink()]
            for name in names:
                if not name.endswith(".py"):
                    continue
                path = Path(directory) / name
                if path.is_symlink():
                    failures += 1
                    continue
                count += 1
                try:
                    source = path.read_bytes()
                    compile(source, str(path), "exec")
                except (OSError, SyntaxError, UnicodeError):
                    failures += 1
    return ("PASS" if failures == 0 and count else "FAIL"), count, failures


def inspect_regular_file(path: Path, expected: str, *, uid: int, gid: int) -> str:
    if has_symlink_component(path):
        return "UNSAFE_PATH"
    try:
        before = path.lstat()
    except FileNotFoundError:
        return "MISSING"
    except OSError:
        return "UNREADABLE"
    if stat.S_ISLNK(before.st_mode):
        return "SYMLINK"
    if not stat.S_ISREG(before.st_mode):
        return "OTHER_TYPE"
    if before.st_size > MAX_FILE_BYTES:
        return "OVERSIZED"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                return "CHANGED_DURING_READ"
            data = stream.read(MAX_FILE_BYTES + 1)
    except OSError:
        return "UNREADABLE"
    if len(data) > MAX_FILE_BYTES:
        return "OVERSIZED"
    if data != expected.encode("utf-8"):
        return "DIFFERENT"
    if (before.st_uid, before.st_gid) != (uid, gid) or stat.S_IMODE(before.st_mode) != 0o644:
        return "CONTENT_EXACT_METADATA_CONFLICT"
    return "EXACT"


def parse_phase07_manifest(data: bytes) -> str:
    try:
        text = data.decode("ascii")
    except UnicodeError:
        return "INVALID"
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or "=" not in line:
            return "INVALID"
        key, value = line.split("=", 1)
        if not key or not value or key in values:
            return "INVALID"
        values[key] = value
    if set(values) != MANIFEST_FIELDS or values.get("FORMAT") != "2":
        return "INVALID"
    if values["STATE"] not in {"PREPARED", "COMMITTED"}:
        return "INVALID"
    for key in ("APP_ACTION", "GRAPHICAL_ACTION", "INTERACTIVE_ACTION"):
        if values[key] not in {"CREATE", "KEEP"}:
            return "INVALID"
    if any(values[key] != expected for key, expected in MANIFEST_HASHES.items()):
        return "POLICY_MISMATCH"
    return "VALID_" + values["STATE"]


def inspect_manifest(path: Path, *, uid: int, gid: int) -> str:
    if has_symlink_component(path):
        return "UNSAFE_PATH"
    try:
        before = path.lstat()
    except FileNotFoundError:
        return "ABSENT"
    except OSError:
        return "UNREADABLE"
    if not stat.S_ISREG(before.st_mode):
        return "UNSAFE_TYPE"
    if (before.st_uid, before.st_gid) != (uid, gid) or stat.S_IMODE(before.st_mode) != 0o600:
        return "UNSAFE_METADATA"
    if before.st_size > MAX_FILE_BYTES:
        return "OVERSIZED"
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                return "CHANGED_DURING_READ"
            data = stream.read(MAX_FILE_BYTES + 1)
    except OSError:
        return "UNREADABLE"
    if len(data) > MAX_FILE_BYTES:
        return "OVERSIZED"
    return parse_phase07_manifest(data)


def load_kando_policy(path: Path) -> tuple[str, dict[str, str]]:
    if has_symlink_component(path):
        return "UNSAFE_PATH", {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError):
        return "INVALID", {}
    if not isinstance(data, dict) or data.get("version") != 1:
        return "INVALID", {}
    apps = [item for item in data.get("applications", []) if isinstance(item, dict) and item.get("id") == "kando"]
    if len(apps) != 1:
        return "KANDO_ENTRY_INVALID", {}
    kando = apps[0]
    groups = data.get("groups", {})
    group = groups.get(kando.get("group"), {}) if isinstance(groups, dict) else {}
    if (
        kando.get("group") != "interactive"
        or group.get("slice") != "app-interactive.slice"
        or group.get("oom_preference") != "avoid"
        or "app-Hyprland-kando@.service" not in kando.get("service_units", [])
        or "app-menu.kando.Kando-.scope" not in kando.get("scope_units", [])
    ):
        return "KANDO_POLICY_MISMATCH", {}
    return "PASS", {"group": "interactive"}


def systemctl_property(manager: str, unit: str, prop: str, *, env: dict[str, str]) -> str | None:
    argv = ["systemctl"]
    if manager == "user":
        argv.append("--user")
    argv.extend(["--no-pager", "show", "-p", prop, "--", unit])
    result = run_command(argv, env=env, timeout=30)
    if result.returncode != 0:
        return None
    for line in result.output.splitlines():
        if line.startswith(prop + "="):
            return line.split("=", 1)[1]
    return None


def phase07_runtime_preflight(*, env: dict[str, str]) -> str:
    allowed_memory = {
        "app.slice": {"0", "536870912", "2147483648"},
        "app-graphical.slice": {"0", "1073741824"},
        "app-interactive.slice": {"0", "536870912", "1073741824"},
    }
    for unit, accepted in allowed_memory.items():
        value = systemctl_property("user", unit, "MemoryLow", env=env)
        if value not in accepted:
            return "UNAVAILABLE" if value is None else "DIVERGENT"
    for prop in ("CPUWeight", "IOWeight"):
        value = systemctl_property("user", "app-interactive.slice", prop, env=env)
        if value in {None, "", "[not set]"}:
            value = "100"
        if value not in {"100", "300"}:
            return "DIVERGENT"
    return "PASS"


def _read_cgroup_file(path: Path) -> str | None:
    if has_symlink_component(path):
        return None
    try:
        before = path.lstat()
    except OSError:
        return None
    if not stat.S_ISREG(before.st_mode):
        return None
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                return None
            data = stream.read(4097)
    except OSError:
        return None
    if len(data) > 4096:
        return None
    try:
        return data.decode("ascii").strip()
    except UnicodeError:
        return None


def inspect_cgroup_runtime(*, env: dict[str, str]) -> tuple[str, str]:
    """Compare active cgroup memory.low/io.weight files with systemd properties."""
    units = ("app.slice", "app-graphical.slice", "app-interactive.slice")
    active_count = 0
    memory_mismatch = False
    memory_unavailable = False

    for unit in units:
        control_group = systemctl_property("user", unit, "ControlGroup", env=env)
        expected = systemctl_property("user", unit, "MemoryLow", env=env)
        if control_group is None or expected is None:
            memory_unavailable = True
            continue
        if not control_group:
            continue
        relative = Path(control_group.lstrip("/"))
        if (
            not control_group.startswith("/")
            or not relative.parts
            or any(part in {"", ".", ".."} for part in relative.parts)
        ):
            memory_unavailable = True
            continue
        directory = CGROUP_ROOT / relative
        try:
            directory.relative_to(CGROUP_ROOT)
        except ValueError:
            memory_unavailable = True
            continue
        actual = _read_cgroup_file(directory / "memory.low")
        if actual is None:
            memory_unavailable = True
            continue
        active_count += 1
        if actual != expected:
            memory_mismatch = True

    if memory_mismatch:
        memory_state = "MISMATCH"
    elif memory_unavailable:
        memory_state = "UNAVAILABLE"
    elif active_count == 0:
        memory_state = "NOT_CREATED"
    elif active_count != len(units):
        memory_state = "PARTIAL"
    else:
        memory_state = "PASS"

    interactive_group = systemctl_property(
        "user", "app-interactive.slice", "ControlGroup", env=env
    )
    io_weight = systemctl_property(
        "user", "app-interactive.slice", "IOWeight", env=env
    )
    if not interactive_group:
        io_state = "NOT_CREATED" if interactive_group == "" else "UNAVAILABLE"
    elif interactive_group is None or io_weight is None:
        io_state = "UNAVAILABLE"
    else:
        relative = Path(interactive_group.lstrip("/"))
        if (
            not interactive_group.startswith("/")
            or not relative.parts
            or any(part in {"", ".", ".."} for part in relative.parts)
        ):
            io_state = "UNAVAILABLE"
        else:
            directory = CGROUP_ROOT / relative
            try:
                directory.relative_to(CGROUP_ROOT)
            except ValueError:
                io_state = "UNAVAILABLE"
            else:
                content = _read_cgroup_file(directory / "io.weight")
                if content is None:
                    io_state = "UNAVAILABLE"
                else:
                    defaults = re.findall(r"(?m)^default\s+(\d+)\s*$", content)
                    expected_io = io_weight if io_weight not in {"", "[not set]"} else "100"
                    io_state = "PASS" if len(defaults) == 1 and defaults[0] == expected_io else "MISMATCH"

    return memory_state, io_state


def inspect_oomd_baseline(*, env: dict[str, str]) -> str:
    expected = {
        "ManagedOOMSwap": "auto",
        "ManagedOOMMemoryPressure": "kill",
        "ManagedOOMMemoryPressureLimit": "2576980377",
    }
    for prop, value in expected.items():
        actual = systemctl_property("user", "app.slice", prop, env=env)
        if actual != value:
            return "MISMATCH" if actual is not None else "UNAVAILABLE"
    duration = systemctl_property("user", "app.slice", "ManagedOOMMemoryPressureDurationUSec", env=env)
    if duration not in {"10s", "10000000"}:
        return "MISMATCH" if duration is not None else "UNAVAILABLE"
    for prop in ("ManagedOOMSwap", "ManagedOOMMemoryPressure"):
        actual = systemctl_property("user", "app-interactive.slice", prop, env=env)
        if actual != "auto":
            return "MISMATCH" if actual is not None else "UNAVAILABLE"
    return "PASS"


def render_report(
    *,
    collected_at: str,
    compiled: tuple[str, int, int],
    tests: CommandResult,
    bash_syntax: CommandResult,
    phase07_dry_run: CommandResult,
    private_state_state: str,
    catalogue_state: str,
    phase07_file_states: dict[str, str],
    manifest_state: str,
    runtime_state: str,
    oomd_state: str,
    cgroup_memory_state: str,
    cgroup_io_state: str,
    kando_files: dict[str, str],
) -> str:
    compile_state, compile_count, compile_failures = compiled
    test_state = result_state(tests)
    test_count_match = re.findall(r"Ran\s+(\d+)\s+tests?", tests.output)
    count = int(test_count_match[-1]) if test_count_match else None
    if test_state == "PASS" and (count is None or count < 1):
        test_state = "FAIL"
    dry_state, dry_reason = classify_dry_run(phase07_dry_run)
    bash_state = result_state(bash_syntax)
    files_ok = all(value in {"MISSING", "EXACT"} for value in phase07_file_states.values())
    manifest_ok = manifest_state in {"ABSENT", "VALID_COMMITTED"}
    if manifest_state == "VALID_COMMITTED" and any(
        value != "EXACT" for value in phase07_file_states.values()
    ):
        manifest_ok = False
    runtime_ok = runtime_state == "PASS"
    oomd_ok = oomd_state == "PASS"
    private_state_ok = private_state_state == "PASS"
    cgroup_memory_ok = cgroup_memory_state == "PASS" or (
        manifest_state == "ABSENT" and cgroup_memory_state in {"PARTIAL", "NOT_CREATED"}
    )
    cgroup_io_ok = cgroup_io_state == "PASS" or (
        cgroup_io_state == "NOT_CREATED" and manifest_state == "ABSENT"
    )
    overall = (
        compile_state == "PASS"
        and test_state == "PASS"
        and bash_state == "PASS"
        and catalogue_state == "PASS"
        and dry_state == "PASS"
        and private_state_ok
        and files_ok
        and manifest_ok
        and runtime_ok
        and oomd_ok
        and cgroup_memory_ok
        and cgroup_io_ok
    )
    lines = [
        "AUDITORIA SANITIZADA — FASE 07 / APP SLICES",
        f"Coletado em UTC: {collected_at}",
        "Escopo: compilação em memória, unittest, bash -n, catálogo Kando, inspeção limitada de arquivos/manifesto, systemd e dry-run da fase 07.",
        "",
        "VALIDAÇÃO DE CÓDIGO",
        f"python_compile: {compile_state}",
        f"python_sources_compiled: {compile_count}",
        f"python_compile_failures: {compile_failures}",
        f"unittest_result: {test_state}",
        f"unittest_count: {count if count is not None else 'UNAVAILABLE'}",
        f"unittest_exit_code: {tests.returncode if tests.returncode is not None else 'UNAVAILABLE'}",
        f"python_runtime: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        f"bash_phase07_syntax: {bash_state}",
        "",
        "POLÍTICA DO CATÁLOGO",
        f"catalogue_kando_policy: {catalogue_state}",
        "catalogue_kando_expected_group: interactive",
        "catalogue_kando_expected_slice: app-interactive.slice",
        "",
        "FASE 07 — ARQUIVOS GERENCIADOS",
    ]
    issues = parse_test_issues(tests.output)
    lines.append(f"unittest_issue_count: {len(issues)}")
    for index, issue in enumerate(issues[:MAX_TEST_IDENTIFIERS], start=1):
        lines.append(
            f"unittest_issue_{index:02d}: {issue.kind} {issue.identifier} {issue.exception_type}"
        )
    if len(issues) > MAX_TEST_IDENTIFIERS:
        lines.append(f"unittest_issues_omitted: {len(issues) - MAX_TEST_IDENTIFIERS}")
    if tests.returncode not in {None, 0} and not issues:
        lines.append("unittest_issue_diagnostic: UNCLASSIFIED")
    for label, state in sorted(phase07_file_states.items()):
        lines.append(f"phase07_file_{label}: {state}")
    lines.extend([
        f"phase07_manifest: {manifest_state}",
        "phase07_manifest_records_device_inode: NO",
        "phase07_dry_run: " + dry_state,
        "phase07_dry_run_reason_code: " + dry_reason,
        f"phase07_private_state_preflight: {private_state_state}",
        f"phase07_runtime_preflight: {runtime_state}",
        f"phase06_oomd_precondition: {oomd_state}",
        f"phase07_cgroup_memory_low: {cgroup_memory_state}",
        f"phase07_cgroup_io_weight: {cgroup_io_state}",
        "",
        "FASE 08 — DROP-INS DO KANDO",
    ])
    for label, state in sorted(kando_files.items()):
        lines.append(f"kando_{label}: {state}")
    lines.extend([
        "Nota: ausência de drop-in é distinguida de divergência; nenhuma regra do catálogo foi criada ou removida.",
        "",
        "GARANTIAS DE ESCOPO",
        "persistent_system_configuration_write_attempted: NO",
        "runtime_resource_control_write_attempted: NO",
        "systemd_daemon_reload_or_unit_start_attempted: NO",
        "install_or_rollback_attempted: NO",
        "pkexec_or_sudo_invoked: NO",
        "phase07_dry_run_private_log_lock_state_write_possible: YES",
        "report_contains_host_paths_or_raw_command_output: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if overall else "FAIL"),
        "",
        "INTERPRETAÇÃO",
        "- O dry-run pode criar o diretório privado de estado, gravar o log e truncar/recriar o lock local; não aplica drop-ins nem inicia/recarrega unidades.",
        "- A presença de conteúdo exato sem manifesto significa configuração preexistente não reivindicada pela fase 07.",
        "- O manifesto Bash atual não registra device/inode; rollback por conteúdo apenas não é prova suficiente de identidade.",
        "- A auditoria não testa enforcement de IOWeight no scheduler do dispositivo e não recomenda BFQ/IOCost.",
        "- Nenhum resultado autoriza --install ou --rollback. A migração Python deve corrigir os bloqueios registrados antes de qualquer mudança.",
        "",
    ])
    return "\n".join(lines)


def minimal_environment(home: Path, *, uid: int) -> dict[str, str]:
    runtime_dir = f"/run/user/{uid}"
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "XDG_RUNTIME_DIR": runtime_dir,
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime_dir}/bus",
        "LC_ALL": "C",
        "LANG": "C",
        "PYTHONPATH": str(SRC),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SYSTEMD_PAGER": "cat",
        "SYSTEMD_COLORS": "0",
    }


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    for directory in (SRC, TESTS, TOOLS):
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("project directory missing or unsafe")
    if PHASE07.is_symlink() or not PHASE07.is_file() or CATALOG.is_symlink() or not CATALOG.is_file():
        raise RuntimeError("phase source or catalogue unavailable")
    account = pwd.getpwuid(os.getuid())
    home = Path(account.pw_dir)
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("home directory unavailable")
    env = minimal_environment(home, uid=os.getuid())

    compiled = compile_python_sources()
    tests = run_command(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        env=env,
        timeout=TEST_TIMEOUT,
    )
    bash_syntax = run_command(["bash", "-n", str(PHASE07)], env=env, timeout=30)
    private_state_state = inspect_phase07_private_state(home, uid=os.getuid(), gid=os.getgid())
    if private_state_state == "PASS":
        phase07_dry_run = run_command(
            ["bash", str(PHASE07), "--dry-run"],
            env=env,
            timeout=COMMAND_TIMEOUT,
        )
    else:
        # Do not invoke the legacy script: it chmods STATE_DIR and opens/truncates
        # its log/lock before reaching the actual dry-run branch.
        phase07_dry_run = CommandResult(1, "LOCAL_STATE_UNSAFE")
    catalogue_state, _ = load_kando_policy(CATALOG)
    systemd_dir = home / ".config" / "systemd" / "user"
    phase07_file_states = {
        label: inspect_regular_file(systemd_dir / relative, content, uid=os.getuid(), gid=os.getgid())
        for label, (relative, content) in PHASE07_FILES.items()
    }
    manifest_state = inspect_manifest(
        home / ".local" / "state" / "hypr-setup" / "07_app_memory_slices_4g.manifest",
        uid=os.getuid(),
        gid=os.getgid(),
    )
    runtime_state = phase07_runtime_preflight(env=env)
    cgroup_memory_state, cgroup_io_state = inspect_cgroup_runtime(env=env)
    oomd_state = inspect_oomd_baseline(env=env)
    legacy_kando_scope = inspect_regular_file(
        systemd_dir / "app-menu.kando.Kando-.scope.d" / "20-session-graphical.conf",
        KANDO_LEGACY_CONTENT,
        uid=os.getuid(),
        gid=os.getgid(),
    )
    if legacy_kando_scope == "EXACT":
        legacy_kando_scope = "PRESENT_LEGACY"
    kando_files = {
        "service_dropin": inspect_regular_file(
            systemd_dir / "app-Hyprland-kando@.service.d" / "90-cachyos-app-policy.conf",
            KANDO_SERVICE_CONTENT,
            uid=os.getuid(),
            gid=os.getgid(),
        ),
        "scope_dropin": inspect_regular_file(
            systemd_dir / "app-menu.kando.Kando-.scope.d" / "90-cachyos-app-policy.conf",
            KANDO_SCOPE_CONTENT,
            uid=os.getuid(),
            gid=os.getgid(),
        ),
        "legacy_scope_override": legacy_kando_scope,
    }
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        compiled=compiled,
        tests=tests,
        bash_syntax=bash_syntax,
        phase07_dry_run=phase07_dry_run,
        private_state_state=private_state_state,
        catalogue_state=catalogue_state,
        phase07_file_states=phase07_file_states,
        manifest_state=manifest_state,
        runtime_state=runtime_state,
        oomd_state=oomd_state,
        cgroup_memory_state=cgroup_memory_state,
        cgroup_io_state=cgroup_io_state,
        kando_files=kando_files,
    )


def write_report(content: str) -> Path:
    absolute = Path(os.path.abspath(REPORT_DIR))
    if has_symlink_component(absolute):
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
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        directory_fd = os.open(REPORT_DIR, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração persistente ou controle runtime do systemd foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
