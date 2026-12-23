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
CGROUP_ROOT = Path("/sys/fs/cgroup")
MOUNTINFO = Path("/proc/self/mountinfo")
MINIMAL_PATH = "/usr/bin:/bin"
MAX_TEXT_BYTES = 1024 * 1024
MAX_CONFIG_BYTES = 8 * 1024 * 1024
MAX_MOUNT_LINES = 4096
MAX_DEVICES = 128
MAX_DEPTH = 16
COMMAND_TIMEOUT = 20

FILE_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
DEV_TOKEN = re.compile(r"([0-9]{1,10}):([0-9]{1,10})\Z")
CONFIG_KEYS = ("IOSCHED_BFQ", "BFQ_GROUP_IOSCHED", "BLK_CGROUP_IOCOST")
CONFIG_LINE = re.compile(r"CONFIG_([A-Z0-9_]+)=(y|m|n)\Z")
CONFIG_UNSET = re.compile(r"# CONFIG_([A-Z0-9_]+) is not set\Z")
SCHED_TOKEN = re.compile(r"\[?([A-Za-z0-9_-]{1,64})\]?\Z")
QOS_KEYS = frozenset({"enable", "ctrl", "rpct", "rlat", "wpct", "wlat", "min", "max"})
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


def resolve_device_node(device: tuple[int, int]) -> Path | None:
    token = f"{device[0]}:{device[1]}"
    if not DEV_TOKEN.fullmatch(token):
        return None
    try:
        root = SYS_DEVICES.resolve(strict=True)
        node = (SYS_DEV_BLOCK / token).resolve(strict=True)
        if not node.is_relative_to(root):
            return None
        return node
    except (OSError, RuntimeError, ValueError):
        return None


def read_node_device(node: Path) -> tuple[int, int] | None:
    state, content = read_text(node / "dev", 64)
    if state != "PASS":
        return None
    match = DEV_TOKEN.fullmatch(content)
    return (int(match.group(1)), int(match.group(2))) if match else None


def map_backing_devices(
    device: tuple[int, int],
    *,
    visiting: frozenset[tuple[int, int]] = frozenset(),
    cache: dict[tuple[int, int], tuple[frozenset[tuple[int, int]], bool]] | None = None,
) -> tuple[set[tuple[int, int]], bool]:
    if cache is None:
        cache = {}
    if device in cache:
        leaves, complete = cache[device]
        return set(leaves), complete
    if device in visiting or len(visiting) >= MAX_DEPTH:
        return set(), False
    node = resolve_device_node(device)
    if node is None:
        return set(), False
    next_visiting = visiting | {device}
    slaves_dir = node / "slaves"
    try:
        slaves = sorted(slaves_dir.iterdir()) if slaves_dir.is_dir() else []
    except OSError:
        return set(), False
    if slaves:
        leaves: set[tuple[int, int]] = set()
        complete = True
        for entry in slaves:
            try:
                target = entry.resolve(strict=True)
                root = SYS_DEVICES.resolve(strict=True)
                if not target.is_relative_to(root):
                    return set(), False
                child = read_node_device(target)
            except (OSError, RuntimeError, ValueError):
                child = None
            if child is None:
                complete = False
                continue
            child_leaves, child_complete = map_backing_devices(
                child, visiting=next_visiting, cache=cache
            )
            leaves.update(child_leaves)
            complete = complete and child_complete
            if len(leaves) > MAX_DEVICES:
                return set(), False
        cache[device] = (frozenset(leaves), complete and bool(leaves))
        return leaves, complete and bool(leaves)

    partition_state, partition_value = read_text(node / "partition", 64)
    if partition_state == "PASS":
        if not partition_value.isdigit():
            return set(), False
        parent = read_node_device(node.parent)
        if parent is None:
            return set(), False
        leaves, complete = map_backing_devices(parent, visiting=next_visiting, cache=cache)
        cache[device] = (frozenset(leaves), complete)
        return leaves, complete
    if partition_state not in {"MISSING"}:
        return set(), False

    # Loop devices are file-backed. Their true storage ancestry is not inferred
    # from the loop scheduler; retain UNKNOWN rather than report false support.
    loop_state, _ = read_text(node / "loop" / "backing_file", 4096)
    if loop_state == "PASS":
        return set(), False
    if loop_state not in {"MISSING"}:
        return set(), False

    cache[device] = (frozenset({device}), True)
    return {device}, True


def parse_mountinfo(content: str) -> tuple[set[tuple[int, int]], bool, bool]:
    devices: set[tuple[int, int]] = set()
    has_btrfs = False
    complete = True
    lines = content.splitlines()
    if len(lines) > MAX_MOUNT_LINES:
        return set(), False, False
    for line in lines:
        if " - " not in line:
            complete = False
            continue
        left, right = line.split(" - ", 1)
        before = left.split()
        after = right.split()
        if len(before) < 6 or len(after) < 3:
            complete = False
            continue
        filesystem = after[0]
        if filesystem == "btrfs":
            has_btrfs = True
        if filesystem in PSEUDO_FS or filesystem in REMOTE_FS:
            continue
        match = DEV_TOKEN.fullmatch(before[2])
        if not match:
            complete = False
            continue
        device = (int(match.group(1)), int(match.group(2)))
        if resolve_device_node(device) is None:
            # Btrfs may expose a filesystem-level/synthetic dev_t in
            # mountinfo. Its member devices are enumerated separately.
            if filesystem == "btrfs":
                continue
            # A non-pseudo, non-remote mount with no sysfs block mapping may
            # be an overlay/FUSE/virtual backing path; do not assume it is safe.
            complete = False
            continue
        devices.add(device)
        if len(devices) > MAX_DEVICES:
            return set(), has_btrfs, False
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


def parse_btrfs_show(
    content: str, *, stat_fn: Any = os.stat
) -> tuple[set[tuple[int, int]], bool]:
    totals: list[tuple[int, list[str]]] = []
    current_total: int | None = None
    current_paths: list[str] = []
    for line in content.splitlines():
        total_match = re.search(r"\bTotal devices\s+([0-9]+)\b", line)
        if total_match:
            if current_total is not None:
                totals.append((current_total, current_paths))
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
        totals.append((current_total, current_paths))
    if not totals:
        return set(), False
    result: set[tuple[int, int]] = set()
    for expected, paths in totals:
        if expected <= 0 or len(paths) != expected:
            return set(), False
        for path in paths:
            if not path.startswith("/dev/") or "\n" in path or "\x00" in path:
                return set(), False
            try:
                info = stat_fn(path)
            except OSError:
                return set(), False
            if not stat.S_ISBLK(info.st_mode):
                return set(), False
            result.add((os.major(info.st_rdev), os.minor(info.st_rdev)))
    return result, bool(result)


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
    for seed in seeds:
        found, ok = map_backing_devices(seed, cache=cache)
        leaves.update(found)
        complete = complete and ok
        if len(leaves) > MAX_DEVICES:
            complete = False
            leaves.clear()
            break

    device_states: list[str] = []
    bfq_supported = 0
    bfq_inactive = 0
    iocost_supported = 0
    iocost_inactive = 0
    for device in sorted(leaves):
        node = resolve_device_node(device)
        if node is None:
            complete = False
            continue
        scheduler_state, scheduler_text = read_text(node / "queue" / "scheduler", 4096)
        scheduler = parse_scheduler(scheduler_text) if scheduler_state == "PASS" else None
        bfq = classify_bfq(config, scheduler_state, scheduler)
        iocost = classify_iocost(config, qos_state, qos, device)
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
    }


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
    keys = (
        "device_count", "bfq_supported_count", "bfq_inactive_count",
        "iocost_supported_count", "iocost_inactive_count",
    )
    counts: dict[str, int] = {}
    for key in keys:
        value = result.get(key, 0)
        counts[key] = value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0
    return "\\n".join([
        "DIAGNOSTICO SANITIZADO — CAPACIDADE DE CONTROLE PROPORCIONAL DE IO",
        f"Coletado em UTC: {collected_at}",
        "Escopo: dispositivos de backing de filesystems montados; leitura somente.",
        "",
        "PRE-CONDICOES E DESCOBERTA",
        f"mountinfo_read: {mount_state}",
        f"btrfs_device_scan: {btrfs_state}",
        f"kernel_config_read: {config_state}",
        f"cgroup_root_controller_read: {controller_read}",
        f"io_controller_available_at_root: {io_controller}",
        f"iocost_qos_read: {qos_state}",
        f"backing_topology: {topology}",
        "",
        "CAPACIDADE AGREGADA",
        f"backing_device_count: {counts['device_count']}",
        f"proportional_io_capacity: {status}",
        f"bfq_supported_device_count: {counts['bfq_supported_count']}",
        f"bfq_available_inactive_device_count: {counts['bfq_inactive_count']}",
        f"iocost_enabled_device_count: {counts['iocost_supported_count']}",
        f"iocost_available_inactive_device_count: {counts['iocost_inactive_count']}",
        "",
        "PRIVACIDADE E LIMITES",
        "device_names_written: NO",
        "device_numbers_or_major_minor_written: NO",
        "mount_paths_or_mount_sources_written: NO",
        "filesystem_labels_or_uuids_written: NO",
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
        "- O diagnostico nao comprova que o peso esteja propagado ate cada unidade; isso depende tambem da hierarquia cgroup observada separadamente.",
        "- RESULTADO_GLOBAL PASS indica coleta estrutural completa, nao disponibilidade de enforcement.",
        "",
    ])


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")

    mount_state, mountinfo = read_text(MOUNTINFO, MAX_TEXT_BYTES)
    seeds: set[tuple[int, int]] = set()
    has_btrfs = False
    topology_complete = False
    btrfs_state = "NOT_REQUIRED"
    if mount_state == "PASS":
        seeds, has_btrfs, topology_complete = parse_mountinfo(mountinfo)

    if has_btrfs:
        btrfs_state, btrfs_output = run_btrfs_show()
        if btrfs_state == "PASS":
            btrfs_devices, btrfs_complete = parse_btrfs_show(btrfs_output)
            seeds.update(btrfs_devices)
            topology_complete = topology_complete and btrfs_complete and bool(btrfs_devices)
        else:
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
        topology_complete=(mount_state == "PASS" and topology_complete),
        config=config,
        qos_state=qos_state,
        qos=qos,
        io_controller=io_controller,
    )
    complete = (
        mount_state == "PASS"
        and result["topology_complete"]
        and config_state == "PASS"
        and controller_read == "PASS"
        and io_controller in {"YES", "NO"}
        and (not has_btrfs or btrfs_state == "PASS")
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
