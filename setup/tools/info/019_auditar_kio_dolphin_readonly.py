#!/usr/bin/env python3
"""Read-only, sanitized observation of Dolphin and external KIO worker processes."""
from __future__ import annotations

import os
import re
import stat
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).absolute().parents[2]
PROC_ROOT = Path("/proc")
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "023_auditar_kio_dolphin"
SAMPLE_TARGET_SECONDS = 60
SAMPLE_INTERVAL_SECONDS = 1
MAX_PROC_ENTRIES = 32768
MAX_PROC_FILE_BYTES = 8192

DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
FILE_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
PROCESS_ROLES = {"dolphin": "DOLPHIN", "kioworker": "KIO_WORKER"}
ROLE_CODES = ("DOLPHIN", "KIO_WORKER")
CGROUP_BUCKETS = ("APP_INTERACTIVE", "APP_GRAPHICAL", "SESSION_GRAPHICAL", "SESSION", "APP", "OTHER_USER_TREE", "OUTSIDE_USER_TREE", "UNAVAILABLE")
UNIT_BUCKETS = ("DOLPHIN_SERVICE", "DOLPHIN_SCOPE", "OTHER_SERVICE", "OTHER_SCOPE", "DIRECT_NO_UNIT", "OUTSIDE_USER_TREE", "UNAVAILABLE")
IO_KEYS = ("rchar", "wchar", "syscr", "syscw", "read_bytes", "write_bytes", "cancelled_write_bytes")
IO_BYTE_KEYS = frozenset({"rchar", "wchar", "read_bytes", "write_bytes", "cancelled_write_bytes"})
UINT_RE = re.compile(r"(?:0|[1-9][0-9]{0,19})\Z")
CGROUP_COMPONENT_RE = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\Z")
DOLPHIN_SERVICE_RE = re.compile(r"app-Hyprland-dolphin@[^/]+\.service\Z")
DOLPHIN_SCOPE_RE = re.compile(r"app-org\.kde\.dolphin-[0-9]+\.scope")


@dataclass(frozen=True)
class ProcessObservation:
    pid: int
    ppid: int
    starttime: int
    role: str
    cgroup_bucket: str
    unit_bucket: str
    io_counters: dict[str, int] | None


def parse_uint(value: str) -> int | None:
    if not UINT_RE.fullmatch(value):
        return None
    number = int(value)
    return number if number <= 2**64 - 1 else None


def parse_proc_stat(content: str, expected_pid: int | None = None) -> dict[str, int | str] | None:
    if not isinstance(content, str) or len(content) > MAX_PROC_FILE_BYTES:
        return None
    opening, closing = content.find("("), content.rfind(")")
    if opening <= 0 or closing <= opening:
        return None
    pid = parse_uint(content[:opening].strip())
    fields = content[closing + 1:].split()
    if pid is None or len(fields) < 20:
        return None
    state, ppid, starttime = fields[0], parse_uint(fields[1]), parse_uint(fields[19])
    if len(state) != 1 or not state.isalpha() or ppid is None or starttime is None:
        return None
    if expected_pid is not None and pid != expected_pid:
        return None
    return {"pid": pid, "state": state, "ppid": ppid, "starttime": starttime}


def parse_proc_io(content: str) -> dict[str, int] | None:
    if not isinstance(content, str) or len(content) > MAX_PROC_FILE_BYTES:
        return None
    values: dict[str, int] = {}
    allowed = set(IO_KEYS)
    for line in content.splitlines():
        fields = line.split()
        if len(fields) != 2 or not fields[0].endswith(":") or fields[0].count(":") != 1:
            return None
        key, raw = fields[0][:-1], fields[1]
        if not key:
            return None
        if key not in allowed:
            continue
        number = parse_uint(raw)
        if number is None or key in values:
            return None
        values[key] = number
    return values if set(IO_KEYS).issubset(values) else None


def parse_proc_cgroup(content: str) -> tuple[str, ...] | None:
    if not isinstance(content, str) or len(content) > MAX_PROC_FILE_BYTES:
        return None
    unified: list[str] = []
    for line in content.splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3:
            return None
        hierarchy, controllers, path = fields
        if hierarchy == "0" and controllers == "":
            unified.append(path)
    if len(unified) != 1:
        return None
    path = unified[0]
    if not path.startswith("/") or len(path) > 4096:
        return None
    parts = path.split("/")[1:]
    if any(not p or p in {".", ".."} or not CGROUP_COMPONENT_RE.fullmatch(p) for p in parts):
        return None
    return tuple(parts)


def process_role(comm: str) -> str | None:
    return PROCESS_ROLES.get(comm.strip().casefold()) if isinstance(comm, str) else None


def user_cgroup_root(uid: int) -> tuple[str, str, str]:
    return ("user.slice", f"user-{uid}.slice", f"user@{uid}.service")


def classify_cgroup(parts: tuple[str, ...] | None, uid: int) -> str:
    if parts is None:
        return "UNAVAILABLE"
    if parts[:3] != user_cgroup_root(uid):
        return "OUTSIDE_USER_TREE"
    tail = parts[3:]
    for component, bucket in (
        ("app-interactive.slice", "APP_INTERACTIVE"),
        ("app-graphical.slice", "APP_GRAPHICAL"),
        ("session-graphical.slice", "SESSION_GRAPHICAL"),
        ("session.slice", "SESSION"),
        ("app.slice", "APP"),
    ):
        if component in tail:
            return bucket
    return "OTHER_USER_TREE"


def classify_unit(parts: tuple[str, ...] | None, uid: int) -> str:
    if parts is None:
        return "UNAVAILABLE"
    if parts[:3] != user_cgroup_root(uid):
        return "OUTSIDE_USER_TREE"
    tail = parts[3:]
    if any(DOLPHIN_SERVICE_RE.fullmatch(p) for p in tail):
        return "DOLPHIN_SERVICE"
    if any(DOLPHIN_SCOPE_RE.fullmatch(p) for p in tail):
        return "DOLPHIN_SCOPE"
    if any(p.endswith(".service") for p in tail):
        return "OTHER_SERVICE"
    if any(p.endswith(".scope") for p in tail):
        return "OTHER_SCOPE"
    return "DIRECT_NO_UNIT"


def read_proc_file(directory_fd: int, filename: str) -> tuple[str, str]:
    try:
        fd = os.open(filename, FILE_FLAGS, dir_fd=directory_fd)
    except FileNotFoundError:
        return "MISSING", ""
    except PermissionError:
        return "PERMISSION_DENIED", ""
    except OSError:
        return "UNAVAILABLE", ""
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return "UNEXPECTED_TYPE", ""
        chunks: list[bytes] = []
        total = 0
        while True:
            block = os.read(fd, min(4096, MAX_PROC_FILE_BYTES + 1 - total))
            if not block:
                break
            chunks.append(block)
            total += len(block)
            if total > MAX_PROC_FILE_BYTES:
                return "OUTPUT_LIMIT", ""
        try:
            return "PASS", b"".join(chunks).decode("ascii").strip()
        except UnicodeError:
            return "INVALID_ENCODING", ""
    except OSError:
        return "UNAVAILABLE", ""
    finally:
        os.close(fd)


def empty_scan_stats() -> dict[str, int]:
    keys = (
        "proc_root_read_failed_total", "proc_entries_seen_total",
        "proc_entry_limit_exceeded_total", "proc_process_directory_open_failed_total",
        "proc_current_uid_comm_read_failed_total", "proc_target_processes_identified_total",
        "proc_target_stat_read_failed_total", "proc_target_stat_invalid_total",
        "proc_target_cgroup_read_failed_total", "proc_target_cgroup_invalid_total",
        "proc_target_io_read_failed_total", "proc_target_io_invalid_total",
        "proc_target_identity_changed_total",
    )
    return {key: 0 for key in keys}


def read_target_process(
    directory_fd: int, pid: int, uid: int, stats: dict[str, int]
) -> ProcessObservation | None:
    comm_state, comm = read_proc_file(directory_fd, "comm")
    if comm_state != "PASS":
        stats["proc_current_uid_comm_read_failed_total"] += 1
        return None
    role = process_role(comm)
    if role is None:
        return None
    stats["proc_target_processes_identified_total"] += 1

    stat_state, stat_text = read_proc_file(directory_fd, "stat")
    before = parse_proc_stat(stat_text, pid) if stat_state == "PASS" else None
    if stat_state != "PASS":
        stats["proc_target_stat_read_failed_total"] += 1
        return None
    if before is None:
        stats["proc_target_stat_invalid_total"] += 1
        return None

    cgroup_state, cgroup_text = read_proc_file(directory_fd, "cgroup")
    parts = parse_proc_cgroup(cgroup_text) if cgroup_state == "PASS" else None
    if cgroup_state != "PASS":
        stats["proc_target_cgroup_read_failed_total"] += 1
    elif parts is None:
        stats["proc_target_cgroup_invalid_total"] += 1

    io_state, io_text = read_proc_file(directory_fd, "io")
    io_counters = parse_proc_io(io_text) if io_state == "PASS" else None
    if io_state != "PASS":
        stats["proc_target_io_read_failed_total"] += 1
    elif io_counters is None:
        stats["proc_target_io_invalid_total"] += 1

    after_state, after_text = read_proc_file(directory_fd, "stat")
    after = parse_proc_stat(after_text, pid) if after_state == "PASS" else None
    if after is None or before["starttime"] != after["starttime"]:
        stats["proc_target_identity_changed_total"] += 1
        return None

    return ProcessObservation(
        pid=pid,
        ppid=int(before["ppid"]),
        starttime=int(before["starttime"]),
        role=role,
        cgroup_bucket=classify_cgroup(parts, uid),
        unit_bucket=classify_unit(parts, uid),
        io_counters=io_counters,
    )


def scan_proc_once(
    proc_root: Path = PROC_ROOT, uid: int | None = None
) -> tuple[dict[str, int], list[ProcessObservation], str]:
    effective_uid = os.getuid() if uid is None else uid
    stats = empty_scan_stats()
    observations: list[ProcessObservation] = []
    try:
        root_fd = os.open(proc_root, DIR_FLAGS)
    except OSError:
        stats["proc_root_read_failed_total"] += 1
        return stats, observations, "UNAVAILABLE"
    try:
        if not stat.S_ISDIR(os.fstat(root_fd).st_mode):
            stats["proc_root_read_failed_total"] += 1
            return stats, observations, "UNSAFE"
        try:
            entries = [name for name in os.listdir(root_fd) if name.isdigit()]
        except OSError:
            stats["proc_root_read_failed_total"] += 1
            return stats, observations, "UNAVAILABLE"
        if len(entries) > MAX_PROC_ENTRIES:
            stats["proc_entry_limit_exceeded_total"] += 1
            entries = entries[:MAX_PROC_ENTRIES]
        stats["proc_entries_seen_total"] += len(entries)

        for entry in entries:
            try:
                pid = int(entry)
                pid_fd = os.open(entry, DIR_FLAGS, dir_fd=root_fd)
            except (ValueError, OSError):
                stats["proc_process_directory_open_failed_total"] += 1
                continue
            try:
                info = os.fstat(pid_fd)
                if stat.S_ISDIR(info.st_mode) and info.st_uid == effective_uid:
                    observation = read_target_process(pid_fd, pid, effective_uid, stats)
                    if observation is not None:
                        observations.append(observation)
            except OSError:
                stats["proc_process_directory_open_failed_total"] += 1
            finally:
                os.close(pid_fd)
        state = "PARTIAL" if stats["proc_entry_limit_exceeded_total"] else "PASS"
        return stats, observations, state
    finally:
        os.close(root_fd)


class WindowAccumulator:
    def __init__(self) -> None:
        self.sample_count = 0
        self.scan_stats = empty_scan_stats()
        self.scan_state = "PASS"
        self.seen = {role: set() for role in ROLE_CODES}
        self.observations = {role: 0 for role in ROLE_CODES}
        self.peak = {role: 0 for role in ROLE_CODES}
        self.io_pass = {role: 0 for role in ROLE_CODES}
        self.io_failed = {role: 0 for role in ROLE_CODES}
        self.io_resets = {role: 0 for role in ROLE_CODES}
        self.io_delta = {role: {key: 0 for key in IO_KEYS} for role in ROLE_CODES}
        self.cgroup = {role: {bucket: 0 for bucket in CGROUP_BUCKETS} for role in ROLE_CODES}
        self.unit = {role: {bucket: 0 for bucket in UNIT_BUCKETS} for role in ROLE_CODES}
        self.worker_parent_dolphin = 0
        self.worker_parent_other = 0
        self.previous_io: dict[tuple[int, int], tuple[str, dict[str, int]]] = {}

    def record(self, stats: dict[str, int], observations: list[ProcessObservation], scan_state: str) -> None:
        self.sample_count += 1
        for key in self.scan_stats:
            self.scan_stats[key] += stats.get(key, 0)
        if scan_state == "UNAVAILABLE":
            self.scan_state = "UNAVAILABLE"
        elif scan_state == "PARTIAL" and self.scan_state != "UNAVAILABLE":
            self.scan_state = "PARTIAL"

        dolphin_pids = {item.pid for item in observations if item.role == "DOLPHIN"}
        current_io: dict[tuple[int, int], tuple[str, dict[str, int]]] = {}
        concurrent = {role: 0 for role in ROLE_CODES}
        for item in observations:
            role = item.role
            identity = (item.pid, item.starttime)
            self.seen[role].add(identity)
            self.observations[role] += 1
            concurrent[role] += 1
            self.cgroup[role][item.cgroup_bucket] += 1
            self.unit[role][item.unit_bucket] += 1
            if item.io_counters is None:
                self.io_failed[role] += 1
            else:
                self.io_pass[role] += 1
                previous = self.previous_io.get(identity)
                if previous is not None and previous[0] == role:
                    for key in IO_KEYS:
                        new, old = item.io_counters[key], previous[1][key]
                        if new >= old:
                            self.io_delta[role][key] += new - old
                        else:
                            self.io_resets[role] += 1
                current_io[identity] = (role, dict(item.io_counters))
            if role == "KIO_WORKER":
                if item.ppid in dolphin_pids:
                    self.worker_parent_dolphin += 1
                else:
                    self.worker_parent_other += 1
        for role in ROLE_CODES:
            self.peak[role] = max(self.peak[role], concurrent[role])
        self.previous_io = current_io

    def snapshot(self) -> dict[str, Any]:
        return {
            "sample_count": self.sample_count,
            "scan_stats": dict(self.scan_stats),
            "scan_state": self.scan_state,
            "seen": {role: len(self.seen[role]) for role in ROLE_CODES},
            "observations": dict(self.observations),
            "peak": dict(self.peak),
            "io_pass": dict(self.io_pass),
            "io_failed": dict(self.io_failed),
            "io_resets": dict(self.io_resets),
            "io_delta": {role: dict(self.io_delta[role]) for role in ROLE_CODES},
            "cgroup": {role: dict(self.cgroup[role]) for role in ROLE_CODES},
            "unit": {role: dict(self.unit[role]) for role in ROLE_CODES},
            "worker_parent_dolphin": self.worker_parent_dolphin,
            "worker_parent_other": self.worker_parent_other,
        }


def collect_window(
    *,
    proc_root: Path = PROC_ROOT,
    uid: int | None = None,
    target_seconds: int = SAMPLE_TARGET_SECONDS,
    interval_seconds: float = SAMPLE_INTERVAL_SECONDS,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    if target_seconds < 0 or interval_seconds <= 0:
        raise ValueError("invalid sampling window")
    effective_uid = os.getuid() if uid is None else uid
    accumulator = WindowAccumulator()
    start = clock()
    deadline = start + target_seconds
    while True:
        stats, observations, state = scan_proc_once(proc_root, effective_uid)
        accumulator.record(stats, observations, state)
        now = clock()
        if target_seconds == 0 or now >= deadline:
            break
        sleep(min(interval_seconds, deadline - now))
    ended = clock()
    return {
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sample_target_seconds": target_seconds,
        "sample_window_ms": max(0, round((ended - start) * 1000)),
        **accumulator.snapshot(),
    }


def render_report(snapshot: dict[str, Any]) -> str:
    stats = snapshot["scan_stats"]
    lines = [
        "AUDITORIA SANITIZADA — DOLPHIN / KIO DURANTE TRANSFERÊNCIA",
        f"Coletado em UTC: {snapshot['collected_at']}",
        "Escopo: leitura somente de /proc para processos allowlisted do usuário atual.",
        "",
        "JANELA DE AMOSTRAGEM",
        f"sample_target_seconds: {snapshot['sample_target_seconds']}",
        f"sample_window_ms: {snapshot['sample_window_ms']}",
        f"sample_count: {snapshot['sample_count']}",
        f"proc_scan_state: {snapshot['scan_state']}",
        f"proc_root_read_failed_total: {stats['proc_root_read_failed_total']}",
        f"proc_entries_seen_total: {stats['proc_entries_seen_total']}",
        f"proc_entry_limit_exceeded_total: {stats['proc_entry_limit_exceeded_total']}",
        "",
        "QUALIDADE DA LEITURA — CONTADORES AGREGADOS",
    ]
    for key, value in stats.items():
        if key not in {"proc_root_read_failed_total", "proc_entries_seen_total", "proc_entry_limit_exceeded_total"}:
            lines.append(f"{key}: {value}")

    for role in ROLE_CODES:
        prefix = role.lower()
        label = "DOLPHIN" if role == "DOLPHIN" else "EXTERNAL_KIO_WORKER"
        lines.extend([
            "",
            f"PROCESS ROLE — {label}",
            f"{prefix}_process_observations_total: {snapshot['observations'][role]}",
            f"{prefix}_unique_processes_total: {snapshot['seen'][role]}",
            f"{prefix}_peak_concurrent_processes: {snapshot['peak'][role]}",
            f"{prefix}_io_file_read_pass_samples: {snapshot['io_pass'][role]}",
            f"{prefix}_io_file_read_failed_samples: {snapshot['io_failed'][role]}",
            f"{prefix}_io_counter_reset_total: {snapshot['io_resets'][role]}",
        ])
        for bucket in CGROUP_BUCKETS:
            lines.append(f"{prefix}_cgroup_{bucket.lower()}_samples: {snapshot['cgroup'][role][bucket]}")
        for bucket in UNIT_BUCKETS:
            lines.append(f"{prefix}_unit_{bucket.lower()}_samples: {snapshot['unit'][role][bucket]}")
        for key in IO_KEYS:
            suffix = "_delta_bytes" if key in IO_BYTE_KEYS else "_delta"
            lines.append(f"{prefix}_io_{key}{suffix}: {snapshot['io_delta'][role][key]}")

    complete = (
        snapshot["scan_state"] == "PASS"
        and stats["proc_root_read_failed_total"] == 0
        and stats["proc_entry_limit_exceeded_total"] == 0
    )
    lines.extend([
        "",
        "RELAÇÃO PAI/FILHO OBSERVADA",
        f"kio_worker_parent_dolphin_samples_total: {snapshot['worker_parent_dolphin']}",
        f"kio_worker_parent_other_or_unobserved_samples_total: {snapshot['worker_parent_other']}",
        f"dolphin_process_seen_during_window: {'YES' if snapshot['seen']['DOLPHIN'] else 'NO'}",
        f"external_kio_worker_seen_during_window: {'YES' if snapshot['seen']['KIO_WORKER'] else 'NO'}",
        "local_file_protocol_worker_visibility: IN_PROCESS_NOT_SEPARATELY_ENUMERATED",
        "",
        "PRIVACIDADE E LIMITES",
        "process_names_or_executable_paths_written: NO",
        "pids_ppids_or_starttimes_written: NO",
        "command_lines_or_environment_written: NO",
        "cgroup_paths_or_unit_names_written: NO",
        "transfer_source_or_destination_paths_written: NO",
        "raw_proc_contents_written: NO",
        "systemd_commands_invoked: NO",
        "configuration_or_runtime_state_changed: NO",
        "workload_started_stopped_or_controlled: NO",
        "",
        f"RESULTADO_GLOBAL: {'PASS' if complete else 'REVIEW_REQUIRED'}",
        "",
        "INTERPRETAÇÃO",
        "- Dolphin e workers são observados separadamente; não somar seus contadores.",
        "- /proc/PID/io pode incluir filhos já aguardados pelo processo; os totais por papel podem se sobrepor.",
        "- rchar/wchar medem bytes de chamadas de leitura/escrita; read_bytes/write_bytes medem bytes enviados ao armazenamento.",
        "- Deltas são calculados por identidade interna (PID + starttime); identidade nova começa com baseline.",
        "- Ausência de kioworker separado não significa ausência de trabalho KIO: operações locais file:// podem executar no próprio Dolphin.",
        "- Nenhum processo-alvo observado significa somente ausência durante esta janela, não ausência histórica nem prova de transferência ativa.",
        "- PASS indica leitura de /proc completa dentro dos limites, não que uma transferência foi detectada.",
        "- Execute durante uma transferência normal já iniciada pelo usuário; o coletor não inicia, pausa ou controla a operação.",
    ])
    return "\n".join(lines) + "\n"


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
    if os.getuid() == 0 or os.geteuid() == 0:
        print("ERRO: execute como usuário normal, sem sudo.", file=sys.stderr)
        return 1
    try:
        snapshot = collect_window()
        report = render_report(snapshot)
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria KIO não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhum processo, unidade, transferência ou configuração foi controlado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
