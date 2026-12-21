#!/usr/bin/python3
"""Fixed-path, root-owned transaction helper for phase-05 sysctl/Udev policy."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pwd
import secrets
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

COMPONENT = "05_memory_sysctl"
HELPER_PATH = Path("/usr/libexec/hypr-setup/05_memory_sysctl_helper.py")
SYSCTL_DIR = Path("/etc/sysctl.d")
SYSCTL_FILE = SYSCTL_DIR / "zz-cachyos-hypr-memory.conf"
UDEV_DIR = Path("/etc/udev/rules.d")
UDEV_FILE = UDEV_DIR / "zz-cachyos-hypr-zram-swappiness.rules"
VENDOR_UDEV = Path("/usr/lib/udev/rules.d/30-zram.rules")
ZRAM_CONFIG = Path("/etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf")
STATE_DIR = Path("/var/lib/cachyos-hypr-setup")
MANIFEST = STATE_DIR / "05-memory-sysctl.manifest"
LOCK_FILE = STATE_DIR / "05-memory-sysctl.transaction.lock"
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
SYSCTL_BYTES = (
    b"# CachyOS + Hyprland memory tuning adapted from Omarchy 4.6.\n"
    b"# Applied by systemd-sysctl at boot. The later zram udev rule reapplies\n"
    b"# vm.swappiness=1 after CachyOS 30-zram.rules sets it to 150.\n"
    b"# CachyOS already sets vm.vfs_cache_pressure=50; keep that value unchanged.\n"
    b"vm.swappiness=1\n"
    b"vm.page-cluster=0\n"
    b"vm.watermark_boost_factor=0\n"
    b"vm.watermark_scale_factor=125\n"
    b"vm.dirty_background_bytes=67108864\n"
    b"vm.dirty_bytes=268435456\n"
    b"vm.dirty_writeback_centisecs=1500\n"
)
UDEV_BYTES = (
    b"# Apply after CachyOS 30-zram.rules; only override its swappiness.\n"
    b'ACTION=="change", KERNEL=="zram0", ATTR{initstate}=="1", SYSCTL{vm.swappiness}="1"\n'
)
PAYLOADS = {"sysctl": SYSCTL_BYTES, "udev": UDEV_BYTES}
TARGETS = {"sysctl": SYSCTL_FILE, "udev": UDEV_FILE}
VENDOR_TOKENS = (
    b'KERNEL=="zram0"',
    b'ATTR{initstate}=="1"',
    b'SYSCTL{vm.swappiness}="150"',
    b"/sys/module/zswap/parameters/enabled",
)
MAX_FILE_BYTES = 64 * 1024
OWNER_ROOT = (0, 0)


class HelperError(RuntimeError):
    pass


def lstat(path: Path) -> os.stat_result | None:
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def validate_directory_chain(
    path: Path,
    *,
    anchor: Path = Path("/"),
    owner: tuple[int, int] = OWNER_ROOT,
    exact_mode: int | None = None,
) -> None:
    try:
        relative = Path(path).relative_to(anchor)
    except ValueError as exc:
        raise HelperError("Managed directory escaped its fixed anchor.") from exc
    current = Path(anchor)
    chain = [current]
    for part in relative.parts:
        if part in ("", ".", ".."):
            raise HelperError("Unsafe path component.")
        current = current / part
        chain.append(current)
    for index, candidate in enumerate(chain):
        info = lstat(candidate)
        if info is None:
            raise HelperError(f"Required directory is missing: {candidate}")
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != owner
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise HelperError(f"Unsafe directory in managed path: {candidate}")
        if exact_mode is not None and index == len(chain) - 1 and stat.S_IMODE(info.st_mode) != exact_mode:
            raise HelperError(f"Unexpected directory mode: {candidate}")


def ensure_directory(
    path: Path,
    *,
    anchor: Path,
    owner: tuple[int, int],
    mode: int = 0o755,
) -> tuple[int, int] | None:
    try:
        relative = Path(path).relative_to(anchor)
    except ValueError as exc:
        raise HelperError("Managed directory escaped its fixed anchor.") from exc
    validate_directory_chain(anchor, anchor=anchor, owner=owner)
    current = Path(anchor)
    created_identity = None
    for part in relative.parts:
        current = current / part
        info = lstat(current)
        if info is None:
            os.mkdir(current, mode)
            os.chown(current, *owner, follow_symlinks=False)
            os.chmod(current, mode, follow_symlinks=False)
            info = current.lstat()
            fsync_directory(current.parent)
            if current == path:
                created_identity = (info.st_dev, info.st_ino)
        if (
            stat.S_ISLNK(info.st_mode)
            or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != owner
            or stat.S_IMODE(info.st_mode) != mode
        ):
            raise HelperError(f"Unsafe managed directory: {current}")
    return created_identity


def _read_regular(path: Path, *, max_bytes: int = MAX_FILE_BYTES) -> tuple[bytes, os.stat_result]:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > max_bytes:
            raise HelperError(f"Expected a regular file of bounded size: {path}")
        data = bytearray()
        while len(data) <= max_bytes:
            chunk = os.read(fd, min(65536, max_bytes + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > max_bytes:
            raise HelperError(f"File exceeds size limit: {path}")
        after = os.fstat(fd)
        named = path.lstat()
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino) or (
            after.st_dev, after.st_ino
        ) != (named.st_dev, named.st_ino):
            raise HelperError(f"File changed during inspection: {path}")
        return bytes(data), after
    finally:
        os.close(fd)


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def capture_identity(
    path: Path,
    payload: bytes,
    *,
    owner: tuple[int, int] = OWNER_ROOT,
    mode: int = 0o644,
) -> dict[str, int | str]:
    data, info = _read_regular(path)
    if data != payload or (info.st_uid, info.st_gid) != owner or stat.S_IMODE(info.st_mode) != mode:
        raise HelperError(f"File does not match the exact managed state: {path}")
    return {
        "dev": info.st_dev,
        "ino": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
        "size": info.st_size,
        "sha256": digest_bytes(data),
    }


def identity_matches(
    path: Path,
    expected: dict[str, Any] | None,
    payload: bytes,
    *,
    owner: tuple[int, int] = OWNER_ROOT,
) -> bool:
    if not isinstance(expected, dict):
        return False
    try:
        actual = capture_identity(path, payload, owner=owner)
    except (OSError, HelperError):
        return False
    return all(
        actual.get(key) == expected.get(key)
        for key in ("dev", "ino", "uid", "gid", "mode", "size", "sha256")
    )


def read_sysctl(key: str) -> int:
    result = subprocess.run(
        ["/usr/bin/sysctl", "-n", key],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="ascii",
        errors="strict",
        timeout=8,
        check=False,
        shell=False,
    )
    value = result.stdout.strip()
    if result.returncode != 0 or not value.isdecimal():
        raise HelperError(f"Could not read numeric runtime sysctl {key}.")
    return int(value)


def write_sysctl(key: str, value: int) -> None:
    result = subprocess.run(
        ["/usr/bin/sysctl", "-w", f"{key}={value}"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=8,
        check=False,
        shell=False,
    )
    if result.returncode != 0 or read_sysctl(key) != value:
        raise HelperError(f"Runtime restoration failed for {key}.")


def read_zram_identity() -> tuple[str, int, int]:
    if not Path("/dev/zram0").is_block_device():
        raise HelperError("The active zram0 block device is unavailable.")
    swaps = Path("/proc/swaps").read_text(encoding="ascii").splitlines()
    row = next((line.split() for line in swaps[1:] if line.split() and line.split()[0] == "/dev/zram0"), None)
    if row is None or len(row) < 5:
        raise HelperError("zram0 is not active as swap.")
    algorithm_text = Path("/sys/block/zram0/comp_algorithm").read_text(encoding="ascii")
    algorithm = next(
        (item[1:-1] for item in algorithm_text.split() if item.startswith("[") and item.endswith("]")),
        None,
    )
    size = Path("/sys/block/zram0/disksize").read_text(encoding="ascii").strip()
    priority = row[4]
    if algorithm is None or not size.isdecimal() or not priority.lstrip("-").isdecimal():
        raise HelperError("The active zram0 identity is unreadable.")
    return algorithm, int(size), int(priority)


def scan_later_overrides() -> None:
    managed = set(KEYS)
    for directory in (Path("/etc/sysctl.d"), Path("/run/sysctl.d"), Path("/usr/local/lib/sysctl.d"), Path("/usr/lib/sysctl.d")):
        if not directory.exists():
            continue
        validate_directory_chain(directory)
        for path in directory.glob("*.conf"):
            if path.name <= SYSCTL_FILE.name:
                continue
            if path.is_symlink():
                raise HelperError("A later sysctl drop-in is a symlink; inspect it manually.")
            data, _ = _read_regular(path)
            for line in data.decode("utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith(("#", ";")) or "=" not in stripped:
                    continue
                key = stripped.split("=", 1)[0].strip().lstrip("-").replace("/", ".")
                if key in managed:
                    raise HelperError("A later sysctl drop-in may override a managed key.")
    legacy = Path("/etc/sysctl.conf")
    if legacy.exists() or legacy.is_symlink():
        data, _ = _read_regular(legacy)
        for line in data.decode("utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith(("#", ";")) and "=" in stripped:
                key = stripped.split("=", 1)[0].strip().lstrip("-").replace("/", ".")
                if key in managed:
                    raise HelperError("/etc/sysctl.conf contains a managed key.")
    for directory in (Path("/etc/udev/rules.d"), Path("/run/udev/rules.d"), Path("/usr/local/lib/udev/rules.d"), Path("/usr/lib/udev/rules.d")):
        if not directory.exists():
            continue
        validate_directory_chain(directory)
        for path in directory.glob("*.rules"):
            if path.name <= UDEV_FILE.name:
                continue
            if path.is_symlink():
                raise HelperError("A later Udev rule is a symlink; inspect it manually.")
            data, _ = _read_regular(path)
            text = data.decode("utf-8", errors="replace")
            if re.search(r'KERNEL=="zram[^" ]*"', text) and 'SYSCTL{vm.swappiness}' in text:
                raise HelperError("A later Udev rule may override managed swappiness.")


def verify_host_preconditions() -> tuple[str, int, int]:
    for directory in (SYSCTL_DIR, UDEV_DIR, VENDOR_UDEV.parent, ZRAM_CONFIG.parent):
        validate_directory_chain(directory)
    # Detect same-name files in higher-priority/later configuration roots.
    # /lib is intentionally omitted: on Arch it is commonly a symlink alias
    # for /usr/lib, which is already checked under its canonical path.
    for directory in (Path("/run/sysctl.d"), Path("/usr/local/lib/sysctl.d"), Path("/usr/lib/sysctl.d")):
        candidate = directory / SYSCTL_FILE.name
        if lstat(candidate) is not None:
            raise HelperError("A sysctl filename collision exists outside /etc/sysctl.d.")
    for directory in (Path("/run/udev/rules.d"), Path("/usr/local/lib/udev/rules.d"), Path("/usr/lib/udev/rules.d")):
        candidate = directory / UDEV_FILE.name
        if lstat(candidate) is not None:
            raise HelperError("A Udev filename collision exists outside /etc/udev/rules.d.")
    scan_later_overrides()
    zram_config, _ = _read_regular(ZRAM_CONFIG)
    if (
        b"compression-algorithm = lzo-rle" not in zram_config
        or b"zram-size = min(ram / 2, 8192)" not in zram_config
    ):
        raise HelperError("Phase-04 persistent zram config differs from approved policy.")
    vendor_rule, _ = _read_regular(VENDOR_UDEV)
    if not all(token in vendor_rule for token in VENDOR_TOKENS):
        raise HelperError("CachyOS vendor zram Udev rule changed; review before applying phase 05.")
    if read_sysctl("vm.vfs_cache_pressure") != 50:
        raise HelperError("vm.vfs_cache_pressure is not 50; refusing to change unrelated policy.")
    return read_zram_identity()


def verify_user_stage(stage: Path, uid: int, gid: int, home: Path) -> None:
    if not stage.is_absolute() or stage.parent != home / ".local/state/hypr-setup":
        raise HelperError("Staging directory is outside the fixed private state location.")
    _check_user_path(home, uid, gid)
    info = lstat(stage)
    if (
        info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
        or (info.st_uid, info.st_gid) != (uid, gid) or stat.S_IMODE(info.st_mode) != 0o700
    ):
        raise HelperError("User staging directory has unsafe metadata.")
    for name, payload in (("sysctl.conf", SYSCTL_BYTES), ("zram.rules", UDEV_BYTES)):
        path = stage / name
        data, file_info = _read_regular(path)
        if data != payload or (file_info.st_uid, file_info.st_gid) != (uid, gid) or stat.S_IMODE(file_info.st_mode) != 0o600:
            raise HelperError(f"User staging payload is unsafe or differs from fixed policy: {name}")
        if name == "zram.rules":
            verified = subprocess.run(
                ["/usr/bin/udevadm", "verify", str(path)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=15, check=False, shell=False,
            )
            if verified.returncode != 0:
                raise HelperError("udevadm verify rejected the staged phase-05 Udev rule.")


def _check_user_path(home: Path, uid: int, gid: int) -> None:
    if not home.is_absolute() or home == Path("/") or ".." in home.parts:
        raise HelperError("The invoking user's home path is invalid.")
    current = Path("/")
    for part in home.parts[1:-1]:
        current = current / part
        info = lstat(current)
        if (
            info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise HelperError("An ancestor of the invoking user's home directory is unsafe.")
    home_info = lstat(home)
    if (
        home_info is None or stat.S_ISLNK(home_info.st_mode) or not stat.S_ISDIR(home_info.st_mode)
        or (home_info.st_uid, home_info.st_gid) != (uid, gid) or stat.S_IMODE(home_info.st_mode) & 0o022
    ):
        raise HelperError("The invoking user's home directory is unsafe.")
    current = home
    for part in (".local", "state", "hypr-setup"):
        current = current / part
        info = lstat(current)
        if (
            info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or (info.st_uid, info.st_gid) != (uid, gid) or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise HelperError("A private user staging ancestor is unsafe.")


def _reload_udev(runner: Callable[..., Any] = subprocess.run) -> None:
    result = runner(
        ["/usr/bin/udevadm", "control", "--reload"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=20,
        check=False,
        shell=False,
    )
    if result.returncode != 0:
        raise HelperError("udevadm control --reload failed.")


class SystemPolicyTransaction:
    """Testable transaction model; production helper instantiates only fixed paths."""

    def __init__(
        self,
        *,
        sysctl_file: Path = SYSCTL_FILE,
        udev_file: Path = UDEV_FILE,
        manifest: Path = MANIFEST,
        state_dir: Path = STATE_DIR,
        system_anchor: Path = Path("/"),
        state_anchor: Path = Path("/var/lib"),
        lock_file: Path = LOCK_FILE,
        owner: tuple[int, int] = OWNER_ROOT,
        require_root: bool = True,
        sysctl_reader: Callable[[str], int] | None = None,
        sysctl_writer: Callable[[str, int], None] | None = None,
        zram_reader: Callable[[], tuple[str, int, int]] | None = None,
        udev_reloader: Callable[[], None] | None = None,
        validate_host: bool = True,
    ) -> None:
        self.sysctl_file = Path(sysctl_file)
        self.udev_file = Path(udev_file)
        self.manifest = Path(manifest)
        self.state_dir = Path(state_dir)
        self.system_anchor = Path(system_anchor)
        self.state_anchor = Path(state_anchor)
        self.lock_file = Path(lock_file)
        self.owner = owner
        self.require_root = require_root
        self.sysctl_reader = sysctl_reader or read_sysctl
        self.sysctl_writer = sysctl_writer or write_sysctl
        self.zram_reader = zram_reader or read_zram_identity
        self.udev_reloader = udev_reloader or _reload_udev
        self.validate_host = validate_host

    def _require_root(self) -> None:
        if self.require_root and os.geteuid() != 0:
            raise HelperError("Phase-05 helper must run as root.")

    def _validate_paths(self) -> None:
        validate_directory_chain(self.sysctl_file.parent, anchor=self.system_anchor, owner=self.owner)
        validate_directory_chain(self.udev_file.parent, anchor=self.system_anchor, owner=self.owner)
        validate_directory_chain(self.state_dir, anchor=self.state_anchor, owner=self.owner)

    def _read_manifest(self) -> dict[str, Any] | None:
        info = lstat(self.manifest)
        if info is None:
            return None
        if (
            stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != self.owner
            or stat.S_IMODE(info.st_mode) != 0o644 or info.st_size > MAX_FILE_BYTES
        ):
            raise HelperError("Phase-05 transaction journal has unsafe metadata.")
        data, _ = _read_regular(self.manifest)
        try:
            journal = json.loads(data.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise HelperError("Phase-05 transaction journal is invalid.") from exc
        if (
            not isinstance(journal, dict) or journal.get("schema") != 1
            or journal.get("component") != COMPONENT
            or journal.get("state") not in {"PREPARED", "COMMITTED", "ROLLBACK_FAILED"}
            or journal.get("target_values") != TARGET_VALUES
            or type(journal.get("udev_reload_pending", False)) is not bool
        ):
            raise HelperError("Phase-05 transaction journal does not match this component.")
        entries = journal.get("entries")
        before = journal.get("before_runtime")
        if not isinstance(entries, dict) or set(entries) != {"sysctl", "udev"}:
            raise HelperError("Phase-05 transaction journal entries are invalid.")
        if not isinstance(before, dict) or set(before) != set(KEYS):
            raise HelperError("Phase-05 transaction runtime baseline is incomplete.")
        if any(type(before[key]) is not int or before[key] < 0 for key in KEYS):
            raise HelperError("Phase-05 transaction runtime values are invalid.")
        for name, target, payload in (
            ("sysctl", self.sysctl_file, SYSCTL_BYTES),
            ("udev", self.udev_file, UDEV_BYTES),
        ):
            entry = entries[name]
            if not isinstance(entry, dict) or entry.get("path") != str(target):
                raise HelperError("Phase-05 transaction journal contains an unexpected target.")
            if entry.get("disposition") not in {"CREATE", "KEEP"} or entry.get("sha256") != digest_bytes(payload):
                raise HelperError("Phase-05 transaction journal disposition/hash is invalid.")
            for key in ("identity", "stage_identity"):
                ident = entry.get(key)
                if ident is not None and (
                    not isinstance(ident, dict)
                    or not all(k in ident for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256"))
                ):
                    raise HelperError("Phase-05 transaction journal file identity is invalid.")
            if entry["disposition"] == "KEEP" and entry.get("identity") is None:
                raise HelperError("A KEEP entry must preserve the pre-existing file identity.")
            if journal["state"] == "COMMITTED" and entry["disposition"] == "CREATE" and entry.get("identity") is None:
                raise HelperError("A COMMITTED CREATE entry must have a target identity.")
            stage_name = entry.get("stage_name")
            if stage_name is not None and (
                not isinstance(stage_name, str)
                or not stage_name.startswith(f".{target.name}.stage-")
                or "/" in stage_name
            ):
                raise HelperError("Phase-05 transaction journal has an unsafe staging name.")
        return journal

    def _write_manifest(self, journal: dict[str, Any]) -> None:
        info = lstat(self.manifest)
        if info is not None and (
            stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
            or (info.st_uid, info.st_gid) != self.owner or stat.S_IMODE(info.st_mode) != 0o644
        ):
            raise HelperError("Refusing to replace an unsafe transaction journal.")
        fd, name = tempfile.mkstemp(prefix=".05-memory-sysctl.manifest.", dir=self.state_dir)
        temporary = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(journal, stream, sort_keys=True, indent=2)
                stream.write("\n")
                stream.flush()
                os.fchown(stream.fileno(), *self.owner)
                os.fchmod(stream.fileno(), 0o644)
                os.fsync(stream.fileno())
            os.replace(temporary, self.manifest)
            os.chown(self.manifest, *self.owner, follow_symlinks=False)
            os.chmod(self.manifest, 0o644, follow_symlinks=False)
            fsync_directory(self.state_dir)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise

    def _lock(self):
        validate_directory_chain(self.lock_file.parent, anchor=self.state_anchor, owner=self.owner)
        fd = os.open(
            self.lock_file,
            os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0),
            0o600,
        )
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode) or (info.st_uid, info.st_gid) != self.owner
        ):
            os.close(fd)
            raise HelperError("Phase-05 transaction lock has unsafe metadata.")
        os.fchown(fd, *self.owner)
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd

    def _read_targets(self) -> dict[str, dict[str, Any] | None]:
        result = {}
        for name, path in (("sysctl", self.sysctl_file), ("udev", self.udev_file)):
            info = lstat(path)
            if info is None:
                result[name] = None
                continue
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise HelperError(f"Target is not a regular file: {path}")
            result[name] = capture_identity(path, PAYLOADS[name], owner=self.owner)
        return result

    def _target_identity_matches(self, name: str, expected: dict[str, Any] | None) -> bool:
        target = self.sysctl_file if name == "sysctl" else self.udev_file
        return identity_matches(target, expected, PAYLOADS[name], owner=self.owner)

    def _write_stage(self, name: str, entry: dict[str, Any]) -> Path:
        target = self.sysctl_file if name == "sysctl" else self.udev_file
        stage_name = entry["stage_name"]
        stage = target.parent / stage_name
        fd = os.open(
            stage,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        try:
            os.fchown(fd, *self.owner)
            os.fchmod(fd, 0o644)
            payload = PAYLOADS[name]
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("short write")
                view = view[written:]
            os.fsync(fd)
            entry["stage_identity"] = {
                "dev": os.fstat(fd).st_dev,
                "ino": os.fstat(fd).st_ino,
                "uid": os.fstat(fd).st_uid,
                "gid": os.fstat(fd).st_gid,
                "mode": stat.S_IMODE(os.fstat(fd).st_mode),
                "size": os.fstat(fd).st_size,
                "sha256": digest_bytes(payload),
            }
        except Exception:
            os.close(fd)
            stage.unlink(missing_ok=True)
            raise
        os.close(fd)
        entry["stage_name"] = stage_name
        fsync_directory(target.parent)
        return stage

    def _create_from_stage(self, name: str, entry: dict[str, Any]) -> None:
        target = self.sysctl_file if name == "sysctl" else self.udev_file
        stage = target.parent / entry["stage_name"]
        payload = PAYLOADS[name]
        if not identity_matches(stage, entry["stage_identity"], payload, owner=self.owner):
            raise HelperError(f"Staging inode changed before promotion: {name}")
        try:
            os.link(stage, target, follow_symlinks=False)
        except FileExistsError as exc:
            raise HelperError(f"Target appeared after preflight; refusing overwrite: {target}") from exc
        fsync_directory(target.parent)
        actual = capture_identity(target, payload, owner=self.owner)
        if any(actual.get(k) != entry["stage_identity"].get(k) for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256")):
            raise HelperError(f"Promoted target inode differs from staging inode: {target}")
        entry["identity"] = actual

    def _host_snapshot(self) -> tuple[dict[str, int], tuple[str, int, int] | None]:
        runtime = {key: self.sysctl_reader(key) for key in KEYS}
        zram = self.zram_reader() if self.validate_host else None
        return runtime, zram

    def apply(self, stage_dir: Path | None = None, user_uid: int | None = None, user_gid: int | None = None) -> str:
        self._require_root()
        if user_uid is None or user_gid is None or stage_dir is None:
            raise HelperError("A validated user staging directory is required.")
        if user_uid <= 0:
            raise HelperError("The invoking user must not be root.")
        _check_user_path(Path(pwd.getpwuid(user_uid).pw_dir), user_uid, user_gid)
        verify_user_stage(stage_dir, user_uid, user_gid, Path(pwd.getpwuid(user_uid).pw_dir))
        ensure_directory(self.state_dir, anchor=self.state_anchor, owner=self.owner, mode=0o755)
        self._validate_paths()
        lock_fd = self._lock()
        try:
            zram_before = verify_host_preconditions() if self.validate_host else None
            previous = self._read_manifest()
            if previous is not None:
                if previous["state"] == "COMMITTED":
                    for name in ("sysctl", "udev"):
                        entry = previous["entries"][name]
                        if entry["disposition"] == "CREATE" and not self._target_identity_matches(name, entry["identity"]):
                            raise HelperError(f"Committed target was replaced or modified: {name}")
                        if entry["disposition"] == "KEEP" and not self._target_identity_matches(name, entry["identity"]):
                            raise HelperError(f"Pre-existing KEEP target changed: {name}")
                    return "ALREADY_COMMITTED"
                raise HelperError("An unfinished phase-05 transaction exists; use --rollback before retrying.")

            existing = self._read_targets()
            before_runtime, zram_snapshot = self._host_snapshot()
            if self.validate_host and zram_snapshot != zram_before:
                raise HelperError("The active zram0 identity changed during phase-05 preflight.")
            if self.validate_host and read_sysctl("vm.vfs_cache_pressure") != 50:
                raise HelperError("vm.vfs_cache_pressure changed from the approved value 50.")
            entries = {}
            for name in ("sysctl", "udev"):
                entries[name] = {
                    "path": str(self.sysctl_file if name == "sysctl" else self.udev_file),
                    "disposition": "KEEP" if existing[name] is not None else "CREATE",
                    "identity": existing[name],
                    "stage_name": None,
                    "stage_identity": None,
                    "sha256": digest_bytes(PAYLOADS[name]),
                }
            if all(entry["disposition"] == "KEEP" for entry in entries.values()):
                return "KEEP"

            journal = {
                "schema": 1,
                "component": COMPONENT,
                "state": "PREPARED",
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "target_values": TARGET_VALUES,
                "before_runtime": before_runtime,
                "entries": entries,
                "udev_reload_pending": False,
            }
            self._write_manifest(journal)
            for name in ("sysctl", "udev"):
                entry = entries[name]
                if entry["disposition"] == "KEEP":
                    continue
                target = self.sysctl_file if name == "sysctl" else self.udev_file
                entry["stage_name"] = f".{target.name}.stage-{secrets.token_hex(8)}"
                self._write_manifest(journal)
                self._write_stage(name, entry)
                self._write_manifest(journal)
                self._create_from_stage(name, entry)
                self._write_manifest(journal)

            if entries["udev"]["disposition"] == "CREATE":
                journal["udev_reload_pending"] = True
                self._write_manifest(journal)
                self.udev_reloader()
                journal["udev_reload_pending"] = False
                self._write_manifest(journal)
            after_runtime, zram_after = self._host_snapshot()
            if after_runtime != before_runtime:
                raise HelperError("Runtime sysctl values changed during persistent-only installation.")
            if self.validate_host and zram_after != zram_before:
                raise HelperError("The active zram0 identity changed during phase-05 installation.")
            if self.validate_host and read_sysctl("vm.vfs_cache_pressure") != 50:
                raise HelperError("vm.vfs_cache_pressure changed during phase-05 installation.")

            journal["state"] = "COMMITTED"
            journal["committed_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._write_manifest(journal)

            for name in ("sysctl", "udev"):
                entry = entries[name]
                if entry["stage_name"] is not None:
                    target = self.sysctl_file if name == "sysctl" else self.udev_file
                    stage = target.parent / entry["stage_name"]
                    if lstat(stage) is not None:
                        if not identity_matches(stage, entry["stage_identity"], PAYLOADS[name], owner=self.owner):
                            raise HelperError(f"Staging inode changed after commit: {name}")
                        stage.unlink()
                        fsync_directory(target.parent)
                    entry["stage_name"] = None
                    entry["stage_identity"] = None
                    self._write_manifest(journal)
            return "CREATED"
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)

    def rollback(self) -> str:
        self._require_root()
        if lstat(self.state_dir) is None:
            return "NO_TRANSACTION"
        self._validate_paths()
        lock_fd = self._lock()
        try:
            journal = self._read_manifest()
            if journal is None:
                return "NO_TRANSACTION"
            conflicts: list[str] = []
            removed = {"sysctl": False, "udev": False}
            for name in ("udev", "sysctl"):
                entry = journal["entries"][name]
                target = self.udev_file if name == "udev" else self.sysctl_file
                payload = PAYLOADS[name]
                if entry["disposition"] == "CREATE":
                    target_info = lstat(target)
                    if target_info is None:
                        removed[name] = True
                    elif identity_matches(
                        target,
                        entry["identity"] or entry["stage_identity"],
                        payload,
                        owner=self.owner,
                    ):
                        if name == "udev":
                            journal["udev_reload_pending"] = True
                            self._write_manifest(journal)
                        target.unlink()
                        fsync_directory(target.parent)
                        removed[name] = True
                        if name == "udev":
                            self.udev_reloader()
                            journal["udev_reload_pending"] = False
                            self._write_manifest(journal)
                    else:
                        conflicts.append(f"target {name} was replaced or modified")

                    stage_name = entry["stage_name"]
                    if stage_name:
                        stage = target.parent / stage_name
                        if lstat(stage) is not None:
                            if identity_matches(stage, entry["stage_identity"], payload, owner=self.owner):
                                stage.unlink()
                                fsync_directory(target.parent)
                            else:
                                conflicts.append(f"staging inode for {name} was replaced or modified")
                        if not lstat(stage):
                            entry["stage_name"] = None
                            entry["stage_identity"] = None
                            self._write_manifest(journal)

            if journal.get("udev_reload_pending"):
                self.udev_reloader()
                journal["udev_reload_pending"] = False
                self._write_manifest(journal)

            if journal.get("committed_at") is not None and self.validate_host:
                for key in KEYS:
                    restore = (
                        (key == "vm.swappiness" and removed["sysctl"] and removed["udev"])
                        or (key != "vm.swappiness" and removed["sysctl"])
                    )
                    if not restore:
                        continue
                    current = self.sysctl_reader(key)
                    if current == TARGET_VALUES[key]:
                        self.sysctl_writer(key, journal["before_runtime"][key])

            for name in ("sysctl", "udev"):
                entry = journal["entries"][name]
                target = self.sysctl_file if name == "sysctl" else self.udev_file
                if entry["disposition"] == "CREATE" and lstat(target) is not None:
                    conflicts.append(f"managed target {name} remains after rollback")
                if entry["disposition"] == "KEEP" and not self._target_identity_matches(name, entry["identity"]):
                    conflicts.append(f"pre-existing KEEP target {name} changed")

            if conflicts:
                journal["state"] = "ROLLBACK_FAILED"
                self._write_manifest(journal)
                raise HelperError("Rollback preserved external objects; unresolved conflict(s): " + "; ".join(conflicts))
            self.manifest.unlink()
            fsync_directory(self.state_dir)
            return "ROLLED_BACK"
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)


def _verify_helper_executable() -> None:
    executable = Path(os.path.abspath(__file__))
    if executable != HELPER_PATH:
        raise HelperError("Phase-05 helper was launched from an unexpected path.")
    current = executable.parent
    while current != Path("/"):
        info = current.lstat()
        if (
            stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != 0 or info.st_gid != 0
            or stat.S_IMODE(info.st_mode) & 0o022
        ):
            raise HelperError("A privileged helper ancestor has unsafe metadata.")
        current = current.parent
    info = executable.lstat()
    if (
        stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0 or info.st_gid != 0
        or stat.S_IMODE(info.st_mode) != 0o755 or info.st_nlink != 1
    ):
        raise HelperError("Privileged helper must be root-owned, mode 0755 and have one link.")


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        if os.geteuid() != 0:
            raise HelperError("Phase-05 helper must run as root.")
        _verify_helper_executable()
        if not args or args[0] not in {"apply", "rollback"}:
            raise HelperError("Supported phase-05 helper actions are apply and rollback.")
        transaction = SystemPolicyTransaction()
        if args[0] == "apply":
            if len(args) != 2 or len(args[1]) != 32 or not all(ch in "0123456789abcdef" for ch in args[1]):
                raise HelperError("A valid 32-character staging token is required.")
            uid_text = os.environ.get("PKEXEC_UID", "")
            if not uid_text.isdecimal():
                raise HelperError("PKEXEC_UID is unavailable.")
            uid = int(uid_text)
            account = pwd.getpwuid(uid)
            stage = Path(account.pw_dir) / ".local/state/hypr-setup" / f"05-memory-sysctl-stage-{args[1]}"
            print(transaction.apply(stage, uid, account.pw_gid))
        else:
            if len(args) != 1:
                raise HelperError("Rollback takes no additional arguments.")
            print(transaction.rollback())
        return 0
    except (HelperError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
