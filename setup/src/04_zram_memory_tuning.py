#!/usr/bin/env python3
"""Transactional persistent zram-generator policy for CachyOS + Hyprland."""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from setup_core.app import run_installer
from setup_core.cli import Mode
from setup_core.errors import ConflictError, PreflightError, TransactionError
from setup_core.locking import FileLock

COMPONENT = "04_zram_memory_tuning"
UID = os.getuid()
GID = os.getgid()
HOME = Path.home()
STATE_DIR = HOME / ".local/state/hypr-setup"
LOCK_PATH = STATE_DIR / "locks" / f"{COMPONENT}.lock"
ROOT_HELPER = Path("/usr/libexec/hypr-setup/04_zram_memory_tuning_helper.py")
HELPER_SOURCE = Path(__file__).with_name("04_zram_memory_tuning_helper.py")
CONFIG_DIR = Path("/etc/systemd/zram-generator.conf.d")
CONFIG_FILE = CONFIG_DIR / "99-cachyos-desktop-zram.conf"
ROOT_STATE_DIR = Path("/var/lib/hypr-setup/phase04")
ROOT_MANIFEST = ROOT_STATE_DIR / "transaction.json"
GENERATOR = Path("/usr/lib/systemd/system-generators/zram-generator")
SYSTEMD_ANALYZE = Path("/usr/bin/systemd-analyze")
EXPECTED_CONFIG = """# CachyOS + Hyprland desktop tuning, adapted from Omarchy 4.6.
# zram is intentionally capped at 8 GiB. No disk-swap overflow is configured
# by this project; therefore this will be the only configured swap device
# unless another swap device is added separately.
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages
"""
EXPECTED_BYTES = EXPECTED_CONFIG.encode("utf-8")
EXPECTED_VALUES = {
    "zram-size": "min(ram / 2, 8192)",
    "compression-algorithm": "lzo-rle",
    "swap-priority": "100",
    "options": "discard=pages",
}
BOOTSTRAP_SCRIPT = r"""
import base64, hashlib, os, stat, sys, tempfile
from pathlib import Path

def fail(message):
    raise SystemExit("phase-04 helper bootstrap: " + message)

if len(sys.argv) != 3:
    fail("invalid internal invocation")
try:
    payload = base64.b64decode(sys.argv[1], validate=True)
except Exception:
    fail("invalid helper payload")
if hashlib.sha256(payload).hexdigest() != sys.argv[2]:
    fail("source payload hash mismatch")
target = Path("/usr/libexec/hypr-setup/04_zram_memory_tuning_helper.py")
parent = target.parent
for path in (Path("/usr"), Path("/usr/libexec")):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) & 0o022):
        fail("unsafe helper parent")
try:
    info = parent.lstat()
except FileNotFoundError:
    os.mkdir(parent, 0o755)
    os.chown(parent, 0, 0, follow_symlinks=False)
    os.chmod(parent, 0o755, follow_symlinks=False)
    info = parent.lstat()
if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
    or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) & 0o022):
    fail("unsafe helper directory")
try:
    info = target.lstat()
except FileNotFoundError:
    info = None
if info is not None:
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) != 0o755
        or target.read_bytes() != payload or info.st_nlink != 1):
        fail("existing helper differs; refusing replacement")
else:
    fd, name = tempfile.mkstemp(prefix=".04-zram-helper.", dir=parent)
    stage = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fchown(stream.fileno(), 0, 0)
            os.fchmod(stream.fileno(), 0o755)
            os.fsync(stream.fileno())
        try:
            os.link(stage, target, follow_symlinks=False)
        except FileExistsError:
            info = target.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_gid != 0
                or stat.S_IMODE(info.st_mode) != 0o755 or target.read_bytes() != payload):
                fail("helper appeared with different content")
        finally:
            stage.unlink(missing_ok=True)
        fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except Exception:
        stage.unlink(missing_ok=True)
        raise
print("Helper installed or already exact.")
"""


def _lstat(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def prepare_user_state() -> None:
    try:
        account_home = Path(pwd.getpwuid(UID).pw_dir)
    except KeyError as exc:
        raise PreflightError("The current UID has no passwd entry.") from exc
    if account_home != HOME or not HOME.is_absolute():
        raise PreflightError("HOME does not match the current account.")

    current = Path(HOME.anchor)
    for part in HOME.parts[1:-1]:
        current = current / part
        info = _lstat(current)
        if (
            info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(f"Unsafe ancestor of the home directory: {current}")
    home_info = _lstat(HOME)
    if (
        home_info is None or stat.S_ISLNK(home_info.st_mode) or not stat.S_ISDIR(home_info.st_mode)
        or home_info.st_uid != UID or stat.S_IMODE(home_info.st_mode) & 0o022
    ):
        raise PreflightError("The home directory has an unexpected owner or permissions.")

    for relative in (Path(".local"), Path(".local/state"), Path(".local/state/hypr-setup"), Path(".local/state/hypr-setup/locks")):
        path = HOME / relative
        info = _lstat(path)
        if info is None:
            try:
                path.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = _lstat(path)
        if (
            info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != UID or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(f"Unsafe private state directory: {path}")

def _verify_system_directory_chain(path: Path, *, allow_missing_final: bool = False) -> None:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for index, component in enumerate(absolute.parts[1:]):
        current = current / component
        info = _lstat(current)
        if info is None:
            is_final = index == len(absolute.parts[1:]) - 1
            if allow_missing_final and is_final:
                return
            raise PreflightError(f"System configuration directory is missing: {current}")
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0
            or info.st_gid != 0
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(f"Unsafe system configuration directory: {current}")


def _read_regular(path: Path, *, max_bytes: int = 64 * 1024) -> tuple[bytes, os.stat_result]:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        raise
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > max_bytes:
            raise ConflictError(f"Managed path is not a regular file of an expected size: {path}")
        data = bytearray()
        while len(data) <= max_bytes:
            chunk = os.read(fd, min(65536, max_bytes + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > max_bytes:
            raise ConflictError(f"Managed file exceeds the permitted size: {path}")
        after = os.fstat(fd)
        named = path.lstat()
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino) or (
            after.st_dev, after.st_ino
        ) != (named.st_dev, named.st_ino):
            raise ConflictError(f"Managed file changed during inspection: {path}")
        return bytes(data), after
    finally:
        os.close(fd)


def _read_root_manifest() -> dict[str, Any] | None:
    current = Path("/")
    for component in ROOT_STATE_DIR.parts[1:]:
        current = current / component
        directory_info = _lstat(current)
        if directory_info is None:
            return None
        if (
            stat.S_ISLNK(directory_info.st_mode) or not stat.S_ISDIR(directory_info.st_mode)
            or directory_info.st_uid != 0 or directory_info.st_gid != 0
            or stat.S_IMODE(directory_info.st_mode) & 0o022
        ):
            raise ConflictError("The root phase-04 journal directory has unsafe metadata.")
    info = _lstat(ROOT_MANIFEST)
    if info is None:
        return None
    if (
        stat.S_ISLNK(info.st_mode)
        or not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or stat.S_IMODE(info.st_mode) != 0o644
        or info.st_size > 64 * 1024
    ):
        raise ConflictError("The root-owned phase-04 journal has unsafe metadata.")
    try:
        data = json.loads(ROOT_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConflictError("The root-owned phase-04 journal is unreadable or invalid.") from exc
    if (
        not isinstance(data, dict)
        or data.get("schema") != 1
        or data.get("component") != COMPONENT
        or data.get("target") != str(CONFIG_FILE)
        or data.get("state") not in {"prepared", "committed", "rollback_failed"}
    ):
        raise ConflictError("The root-owned phase-04 journal does not match this component.")
    identity = data.get("file_identity")
    if not isinstance(identity, dict) or not all(
        key in identity for key in ("dev", "ino", "uid", "gid", "mode", "size", "sha256")
    ):
        raise ConflictError("The root-owned phase-04 journal has no valid file identity.")
    return data


def _target_state() -> tuple[str, dict[str, Any] | None]:
    info = _lstat(CONFIG_FILE)
    if info is None:
        return "MISSING", None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ConflictError("The zram configuration target is not a regular file.")
    content, metadata = _read_regular(CONFIG_FILE)
    if content != EXPECTED_BYTES:
        raise ConflictError("A different zram configuration already exists; it will not be overwritten.")
    if (metadata.st_uid, metadata.st_gid, stat.S_IMODE(metadata.st_mode)) != (0, 0, 0o644):
        raise ConflictError("The exact zram configuration has unexpected owner, group or mode.")
    digest = hashlib.sha256(content).hexdigest()
    identity = {
        "dev": metadata.st_dev,
        "ino": metadata.st_ino,
        "uid": metadata.st_uid,
        "gid": metadata.st_gid,
        "mode": stat.S_IMODE(metadata.st_mode),
        "size": metadata.st_size,
        "sha256": digest,
    }
    return "EXACT", identity


def _journal_matches_target(journal: dict[str, Any], identity: dict[str, Any] | None) -> bool:
    if identity is None:
        return False
    expected = journal["file_identity"]
    return all(identity.get(key) == expected.get(key) for key in ("dev", "ino", "uid", "gid", "mode", "size", "sha256"))


def _inspect_plan() -> tuple[str, dict[str, Any] | None]:
    journal = _read_root_manifest()
    target_state, identity = _target_state()
    if journal is None:
        return ("CREATE" if target_state == "MISSING" else "KEEP_PREEXISTING"), None
    if journal["state"] != "committed":
        raise TransactionError("An unfinished phase-04 transaction exists; use --rollback before retrying.")
    if not _journal_matches_target(journal, identity):
        raise ConflictError("The phase-04 managed file was changed or replaced; refusing to modify it.")
    return "KEEP_MANAGED", journal


def read_live_zram() -> dict[str, Any]:
    if not Path("/dev/zram0").is_block_device():
        raise PreflightError("/dev/zram0 is not present as a block device.")
    swaps = Path("/proc/swaps").read_text(encoding="utf-8").splitlines()
    swap_fields = next((line.split() for line in swaps[1:] if line.split() and line.split()[0] == "/dev/zram0"), None)
    if swap_fields is None or len(swap_fields) < 5:
        raise PreflightError("/dev/zram0 is not active as swap.")
    algo_text = Path("/sys/block/zram0/comp_algorithm").read_text(encoding="ascii")
    active = re.search(r"\[([^\]]+)\]", algo_text)
    if not active or not re.search(r"(?<![A-Za-z0-9_-])lzo-rle(?![A-Za-z0-9_-])", algo_text):
        raise PreflightError("The running kernel does not report lzo-rle as a supported zram algorithm.")
    disk_size = Path("/sys/block/zram0/disksize").read_text(encoding="ascii").strip()
    if not disk_size.isdecimal() or not swap_fields[4].lstrip("-").isdecimal():
        raise PreflightError("The active zram capacity or swap priority is unreadable.")
    if shutil.which("zramctl") is None:
        raise PreflightError("zramctl is required to inspect the active zram device.")
    stats = subprocess.run(
        ["zramctl", "--noheadings", "--raw", "--output", "NAME,ALGORITHM,DISKSIZE,DATA,COMPR,TOTAL"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", timeout=10, check=False, shell=False,
    )
    if stats.returncode != 0:
        raise PreflightError("Could not read zramctl statistics.")
    row = next((line.strip() for line in stats.stdout.splitlines() if line.split() and line.split()[0] == "/dev/zram0"), "")
    if not row:
        raise PreflightError("zramctl did not report /dev/zram0.")
    return {
        "algorithm": active.group(1),
        "disksize": int(disk_size),
        "priority": int(swap_fields[4]),
        "stats": row,
    }


def ram_target_mib() -> int:
    mem = Path("/proc/meminfo").read_text(encoding="ascii")
    match = re.search(r"^MemTotal:\s+(\d+)\s+kB$", mem, re.MULTILINE)
    if not match:
        raise PreflightError("Could not determine physical RAM size.")
    ram_mib = int(match.group(1)) // 1024
    return min(ram_mib // 2, 8192)


def _copy_generator_config(root: Path) -> None:
    for prefix in ("/usr/lib", "/usr/local/lib", "/etc", "/run"):
        source_base = Path(prefix) / "systemd"
        target_base = root / prefix.lstrip("/") / "systemd"
        main_file = source_base / "zram-generator.conf"
        dropin_dir = source_base / "zram-generator.conf.d"
        if main_file.exists() or main_file.is_symlink():
            target_base.mkdir(parents=True, exist_ok=True)
            if main_file.is_symlink():
                os.symlink(os.readlink(main_file), target_base / main_file.name)
            else:
                shutil.copy2(main_file, target_base / main_file.name)
        if dropin_dir.is_dir() and not dropin_dir.is_symlink():
            target_base.mkdir(parents=True, exist_ok=True)
            shutil.copytree(dropin_dir, target_base / dropin_dir.name, symlinks=True, dirs_exist_ok=True)


def run_generator_test(logger: logging.Logger, *, overlay: bool, label: str) -> None:
    if not GENERATOR.is_file() or not os.access(GENERATOR, os.X_OK):
        raise PreflightError("The zram-generator executable is unavailable.")
    target_mib = ram_target_mib()
    with tempfile.TemporaryDirectory(prefix="04-zram-root-", dir=STATE_DIR) as root_name, tempfile.TemporaryDirectory(
        prefix="04-zram-out-", dir=STATE_DIR
    ) as output_name:
        root, output = Path(root_name), Path(output_name)
        (root / "proc").mkdir(parents=True)
        shutil.copy2("/proc/meminfo", root / "proc/meminfo")
        shutil.copy2("/proc/cmdline", root / "proc/cmdline")
        _copy_generator_config(root)
        if overlay:
            staged_target = root / CONFIG_FILE.relative_to("/")
            staged_target.parent.mkdir(parents=True, exist_ok=True)
            staged_target.write_bytes(EXPECTED_BYTES)
            staged_target.chmod(0o644)
        normal, early, late = output / "normal", output / "early", output / "late"
        for path in (normal, early, late):
            path.mkdir()
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "SYSTEMD_COLORS": "0", "ZRAM_GENERATOR_ROOT": str(root)}
        result = subprocess.run(
            [str(GENERATOR), str(normal), str(early), str(late)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", env=env, cwd=STATE_DIR,
            timeout=45, check=False, shell=False,
        )
        if result.returncode != 0:
            raise PreflightError(f"zram-generator {label} test failed (exit {result.returncode}).")
        swap_unit = next((p for p in output.rglob("dev-zram0.swap") if p.is_file() and not p.is_symlink()), None)
        if swap_unit is None:
            raise PreflightError("zram-generator did not produce dev-zram0.swap.")
        unit_text = swap_unit.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^Priority=100\s*$", unit_text, re.MULTILINE):
            raise PreflightError("Generated zram swap unit does not contain Priority=100.")
        if not re.search(r"^Options=discard=pages\s*$", unit_text, re.MULTILINE):
            raise PreflightError("Generated zram swap unit does not contain Options=discard=pages.")
        expected_line = f"Creating unit file dev-zram0.swap (/dev/zram0 with {target_mib}MB)"
        if expected_line not in result.stdout:
            raise PreflightError("zram-generator produced a different size than min(ram / 2, 8192).")
    logger.info("zram-generator %s: generated dev-zram0.swap with %s MB, priority 100 and discard=pages.", label, target_mib)


def _parse_effective_config(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    in_zram = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_zram = stripped == "[zram0]"
            continue
        if in_zram and "=" in stripped and not stripped.startswith(("#", ";")):
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def verify_effective_config(logger: logging.Logger) -> None:
    result = subprocess.run(
        [str(SYSTEMD_ANALYZE), "--no-pager", "cat-config", "systemd/zram-generator.conf"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", timeout=15, check=False, shell=False,
    )
    if result.returncode != 0:
        raise PreflightError("systemd-analyze could not read the merged zram-generator configuration.")
    values = _parse_effective_config(result.stdout)
    for key, expected in EXPECTED_VALUES.items():
        if values.get(key) != expected:
            raise PreflightError(f"Effective zram-generator value {key!r} differs from the approved policy.")
    logger.info("Merged zram-generator configuration matches the approved policy.")


def _verify_root_helper(*, require_current_source: bool) -> None:
    if HELPER_SOURCE.is_symlink() or not HELPER_SOURCE.is_file():
        raise PreflightError("The phase-04 privileged helper source is missing or unsafe.")
    source = HELPER_SOURCE.read_bytes()
    current = Path("/")
    for component in ROOT_HELPER.parts[1:-1]:
        current = current / component
        info = _lstat(current)
        if (
            info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError("The installed privileged-helper path is unsafe.")
    info = _lstat(ROOT_HELPER)
    if info is None:
        raise FileNotFoundError(ROOT_HELPER)
    if (
        stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) != 0o755
        or info.st_nlink != 1
    ):
        raise PreflightError("The installed phase-04 helper has unsafe metadata.")
    if require_current_source and ROOT_HELPER.read_bytes() != source:
        raise PreflightError("The installed phase-04 helper differs from the repository version; refusing replacement.")


def _run_pkexec(argv: list[str]) -> subprocess.CompletedProcess[str]:
    if not Path("/usr/bin/pkexec").is_file():
        raise PreflightError("pkexec is required for the privileged phase-04 operation.")
    try:
        result = subprocess.run(
            ["/usr/bin/pkexec", *argv], stdin=None, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", timeout=90, check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PreflightError(f"Privileged phase-04 helper could not run: {type(exc).__name__}") from exc
    if result.returncode != 0:
        detail = result.stdout.strip().splitlines()[-1] if result.stdout.strip() else "no helper output"
        raise TransactionError(f"Privileged phase-04 action failed (exit {result.returncode}): {detail}")
    return result


def ensure_root_helper() -> None:
    source = HELPER_SOURCE.read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    try:
        _verify_root_helper(require_current_source=True)
        return
    except FileNotFoundError:
        pass
    _run_pkexec([
        "/usr/bin/python3", "-c", BOOTSTRAP_SCRIPT,
        base64.b64encode(source).decode("ascii"), digest,
    ])
    _verify_root_helper(require_current_source=True)


def run_root_helper(action: str, *, rollback: bool = False) -> str:
    if action not in {"apply", "rollback"}:
        raise ValueError("Unsupported root helper action.")
    _verify_root_helper(require_current_source=not rollback)
    result = _run_pkexec([str(ROOT_HELPER), action])
    return result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""


def _require_interactive(mode: Mode) -> None:
    if mode in {Mode.INSTALL, Mode.ROLLBACK} and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise PreflightError("Phase-04 install/rollback requires an interactive terminal.")
    if mode is Mode.AUTO_INSTALL:
        raise PreflightError("Phase 04 requires an interactive Polkit authorization and cannot auto-install.")


def _preflight(logger: logging.Logger) -> dict[str, Any]:
    if os.geteuid() == 0 or UID <= 0:
        raise PreflightError("Run phase 04 as the regular desktop user, not as root.")
    if shutil.which("systemd-analyze") is None:
        raise PreflightError("systemd-analyze is required.")
    if not GENERATOR.is_file():
        raise PreflightError("zram-generator is not installed.")
    live = read_live_zram()
    logger.info(
        "Active zram identity before operation: algorithm=%s, disksize_bytes=%s, priority=%s",
        live["algorithm"], live["disksize"], live["priority"],
    )
    logger.info("Active zram statistics (informational only): %s", live["stats"])
    return live


def _verify_live_unchanged(before: dict[str, Any], logger: logging.Logger) -> None:
    after = read_live_zram()
    stable_before = (before["algorithm"], before["disksize"], before["priority"])
    stable_after = (after["algorithm"], after["disksize"], after["priority"])
    if stable_before != stable_after:
        raise TransactionError("The active /dev/zram0 identity changed during configuration; inspect the host.")
    logger.info("Active zram identity unchanged; no running swap device was reset or restarted.")


def run(mode: Mode, logger: logging.Logger) -> None:
    _require_interactive(mode)
    if mode is Mode.ROLLBACK:
        journal = _read_root_manifest()
        if journal is None:
            logger.info("No phase-04 root transaction exists; no system file was changed.")
            return
        run_root_helper("rollback", rollback=True)
        logger.info("Phase-04 zram configuration transaction rolled back.")
        return

    with FileLock(LOCK_PATH):
        live_before = _preflight(logger)
        _verify_system_directory_chain(CONFIG_DIR, allow_missing_final=True)
        plan, journal = _inspect_plan()
        logger.info("Zram configuration plan: %s", plan)
        if mode is Mode.STATUS:
            if plan == "CREATE":
                raise PreflightError("The approved persistent zram configuration is not installed.")
            verify_effective_config(logger)
            run_generator_test(logger, overlay=False, label="status")
            _verify_live_unchanged(live_before, logger)
            if plan == "KEEP_PREEXISTING":
                logger.info("The exact configuration predates the Python transaction; it is preserved as unowned state.")
            else:
                logger.info("The phase-04 configuration is committed and its root journal matches the exact file identity.")
            return

        if mode is Mode.DRY_RUN:
            run_generator_test(logger, overlay=True, label="dry-run")
            if plan == "CREATE":
                logger.info("[CREATE] %s (root-owned transaction helper required)", CONFIG_FILE)
            else:
                logger.info("[%s] %s", plan, CONFIG_FILE)
            logger.info("DRY-RUN: no system configuration or active zram state was changed.")
            return

        if mode is Mode.INSTALL:
            if plan == "CREATE":
                run_generator_test(logger, overlay=True, label="pre-install")
                ensure_root_helper()
                outcome = run_root_helper("apply")
                if outcome not in {"CREATED", "ALREADY_COMMITTED", "KEEP"}:
                    raise TransactionError(f"Unexpected privileged helper result: {outcome}")
                try:
                    state, identity = _target_state()
                    if state != "EXACT":
                        raise TransactionError("The privileged helper did not create the exact configuration.")
                    verify_effective_config(logger)
                    run_generator_test(logger, overlay=False, label="post-install")
                    _verify_live_unchanged(live_before, logger)
                except Exception:
                    if outcome == "CREATED":
                        try:
                            run_root_helper("rollback", rollback=True)
                        except Exception as rollback_exc:
                            raise TransactionError(
                                f"Post-install verification failed and automatic rollback also failed: {rollback_exc}"
                            )
                    raise
                logger.info("SUCCESS: persistent zram configuration created and verified; it takes effect after reboot.")
            else:
                verify_effective_config(logger)
                run_generator_test(logger, overlay=False, label="already-installed")
                _verify_live_unchanged(live_before, logger)
                logger.info("The exact zram configuration is already present; no file was rewritten.")
            return

        raise PreflightError(f"Unsupported phase-04 mode: {mode.value}")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" not in args and "-h" not in args:
        try:
            prepare_user_state()
        except (OSError, PreflightError) as exc:
            print(f"ERROR: phase-04 local state is unsafe: {exc}", file=sys.stderr)
            return 1
    return run_installer(
        COMPONENT,
        "Configure persistent zram-generator settings without changing the active zram device.",
        args,
        dry_run=run,
        status=run,
        install=run,
        rollback=run,
        state_dir=STATE_DIR,
    )


if __name__ == "__main__":
    raise SystemExit(main())
