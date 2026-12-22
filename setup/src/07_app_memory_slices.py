#!/usr/bin/env python3
"""Transactional app.slice resource policy (phase 07)."""
from __future__ import annotations

import hashlib
import os
import pwd
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from setup_core.app import run_installer
from setup_core.cli import Mode
from setup_core.errors import ConflictError, PreflightError, TransactionError
from setup_core.filesystem import ensure_no_symlink_parents
from setup_core.identity_transaction import IdentityFileTransaction, ObjectIdentity
from setup_core.locking import FileLock
from setup_core.systemd import OomdClient, SystemdClient
from setup_core.transaction import FileChange

COMPONENT = "07_app_memory_slices"
UID = os.getuid()
GID = os.getgid()
HOME = Path.home()
SYSTEMD_USER_DIR = HOME / ".config/systemd/user"
STATE_DIR = HOME / ".local/state/hypr-setup"
LEGACY_MANIFEST = STATE_DIR / "07_app_memory_slices_4g.manifest"
MANIFEST = STATE_DIR / "transactions" / f"{COMPONENT}.json"
LOCK_PATH = STATE_DIR / "locks" / f"{COMPONENT}.lock"
DROPIN_NAME = "30-desktop-memory-low-4g-test.conf"
APP_FILE = SYSTEMD_USER_DIR / "app.slice.d" / DROPIN_NAME
GRAPHICAL_FILE = SYSTEMD_USER_DIR / "app-graphical.slice.d" / DROPIN_NAME
INTERACTIVE_FILE = SYSTEMD_USER_DIR / "app-interactive.slice.d" / DROPIN_NAME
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
APP_BYTES = 2147483648
CHILD_BYTES = 1073741824
CPU_WEIGHT = 300
IO_WEIGHT = 300
SYSTEM_BUDGET_BYTES = 4294967296
TARGET_UNITS = ("app.slice", "app-graphical.slice", "app-interactive.slice")
BASELINE_PROPERTIES = ("MemoryLow", "CPUWeight", "IOWeight", "Slice")
BASELINE_CGROUP_FILES = ("memory.low", "cpu.weight", "io.weight")
MAX_LEGACY_BYTES = 4096
LEGACY_KEYS = (
    "FORMAT", "STATE", "APP_ACTION", "GRAPHICAL_ACTION", "INTERACTIVE_ACTION",
    "APP_SHA256", "GRAPHICAL_SHA256", "INTERACTIVE_SHA256",
)
LEGACY_HASHES = {
    "APP_SHA256": hashlib.sha256(APP_CONTENT.encode()).hexdigest(),
    "GRAPHICAL_SHA256": hashlib.sha256(GRAPHICAL_CONTENT.encode()).hexdigest(),
    "INTERACTIVE_SHA256": hashlib.sha256(INTERACTIVE_CONTENT.encode()).hexdigest(),
}
CHANGES = (
    FileChange.text(APP_FILE, APP_CONTENT, 0o644),
    FileChange.text(GRAPHICAL_FILE, GRAPHICAL_CONTENT, 0o644),
    FileChange.text(INTERACTIVE_FILE, INTERACTIVE_CONTENT, 0o644),
)


@dataclass(frozen=True)
class LegacyManifest:
    state: str
    actions: tuple[str, str, str]


def parse_legacy_manifest(data: bytes) -> LegacyManifest:
    if len(data) > MAX_LEGACY_BYTES or not data.endswith(b"\n") or b"\r" in data:
        raise ConflictError("Legacy phase-07 manifest has an invalid size or terminator.")
    try:
        lines = data.decode("ascii").splitlines()
    except UnicodeError as exc:
        raise ConflictError("Legacy phase-07 manifest is not ASCII.") from exc
    if len(lines) != len(LEGACY_KEYS):
        raise ConflictError("Legacy phase-07 manifest has an unexpected field count.")
    values: dict[str, str] = {}
    for expected, line in zip(LEGACY_KEYS, lines, strict=True):
        if line.count("=") != 1:
            raise ConflictError("Legacy phase-07 manifest contains a malformed field.")
        key, value = line.split("=", 1)
        if key != expected or not value or key in values:
            raise ConflictError("Legacy phase-07 manifest fields are invalid or out of order.")
        values[key] = value
    if values["FORMAT"] != "2" or values["STATE"] not in {"PREPARED", "COMMITTED"}:
        raise ConflictError("Unsupported legacy phase-07 manifest format or state.")
    actions = tuple(values[key] for key in LEGACY_KEYS[2:5])
    if any(action not in {"CREATE", "KEEP"} for action in actions):
        raise ConflictError("Legacy phase-07 manifest has an invalid file action.")
    if any(values[key] != digest for key, digest in LEGACY_HASHES.items()):
        raise ConflictError("Legacy phase-07 manifest payload hashes do not match.")
    return LegacyManifest(values["STATE"], actions)


def load_legacy_manifest(path: Path | None = None) -> LegacyManifest | None:
    target = LEGACY_MANIFEST if path is None else Path(path)
    ensure_no_symlink_parents(target)
    try:
        before = target.lstat()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise PreflightError("Could not inspect the legacy phase-07 manifest.") from exc
    if (
        not stat.S_ISREG(before.st_mode)
        or (before.st_uid, before.st_gid) != (UID, GID)
        or stat.S_IMODE(before.st_mode) != 0o600
        or before.st_nlink != 1
        or before.st_size > MAX_LEGACY_BYTES
    ):
        raise ConflictError("Legacy phase-07 manifest has unsafe type or metadata.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(target, flags)
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                raise ConflictError("Legacy phase-07 manifest changed while opening.")
            data = stream.read(MAX_LEGACY_BYTES + 1)
            after = os.fstat(stream.fileno())
        current = target.lstat()
    except OSError as exc:
        raise PreflightError("Could not read the legacy phase-07 manifest safely.") from exc
    fields = (
        "st_dev", "st_ino", "st_uid", "st_gid", "st_mode",
        "st_size", "st_nlink", "st_mtime_ns", "st_ctime_ns",
    )
    if (
        len(data) > MAX_LEGACY_BYTES
        or tuple(getattr(before, field) for field in fields) != tuple(getattr(after, field) for field in fields)
        or tuple(getattr(before, field) for field in fields) != tuple(getattr(current, field) for field in fields)
    ):
        raise ConflictError("Legacy phase-07 manifest changed during inspection.")
    return parse_legacy_manifest(data)


def transaction(logger) -> IdentityFileTransaction:
    return IdentityFileTransaction(COMPONENT, MANIFEST, logger, allowed_roots=[SYSTEMD_USER_DIR])


def clients(logger, mode: Mode):
    return (
        SystemdClient(logger, mode, user=True),
        SystemdClient(logger, mode, user=False),
        OomdClient(logger, mode),
    )


def _safe_directory(path: Path, label: str) -> None:
    ensure_no_symlink_parents(path)
    try:
        info = path.lstat()
    except OSError as exc:
        raise PreflightError(f"Required directory is unavailable: {label}.") from exc
    if (
        not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (UID, GID)
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise ConflictError(f"Directory ownership, type or permissions are unsafe: {label}.")


def check_user_systemd_paths() -> None:
    for path, label in (
        (HOME, "home"),
        (HOME / ".config", ".config"),
        (HOME / ".config/systemd", ".config/systemd"),
        (SYSTEMD_USER_DIR, ".config/systemd/user"),
    ):
        _safe_directory(path, label)
    for change in CHANGES:
        parent = change.path.parent
        while parent != SYSTEMD_USER_DIR:
            ensure_no_symlink_parents(parent)
            if parent.exists():
                _safe_directory(parent, "systemd drop-in parent")
            if SYSTEMD_USER_DIR not in parent.parents:
                raise ConflictError("Drop-in parent escaped the user systemd directory.")
            parent = parent.parent


def _property(client: SystemdClient, unit: str, name: str) -> str:
    value = client.show(unit, name).get(name)
    if value is None:
        raise PreflightError(f"Could not read {name} for {unit}.")
    return value


def _user_root_cgroup(user: SystemdClient) -> str:
    root = _property(user, "-.slice", "ControlGroup")
    parts = Path(root).parts
    if not root.startswith("/user.slice/") or any(part in {"", ".", ".."} for part in parts[1:]):
        raise PreflightError("Could not resolve a safe user-manager root cgroup.")
    return root.rstrip("/")


def _cgroup_directory(control_group: str) -> Path:
    if not control_group.startswith("/"):
        raise PreflightError("systemd returned an invalid ControlGroup path.")
    relative = Path(control_group.lstrip("/"))
    if not relative.parts or any(part in {"", ".", ".."} for part in relative.parts):
        raise PreflightError("systemd returned an unsafe ControlGroup path.")
    result = CGROUP_ROOT / relative
    try:
        result.relative_to(CGROUP_ROOT)
    except ValueError as exc:
        raise PreflightError("ControlGroup path escaped cgroup v2.") from exc
    ensure_no_symlink_parents(result)
    return result


def _read_control_file(path: Path) -> str:
    ensure_no_symlink_parents(path)
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_size > 4096:
            raise PreflightError("A cgroup control file has an unexpected type or size.")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                raise PreflightError("A cgroup control file changed while opening.")
            raw = stream.read(4097)
            after = os.fstat(stream.fileno())
        if len(raw) > 4096 or (after.st_dev, after.st_ino, after.st_size) != (before.st_dev, before.st_ino, before.st_size):
            raise PreflightError("A cgroup control file changed while reading.")
        return raw.decode("ascii").strip()
    except (OSError, UnicodeError) as exc:
        raise PreflightError("Could not read an effective cgroup control file.") from exc


def _unit_cgroup_file(user: SystemdClient, unit: str, filename: str) -> str:
    props = user.show(unit, "ControlGroup")
    return _read_control_file(_cgroup_directory(props.get("ControlGroup", "")) / filename)


def check_static_prerequisites(user: SystemdClient, system: SystemdClient, oomd: OomdClient) -> None:
    if os.geteuid() == 0 or UID <= 0:
        raise PreflightError("Run phase 07 as the regular desktop user, not root.")
    try:
        account_home = Path(pwd.getpwuid(UID).pw_dir)
    except KeyError as exc:
        raise PreflightError("The current UID has no passwd entry.") from exc
    if account_home.absolute() != HOME.absolute():
        raise PreflightError("HOME does not match the current user's passwd home.")
    check_user_systemd_paths()
    if shutil.which("systemctl") is None or shutil.which("oomctl") is None:
        raise PreflightError("systemctl and oomctl are required.")
    if not (CGROUP_ROOT / "cgroup.controllers").is_file():
        raise PreflightError("Unified cgroup v2 is not active.")
    if user.version() < 240:
        raise PreflightError("systemd >= 240 is required.")
    _user_root_cgroup(user)
    if not oomd.active():
        raise PreflightError("systemd-oomd is not active.")


def check_controllers(user: SystemdClient, logger) -> None:
    root = _cgroup_directory(_user_root_cgroup(user))
    available = set(_read_control_file(root / "cgroup.controllers").split())
    _read_control_file(root / "cgroup.subtree_control")
    missing = {"cpu", "io", "memory"} - available
    if missing:
        raise PreflightError(f"Required cgroup controllers are unavailable: {', '.join(sorted(missing))}.")
    logger.info("User-manager cgroup v2 controllers are available.")


def check_memory_ancestors(user: SystemdClient, system: SystemdClient) -> None:
    for unit in ("user.slice", f"user-{UID}.slice", f"user@{UID}.service"):
        if _property(system, unit, "MemoryLow") != str(SYSTEM_BUDGET_BYTES):
            raise PreflightError(f"Expected 4 GiB MemoryLow on {unit}; phase 02 must be installed first.")
    for unit in ("session.slice", "session-graphical.slice"):
        if _property(user, unit, "MemoryLow") != str(CHILD_BYTES):
            raise PreflightError(f"Expected 1 GiB MemoryLow on {unit}; phase 02 must be installed first.")


def parse_oomctl_paths(dump: str) -> list[tuple[str, str]]:
    section = ""
    paths: list[tuple[str, str]] = []
    for line in dump.splitlines():
        if "Swap Monitored CGroups:" in line:
            section = "swap"
            continue
        if "Memory Pressure Monitored CGroups:" in line:
            section = "memory"
            continue
        match = re.match(r"\s*Path:\s*(\S+)\s*$", line)
        if match and section:
            paths.append((section, match.group(1)))
    return paths


def check_oomd_phase06(user: SystemdClient, system: SystemdClient, oomd: OomdClient) -> None:
    for unit in ("user.slice", f"user-{UID}.slice", f"user@{UID}.service"):
        values = system.show(unit, "ManagedOOMSwap", "ManagedOOMMemoryPressure")
        if (values.get("ManagedOOMSwap"), values.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
            raise PreflightError(f"System-manager OOMD settings on {unit} must remain auto/auto.")
    root = user.show("-.slice", "ManagedOOMSwap", "ManagedOOMMemoryPressure")
    if (root.get("ManagedOOMSwap"), root.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
        raise PreflightError("The user-manager root must remain OOMD auto/auto.")
    app = user.show(
        "app.slice", "ManagedOOMSwap", "ManagedOOMMemoryPressure",
        "ManagedOOMMemoryPressureLimit", "ManagedOOMMemoryPressureDurationUSec",
    )
    if app.get("ManagedOOMSwap") != "auto" or app.get("ManagedOOMMemoryPressure") != "kill":
        raise PreflightError("Phase 06 app.slice OOMD policy must remain auto/kill.")
    if app.get("ManagedOOMMemoryPressureLimit") != "2576980377":
        raise PreflightError("Phase 06 app.slice memory-pressure limit must remain 60%.")
    if app.get("ManagedOOMMemoryPressureDurationUSec") not in {"10s", "10000000"}:
        raise PreflightError("Phase 06 app.slice memory-pressure duration must remain 10 seconds.")
    interactive = user.show("app-interactive.slice", "ManagedOOMSwap", "ManagedOOMMemoryPressure")
    if (interactive.get("ManagedOOMSwap"), interactive.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
        raise PreflightError("app-interactive.slice must remain OOMD auto/auto.")
    root_path = _user_root_cgroup(user)
    expected = f"{root_path}/app.slice"
    memory: list[str] = []
    swap: list[str] = []
    for kind, path in parse_oomctl_paths(oomd.dump()):
        if path == root_path or path.startswith(root_path + "/"):
            (memory if kind == "memory" else swap).append(path)
    if memory != [expected] or swap:
        raise PreflightError("Phase 06 OOMD topology differs from app.slice-only memory monitoring.")


def check_property_conflicts(user: SystemdClient) -> None:
    allowed_memory = {
        "app.slice": {"0", "536870912", str(APP_BYTES)},
        "app-graphical.slice": {"0", str(CHILD_BYTES)},
        "app-interactive.slice": {"0", "536870912", str(CHILD_BYTES)},
    }
    for unit, allowed in allowed_memory.items():
        value = user.show(unit, "MemoryLow").get("MemoryLow", "")
        if value in {"", "[not set]"}:
            value = "0"
        if value not in allowed:
            raise ConflictError(f"External {unit} MemoryLow={value}; refusing to replace it.")
    for prop in ("CPUWeight", "IOWeight"):
        value = user.show("app-interactive.slice", prop).get(prop, "")
        if value in {"", "[not set]"}:
            value = "100"
        if value not in {"100", str(CPU_WEIGHT)}:
            raise ConflictError(f"External app-interactive.slice {prop}={value}; refusing to replace it.")


def _preflight(user: SystemdClient, system: SystemdClient, oomd: OomdClient, logger) -> None:
    check_static_prerequisites(user, system, oomd)
    check_controllers(user, logger)
    check_memory_ancestors(user, system)
    check_oomd_phase06(user, system, oomd)


def _verify_file(path: Path, content: str) -> None:
    encoded = content.encode("utf-8")
    identity = ObjectIdentity.capture(path)
    if (
        identity.sha256 != hashlib.sha256(encoded).hexdigest()
        or identity.size != len(encoded)
        or (identity.uid, identity.gid, identity.mode) != (UID, GID, 0o644)
    ):
        raise PreflightError(f"Policy drop-in is not exact: {path.name}")


def verify_policy_files() -> None:
    _verify_file(APP_FILE, APP_CONTENT)
    _verify_file(GRAPHICAL_FILE, GRAPHICAL_CONTENT)
    _verify_file(INTERACTIVE_FILE, INTERACTIVE_CONTENT)


def _verify_io_default(value: str) -> None:
    if re.findall(r"(?m)^default\s+(\d+)\s*$", value) != [str(IO_WEIGHT)]:
        raise PreflightError("app-interactive.slice cgroup io.weight does not match IOWeight=300.")


def verify_effective(user: SystemdClient, system: SystemdClient, oomd: OomdClient) -> None:
    for unit, expected in (
        ("app.slice", APP_BYTES),
        ("app-graphical.slice", CHILD_BYTES),
        ("app-interactive.slice", CHILD_BYTES),
    ):
        values = user.show(unit, "MemoryLow", "Slice")
        if values.get("MemoryLow") != str(expected):
            raise PreflightError(f"{unit} MemoryLow is not the requested value.")
        if unit != "app.slice" and values.get("Slice") != "app.slice":
            raise PreflightError(f"{unit} is not attached to app.slice.")
        if _unit_cgroup_file(user, unit, "memory.low") != str(expected):
            raise PreflightError(f"{unit} cgroup memory.low does not match MemoryLow.")
    interactive = user.show("app-interactive.slice", "CPUWeight", "IOWeight", "ManagedOOMSwap", "ManagedOOMMemoryPressure")
    if interactive.get("CPUWeight") != str(CPU_WEIGHT) or interactive.get("IOWeight") != str(IO_WEIGHT):
        raise PreflightError("app-interactive.slice CPUWeight/IOWeight differ from approved values.")
    _verify_io_default(_unit_cgroup_file(user, "app-interactive.slice", "io.weight"))
    if (interactive.get("ManagedOOMSwap"), interactive.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
        raise PreflightError("app-interactive.slice OOMD settings must remain auto/auto.")
    check_oomd_phase06(user, system, oomd)


def verify_kept_effective(user: SystemdClient, actions: list[tuple[Path, str]]) -> None:
    units = {
        APP_FILE: ("app.slice", APP_BYTES),
        GRAPHICAL_FILE: ("app-graphical.slice", CHILD_BYTES),
        INTERACTIVE_FILE: ("app-interactive.slice", CHILD_BYTES),
    }
    for path, action in actions:
        if action != "KEEP":
            continue
        unit, memory = units[path]
        values = user.show(unit, "MemoryLow", "Slice")
        if values.get("MemoryLow") != str(memory):
            raise PreflightError(f"Pre-existing {unit} KEEP file is not already effective.")
        if unit != "app.slice" and values.get("Slice") != "app.slice":
            raise PreflightError(f"Pre-existing {unit} KEEP file has an unexpected parent slice.")
        if _unit_cgroup_file(user, unit, "memory.low") != str(memory):
            raise PreflightError(f"Pre-existing {unit} KEEP file has a mismatched memory.low.")
        if unit == "app-interactive.slice":
            weights = user.show(unit, "CPUWeight", "IOWeight")
            if weights.get("CPUWeight") != str(CPU_WEIGHT) or weights.get("IOWeight") != str(IO_WEIGHT):
                raise PreflightError("Pre-existing app-interactive.slice KEEP file is not fully effective.")
            _verify_io_default(_unit_cgroup_file(user, unit, "io.weight"))


def capture_baseline(user: SystemdClient) -> dict[str, Any]:
    result: dict[str, Any] = {"units": {}}
    for unit in TARGET_UNITS:
        props = user.show(unit, *BASELINE_PROPERTIES, "ControlGroup")
        group = props.get("ControlGroup", "")
        cgroup: dict[str, str | None] = {name: None for name in BASELINE_CGROUP_FILES}
        if group:
            directory = _cgroup_directory(group)
            for filename in BASELINE_CGROUP_FILES:
                try:
                    cgroup[filename] = _read_control_file(directory / filename)
                except PreflightError:
                    cgroup[filename] = None
        result["units"][unit] = {
            "properties": {name: props.get(name, "") for name in BASELINE_PROPERTIES},
            "control_group": group,
            "cgroup": cgroup,
        }
    return result


def _baseline_cgroup_matches(filename: str, actual: str, props: dict[str, str]) -> bool:
    prop = {"memory.low": "MemoryLow", "cpu.weight": "CPUWeight", "io.weight": "IOWeight"}[filename]
    default = "0" if filename == "memory.low" else "100"
    expected = props.get(prop, "")
    if expected in {"", "[not set]"}:
        expected = default
    if expected in {"infinity", "inf"}:
        expected = "max"
    if filename == "io.weight":
        return re.findall(r"(?m)^default\s+(\d+)\s*$", actual) == [expected]
    return actual == expected


def verify_baseline(user: SystemdClient, baseline: dict[str, Any]) -> None:
    units = baseline.get("units")
    if not isinstance(units, dict) or set(units) != set(TARGET_UNITS):
        raise PreflightError("Transaction baseline metadata is malformed.")
    for unit in TARGET_UNITS:
        entry = units[unit]
        expected_props = entry.get("properties")
        if not isinstance(expected_props, dict) or set(expected_props) != set(BASELINE_PROPERTIES):
            raise PreflightError("Transaction baseline properties are malformed.")
        current = user.show(unit, *BASELINE_PROPERTIES, "ControlGroup")
        for name, expected in expected_props.items():
            if current.get(name, "") != expected:
                raise PreflightError(f"{unit} {name} was not restored to its pre-install value.")
        old_group = entry.get("control_group", "")
        current_group = current.get("ControlGroup", "")
        if old_group and current_group != old_group:
            raise PreflightError(f"{unit} ControlGroup changed while restoring previous state.")
        if current_group:
            directory = _cgroup_directory(current_group)
            saved_files = entry.get("cgroup")
            if not isinstance(saved_files, dict) or set(saved_files) != set(BASELINE_CGROUP_FILES):
                raise PreflightError("Transaction baseline cgroup data is malformed.")
            for filename, expected in saved_files.items():
                path = directory / filename
                if expected is not None:
                    if _read_control_file(path) != expected:
                        raise PreflightError(f"{unit} {filename} was not restored.")
                elif path.exists() and not _baseline_cgroup_matches(filename, _read_control_file(path), current):
                    raise PreflightError(f"{unit} {filename} differs from the restored property.")


def activate_policy(user: SystemdClient) -> None:
    user.daemon_reload()
    for unit in TARGET_UNITS:
        user.start(unit)


def _verify_legacy_noop(legacy: LegacyManifest, user: SystemdClient, system: SystemdClient, oomd: OomdClient, logger) -> None:
    if legacy.state != "COMMITTED":
        raise TransactionError("Legacy Bash FORMAT=2 is PREPARED; manual inspection is required.")
    ensure_no_symlink_parents(MANIFEST)
    try:
        MANIFEST.lstat()
    except FileNotFoundError:
        pass
    else:
        raise ConflictError("Both legacy and Python phase-07 manifests exist; refusing to infer ownership.")
    _preflight(user, system, oomd, logger)
    verify_policy_files()
    verify_effective(user, system, oomd)
    logger.info("Verified legacy FORMAT=2 as pre-existing; no file or manifest was rewritten.")


def _prepare(user: SystemdClient, system: SystemdClient, oomd: OomdClient, logger) -> IdentityFileTransaction:
    _preflight(user, system, oomd, logger)
    check_property_conflicts(user)
    return transaction(logger)


def run(mode: Mode, logger) -> None:
    if mode is Mode.AUTO_INSTALL:
        raise PreflightError("Phase 07 requires a manually approved --install operation.")
    user, system, oomd = clients(logger, mode)
    legacy = load_legacy_manifest()
    if legacy is not None:
        _verify_legacy_noop(legacy, user, system, oomd, logger)
        if mode is Mode.INSTALL:
            logger.info("INSTALL is a no-op for verified legacy state; ownership was not adopted.")
        return

    if mode in {Mode.DRY_RUN, Mode.STATUS}:
        component = _prepare(user, system, oomd, logger)
        actions = component.dry_run(CHANGES)
        if mode is Mode.STATUS and any(action == "CREATE" for _path, action in actions):
            raise PreflightError("One or more phase-07 policy drop-ins are missing.")
        if any(action == "KEEP" for _path, action in actions):
            verify_kept_effective(user, actions)
        if all(action in {"MANAGED", "KEEP"} for _path, action in actions):
            verify_policy_files()
            verify_effective(user, system, oomd)
        for path, action in actions:
            logger.info("[%s] %s", action, path.name)
        logger.info("Read-only mode created no state directory, log, lock or drop-in.")
        return

    with FileLock(LOCK_PATH):
        legacy = load_legacy_manifest()
        if legacy is not None:
            _verify_legacy_noop(legacy, user, system, oomd, logger)
            logger.info("INSTALL is a no-op for verified legacy state; ownership was not adopted.")
            return
        component = _prepare(user, system, oomd, logger)
        current = component.status()
        actions = component.dry_run(CHANGES)
        if current is not None:
            verify_policy_files()
            verify_effective(user, system, oomd)
            logger.info("Python identity transaction is already committed and effective.")
            return
        if all(action == "KEEP" for _path, action in actions):
            verify_policy_files()
            verify_effective(user, system, oomd)
            logger.info("All exact files were pre-existing KEEP objects; no manifest was created.")
            return
        if any(action == "KEEP" for _path, action in actions):
            verify_kept_effective(user, actions)
        baseline = capture_baseline(user)
        component.install(
            CHANGES,
            metadata={"baseline": baseline, "activation_required": True},
            activate=lambda: activate_policy(user),
            validate=lambda: verify_effective(user, system, oomd),
            rollback_activate=lambda: activate_policy(user),
            rollback_validate=lambda: verify_baseline(user, baseline),
        )
        logger.info("SUCCESS: phase-07 app subtree policy installed and verified.")


def rollback(mode: Mode, logger) -> None:
    if load_legacy_manifest() is not None:
        raise PreflightError("Legacy Bash FORMAT=2 has no device/inode identity; rollback is refused.")
    ensure_no_symlink_parents(MANIFEST)
    try:
        MANIFEST.lstat()
    except FileNotFoundError:
        logger.info("No Python-owned phase-07 transaction exists; all pre-existing files were preserved.")
        return
    user, _system, _oomd = clients(logger, mode)
    with FileLock(LOCK_PATH):
        if load_legacy_manifest() is not None:
            raise PreflightError("Legacy Bash FORMAT=2 appeared while rollback was waiting for the lock.")
        component = transaction(logger)
        data = component.status()
        if data is None:
            return
        metadata = data.get("metadata", {})
        baseline = metadata.get("baseline") if isinstance(metadata, dict) else None
        if not isinstance(baseline, dict):
            raise TransactionError("Python phase-07 journal has no valid pre-install baseline.")
        if data["state"] == "committed":
            component.verify_managed(data)
            verify_policy_files()
            system = SystemdClient(logger, mode, user=False)
            oomd = OomdClient(logger, mode)
            verify_effective(user, system, oomd)
        component.rollback(
            activate=lambda: activate_policy(user),
            validate=lambda: verify_baseline(user, baseline),
        )


def main(argv: list[str] | None = None) -> int:
    return run_installer(
        COMPONENT,
        "Configure app.slice MemoryLow and interactive CPU/I/O weights.",
        argv,
        dry_run=run,
        status=run,
        install=run,
        rollback=rollback,
        state_dir=STATE_DIR,
        read_only_no_state=True,
        allow_auto_install=False,
    )


if __name__ == "__main__":
    raise SystemExit(main())
