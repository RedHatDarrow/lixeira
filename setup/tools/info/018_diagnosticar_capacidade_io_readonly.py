#!/usr/bin/env python3
"""Sanitized, read-only assessment of proportional I/O support per backing device."""
from __future__ import annotations

import gzip
import os
import pwd
import re
import shutil
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "022_capacidade_controle_io"
SYS_DEV_BLOCK = Path("/sys/dev/block")
SYS_DEVICES = Path("/sys/devices")
SYS_FS_BTRFS = Path("/sys/fs/btrfs")
CGROUP_ROOT = Path("/sys/fs/cgroup")
MOUNTINFO = Path("/proc/self/mountinfo")
PROC_FILESYSTEMS = Path("/proc/filesystems")
MINIMAL_PATH = "/usr/bin:/bin"
MAX_TEXT_BYTES = 1024 * 1024
MAX_CONFIG_BYTES = 8 * 1024 * 1024
MAX_MOUNT_LINES = 4096
MAX_FILESYSTEM_LINES = 1024
MAX_DEVICES = 128
MAX_DEPTH = 16
COMMAND_TIMEOUT = 20

FILE_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
DEV_TOKEN = re.compile(r"([0-9]{1,10}):([0-9]{1,10})\Z")
FSID_TOKEN = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z")
FILESYSTEM_NAME = re.compile(r"[A-Za-z0-9_.+-]{1,64}\Z")
CONFIG_KEYS = ("IOSCHED_BFQ", "BFQ_GROUP_IOSCHED", "BLK_CGROUP_IOCOST")
CONFIG_LINE = re.compile(r"CONFIG_([A-Z0-9_]+)=(y|m|n)\Z")
CONFIG_UNSET = re.compile(r"# CONFIG_([A-Z0-9_]+) is not set\Z")
SCHED_TOKEN = re.compile(r"\[?([A-Za-z0-9_-]{1,64})\]?\Z")
QOS_KEYS = frozenset({"enable", "ctrl", "rpct", "rlat", "wpct", "wlat", "min", "max"})

MOUNTINFO_REASON_COUNTERS = {
    "INVALID_DEVICE_NUMBER": "mountinfo_unresolved_invalid_device_number_total",
    "SYSFS_ROOT_MISSING": "mountinfo_unresolved_sysfs_root_missing_total",
    "SYSFS_ROOT_PERMISSION_DENIED": "mountinfo_unresolved_sysfs_root_permission_denied_total",
    "SYSFS_ROOT_INVALID": "mountinfo_unresolved_sysfs_root_invalid_total",
    "SYSFS_ROOT_UNAVAILABLE": "mountinfo_unresolved_sysfs_root_unavailable_total",
    "DEVICE_ENTRY_MISSING": "mountinfo_unresolved_device_entry_missing_total",
    "DEVICE_ENTRY_PERMISSION_DENIED": "mountinfo_unresolved_device_entry_permission_denied_total",
    "DEVICE_ENTRY_INVALID": "mountinfo_unresolved_device_entry_invalid_total",
    "DEVICE_ENTRY_UNAVAILABLE": "mountinfo_unresolved_device_entry_unavailable_total",
    "DEVICE_PATH_OUTSIDE_SYSFS": "mountinfo_unresolved_device_path_outside_sysfs_total",
    "DEVICE_METADATA_MISSING": "mountinfo_unresolved_device_metadata_missing_total",
    "DEVICE_METADATA_PERMISSION_DENIED": "mountinfo_unresolved_device_metadata_permission_denied_total",
    "DEVICE_METADATA_INVALID": "mountinfo_unresolved_device_metadata_invalid_total",
    "DEVICE_METADATA_UNAVAILABLE": "mountinfo_unresolved_device_metadata_unavailable_total",
    "DEVICE_METADATA_MISMATCH": "mountinfo_unresolved_device_metadata_mismatch_total",
    "DEVICE_LIMIT_EXCEEDED": "mountinfo_unresolved_device_limit_exceeded_total",
    "OTHER": "mountinfo_unresolved_other_total",
}
BTRFS_REASON_COUNTERS = {
    "NO_FILESYSTEM_RECORDS": "btrfs_inventory_no_filesystem_records_total",
    "INVALID_DEVICE_COUNT": "btrfs_inventory_invalid_device_count_total",
    "DEVICE_COUNT_MISMATCH": "btrfs_inventory_device_count_mismatch_total",
    "PATH_INVALID": "btrfs_inventory_path_invalid_total",
    "PATH_MISSING": "btrfs_inventory_path_missing_total",
    "PATH_PERMISSION_DENIED": "btrfs_inventory_path_permission_denied_total",
    "PATH_NOT_DIRECTORY": "btrfs_inventory_path_not_directory_total",
    "PATH_STAT_ERROR": "btrfs_inventory_path_stat_error_total",
    "PATH_NOT_BLOCK_DEVICE": "btrfs_inventory_path_not_block_device_total",
    "DEVICE_IDENTITY_INVALID": "btrfs_inventory_device_identity_invalid_total",
}
BTRFS_SYSFS_REASON_COUNTERS = {
    "INVALID_FSID": "btrfs_sysfs_invalid_fsid_total",
    "ROOT_MISSING": "btrfs_sysfs_root_missing_total",
    "ROOT_PERMISSION_DENIED": "btrfs_sysfs_root_permission_denied_total",
    "ROOT_UNAVAILABLE": "btrfs_sysfs_root_unavailable_total",
    "FILESYSTEM_DIRECTORY_MISSING": "btrfs_sysfs_filesystem_directory_missing_total",
    "FILESYSTEM_DIRECTORY_INVALID": "btrfs_sysfs_filesystem_directory_invalid_total",
    "DEVICES_DIRECTORY_MISSING": "btrfs_sysfs_devices_directory_missing_total",
    "DEVICES_DIRECTORY_UNAVAILABLE": "btrfs_sysfs_devices_directory_unavailable_total",
    "DEVINFO_DIRECTORY_MISSING": "btrfs_sysfs_devinfo_directory_missing_total",
    "DEVINFO_DIRECTORY_UNAVAILABLE": "btrfs_sysfs_devinfo_directory_unavailable_total",
    "DEVICE_LINK_INVALID": "btrfs_sysfs_device_link_invalid_total",
    "DEVICE_LINK_OUTSIDE_SYSFS": "btrfs_sysfs_device_link_outside_sysfs_total",
    "DEVICE_LINK_METADATA_INVALID": "btrfs_sysfs_device_link_metadata_invalid_total",
    "DEVICE_INFO_INVALID": "btrfs_sysfs_device_info_invalid_total",
    "DEVICE_MARKED_MISSING": "btrfs_sysfs_device_marked_missing_total",
    "DEVICE_COUNT_MISMATCH": "btrfs_sysfs_device_count_mismatch_total",
    "DEVICE_IDENTITY_MISMATCH": "btrfs_sysfs_device_identity_mismatch_total",
}
MOUNTINFO_FS_CLASSES = frozenset({
    "ext4", "xfs", "btrfs", "f2fs", "fuseblk", "vfat", "exfat", "ntfs3",
    "squashfs", "erofs", "iso9660",
})
MOUNTINFO_FS_CLASS_COUNTERS = {
    name: f"mountinfo_unresolved_fs_{name}_total"
    for name in (*sorted(MOUNTINFO_FS_CLASSES), "other")
}
PSEUDO_FS = frozenset({
    "proc", "sysfs", "tmpfs", "devtmpfs", "devpts", "cgroup", "cgroup2",
    "securityfs", "pstore", "debugfs", "tracefs", "configfs", "mqueue",
    "hugetlbfs", "rpc_pipefs", "fusectl", "autofs", "binfmt_misc", "bpf",
    "nsfs", "ramfs",
})
REMOTE_FS = frozenset({
    "nfs", "nfs4", "cifs", "smb3", "9p", "ceph", "glusterfs",
    "fuse.sshfs", "sshfs", "virtiofs",
})
STATES = frozenset({"SUPPORTED", "AVAILABLE_INACTIVE", "UNSUPPORTED", "UNKNOWN", "PARTIAL"})


def read_bytes(path: Path, limit: int) -> tuple[str, bytes]:
    try:
        fd = os.open(path, FILE_FLAGS)
    except FileNotFoundError:
        return "MISSING", b""
    except PermissionError:
        return "PERMISSION_DENIED", b""
    except OSError:
        return "UNAVAILABLE", b""
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            return "UNSAFE_TYPE", b""
        chunks: list[bytes] = []
        total = 0
        while True:
            block = os.read(fd, min(65536, limit + 1 - total))
            if not block:
                break
            chunks.append(block)
            total += len(block)
            if total > limit:
                return "OUTPUT_LIMIT", b""
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
            return "CHANGED_DURING_READ", b""
        return "PASS", b"".join(chunks)
    except PermissionError:
        return "PERMISSION_DENIED", b""
    except OSError:
        return "UNAVAILABLE", b""
    finally:
        os.close(fd)


def read_text(path: Path, limit: int = 4096) -> tuple[str, str]:
    state, raw = read_bytes(path, limit)
    if state != "PASS":
        return state, ""
    try:
        return "PASS", raw.decode("ascii").strip()
    except UnicodeError:
        return "INVALID_ENCODING", ""


def parse_kernel_config(content: str) -> dict[str, str | None]:
    values: dict[str, str | None] = {key: None for key in CONFIG_KEYS}
    for line in content.splitlines():
        match = CONFIG_LINE.fullmatch(line)
        if match and match.group(1) in values:
            values[match.group(1)] = match.group(2)
            continue
        match = CONFIG_UNSET.fullmatch(line)
        if match and match.group(1) in values:
            values[match.group(1)] = "n"
    return values


def read_kernel_config() -> tuple[str, dict[str, str | None]]:
    release = os.uname().release
    if not re.fullmatch(r"[A-Za-z0-9._+-]{1,128}", release):
        return "INVALID", {key: None for key in CONFIG_KEYS}
    candidates = (
        Path("/proc/config.gz"),
        Path("/boot") / f"config-{release}",
        Path("/usr/lib/modules") / release / "build" / ".config",
        Path("/lib/modules") / release / "build" / ".config",
    )
    for path in candidates:
        state, raw = read_bytes(path, MAX_CONFIG_BYTES)
        if state != "PASS":
            continue
        try:
            if path.name.endswith(".gz"):
                import io
                with gzip.GzipFile(fileobj=io.BytesIO(raw), mode="rb") as stream:
                    decoded = stream.read(MAX_CONFIG_BYTES + 1)
                if len(decoded) > MAX_CONFIG_BYTES:
                    return "OUTPUT_LIMIT", {key: None for key in CONFIG_KEYS}
                content = decoded.decode("ascii")
            else:
                content = raw.decode("ascii")
        except (OSError, UnicodeError, EOFError):
            continue
        values = parse_kernel_config(content)
        return ("PASS" if all(value is not None for value in values.values()) else "PARTIAL"), values
    return "UNAVAILABLE", {key: None for key in CONFIG_KEYS}


def parse_scheduler(content: str) -> tuple[frozenset[str], str | None] | None:
    available: set[str] = set()
    active: list[str] = []
    for token in content.split():
        match = SCHED_TOKEN.fullmatch(token)
        if not match:
            return None
        name = match.group(1)
        if name in available:
            return None
        available.add(name)
        if token.startswith("[") and token.endswith("]"):
            active.append(name)
    if len(active) != 1:
        return None
    return frozenset(available), active[0]


def parse_iocost_qos(content: str) -> dict[tuple[int, int], bool] | None:
    result: dict[tuple[int, int], bool] = {}
    for line in content.splitlines():
        fields = line.split()
        if not fields:
            continue
        match = DEV_TOKEN.fullmatch(fields[0])
        if not match:
            return None
        device = (int(match.group(1)), int(match.group(2)))
        values: dict[str, str] = {}
        for field in fields[1:]:
            if "=" not in field:
                return None
            key, value = field.split("=", 1)
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", key) or not value or key in values:
                return None
            if key in QOS_KEYS:
                values[key] = value
        if "enable" not in values or values["enable"] not in {"0", "1"} or device in result:
            return None
        result[device] = values["enable"] == "1"
    return result


def resolve_device_node_detailed(
    device: tuple[int, int],
) -> tuple[str, Path | None]:
    token = f"{device[0]}:{device[1]}"
    if not DEV_TOKEN.fullmatch(token):
        return "INVALID_DEVICE_NUMBER", None
    try:
        root = SYS_DEVICES.resolve(strict=True)
    except FileNotFoundError:
        return "SYSFS_ROOT_MISSING", None
    except PermissionError:
        return "SYSFS_ROOT_PERMISSION_DENIED", None
    except (RuntimeError, ValueError):
        return "SYSFS_ROOT_INVALID", None
    except OSError:
        return "SYSFS_ROOT_UNAVAILABLE", None

    try:
        node = (SYS_DEV_BLOCK / token).resolve(strict=True)
    except FileNotFoundError:
        return "DEVICE_ENTRY_MISSING", None
    except PermissionError:
        return "DEVICE_ENTRY_PERMISSION_DENIED", None
    except (RuntimeError, ValueError):
        return "DEVICE_ENTRY_INVALID", None
    except OSError:
        return "DEVICE_ENTRY_UNAVAILABLE", None
    if not node.is_relative_to(root):
        return "DEVICE_PATH_OUTSIDE_SYSFS", None

    metadata_state, metadata = read_text(node / "dev", 64)
    if metadata_state == "MISSING":
        return "DEVICE_METADATA_MISSING", None
    if metadata_state == "PERMISSION_DENIED":
        return "DEVICE_METADATA_PERMISSION_DENIED", None
    if metadata_state in {"UNSAFE_TYPE", "INVALID_ENCODING"}:
        return "DEVICE_METADATA_INVALID", None
    if metadata_state != "PASS":
        return "DEVICE_METADATA_UNAVAILABLE", None
    match = DEV_TOKEN.fullmatch(metadata)
    if not match:
        return "DEVICE_METADATA_INVALID", None
    if (int(match.group(1)), int(match.group(2))) != device:
        return "DEVICE_METADATA_MISMATCH", None
    return "PASS", node


def resolve_device_node(device: tuple[int, int]) -> Path | None:
    state, node = resolve_device_node_detailed(device)
    return node if state == "PASS" else None


def read_node_device(node: Path) -> tuple[int, int] | None:
    state, content = read_text(node / "dev", 64)
    if state != "PASS":
        return None
    match = DEV_TOKEN.fullmatch(content)
    return (int(match.group(1)), int(match.group(2))) if match else None



def _increment(counter: dict[str, int] | None, key: str) -> None:
    if counter is not None:
        counter[key] = counter.get(key, 0) + 1


def map_backing_devices(
    device: tuple[int, int],
    *,
    visiting: frozenset[tuple[int, int]] = frozenset(),
    cache: dict[tuple[int, int], tuple[frozenset[tuple[int, int]], bool]] | None = None,
    failures: dict[str, int] | None = None,
) -> tuple[set[tuple[int, int]], bool]:
    if cache is None:
        cache = {}
    if device in cache:
        leaves, complete = cache[device]
        return set(leaves), complete
    if device in visiting or len(visiting) >= MAX_DEPTH:
        _increment(failures, "mapping_cycle_or_depth_limit_total")
        return set(), False
    node = resolve_device_node(device)
    if node is None:
        _increment(failures, "mapping_sysfs_device_unresolved_total")
        return set(), False
    next_visiting = visiting | {device}
    slaves_dir = node / "slaves"
    try:
        slaves = sorted(slaves_dir.iterdir()) if slaves_dir.is_dir() else []
    except OSError:
        _increment(failures, "mapping_slave_directory_unreadable_total")
        return set(), False
    if slaves:
        leaves: set[tuple[int, int]] = set()
        complete = True
        for entry in slaves:
            try:
                target = entry.resolve(strict=True)
                root = SYS_DEVICES.resolve(strict=True)
                child = read_node_device(target) if target.is_relative_to(root) else None
            except (OSError, RuntimeError, ValueError):
                child = None
            if child is None:
                _increment(failures, "mapping_slave_target_unresolved_total")
                complete = False
                continue
            child_leaves, child_complete = map_backing_devices(
                child, visiting=next_visiting, cache=cache, failures=failures
            )
            leaves.update(child_leaves)
            complete = complete and child_complete
            if len(leaves) > MAX_DEVICES:
                _increment(failures, "mapping_device_limit_exceeded_total")
                return set(), False
        cache[device] = (frozenset(leaves), complete and bool(leaves))
        return leaves, complete and bool(leaves)

    partition_state, partition_value = read_text(node / "partition", 64)
    if partition_state == "PASS":
        if not partition_value.isdigit():
            _increment(failures, "mapping_partition_metadata_invalid_total")
            return set(), False
        parent = read_node_device(node.parent)
        if parent is None:
            _increment(failures, "mapping_partition_parent_unresolved_total")
            return set(), False
        leaves, complete = map_backing_devices(
            parent, visiting=next_visiting, cache=cache, failures=failures
        )
        cache[device] = (frozenset(leaves), complete)
        return leaves, complete
    if partition_state != "MISSING":
        _increment(failures, "mapping_partition_metadata_unavailable_total")
        return set(), False

    # Loop devices are file-backed. Their true storage ancestry is not inferred
    # from the loop scheduler; retain UNKNOWN rather than report false support.
    loop_state, _ = read_text(node / "loop" / "backing_file", 4096)
    if loop_state == "PASS":
        _increment(failures, "mapping_loop_backing_unknown_total")
        return set(), False
    if loop_state != "MISSING":
        _increment(failures, "mapping_loop_metadata_unavailable_total")
        return set(), False

    cache[device] = (frozenset({device}), True)
    return {device}, True


LOGICAL_FILESYSTEMS = frozenset({"overlay", "fuse"})


def parse_nodev_filesystems(content: str) -> frozenset[str] | None:
    lines = content.splitlines()
    if not lines or len(lines) > MAX_FILESYSTEM_LINES:
        return None
    nodev: set[str] = set()
    seen: set[str] = set()
    for line in lines:
        fields = line.split()
        if not fields:
            continue
        if len(fields) == 1 and fields[0] != "nodev":
            filesystem = fields[0]
            is_nodev = False
        elif len(fields) == 2 and fields[0] == "nodev":
            filesystem = fields[1]
            is_nodev = True
        else:
            return None
        if not FILESYSTEM_NAME.fullmatch(filesystem) or filesystem in seen:
            return None
        seen.add(filesystem)
        if is_nodev:
            nodev.add(filesystem)
    if not seen:
        return None
    return frozenset(nodev)


def read_nodev_filesystems() -> tuple[str, frozenset[str]]:
    state, content = read_text(PROC_FILESYSTEMS, 64 * 1024)
    if state != "PASS":
        return state, frozenset()
    parsed = parse_nodev_filesystems(content)
    if parsed is None:
        return "INVALID", frozenset()
    return "PASS", parsed


def empty_mountinfo_stats() -> dict[str, int]:
    stats = {
        "mountinfo_entries_total": 0,
        "mountinfo_block_entries_total": 0,
        "mountinfo_pseudo_remote_skipped_total": 0,
        "mountinfo_nodev_skipped_total": 0,
        "mountinfo_logical_skipped_total": 0,
        "mountinfo_btrfs_synthetic_total": 0,
        "mountinfo_unresolved_local_total": 0,
        "mountinfo_malformed_total": 0,
    }
    stats.update({counter: 0 for counter in MOUNTINFO_REASON_COUNTERS.values()})
    stats.update({counter: 0 for counter in MOUNTINFO_FS_CLASS_COUNTERS.values()})
    return stats


def empty_btrfs_stats() -> dict[str, int]:
    stats = {
        "btrfs_filesystems_total": 0,
        "btrfs_devices_declared_total": 0,
        "btrfs_device_paths_reported_total": 0,
        "btrfs_device_paths_valid_total": 0,
        "btrfs_inventory_errors_total": 0,
        "btrfs_sysfs_filesystems_checked_total": 0,
        "btrfs_sysfs_device_links_total": 0,
        "btrfs_sysfs_device_links_valid_total": 0,
        "btrfs_sysfs_devinfo_entries_total": 0,
        "btrfs_sysfs_device_missing_total": 0,
        "btrfs_sysfs_recovered_filesystems_total": 0,
    }
    stats.update({counter: 0 for counter in BTRFS_REASON_COUNTERS.values()})
    stats.update({counter: 0 for counter in BTRFS_SYSFS_REASON_COUNTERS.values()})
    return stats


def parse_mountinfo_detailed(
    content: str,
    *,
    nodev_filesystems: frozenset[str] | None = None,
) -> tuple[set[tuple[int, int]], bool, bool, dict[str, int]]:
    devices: set[tuple[int, int]] = set()
    has_btrfs = False
    complete = True
    stats = empty_mountinfo_stats()
    lines = content.splitlines()
    if len(lines) > MAX_MOUNT_LINES:
        stats["mountinfo_malformed_total"] = 1
        return set(), False, False, stats
    for line in lines:
        stats["mountinfo_entries_total"] += 1
        if " - " not in line:
            stats["mountinfo_malformed_total"] += 1
            complete = False
            continue
        left, right = line.split(" - ", 1)
        before = left.split()
        after = right.split()
        if len(before) < 6 or len(after) < 3:
            stats["mountinfo_malformed_total"] += 1
            complete = False
            continue
        filesystem = after[0]
        if filesystem == "btrfs":
            has_btrfs = True
        if filesystem in LOGICAL_FILESYSTEMS or filesystem.startswith("fuse."):
            stats["mountinfo_logical_skipped_total"] += 1
            continue
        if filesystem in PSEUDO_FS or filesystem in REMOTE_FS:
            stats["mountinfo_pseudo_remote_skipped_total"] += 1
            continue
        if nodev_filesystems is not None and filesystem in nodev_filesystems:
            stats["mountinfo_nodev_skipped_total"] += 1
            continue
        match = DEV_TOKEN.fullmatch(before[2])
        if not match:
            if filesystem in LOGICAL_FILESYSTEMS or filesystem.startswith("fuse."):
                stats["mountinfo_logical_skipped_total"] += 1
                continue
            stats["mountinfo_malformed_total"] += 1
            stats[MOUNTINFO_REASON_COUNTERS["INVALID_DEVICE_NUMBER"]] += 1
            complete = False
            continue
        device = (int(match.group(1)), int(match.group(2)))
        resolve_state, resolved_node = resolve_device_node_detailed(device)
        if resolve_state != "PASS" or resolved_node is None:
            if filesystem == "btrfs":
                stats["mountinfo_btrfs_synthetic_total"] += 1
                continue
            if filesystem in LOGICAL_FILESYSTEMS or filesystem.startswith("fuse."):
                stats["mountinfo_logical_skipped_total"] += 1
                continue
            stats["mountinfo_unresolved_local_total"] += 1
            reason_counter = MOUNTINFO_REASON_COUNTERS.get(
                resolve_state, MOUNTINFO_REASON_COUNTERS["OTHER"]
            )
            stats[reason_counter] += 1
            fs_class = filesystem if filesystem in MOUNTINFO_FS_CLASSES else "other"
            stats[MOUNTINFO_FS_CLASS_COUNTERS[fs_class]] += 1
            complete = False
            continue
        devices.add(device)
        stats["mountinfo_block_entries_total"] += 1
        if len(devices) > MAX_DEVICES:
            stats["mountinfo_unresolved_local_total"] += 1
            stats[MOUNTINFO_REASON_COUNTERS["DEVICE_LIMIT_EXCEEDED"]] += 1
            return set(), has_btrfs, False, stats
    return devices, has_btrfs, complete, stats


def parse_mountinfo(
    content: str, *, nodev_filesystems: frozenset[str] | None = None
) -> tuple[set[tuple[int, int]], bool, bool]:
    devices, has_btrfs, complete, _ = parse_mountinfo_detailed(
        content, nodev_filesystems=nodev_filesystems
    )
    return devices, has_btrfs, complete

def run_btrfs_show() -> tuple[str, str]:
    executable = shutil.which("btrfs", path=MINIMAL_PATH)
    if executable is None:
        return "UNAVAILABLE", ""
    try:
        result = subprocess.run(
            [executable, "filesystem", "show", "--raw", "--mounted"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={"PATH": MINIMAL_PATH, "LANG": "C", "LC_ALL": "C"},
            timeout=COMMAND_TIMEOUT,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""
    except OSError:
        return "ERROR", ""
    output = result.stdout or ""
    if len(output.encode("utf-8", errors="replace")) > 256 * 1024:
        return "OUTPUT_LIMIT", ""
    return ("PASS" if result.returncode == 0 else "FAIL"), output



def inspect_btrfs_sysfs_devices(
    fsid: str,
    expected_devices: int,
    stats: dict[str, int],
    *,
    sysfs_root: Path = SYS_FS_BTRFS,
    devices_root: Path = SYS_DEVICES,
) -> tuple[set[tuple[int, int]], bool, str]:
    def fail(reason: str) -> tuple[set[tuple[int, int]], bool, str]:
        counter = BTRFS_SYSFS_REASON_COUNTERS.get(
            reason, BTRFS_SYSFS_REASON_COUNTERS["DEVICE_INFO_INVALID"]
        )
        stats[counter] += 1
        return set(), False, reason

    if not FSID_TOKEN.fullmatch(fsid):
        return fail("INVALID_FSID")
    stats["btrfs_sysfs_filesystems_checked_total"] += 1

    try:
        root = sysfs_root.resolve(strict=True)
    except FileNotFoundError:
        return fail("ROOT_MISSING")
    except PermissionError:
        return fail("ROOT_PERMISSION_DENIED")
    except OSError:
        return fail("ROOT_UNAVAILABLE")
    try:
        device_root = devices_root.resolve(strict=True)
    except (FileNotFoundError, PermissionError, OSError):
        return fail("ROOT_UNAVAILABLE")

    try:
        filesystem_dir = (root / fsid).resolve(strict=True)
    except FileNotFoundError:
        return fail("FILESYSTEM_DIRECTORY_MISSING")
    except (PermissionError, OSError, RuntimeError, ValueError):
        return fail("FILESYSTEM_DIRECTORY_INVALID")
    if not filesystem_dir.is_relative_to(root) or not filesystem_dir.is_dir():
        return fail("FILESYSTEM_DIRECTORY_INVALID")

    try:
        devices_dir = (filesystem_dir / "devices").resolve(strict=True)
    except FileNotFoundError:
        return fail("DEVICES_DIRECTORY_MISSING")
    except (PermissionError, OSError, RuntimeError, ValueError):
        return fail("DEVICES_DIRECTORY_UNAVAILABLE")
    if not devices_dir.is_relative_to(filesystem_dir) or not devices_dir.is_dir():
        return fail("DEVICES_DIRECTORY_UNAVAILABLE")

    try:
        devinfo_dir = (filesystem_dir / "devinfo").resolve(strict=True)
    except FileNotFoundError:
        return fail("DEVINFO_DIRECTORY_MISSING")
    except (PermissionError, OSError, RuntimeError, ValueError):
        return fail("DEVINFO_DIRECTORY_UNAVAILABLE")
    if not devinfo_dir.is_relative_to(filesystem_dir) or not devinfo_dir.is_dir():
        return fail("DEVINFO_DIRECTORY_UNAVAILABLE")

    try:
        device_entries = list(devices_dir.iterdir())
        devinfo_entries = list(devinfo_dir.iterdir())
    except FileNotFoundError:
        return fail("DEVICES_DIRECTORY_MISSING")
    except PermissionError:
        return fail("DEVICES_DIRECTORY_UNAVAILABLE")
    except OSError:
        return fail("DEVICES_DIRECTORY_UNAVAILABLE")

    if len(device_entries) > MAX_DEVICES or len(devinfo_entries) > MAX_DEVICES:
        return fail("DEVICE_COUNT_MISMATCH")
    stats["btrfs_sysfs_device_links_total"] += len(device_entries)
    numeric_devinfo = [
        entry for entry in devinfo_entries
        if re.fullmatch(r"[1-9][0-9]{0,9}", entry.name)
    ]
    stats["btrfs_sysfs_devinfo_entries_total"] += len(numeric_devinfo)
    if len(numeric_devinfo) != len(devinfo_entries):
        return fail("DEVICE_INFO_INVALID")

    resolved_devices: set[tuple[int, int]] = set()
    for entry in device_entries:
        if not entry.is_symlink():
            return fail("DEVICE_LINK_INVALID")
        try:
            target = entry.resolve(strict=True)
        except (FileNotFoundError, PermissionError, OSError, RuntimeError, ValueError):
            return fail("DEVICE_LINK_INVALID")
        if not target.is_relative_to(device_root):
            return fail("DEVICE_LINK_OUTSIDE_SYSFS")
        metadata_state, metadata = read_text(target / "dev", 64)
        match = DEV_TOKEN.fullmatch(metadata) if metadata_state == "PASS" else None
        if not match:
            return fail("DEVICE_LINK_METADATA_INVALID")
        device = (int(match.group(1)), int(match.group(2)))
        resolved_state, resolved_node = resolve_device_node_detailed(device)
        if resolved_state != "PASS" or resolved_node != target:
            return fail("DEVICE_IDENTITY_MISMATCH")
        if device in resolved_devices:
            return fail("DEVICE_INFO_INVALID")
        resolved_devices.add(device)
        stats["btrfs_sysfs_device_links_valid_total"] += 1

    missing_count = 0
    for entry in numeric_devinfo:
        try:
            info = entry.lstat()
        except (FileNotFoundError, PermissionError, OSError):
            return fail("DEVICE_INFO_INVALID")
        if not stat.S_ISDIR(info.st_mode):
            return fail("DEVICE_INFO_INVALID")
        missing_state, missing = read_text(entry / "missing", 16)
        metadata_state, in_metadata = read_text(entry / "in_fs_metadata", 16)
        if missing_state != "PASS" or metadata_state != "PASS":
            return fail("DEVICE_INFO_INVALID")
        if missing not in {"0", "1"} or in_metadata not in {"0", "1"}:
            return fail("DEVICE_INFO_INVALID")
        if missing == "1":
            missing_count += 1
            stats["btrfs_sysfs_device_missing_total"] += 1
        if in_metadata != "1":
            return fail("DEVICE_INFO_INVALID")

    if missing_count:
        return fail("DEVICE_MARKED_MISSING")
    if len(resolved_devices) != expected_devices or len(numeric_devinfo) != expected_devices:
        return fail("DEVICE_COUNT_MISMATCH")
    return resolved_devices, True, "PASS"


def parse_btrfs_show_detailed(
    content: str,
    *,
    stat_fn: Any = os.stat,
    sysfs_root: Path = SYS_FS_BTRFS,
    devices_root: Path = SYS_DEVICES,
) -> tuple[set[tuple[int, int]], bool, dict[str, int]]:
    totals: list[tuple[int, list[str], str | None]] = []
    current_total: int | None = None
    current_paths: list[str] = []
    current_fsid: str | None = None
    for line in content.splitlines():
        fs_match = re.search(
            r"(?:\buuid:\s*|^\s*Filesystem UUID:\s*)([0-9a-fA-F-]{36})\b",
            line,
            re.IGNORECASE,
        )
        if fs_match:
            if current_total is not None:
                totals.append((current_total, current_paths, current_fsid))
                current_total = None
                current_paths = []
            current_fsid = fs_match.group(1)
        total_match = re.search(r"\bTotal devices\s+([0-9]+)\b", line)
        if total_match:
            if current_total is not None:
                totals.append((current_total, current_paths, current_fsid))
            current_total = int(total_match.group(1))
            current_paths = []
            continue
        device_match = re.match(
            r"\s*devid\s+[0-9]+\s+size\s+[0-9]+\s+used\s+[0-9]+\s+path\s+(.+?)\s*$",
            line,
        )
        if device_match and current_total is not None:
            current_paths.append(device_match.group(1))
    if current_total is not None:
        totals.append((current_total, current_paths, current_fsid))

    stats = empty_btrfs_stats()
    stats["btrfs_filesystems_total"] = len(totals)
    stats["btrfs_devices_declared_total"] = sum(max(0, total) for total, _, _ in totals)
    stats["btrfs_device_paths_reported_total"] = sum(len(paths) for _, paths, _ in totals)

    def record_path_error(reason: str) -> None:
        stats["btrfs_inventory_errors_total"] += 1
        stats[BTRFS_REASON_COUNTERS[reason]] += 1

    if not totals:
        record_path_error("NO_FILESYSTEM_RECORDS")
        return set(), False, stats

    result: set[tuple[int, int]] = set()
    all_complete = True
    for expected, paths, fsid in totals:
        path_devices: set[tuple[int, int]] = set()
        path_complete = expected > 0 and len(paths) == expected
        if expected <= 0:
            record_path_error("INVALID_DEVICE_COUNT")
        if len(paths) != expected:
            record_path_error("DEVICE_COUNT_MISMATCH")

        for path in paths:
            if not path.startswith("/dev/") or "\n" in path or "\x00" in path:
                record_path_error("PATH_INVALID")
                path_complete = False
                continue
            try:
                info = stat_fn(path)
            except FileNotFoundError:
                record_path_error("PATH_MISSING")
                path_complete = False
                continue
            except PermissionError:
                record_path_error("PATH_PERMISSION_DENIED")
                path_complete = False
                continue
            except NotADirectoryError:
                record_path_error("PATH_NOT_DIRECTORY")
                path_complete = False
                continue
            except OSError:
                record_path_error("PATH_STAT_ERROR")
                path_complete = False
                continue
            except (TypeError, ValueError):
                record_path_error("PATH_INVALID")
                path_complete = False
                continue
            try:
                mode = info.st_mode
                if not stat.S_ISBLK(mode):
                    record_path_error("PATH_NOT_BLOCK_DEVICE")
                    path_complete = False
                    continue
                device = (os.major(info.st_rdev), os.minor(info.st_rdev))
            except (AttributeError, TypeError, ValueError, OverflowError):
                record_path_error("DEVICE_IDENTITY_INVALID")
                path_complete = False
                continue
            path_devices.add(device)
            stats["btrfs_device_paths_valid_total"] += 1

        if path_complete and len(path_devices) != expected:
            record_path_error("DEVICE_COUNT_MISMATCH")
            path_complete = False

        sysfs_devices, sysfs_complete, sysfs_state = inspect_btrfs_sysfs_devices(
            fsid or "", expected, stats,
            sysfs_root=sysfs_root, devices_root=devices_root,
        )
        if path_complete and sysfs_complete and path_devices != sysfs_devices:
            stats[BTRFS_SYSFS_REASON_COUNTERS["DEVICE_IDENTITY_MISMATCH"]] += 1
            all_complete = False
            continue
        if path_complete and sysfs_state not in {
            "DEVICE_MARKED_MISSING", "DEVICE_COUNT_MISMATCH", "DEVICE_IDENTITY_MISMATCH"
        }:
            result.update(path_devices)
            continue
        if sysfs_complete:
            result.update(sysfs_devices)
            stats["btrfs_sysfs_recovered_filesystems_total"] += 1
            continue
        all_complete = False

    if not result:
        all_complete = False
    if len(result) > MAX_DEVICES:
        stats[BTRFS_SYSFS_REASON_COUNTERS["DEVICE_COUNT_MISMATCH"]] += 1
        return set(), False, stats
    return (result if all_complete else set()), all_complete, stats

def parse_btrfs_show(
    content: str, *, stat_fn: Any = os.stat
) -> tuple[set[tuple[int, int]], bool]:
    devices, complete, _ = parse_btrfs_show_detailed(content, stat_fn=stat_fn)
    return devices, complete

def classify_bfq(config: dict[str, str | None], scheduler_state: str, scheduler: tuple[frozenset[str], str | None] | None) -> str:
    iosched = config.get("IOSCHED_BFQ")
    group = config.get("BFQ_GROUP_IOSCHED")
    if iosched == "n" or group == "n":
        return "UNSUPPORTED"
    if iosched not in {"y", "m"} or group != "y":
        return "UNKNOWN"
    if scheduler_state != "PASS" or scheduler is None:
        return "UNKNOWN"
    available, active = scheduler
    if active == "bfq":
        return "SUPPORTED"
    if "bfq" in available or iosched == "m":
        return "AVAILABLE_INACTIVE"
    return "UNSUPPORTED"


def classify_iocost(config: dict[str, str | None], qos_state: str, qos: dict[tuple[int, int], bool] | None, device: tuple[int, int]) -> str:
    feature = config.get("BLK_CGROUP_IOCOST")
    if feature == "n":
        return "UNSUPPORTED"
    if feature not in {"y", "m"}:
        return "UNKNOWN"
    if qos_state != "PASS" or qos is None:
        return "UNKNOWN"
    return "SUPPORTED" if qos.get(device, False) else "AVAILABLE_INACTIVE"

def combine_methods(*states: str) -> str:
    if "SUPPORTED" in states:
        return "SUPPORTED"
    if "UNKNOWN" in states:
        return "UNKNOWN"
    if "AVAILABLE_INACTIVE" in states:
        return "AVAILABLE_INACTIVE"
    return "UNSUPPORTED"


def effective_device_state(backend: str, io_controller: str) -> str:
    if io_controller == "YES":
        return backend
    if io_controller == "NO":
        if backend in {"SUPPORTED", "AVAILABLE_INACTIVE"}:
            return "AVAILABLE_INACTIVE"
        return backend if backend == "UNSUPPORTED" else "UNKNOWN"
    return "UNKNOWN"


def aggregate_states(states: list[str], topology_complete: bool) -> str:
    if not topology_complete or not states or any(state == "UNKNOWN" for state in states):
        return "UNKNOWN"
    unique = set(states)
    if len(unique) == 1:
        return states[0]
    return "PARTIAL"


def controller_state(read_state: str, content: str) -> str:
    if read_state != "PASS":
        return "UNAVAILABLE"
    tokens = content.split()
    if any(not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", token) for token in tokens):
        return "INVALID"
    if len(tokens) != len(set(tokens)):
        return "INVALID"
    return "YES" if "io" in tokens else "NO"



def inspect_devices(
    seeds: set[tuple[int, int]],
    *,
    topology_complete: bool,
    config: dict[str, str | None],
    qos_state: str,
    qos: dict[tuple[int, int], bool] | None,
    io_controller: str,
) -> dict[str, Any]:
    leaves: set[tuple[int, int]] = set()
    complete = topology_complete
    cache: dict[tuple[int, int], tuple[frozenset[tuple[int, int]], bool]] = {}
    mapping_failures = {
        "mapping_cycle_or_depth_limit_total": 0,
        "mapping_sysfs_device_unresolved_total": 0,
        "mapping_slave_directory_unreadable_total": 0,
        "mapping_slave_target_unresolved_total": 0,
        "mapping_partition_metadata_invalid_total": 0,
        "mapping_partition_metadata_unavailable_total": 0,
        "mapping_partition_parent_unresolved_total": 0,
        "mapping_loop_backing_unknown_total": 0,
        "mapping_loop_metadata_unavailable_total": 0,
        "mapping_device_limit_exceeded_total": 0,
    }
    for seed in seeds:
        found, ok = map_backing_devices(seed, cache=cache, failures=mapping_failures)
        leaves.update(found)
        complete = complete and ok
        if len(leaves) > MAX_DEVICES:
            _increment(mapping_failures, "mapping_device_limit_exceeded_total")
            complete = False
            leaves.clear()
            break

    device_states: list[str] = []
    bfq_supported = 0
    bfq_inactive = 0
    iocost_supported = 0
    iocost_inactive = 0
    scheduler_unknown = 0
    for device in sorted(leaves):
        node = resolve_device_node(device)
        if node is None:
            _increment(mapping_failures, "mapping_sysfs_device_unresolved_total")
            complete = False
            continue
        scheduler_state, scheduler_text = read_text(node / "queue" / "scheduler", 4096)
        scheduler = parse_scheduler(scheduler_text) if scheduler_state == "PASS" else None
        bfq = classify_bfq(config, scheduler_state, scheduler)
        iocost = classify_iocost(config, qos_state, qos, device)
        if scheduler is None:
            scheduler_unknown += 1
        if bfq == "SUPPORTED":
            bfq_supported += 1
        elif bfq == "AVAILABLE_INACTIVE":
            bfq_inactive += 1
        if iocost == "SUPPORTED":
            iocost_supported += 1
        elif iocost == "AVAILABLE_INACTIVE":
            iocost_inactive += 1
        device_states.append(effective_device_state(combine_methods(bfq, iocost), io_controller))
    return {
        "topology_complete": complete and bool(leaves),
        "device_count": len(leaves),
        "effective_state": aggregate_states(device_states, complete and bool(leaves)),
        "bfq_supported_count": bfq_supported,
        "bfq_inactive_count": bfq_inactive,
        "iocost_supported_count": iocost_supported,
        "iocost_inactive_count": iocost_inactive,
        "scheduler_unknown_device_count": scheduler_unknown,
        "mapping_failures": mapping_failures,
    }


def _safe_counter(mapping: dict[str, Any], key: str) -> int:
    value = mapping.get(key, 0)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def render_report(
    *,
    collected_at: str,
    mount_state: str,
    btrfs_state: str,
    config_state: str,
    controller_read: str,
    io_controller: str,
    qos_state: str,
    result: dict[str, Any],
    complete: bool,
) -> str:
    status = result.get("effective_state", "UNKNOWN")
    if status not in STATES:
        status = "UNKNOWN"
    topology = "COMPLETE" if result.get("topology_complete") is True else "INCOMPLETE"
    mount_stats = result.get("mount_stats", {})
    btrfs_stats = result.get("btrfs_stats", {})
    mapping_failures = result.get("mapping_failures", {})
    nodev_catalog_state = result.get("nodev_filesystem_catalog_read", "UNKNOWN")
    if not isinstance(nodev_catalog_state, str) or nodev_catalog_state not in {"PASS", "MISSING", "PERMISSION_DENIED", "UNAVAILABLE", "INVALID"}:
        nodev_catalog_state = "INVALID"
    lines = [
        "DIAGNOSTICO SANITIZADO — CAPACIDADE DE CONTROLE PROPORCIONAL DE IO",
        f"Coletado em UTC: {collected_at}",
        "Escopo: dispositivos de backing de filesystems montados; leitura somente.",
        "",
        "PRE-CONDICOES E DESCOBERTA",
        f"mountinfo_read: {mount_state}",
        f"nodev_filesystem_catalog_read: {nodev_catalog_state}",
        f"nodev_filesystem_catalog_entries_total: {_safe_counter(result, 'nodev_filesystem_catalog_entries_total')}",
        f"mountinfo_entries_total: {_safe_counter(mount_stats, 'mountinfo_entries_total')}",
        f"mountinfo_block_entries_total: {_safe_counter(mount_stats, 'mountinfo_block_entries_total')}",
        f"mountinfo_pseudo_remote_skipped_total: {_safe_counter(mount_stats, 'mountinfo_pseudo_remote_skipped_total')}",
        f"mountinfo_nodev_skipped_total: {_safe_counter(mount_stats, 'mountinfo_nodev_skipped_total')}",
        f"mountinfo_logical_skipped_total: {_safe_counter(mount_stats, 'mountinfo_logical_skipped_total')}",
        f"mountinfo_btrfs_synthetic_total: {_safe_counter(mount_stats, 'mountinfo_btrfs_synthetic_total')}",
        f"mountinfo_unresolved_local_total: {_safe_counter(mount_stats, 'mountinfo_unresolved_local_total')}",
        f"mountinfo_malformed_total: {_safe_counter(mount_stats, 'mountinfo_malformed_total')}",
        *[f"{key}: {_safe_counter(mount_stats, key)}" for key in MOUNTINFO_REASON_COUNTERS.values()],
        *[f"{key}: {_safe_counter(mount_stats, key)}" for key in MOUNTINFO_FS_CLASS_COUNTERS.values()],
        f"btrfs_device_scan: {btrfs_state}",
        f"btrfs_inventory_complete: {'YES' if result.get('btrfs_inventory_complete') is True else 'NO'}",
        f"btrfs_filesystems_total: {_safe_counter(btrfs_stats, 'btrfs_filesystems_total')}",
        f"btrfs_devices_declared_total: {_safe_counter(btrfs_stats, 'btrfs_devices_declared_total')}",
        f"btrfs_device_paths_reported_total: {_safe_counter(btrfs_stats, 'btrfs_device_paths_reported_total')}",
        f"btrfs_device_paths_valid_total: {_safe_counter(btrfs_stats, 'btrfs_device_paths_valid_total')}",
        f"btrfs_inventory_errors_total: {_safe_counter(btrfs_stats, 'btrfs_inventory_errors_total')}",
        *[f"{key}: {_safe_counter(btrfs_stats, key)}" for key in BTRFS_REASON_COUNTERS.values()],
        *[f"{key}: {_safe_counter(btrfs_stats, key)}" for key in BTRFS_SYSFS_REASON_COUNTERS.values()],
        *[f"{key}: {_safe_counter(btrfs_stats, key)}" for key in ("btrfs_sysfs_filesystems_checked_total", "btrfs_sysfs_device_links_total", "btrfs_sysfs_device_links_valid_total", "btrfs_sysfs_devinfo_entries_total", "btrfs_sysfs_device_missing_total", "btrfs_sysfs_recovered_filesystems_total")],
        f"kernel_config_read: {config_state}",
        f"cgroup_root_controller_read: {controller_read}",
        f"io_controller_available_at_root: {io_controller}",
        f"iocost_qos_read: {qos_state}",
        f"backing_topology: {topology}",
        "",
        "MAPEAMENTO DE DISPOSITIVOS — SOMENTE CONTAGENS",
        f"mapping_cycle_or_depth_limit_total: {_safe_counter(mapping_failures, 'mapping_cycle_or_depth_limit_total')}",
        f"mapping_sysfs_device_unresolved_total: {_safe_counter(mapping_failures, 'mapping_sysfs_device_unresolved_total')}",
        f"mapping_slave_directory_unreadable_total: {_safe_counter(mapping_failures, 'mapping_slave_directory_unreadable_total')}",
        f"mapping_slave_target_unresolved_total: {_safe_counter(mapping_failures, 'mapping_slave_target_unresolved_total')}",
        f"mapping_partition_metadata_invalid_total: {_safe_counter(mapping_failures, 'mapping_partition_metadata_invalid_total')}",
        f"mapping_partition_metadata_unavailable_total: {_safe_counter(mapping_failures, 'mapping_partition_metadata_unavailable_total')}",
        f"mapping_partition_parent_unresolved_total: {_safe_counter(mapping_failures, 'mapping_partition_parent_unresolved_total')}",
        f"mapping_loop_backing_unknown_total: {_safe_counter(mapping_failures, 'mapping_loop_backing_unknown_total')}",
        f"mapping_loop_metadata_unavailable_total: {_safe_counter(mapping_failures, 'mapping_loop_metadata_unavailable_total')}",
        f"mapping_device_limit_exceeded_total: {_safe_counter(mapping_failures, 'mapping_device_limit_exceeded_total')}",
        "",
        "CAPACIDADE AGREGADA",
        f"backing_device_count: {_safe_counter(result, 'device_count')}",
        f"proportional_io_capacity: {status}",
        f"bfq_supported_device_count: {_safe_counter(result, 'bfq_supported_count')}",
        f"bfq_available_inactive_device_count: {_safe_counter(result, 'bfq_inactive_count')}",
        f"iocost_enabled_device_count: {_safe_counter(result, 'iocost_supported_count')}",
        f"iocost_available_inactive_device_count: {_safe_counter(result, 'iocost_inactive_count')}",
        f"scheduler_unknown_device_count: {_safe_counter(result, 'scheduler_unknown_device_count')}",
        "",
        "PRIVACIDADE E LIMITES",
        "device_names_written: NO",
        "device_numbers_or_major_minor_written: NO",
        "mount_paths_or_mount_sources_written: NO",
        "filesystem_labels_or_uuids_written: NO",
        "filesystem_names_or_types_written: NO",
        "filesystem_catalog_content_written: NO",
        "kernel_config_content_written: NO",
        "raw_sysfs_or_cgroup_content_written: NO",
        "raw_command_output_written: NO",
        "environment_values_written: NO",
        "scheduler_changed: NO",
        "iocost_enabled_or_configured: NO",
        "cgroup_or_unit_modified: NO",
        "policy_or_io_weight_changed: NO",
        "workload_started: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if complete else "REVIEW_REQUIRED"),
        "",
        "INTERPRETACAO",
        "- SUPPORTED exige BFQ ativo com suporte hierarquico ou IOCost habilitado no dispositivo.",
        "- AVAILABLE_INACTIVE indica mecanismo compativel conhecido, mas nao ativo para aquele dispositivo ou controlador io indisponivel na raiz.",
        "- UNSUPPORTED exige evidencias positivas de que os mecanismos avaliados nao estao disponiveis.",
        "- UNKNOWN e usado quando configuracao, leitura ou mapeamento do backing nao permite conclusao segura.",
        "- PARTIAL indica dispositivos de backing com estados conhecidos diferentes.",
        "- Montagens overlay/FUSE logicas sao contadas separadamente; os filesystems locais de backing continuam na enumeracao de mountinfo.",
        "- Mounts locais nao resolvidos, loops/file-backed e topologia Btrfs incompleta impedem conclusao positiva.",
        "- Contadores unresolved e Btrfs indicam somente classes de falha fixas; nao identificam caminhos ou dispositivos.",
        "- O inventario Btrfs pode usar links de dispositivo do sysfs quando a entrada /dev reportada nao pode ser validada; a recuperacao exige contagem e estado devinfo completos.",
        "- O diagnostico nao comprova que o peso esteja propagado ate cada unidade; isso depende tambem da hierarquia cgroup observada separadamente.",
        "- RESULTADO_GLOBAL PASS indica coleta estrutural completa, nao disponibilidade de enforcement.",
        "",
    ]
    return "\n".join(lines)

def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")

    filesystem_catalog_state, nodev_filesystems = read_nodev_filesystems()
    mount_state, mountinfo = read_text(MOUNTINFO, MAX_TEXT_BYTES)
    seeds: set[tuple[int, int]] = set()
    has_btrfs = False
    topology_complete = False
    mount_stats = empty_mountinfo_stats()
    btrfs_stats = empty_btrfs_stats()
    btrfs_inventory_complete = True
    btrfs_state = "NOT_REQUIRED"
    if mount_state == "PASS":
        seeds, has_btrfs, topology_complete, mount_stats = parse_mountinfo_detailed(
            mountinfo,
            nodev_filesystems=nodev_filesystems if filesystem_catalog_state == "PASS" else None,
        )
        if filesystem_catalog_state != "PASS":
            topology_complete = False

    if has_btrfs:
        btrfs_state, btrfs_output = run_btrfs_show()
        if btrfs_state == "PASS":
            btrfs_devices, btrfs_inventory_complete, btrfs_stats = parse_btrfs_show_detailed(btrfs_output)
            seeds.update(btrfs_devices)
            topology_complete = topology_complete and btrfs_inventory_complete and bool(btrfs_devices)
        else:
            btrfs_inventory_complete = False
            topology_complete = False

    config_state, config = read_kernel_config()
    controller_read, controller_content = read_text(CGROUP_ROOT / "cgroup.controllers", 4096)
    io_controller = controller_state(controller_read, controller_content)
    qos_state, qos_content = read_text(CGROUP_ROOT / "io.cost.qos", 128 * 1024)
    qos = parse_iocost_qos(qos_content) if qos_state == "PASS" else None
    if qos_state == "PASS" and qos is None:
        qos_state = "INVALID"

    result = inspect_devices(
        seeds,
        topology_complete=(
            mount_state == "PASS"
            and filesystem_catalog_state == "PASS"
            and topology_complete
        ),
        config=config,
        qos_state=qos_state,
        qos=qos,
        io_controller=io_controller,
    )
    result["nodev_filesystem_catalog_read"] = filesystem_catalog_state
    result["nodev_filesystem_catalog_entries_total"] = len(nodev_filesystems)
    result["mount_stats"] = mount_stats
    result["btrfs_stats"] = btrfs_stats
    result["btrfs_inventory_complete"] = btrfs_inventory_complete
    complete = (
        mount_state == "PASS"
        and filesystem_catalog_state == "PASS"
        and result["topology_complete"]
        and config_state == "PASS"
        and controller_read == "PASS"
        and io_controller in {"YES", "NO"}
        and (not has_btrfs or (btrfs_state == "PASS" and btrfs_inventory_complete))
    )
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        mount_state=mount_state,
        btrfs_state=btrfs_state,
        config_state=config_state,
        controller_read=controller_read,
        io_controller=io_controller,
        qos_state=qos_state,
        result=result,
        complete=complete,
    )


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


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: diagnostico de capacidade IO nao concluido ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatorio sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhum scheduler, parametro IOCost, controlador, cgroup, unidade ou politica foi alterado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
