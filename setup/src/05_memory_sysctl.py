#!/usr/bin/env python3
"""Persistent sysctl/Udev policy for CachyOS + Hyprland."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import os
import pwd
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from setup_core.app import run_installer
from setup_core.cli import Mode
from setup_core.errors import ConflictError, PreflightError, TransactionError
from setup_core.locking import FileLock

COMPONENT = "05_memory_sysctl"
UID = os.getuid()
GID = os.getgid()
HOME = Path.home()
STATE_DIR = HOME / ".local/state/hypr-setup"
LOCK_PATH = STATE_DIR / "locks" / f"{COMPONENT}.lock"
HELPER_SOURCE = Path(__file__).with_name("05_memory_sysctl_helper.py")
ROOT_HELPER = Path("/usr/libexec/hypr-setup/05_memory_sysctl_helper.py")
SYSCTL_DIR = Path("/etc/sysctl.d")
SYSCTL_FILE = SYSCTL_DIR / "zz-cachyos-hypr-memory.conf"
UDEV_DIR = Path("/etc/udev/rules.d")
UDEV_FILE = UDEV_DIR / "zz-cachyos-hypr-zram-swappiness.rules"
VENDOR_UDEV = Path("/usr/lib/udev/rules.d/30-zram.rules")
ZRAM_CONFIG = Path("/etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf")
ROOT_STATE_DIR = Path("/var/lib/cachyos-hypr-setup")
ROOT_MANIFEST = ROOT_STATE_DIR / "05-memory-sysctl.manifest"
SYSCTL_SEARCH_DIRS = (
    Path("/etc/sysctl.d"),
    Path("/run/sysctl.d"),
    Path("/usr/local/lib/sysctl.d"),
    Path("/usr/lib/sysctl.d"),
)
UDEV_SEARCH_DIRS = (
    Path("/etc/udev/rules.d"),
    Path("/run/udev/rules.d"),
    Path("/usr/local/lib/udev/rules.d"),
    Path("/usr/lib/udev/rules.d"),
)
KEYS = (
    "vm.swappiness",
    "vm.page-cluster",
    "vm.watermark_boost_factor",
    "vm.watermark_scale_factor",
    "vm.dirty_background_bytes",
    "vm.dirty_bytes",
    "vm.dirty_writeback_centisecs",
)
TARGET_VALUES = {
    "vm.swappiness": 1,
    "vm.page-cluster": 0,
    "vm.watermark_boost_factor": 0,
    "vm.watermark_scale_factor": 125,
    "vm.dirty_background_bytes": 67108864,
    "vm.dirty_bytes": 268435456,
    "vm.dirty_writeback_centisecs": 1500,
}
# Load the helper from one immutable byte snapshot. The exact same bytes
# are later installed and hash-verified before the privileged executable runs.
if HELPER_SOURCE.is_symlink() or not HELPER_SOURCE.is_file():
    raise RuntimeError("Phase-05 helper source is missing or unsafe.")
_HELPER_SOURCE_BYTES = HELPER_SOURCE.read_bytes()
_HELPER_SOURCE_SHA256 = hashlib.sha256(_HELPER_SOURCE_BYTES).hexdigest()
_HELPER_MODULE = types.ModuleType("phase05_policy_payloads")
_HELPER_MODULE.__file__ = str(HELPER_SOURCE)
exec(compile(_HELPER_SOURCE_BYTES, str(HELPER_SOURCE), "exec"), _HELPER_MODULE.__dict__)
SYSCTL_BYTES = _HELPER_MODULE.SYSCTL_BYTES
UDEV_BYTES = _HELPER_MODULE.UDEV_BYTES
EXPECTED_SYSCTL = SYSCTL_BYTES.decode("utf-8")
EXPECTED_UDEV = UDEV_BYTES.decode("utf-8")
MAX_FILE_BYTES = 64 * 1024
TIMEOUT = 20

BOOTSTRAP_SCRIPT = r"""
import base64, hashlib, os, stat, sys, tempfile
from pathlib import Path

def fail(message):
    raise SystemExit("phase-05 helper bootstrap: " + message)

if len(sys.argv) != 3:
    fail("invalid argument count")
try:
    payload = base64.b64decode(sys.argv[1], validate=True)
except Exception:
    fail("invalid helper payload")
digest = hashlib.sha256(payload).hexdigest()
if digest != sys.argv[2]:
    fail("helper source hash mismatch")

target = Path("/usr/libexec/hypr-setup/05_memory_sysctl_helper.py")
for path in (Path("/usr"), Path("/usr/libexec")):
    info = path.lstat()
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) & 0o022):
        fail("unsafe helper parent")
parent = target.parent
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
        or info.st_nlink != 1 or target.read_bytes() != payload):
        fail("installed helper differs; refusing replacement")
else:
    fd, temp_name = tempfile.mkstemp(prefix=".05-memory-sysctl-helper.", dir=parent)
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fchown(stream.fileno(), 0, 0)
            os.fchmod(stream.fileno(), 0o755)
            os.fsync(stream.fileno())
        try:
            os.link(temp, target, follow_symlinks=False)
        except FileExistsError:
            info = target.lstat()
            if (stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
                or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) != 0o755
                or info.st_nlink != 1 or target.read_bytes() != payload):
                fail("helper appeared with unexpected identity or content")
        fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        temp.unlink(missing_ok=True)
print("READY")
"""


def _lstat(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _verify_user_directory(path: Path, *, create: bool) -> None:
    try:
        relative = Path(path).relative_to(HOME)
    except ValueError as exc:
        raise PreflightError("Private directory escaped HOME.") from exc
    current = HOME
    for part in relative.parts:
        current = current / part
        info = _lstat(current)
        if info is None:
            if not create:
                raise PreflightError(f"Required private directory is missing: {current}")
            try:
                current.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = _lstat(current)
        if (
            info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != UID or info.st_gid != GID
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(f"Unsafe private state directory: {current}")


def prepare_user_state() -> None:
    if os.geteuid() == 0 or UID <= 0:
        raise PreflightError("Run phase 05 as the regular desktop user, not as root.")
    try:
        account_home = Path(pwd.getpwuid(UID).pw_dir)
    except KeyError as exc:
        raise PreflightError("Current UID has no passwd entry.") from exc
    if account_home != HOME or not HOME.is_absolute() or not HOME.is_dir():
        raise PreflightError("HOME does not match the current account.")
    try:
        home_info = HOME.lstat()
    except OSError as exc:
        raise PreflightError("HOME cannot be inspected safely.") from exc
    if (
        stat.S_ISLNK(home_info.st_mode) or not stat.S_ISDIR(home_info.st_mode)
        or (home_info.st_uid, home_info.st_gid) != (UID, GID)
        or stat.S_IMODE(home_info.st_mode) & 0o022
    ):
        raise PreflightError("HOME has unsafe ownership, mode or symlink state.")
    _validate_system_directory(HOME.parent)
    for path in (
        HOME / ".local",
        HOME / ".local/state",
        STATE_DIR,
        STATE_DIR / "locks",
    ):
        _verify_user_directory(path, create=True)


def _validate_system_directory(path: Path, *, allow_missing_final: bool = False) -> None:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    parts = absolute.parts[1:]
    for index, part in enumerate(parts):
        current = current / part
        info = _lstat(current)
        if info is None:
            if allow_missing_final and index == len(parts) - 1:
                return
            raise PreflightError(f"System directory is missing: {current}")
        if (
            stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0 or info.st_gid != 0
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise PreflightError(f"Unsafe system directory: {current}")


def _read_regular(path: Path, *, maximum: int = MAX_FILE_BYTES) -> tuple[bytes, os.stat_result]:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise ConflictError(f"Expected a regular file of bounded size: {path}")
        data = bytearray()
        while len(data) <= maximum:
            chunk = os.read(fd, min(65536, maximum + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > maximum:
            raise ConflictError(f"File exceeds maximum size: {path}")
        after = os.fstat(fd)
        named = path.lstat()
        if (after.st_dev, after.st_ino) != (info.st_dev, info.st_ino) or (
            named.st_dev, named.st_ino
        ) != (after.st_dev, after.st_ino):
            raise ConflictError(f"File changed during inspection: {path}")
        return bytes(data), after
    finally:
        os.close(fd)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read_sysctl(key: str) -> int:
    result = subprocess.run(
        ["/usr/bin/sysctl", "-n", key],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="ascii", errors="strict", timeout=8, check=False, shell=False,
    )
    if result.returncode != 0 or not result.stdout.strip().isdecimal():
        raise PreflightError(f"Could not read numeric runtime sysctl: {key}")
    return int(result.stdout.strip())


def _read_zram_identity() -> tuple[str, int, int]:
    if not Path("/dev/zram0").is_block_device():
        raise PreflightError("/dev/zram0 block device is unavailable.")
    swaps = Path("/proc/swaps").read_text(encoding="ascii").splitlines()
    row = next((x.split() for x in swaps[1:] if x.split() and x.split()[0] == "/dev/zram0"), None)
    if row is None or len(row) < 5:
        raise PreflightError("/dev/zram0 is not active as swap.")
    algorithm_data = Path("/sys/block/zram0/comp_algorithm").read_text(encoding="ascii")
    algorithm = next((x[1:-1] for x in algorithm_data.split() if x.startswith("[") and x.endswith("]")), None)
    size = Path("/sys/block/zram0/disksize").read_text(encoding="ascii").strip()
    priority = row[4]
    if algorithm is None or not size.isdecimal() or not priority.lstrip("-").isdecimal():
        raise PreflightError("Cannot read active zram identity.")
    return algorithm, int(size), int(priority)


def _verify_zram_policy() -> None:
    _validate_system_directory(ZRAM_CONFIG.parent)
    data, _ = _read_regular(ZRAM_CONFIG)
    if b"compression-algorithm = lzo-rle" not in data or b"zram-size = min(ram / 2, 8192)" not in data:
        raise PreflightError("Phase-04 zram-generator policy does not match the approved configuration.")


def _verify_vendor_udev() -> None:
    _validate_system_directory(VENDOR_UDEV.parent)
    data, _ = _read_regular(VENDOR_UDEV)
    tokens = (
        b'KERNEL=="zram0"',
        b'ATTR{initstate}=="1"',
        b'SYSCTL{vm.swappiness}="150"',
        b"/sys/module/zswap/parameters/enabled",
    )
    if not all(token in data for token in tokens):
        raise PreflightError("CachyOS vendor zram rule changed; refusing to guess ordering.")


def _managed_sysctl_re() -> re.Pattern[str]:
    names = "|".join(re.escape(x.removeprefix("vm.")) for x in KEYS)
    return re.compile(r"^[ 	]*-?(?:vm[./])(?:" + names + r")[ 	]*=", re.MULTILINE)


def _scan_later_overrides() -> None:
    sysctl_re = _managed_sysctl_re()
    for directory in SYSCTL_SEARCH_DIRS:
        if not directory.is_dir():
            continue
        if directory.is_symlink():
            raise PreflightError("A sysctl search directory is a symlink; inspect it manually.")
        try:
            files = sorted(directory.glob("*.conf"))
        except OSError as exc:
            raise PreflightError("Could not inspect sysctl drop-in directory.") from exc
        for path in files:
            if path.name <= SYSCTL_FILE.name:
                continue
            if path.is_symlink():
                raise PreflightError("A later sysctl drop-in is a symlink; inspect it manually.")
            data, _ = _read_regular(path)
            if sysctl_re.search(data.decode("utf-8", errors="replace")):
                raise PreflightError("A later sysctl drop-in may override a managed key.")
    legacy = Path("/etc/sysctl.conf")
    if legacy.exists() or legacy.is_symlink():
        if legacy.is_symlink():
            raise PreflightError("/etc/sysctl.conf is a symlink; inspect it manually.")
        data, _ = _read_regular(legacy)
        if sysctl_re.search(data.decode("utf-8", errors="replace")):
            raise PreflightError("/etc/sysctl.conf contains a managed key.")
    for directory in UDEV_SEARCH_DIRS:
        if not directory.exists():
            continue
        if directory.is_symlink():
            raise PreflightError("A Udev search directory is a symlink; inspect it manually.")
        for path in directory.glob("*.rules"):
            if path.name <= UDEV_FILE.name:
                continue
            if path.is_symlink():
                raise PreflightError("A later Udev rule is a symlink; inspect it manually.")
            data, _ = _read_regular(path)
            text = data.decode("utf-8", errors="replace")
            if re.search(r'KERNEL=="zram[^" ]*"', text) and 'SYSCTL{vm.swappiness}' in text:
                raise PreflightError("A later Udev rule may override the managed swappiness value.")


def _check_collisions() -> None:
    for directory in (Path("/run/sysctl.d"), Path("/usr/local/lib/sysctl.d"), Path("/usr/lib/sysctl.d")):
        candidate = directory / SYSCTL_FILE.name
        if candidate.exists() or candidate.is_symlink():
            raise PreflightError("A sysctl filename collision exists outside /etc/sysctl.d.")
    for directory in (Path("/run/udev/rules.d"), Path("/usr/local/lib/udev/rules.d"), Path("/usr/lib/udev/rules.d")):
        candidate = directory / UDEV_FILE.name
        if candidate.exists() or candidate.is_symlink():
            raise PreflightError("A Udev filename collision exists outside /etc/udev/rules.d.")


def _target_state(path: Path, payload: bytes) -> tuple[str, dict[str, Any] | None]:
    info = _lstat(path)
    if info is None:
        return "MISSING", None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ConflictError(f"Managed target is not a regular file: {path}")
    data, metadata = _read_regular(path)
    if data != payload:
        raise ConflictError(f"Managed target differs from approved content: {path}")
    if (metadata.st_uid, metadata.st_gid, stat.S_IMODE(metadata.st_mode)) != (0, 0, 0o644):
        raise ConflictError(f"Managed target metadata differs from policy: {path}")
    return "EXACT", {
        "dev": metadata.st_dev, "ino": metadata.st_ino, "uid": metadata.st_uid,
        "gid": metadata.st_gid, "mode": stat.S_IMODE(metadata.st_mode),
        "size": metadata.st_size, "sha256": _sha(data),
    }


@dataclass(frozen=True)
class LegacyManifest:
    state: str
    sysctl_created: bool
    udev_created: bool
    before_runtime: dict[str, int]
    sysctl_sha256: str
    udev_sha256: str


def _parse_legacy_manifest(data: bytes) -> LegacyManifest | None:
    lines = data.splitlines()
    if not lines or lines[0] != b"FORMAT=2":
        return None
    try:
        text = data.decode("ascii")
    except UnicodeError as exc:
        raise ConflictError("Legacy phase-05 root journal is not valid ASCII.") from exc

    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.count("=") != 1:
            raise ConflictError("Legacy phase-05 root journal is malformed.")
        key, value = line.split("=", 1)
        if not key or not value or key in values:
            raise ConflictError("Legacy phase-05 root journal has duplicate or empty fields.")
        values[key] = value

    expected = {
        "FORMAT", "STATE", "SYSCTL_CREATED", "UDEV_CREATED",
        "SYSCTL_SHA256", "UDEV_SHA256",
    }
    expected.update(f"BEFORE_{key}" for key in KEYS)
    expected.update(f"TARGET_{key}" for key in KEYS)
    if set(values) != expected or values.get("FORMAT") != "2":
        raise ConflictError("Legacy phase-05 root journal does not contain the exact format-2 field set.")
    if values["STATE"] not in {"PREPARED", "COMMITTED"}:
        raise ConflictError("Legacy phase-05 root journal has an unsupported state.")
    if values["SYSCTL_CREATED"] not in {"0", "1"} or values["UDEV_CREATED"] not in {"0", "1"}:
        raise ConflictError("Legacy phase-05 root journal has invalid ownership flags.")
    if values["SYSCTL_SHA256"] != _sha(SYSCTL_BYTES) or values["UDEV_SHA256"] != _sha(UDEV_BYTES):
        raise ConflictError("Legacy phase-05 root journal belongs to a different policy payload.")

    before_runtime: dict[str, int] = {}
    for key in KEYS:
        before = values[f"BEFORE_{key}"]
        if not before.isdecimal() or values[f"TARGET_{key}"] != str(TARGET_VALUES[key]):
            raise ConflictError("Legacy phase-05 root journal contains invalid runtime policy values.")
        before_runtime[key] = int(before)

    return LegacyManifest(
        state=values["STATE"],
        sysctl_created=values["SYSCTL_CREATED"] == "1",
        udev_created=values["UDEV_CREATED"] == "1",
        before_runtime=before_runtime,
        sysctl_sha256=values["SYSCTL_SHA256"],
        udev_sha256=values["UDEV_SHA256"],
    )


def _read_manifest_unprivileged() -> dict[str, Any] | LegacyManifest | None:
    if not ROOT_STATE_DIR.exists() and not ROOT_STATE_DIR.is_symlink():
        return None
    _validate_system_directory(ROOT_STATE_DIR)
    info = _lstat(ROOT_MANIFEST)
    if info is None:
        return None
    if (
        stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
        or (info.st_uid, info.st_gid) != (0, 0)
        or stat.S_IMODE(info.st_mode) != 0o644 or info.st_size > MAX_FILE_BYTES
    ):
        raise ConflictError("Root transaction journal metadata is unsafe.")
    data, _ = _read_regular(ROOT_MANIFEST)
    legacy_journal = _parse_legacy_manifest(data)
    if legacy_journal is not None:
        return legacy_journal
    try:
        journal = json.loads(data.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ConflictError("Root transaction journal is invalid.") from exc
    if (
        not isinstance(journal, dict) or journal.get("schema") != 1
        or journal.get("component") != COMPONENT
        or journal.get("state") not in {"PREPARED", "COMMITTED", "ROLLBACK_FAILED"}
        or journal.get("target_values") != TARGET_VALUES
        or type(journal.get("udev_reload_pending", False)) is not bool
        or not isinstance(journal.get("entries"), dict)
        or set(journal["entries"]) != {"sysctl", "udev"}
    ):
        raise ConflictError("Root transaction journal does not match phase 05.")
    for name, target, payload in (("sysctl", SYSCTL_FILE, SYSCTL_BYTES), ("udev", UDEV_FILE, UDEV_BYTES)):
        entry = journal["entries"][name]
        if (
            not isinstance(entry, dict) or entry.get("path") != str(target)
            or entry.get("disposition") not in {"CREATE", "KEEP"}
            or entry.get("sha256") != _sha(payload)
        ):
            raise ConflictError("Root transaction journal contains invalid ownership data.")
        identity = entry.get("identity")
        if identity is not None and (not isinstance(identity, dict) or not all(k in identity for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256"))):
            raise ConflictError("Root transaction journal contains an invalid file identity.")
    return journal


def inspect_plan() -> tuple[str, dict[str, Any] | LegacyManifest | None]:
    journal = _read_manifest_unprivileged()
    sysctl_state, sysctl_identity = _target_state(SYSCTL_FILE, SYSCTL_BYTES)
    udev_state, udev_identity = _target_state(UDEV_FILE, UDEV_BYTES)
    if isinstance(journal, LegacyManifest):
        if journal.state != "COMMITTED":
            raise TransactionError(
                "An unfinished legacy phase-05 transaction exists; automatic recovery is disabled."
            )
        if sysctl_state != "EXACT" or udev_state != "EXACT":
            raise ConflictError(
                "Legacy phase-05 journal does not match both exact managed configuration files."
            )
        return "KEEP_LEGACY_COMMITTED", journal
    if journal is None:
        if sysctl_state == "EXACT" and udev_state == "EXACT":
            return "KEEP_PREEXISTING", None
        if sysctl_state == "MISSING" and udev_state == "MISSING":
            return "CREATE", None
        return "CREATE_WITH_KEEP", None
    if journal["state"] != "COMMITTED":
        raise TransactionError("An unfinished phase-05 transaction exists; run --rollback before retrying.")
    for name, identity in (("sysctl", sysctl_identity), ("udev", udev_identity)):
        entry = journal["entries"][name]
        if entry["disposition"] == "CREATE":
            expected = entry.get("identity")
            if identity is None or expected is None or any(identity.get(k) != expected.get(k) for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256")):
                raise ConflictError(f"Managed {name} target changed or was replaced.")
        elif identity is None or any(identity.get(k) != entry["identity"].get(k) for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256")):
            raise ConflictError(f"Pre-existing KEEP {name} target changed.")
    return "KEEP_MANAGED", journal


def _run(argv: list[str], *, timeout: int = TIMEOUT) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
            check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PreflightError(f"Read-only command failed: {type(exc).__name__}") from exc


def _parse_merged_sysctl(output: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in output.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", ";")):
            continue
        line = re.sub(r"[ 	]+#.*$", "", stripped)
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().replace("/", ".")
        value = value.strip()
        if key in TARGET_VALUES:
            values[key] = value
    return values


def verify_merged_sysctl(*, require_values: bool) -> None:
    result = _run(["/usr/bin/systemd-analyze", "--no-pager", "cat-config", "sysctl.d"])
    if result.returncode != 0:
        raise PreflightError("systemd-analyze could not read merged sysctl.d configuration.")
    values = _parse_merged_sysctl(result.stdout)
    if require_values:
        for key, expected in TARGET_VALUES.items():
            if values.get(key) != str(expected):
                raise PreflightError(f"Merged sysctl.d value differs from policy: {key}")
    # For dry-run/pre-install, the fixed target may not exist yet. The scan
    # above has already rejected later filenames that could override it.


def verify_udev(path: Path) -> None:
    result = _run(["/usr/bin/udevadm", "verify", str(path)])
    if result.returncode != 0:
        raise PreflightError("udevadm verify rejected the managed Udev rule.")


def _verify_live_unchanged(before: tuple[str, int, int]) -> None:
    after = _read_zram_identity()
    if before != after:
        raise TransactionError("The active /dev/zram0 identity changed during phase 05.")


def _verify_runtime_unchanged(before: dict[str, int]) -> None:
    after = {key: _read_sysctl(key) for key in KEYS}
    if before != after:
        raise TransactionError("Runtime sysctl values changed during persistent-only phase 05.")


def _read_runtime() -> dict[str, int]:
    result = {key: _read_sysctl(key) for key in KEYS}
    if _read_sysctl("vm.vfs_cache_pressure") != 50:
        raise PreflightError("vm.vfs_cache_pressure is not 50; refusing to change unrelated policy.")
    return result


def _preflight(
    logger: logging.Logger, *, for_status: bool
) -> tuple[str, dict[str, Any] | LegacyManifest | None, dict[str, int], tuple[str, int, int]]:
    if os.geteuid() == 0 or UID <= 0:
        raise PreflightError("Run phase 05 as the regular desktop user, not as root.")
    _validate_system_directory(SYSCTL_DIR)
    _validate_system_directory(UDEV_DIR)
    _verify_zram_policy()
    _verify_vendor_udev()
    _scan_later_overrides()
    _check_collisions()
    plan, journal = inspect_plan()
    runtime = _read_runtime()
    zram = _read_zram_identity()
    if plan in {"KEEP_PREEXISTING", "KEEP_MANAGED", "KEEP_LEGACY_COMMITTED"}:
        verify_merged_sysctl(require_values=True)
        verify_udev(UDEV_FILE)
    else:
        verify_merged_sysctl(require_values=False)
    logger.info("Phase-05 configuration plan: %s", plan)
    logger.info("Runtime baseline captured for seven managed keys; vfs_cache_pressure remains excluded.")
    logger.info("Active zram0 identity is available and will be checked unchanged.")
    return plan, journal, runtime, zram


def _stage_dir(token: str) -> Path:
    return STATE_DIR / f"05-memory-sysctl-stage-{token}"


def _write_stage_files(stage: Path) -> None:
    stage.mkdir(mode=0o700)
    os.chmod(stage, 0o700)
    for name, payload in (("sysctl.conf", SYSCTL_BYTES), ("zram.rules", UDEV_BYTES)):
        path = stage / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
    fd = os.open(stage.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _remove_stage(stage: Path) -> None:
    for child in (stage / "sysctl.conf", stage / "zram.rules"):
        try:
            info = child.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_uid != UID:
            continue
        child.unlink()
    try:
        info = stage.lstat()
        if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode) and info.st_uid == UID:
            stage.rmdir()
    except OSError:
        pass


def _run_pkexec(argv: list[str]) -> str:
    if not Path("/usr/bin/pkexec").is_file():
        raise PreflightError("pkexec is required for privileged phase-05 operations.")
    try:
        result = subprocess.run(
            ["/usr/bin/pkexec", *argv], stdin=None,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            timeout=120, check=False, shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PreflightError(f"Polkit helper could not run: {type(exc).__name__}") from exc
    if result.returncode != 0:
        raise TransactionError(f"Privileged phase-05 action failed (exit {result.returncode}).")
    return result.stdout.strip().splitlines()[-1] if result.stdout.strip() else ""


def _helper_source() -> bytes:
    if HELPER_SOURCE.is_symlink() or not HELPER_SOURCE.is_file():
        raise PreflightError("Phase-05 helper source is missing or unsafe.")
    data, info = _read_regular(HELPER_SOURCE, maximum=256 * 1024)
    if (
        info.st_uid != UID
        or hashlib.sha256(data).hexdigest() != _HELPER_SOURCE_SHA256
        or data != _HELPER_SOURCE_BYTES
    ):
        raise PreflightError("Phase-05 helper source changed after policy loading; refusing to elevate it.")
    return _HELPER_SOURCE_BYTES


def _verify_installed_helper(source: bytes) -> bool:
    if _lstat(ROOT_HELPER.parent) is None:
        _validate_system_directory(ROOT_HELPER.parent.parent)
        return False
    _validate_system_directory(ROOT_HELPER.parent)
    info = _lstat(ROOT_HELPER)
    if info is None:
        return False
    if (
        stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
        or (info.st_uid, info.st_gid) != (0, 0)
        or stat.S_IMODE(info.st_mode) != 0o755 or info.st_nlink != 1
    ):
        raise PreflightError("Installed phase-05 helper has unsafe identity.")
    data, _ = _read_regular(ROOT_HELPER, maximum=256 * 1024)
    if hashlib.sha256(data).digest() != hashlib.sha256(source).digest():
        raise PreflightError("Installed phase-05 helper differs from reviewed source; refusing replacement.")
    return True


def ensure_root_helper(source: bytes) -> None:
    if _verify_installed_helper(source):
        return
    encoded = base64.b64encode(source).decode("ascii")
    digest = hashlib.sha256(source).hexdigest()
    output = _run_pkexec(["/usr/bin/python3", "-c", BOOTSTRAP_SCRIPT, encoded, digest])
    if output != "READY" or not _verify_installed_helper(source):
        raise TransactionError("Phase-05 root helper installation could not be verified.")


def run_root_helper(action: str, token: str | None = None) -> str:
    if action == "apply":
        if token is None or not re.fullmatch(r"[0-9a-f]{32}", token):
            raise ValueError("Invalid private staging token.")
        argv = [str(ROOT_HELPER), "apply", token]
    elif action == "rollback":
        argv = [str(ROOT_HELPER), "rollback"]
    else:
        raise ValueError("Unsupported phase-05 helper action.")
    return _run_pkexec(argv)


def _require_interactive(mode: Mode) -> None:
    if mode in {Mode.INSTALL, Mode.ROLLBACK} and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise PreflightError("Phase-05 install/rollback requires an interactive terminal.")
    if mode is Mode.AUTO_INSTALL:
        raise PreflightError("Phase 05 requires interactive Polkit authorization and refuses --auto-install.")


def run(mode: Mode, logger: logging.Logger) -> None:
    _require_interactive(mode)
    if mode is Mode.ROLLBACK:
        with FileLock(LOCK_PATH):
            journal = _read_manifest_unprivileged()
            if journal is None:
                logger.info("No phase-05 root transaction exists; no system changes are owned.")
                return
            if isinstance(journal, LegacyManifest):
                raise PreflightError(
                    "Automatic rollback is disabled for the legacy format-2 journal because it has no inode identity; the journal and configuration files were left untouched."
                )
            ensure_root_helper(_helper_source())
            run_root_helper("rollback")
            logger.info("Phase-05 transaction rollback completed.")
        return

    with FileLock(LOCK_PATH):
        plan, journal, runtime_before, zram_before = _preflight(logger, for_status=(mode is Mode.STATUS))
        if mode is Mode.STATUS:
            if plan not in {"KEEP_PREEXISTING", "KEEP_MANAGED", "KEEP_LEGACY_COMMITTED"}:
                raise PreflightError("The two approved phase-05 configuration files are not both installed.")
            after_runtime = _read_runtime()
            _verify_live_unchanged(zram_before)
            if after_runtime != runtime_before:
                raise TransactionError("Runtime sysctl values changed during status inspection.")
            logger.info("SUCCESS: both phase-05 files and merged policy are valid; no changes made.")
            if plan == "KEEP_PREEXISTING":
                logger.info("The exact files predate the Python transaction and remain unowned KEEP state.")
            elif plan == "KEEP_LEGACY_COMMITTED":
                logger.info("A committed legacy Bash journal and both exact configuration files were recognized without conversion.")
                logger.info("The legacy journal is preserved; automatic rollback is disabled because it has no inode identities.")
            return

        if mode is Mode.DRY_RUN:
            with tempfile.TemporaryDirectory(prefix="05-memory-sysctl-dryrun-", dir=STATE_DIR) as tmp:
                stage = Path(tmp)
                payload_file = stage / "zram.rules"
                payload_file.write_bytes(UDEV_BYTES)
                payload_file.chmod(0o600)
                verify_udev(payload_file)
            _verify_live_unchanged(zram_before)
            if _read_runtime() != runtime_before:
                raise TransactionError("Runtime sysctl values changed during dry-run.")
            logger.info("DRY-RUN: %s; target files and Udev payload checks passed.", plan)
            logger.info("No privileged helper, system write or runtime sysctl change was performed.")
            return

        if mode is Mode.INSTALL:
            if plan in {"KEEP_PREEXISTING", "KEEP_MANAGED"}:
                logger.info("Both exact targets are already present; no file will be rewritten.")
                return
            if plan == "KEEP_LEGACY_COMMITTED":
                logger.info("A committed legacy Bash transaction is already present; no file or journal will be rewritten.")
                return
            token = secrets.token_hex(16)
            stage = _stage_dir(token)
            try:
                _write_stage_files(stage)
                source = _helper_source()
                ensure_root_helper(source)
                outcome = run_root_helper("apply", token)
                if outcome not in {"CREATED", "ALREADY_COMMITTED", "KEEP"}:
                    raise TransactionError("Privileged phase-05 helper returned an unexpected status.")
                try:
                    current_plan, _ = inspect_plan()
                    if current_plan not in {"KEEP_MANAGED", "KEEP_PREEXISTING"}:
                        raise TransactionError("The privileged helper did not leave both approved files committed.")
                    verify_merged_sysctl(require_values=True)
                    verify_udev(UDEV_FILE)
                    _verify_live_unchanged(zram_before)
                    if _read_runtime() != runtime_before:
                        raise TransactionError("Runtime sysctl values changed during persistent installation.")
                except Exception as validation_error:
                    if outcome == "CREATED":
                        try:
                            run_root_helper("rollback")
                        except Exception as rollback_error:
                            raise TransactionError(
                                f"Post-install validation failed and safe rollback also failed: {rollback_error}"
                            ) from validation_error
                    raise
                logger.info("SUCCESS: persistent phase-05 transaction committed; values apply on next boot/Udev event.")
            finally:
                _remove_stage(stage)
            return

        raise PreflightError(f"Unsupported phase-05 mode: {mode.value}")


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--help" not in args and "-h" not in args:
        try:
            prepare_user_state()
        except (OSError, PreflightError) as exc:
            print(f"ERROR: phase-05 private state is unsafe: {exc}", file=sys.stderr)
            return 1
    return run_installer(
        COMPONENT,
        "Configure persistent sysctl and zram Udev policy without changing live sysctls.",
        args,
        dry_run=run,
        status=run,
        install=run,
        rollback=run,
        state_dir=STATE_DIR,
    )


if __name__ == "__main__":
    raise SystemExit(main())
