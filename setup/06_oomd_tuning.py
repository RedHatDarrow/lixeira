#!/usr/bin/env python3
"""Configure a single systemd-oomd pressure monitor for the user's app tree."""
from __future__ import annotations

import logging
import os
import re
import shutil
import time
from pathlib import Path

from setup_core.app import run_installer
from setup_core.cli import Mode
from setup_core.errors import PreflightError
from setup_core.filesystem import FileSnapshot
from setup_core.locking import FileLock
from setup_core.systemd import OomdClient, SystemdClient
from setup_core.transaction import FileChange, FileTransaction

COMPONENT = "06_oomd_tuning"
HOME = Path.home()
SYSTEMD_USER_DIR = HOME / ".config/systemd/user"
STATE_DIR = HOME / ".local/state/hypr-setup"
TRANSACTION_DIR = STATE_DIR / "transactions"
MANIFEST = TRANSACTION_DIR / f"{COMPONENT}.json"
UID = os.getuid()

BASE_FILE = SYSTEMD_USER_DIR / "slice.d/20-desktop-oomd-baseline.conf"
APP_FILE = SYSTEMD_USER_DIR / "app.slice.d/30-desktop-oomd-monitor.conf"
SCOPE_FILE = SYSTEMD_USER_DIR / "app-.scope.d/10-desktop-oomd-defaults.conf"

BASE_CONTENT = """[Slice]
# Disable CachyOS per-slice OOMD defaults inside this user manager.
# The app.slice policy below is the sole user-app memory-pressure monitor.
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=auto
"""
APP_CONTENT = """[Slice]
# Monitor the application tree for sustained memory pressure only.
# Swap occupancy alone is not used to kill user applications.
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=kill
ManagedOOMMemoryPressureLimit=60%
ManagedOOMMemoryPressureDurationSec=10s
"""
SCOPE_CONTENT = """[Scope]
# App scopes remain eligible below the app.slice monitor, but are not monitored separately.
ManagedOOMSwap=auto
ManagedOOMMemoryPressure=auto
"""

SYSTEM_ANCESTORS = ("-.slice", "user.slice", f"user-{UID}.slice", f"user@{UID}.service")
EXPECTED_LIMIT = "2576980377"  # systemd's normalized uint32 representation of 60%.


def transaction(logger: logging.Logger) -> FileTransaction:
    return FileTransaction(COMPONENT, MANIFEST, logger, allowed_roots=[SYSTEMD_USER_DIR])


def policy_changes() -> list[FileChange]:
    return [
        FileChange.text(BASE_FILE, BASE_CONTENT),
        FileChange.text(APP_FILE, APP_CONTENT),
        FileChange.text(SCOPE_FILE, SCOPE_CONTENT),
    ]


def clients(logger: logging.Logger, mode: Mode) -> tuple[SystemdClient, SystemdClient, OomdClient]:
    return SystemdClient(logger, mode, user=True), SystemdClient(logger, mode, user=False), OomdClient(logger, mode)


def check_static_prerequisites(user: SystemdClient, system: SystemdClient, oomd: OomdClient) -> None:
    if os.geteuid() == 0:
        raise PreflightError("Run this user-manager installer as the regular desktop user, not as root.")
    if shutil.which("systemctl") is None or shutil.which("oomctl") is None:
        raise PreflightError("Both systemctl and oomctl are required.")
    if Path("/sys/fs/cgroup/cgroup.controllers").exists() is False:
        raise PreflightError("Unified cgroup v2 is not mounted at /sys/fs/cgroup.")
    if user.version() < 257:
        raise PreflightError("systemd >= 257 is required for ManagedOOMMemoryPressureDurationSec.")
    user_root = user.show("-.slice", "ControlGroup").get("ControlGroup", "")
    if not user_root.startswith("/"):
        raise PreflightError("Could not connect to the systemd user manager or resolve its root ControlGroup.")
    if not system.is_active("systemd-oomd"):
        raise PreflightError("systemd-oomd is not active in the system manager.")
    oomd.dump()


def get_user_root(user: SystemdClient) -> str:
    properties = user.show("-.slice", "ControlGroup")
    root = properties.get("ControlGroup", "")
    if not root.startswith("/"):
        raise PreflightError("Could not resolve the user-manager root ControlGroup.")
    return root.rstrip("/")


def check_system_ancestors(system: SystemdClient) -> None:
    for unit in SYSTEM_ANCESTORS:
        props = system.show(unit, "ManagedOOMSwap", "ManagedOOMMemoryPressure")
        swap = props.get("ManagedOOMSwap", "")
        pressure = props.get("ManagedOOMMemoryPressure", "")
        if (swap, pressure) != ("auto", "auto"):
            raise PreflightError(
                f"System-manager ancestor {unit} is not auto/auto "
                f"(ManagedOOMSwap={swap}, ManagedOOMMemoryPressure={pressure}). "
                "This installer never modifies system-manager units."
            )


def parse_oomctl_paths(dump: str) -> list[tuple[str, str]]:
    section = ""
    result: list[tuple[str, str]] = []
    for line in dump.splitlines():
        if "Swap Monitored CGroups:" in line:
            section = "swap"
        elif "Memory Pressure Monitored CGroups:" in line:
            section = "memory"
        else:
            match = re.match(r"\s*Path:\s*(\S+)\s*$", line)
            if match and section:
                result.append((section, match.group(1)))
    return result


def verify_policy(
    user: SystemdClient,
    system: SystemdClient,
    oomd: OomdClient,
    logger: logging.Logger,
) -> None:
    check_system_ancestors(system)
    root = get_user_root(user)

    root_props = user.show("-.slice", "ManagedOOMSwap", "ManagedOOMMemoryPressure")
    if (root_props.get("ManagedOOMSwap"), root_props.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
        raise PreflightError("The user-manager root (-.slice) must remain ManagedOOMSwap=auto and ManagedOOMMemoryPressure=auto.")

    app = user.show(
        "app.slice",
        "ControlGroup",
        "ManagedOOMSwap",
        "ManagedOOMMemoryPressure",
        "ManagedOOMMemoryPressureLimit",
        "ManagedOOMMemoryPressureDurationUSec",
    )
    app_cgroup = app.get("ControlGroup", "").rstrip("/")
    if not app_cgroup or app_cgroup != f"{root}/app.slice":
        raise PreflightError(f"app.slice has an unexpected ControlGroup: {app_cgroup!r} (expected {root}/app.slice)")
    if app.get("ManagedOOMSwap") != "auto" or app.get("ManagedOOMMemoryPressure") != "kill":
        raise PreflightError("app.slice must be ManagedOOMSwap=auto and ManagedOOMMemoryPressure=kill.")
    if app.get("ManagedOOMMemoryPressureLimit") != EXPECTED_LIMIT:
        raise PreflightError(f"app.slice memory-pressure limit is not 60% (reported {app.get('ManagedOOMMemoryPressureLimit')!r}).")
    if app.get("ManagedOOMMemoryPressureDurationUSec") not in {"10s", "10000000"}:
        raise PreflightError("app.slice memory-pressure duration is not 10 seconds.")

    for unit in user.list_units("slice"):
        if unit == "-.slice" or unit == "app.slice":
            continue
        props = user.show(unit, "ManagedOOMSwap", "ManagedOOMMemoryPressure")
        if (props.get("ManagedOOMSwap"), props.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
            raise PreflightError(
                f"Loaded user slice {unit} must be auto/auto; got "
                f"{props.get('ManagedOOMSwap')}/{props.get('ManagedOOMMemoryPressure')}."
            )

    checked_scopes = 0
    for unit in user.list_units("scope"):
        if not (unit.startswith("app-") and unit.endswith(".scope")):
            continue
        props = user.show(unit, "ControlGroup", "ManagedOOMSwap", "ManagedOOMMemoryPressure")
        cgroup = props.get("ControlGroup", "")
        if not cgroup.startswith(root + "/"):
            continue
        checked_scopes += 1
        if (props.get("ManagedOOMSwap"), props.get("ManagedOOMMemoryPressure")) != ("auto", "auto"):
            raise PreflightError(f"Active scope {unit} is not OOMD auto/auto.")

    memory_paths: list[str] = []
    swap_paths: list[str] = []
    for section, path in parse_oomctl_paths(oomd.dump()):
        if path == root or path.startswith(root + "/"):
            (memory_paths if section == "memory" else swap_paths).append(path)
    if memory_paths != [app_cgroup] or swap_paths:
        raise PreflightError(
            "Unexpected OOMD topology in this user tree: "
            f"memory monitors={memory_paths}; swap monitors={swap_paths}; expected only {app_cgroup}."
        )

    logger.info("Verified OOMD topology: app.slice is the only user memory-pressure monitor; no user swap monitors.")
    logger.info("Verified %d loaded app-*.scope units are auto/auto.", checked_scopes)


def verify_policy_converges(
    user: SystemdClient,
    system: SystemdClient,
    oomd: OomdClient,
    logger: logging.Logger,
) -> None:
    last_error: PreflightError | None = None
    for attempt in range(12):
        try:
            verify_policy(user, system, oomd, logger)
            return
        except PreflightError as exc:
            last_error = exc
            if attempt < 11:
                time.sleep(0.25)
    assert last_error is not None
    raise last_error


def check_files(component: FileTransaction, logger: logging.Logger) -> None:
    for path, action in component.dry_run(policy_changes()):
        logger.info("[%s] %s", action, path)


def run(mode: Mode, logger: logging.Logger) -> None:
    if mode is Mode.AUTO_INSTALL:
        raise PreflightError(
            "Phase 06 is a manually approved OOMD policy. Use --install explicitly; "
            "the unattended runner intentionally skips this step."
        )

    user, system, oomd = clients(logger, mode)
    component = transaction(logger)

    with FileLock(STATE_DIR / "locks" / f"{COMPONENT}.lock"):
        if mode is Mode.STATUS:
            logger.info("Managed drop-in state:")
            expected = {BASE_FILE: BASE_CONTENT, APP_FILE: APP_CONTENT, SCOPE_FILE: SCOPE_CONTENT}
            for path, content in expected.items():
                snapshot = FileSnapshot.capture(path)
                state = "MISSING" if not snapshot.exists else "EXACT" if snapshot.content == content.encode("utf-8") else "DIFFERENT"
                logger.info("%-8s %s", state, path)
                if state != "EXACT":
                    raise PreflightError(f"Managed drop-in is {state.lower()}: {path}")
            manifest = component.status()
            logger.info("Transaction manifest: %s", "absent" if manifest is None else manifest["state"])
            if manifest is not None and manifest["state"] != "committed":
                raise PreflightError(f"Transaction manifest is not committed: {manifest['state']}")
            check_static_prerequisites(user, system, oomd)
            verify_policy_converges(user, system, oomd, logger)
            logger.info("SUCCESS: the effective OOMD policy is verified.")
            return

        if mode is Mode.ROLLBACK:
            component.rollback(activate=user.daemon_reload)
            return

        check_static_prerequisites(user, system, oomd)
        check_system_ancestors(system)
        check_files(component, logger)
        if mode is Mode.DRY_RUN:
            logger.info("DRY-RUN: no systemd drop-in, unit property, or systemd manager state was changed.")
            logger.info("Policy: app.slice pressure kill at 60%% for 10s; swap=auto; user slices and app scopes auto/auto.")
            return

        component.install(
            policy_changes(),
            activate=user.daemon_reload,
            validate=lambda: verify_policy_converges(user, system, oomd, logger),
        )


def main(argv: list[str] | None = None) -> int:
    return run_installer(
        COMPONENT,
        "Configure systemd-oomd monitoring for the current user's application tree.",
        argv,
        dry_run=run,
        status=run,
        install=run,
        rollback=run,
    )


if __name__ == "__main__":
    raise SystemExit(main())
