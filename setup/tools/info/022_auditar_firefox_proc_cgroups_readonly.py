#!/usr/bin/env python3
"""Sanitized, read-only discovery of Firefox process cgroups."""
from __future__ import annotations

import os
import re
import stat
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
PROC_ROOT = Path("/proc")
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "026_auditar_firefox_proc_cgroups"
MAX_PROC_ENTRIES = 32768
MAX_PROC_FILE_BYTES = 8192

DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
FILE_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
PROCESS_VARIANTS = {"firefox": "FIREFOX", "firefox-bin": "FIREFOX_BIN"}
FIREFOX_SCOPE_PATTERNS = (
    re.compile(r"app-org\.mozilla\.firefox-[0-9]+\.scope\Z"),
    re.compile(r"app-firefox-[0-9]+\.scope\Z"),
)
FIREFOX_SERVICE_PATTERNS = (
    re.compile(r"app-Hyprland-firefox@[^/]+\.service\Z"),
    re.compile(r"app-Hyprland-firefox-stable@[^/]+\.service\Z"),
)
UINT_RE = re.compile(r"(?:0|[1-9][0-9]{0,19})\Z")
CGROUP_COMPONENT_RE = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\Z")
SLICE_COMPONENTS = (
    ("app-interactive.slice", "APP_INTERACTIVE"),
    ("app-graphical.slice", "APP_GRAPHICAL"),
    ("session-graphical.slice", "SESSION_GRAPHICAL"),
    ("session.slice", "SESSION"),
    ("app.slice", "APP"),
)
SLICE_BUCKETS = ("APP_INTERACTIVE", "APP_GRAPHICAL", "SESSION_GRAPHICAL", "SESSION", "APP", "OTHER_USER_TREE", "OUTSIDE_USER_TREE", "UNAVAILABLE")
UNIT_BUCKETS = ("FIREFOX_SERVICE", "FIREFOX_SCOPE", "OTHER_SERVICE", "OTHER_SCOPE", "DIRECT_NO_UNIT", "OUTSIDE_USER_TREE", "UNAVAILABLE")


@dataclass(frozen=True)
class ProcessObservation:
    pid: int
    starttime: int
    process_variant: str
    slice_bucket: str
    unit_bucket: str
    unit_component: str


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
    fields = content[closing + 1 :].split()
    if pid is None or len(fields) < 20:
        return None
    state, ppid, starttime = fields[0], parse_uint(fields[1]), parse_uint(fields[19])
    if len(state) != 1 or not state.isalpha() or ppid is None or starttime is None:
        return None
    if expected_pid is not None and pid != expected_pid:
        return None
    return {"pid": pid, "state": state, "ppid": ppid, "starttime": starttime}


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
    if any(not part or part in {".", ".."} or not CGROUP_COMPONENT_RE.fullmatch(part) for part in parts):
        return None
    return tuple(parts)


def process_variant(comm: str) -> str | None:
    if not isinstance(comm, str):
        return None
    return PROCESS_VARIANTS.get(comm.strip().casefold())


def user_cgroup_root(uid: int) -> tuple[str, str, str]:
    return ("user.slice", f"user-{uid}.slice", f"user@{uid}.service")


def classify_cgroup(parts: tuple[str, ...] | None, uid: int) -> tuple[str, str, str]:
    """Return fixed buckets and one transient unit component held only in memory."""
    if parts is None:
        return "UNAVAILABLE", "UNAVAILABLE", ""
    if parts[:3] != user_cgroup_root(uid):
        return "OUTSIDE_USER_TREE", "OUTSIDE_USER_TREE", ""
    tail = parts[3:]
    slice_bucket = "OTHER_USER_TREE"
    for component, bucket in SLICE_COMPONENTS:
        if component in tail:
            slice_bucket = bucket
            break
    unit_components = [part for part in tail if part.endswith((".service", ".scope"))]
    if not unit_components:
        return slice_bucket, "DIRECT_NO_UNIT", ""
    unit_component = unit_components[-1]
    if any(pattern.fullmatch(unit_component) for pattern in FIREFOX_SERVICE_PATTERNS):
        unit_bucket = "FIREFOX_SERVICE"
    elif any(pattern.fullmatch(unit_component) for pattern in FIREFOX_SCOPE_PATTERNS):
        unit_bucket = "FIREFOX_SCOPE"
    elif unit_component.endswith(".service"):
        unit_bucket = "OTHER_SERVICE"
    else:
        unit_bucket = "OTHER_SCOPE"
    return slice_bucket, unit_bucket, unit_component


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
        "proc_root_read_failed_total", "proc_entries_seen_total", "proc_entry_limit_exceeded_total",
        "proc_process_directory_open_failed_total", "proc_current_uid_comm_read_failed_total",
        "proc_firefox_processes_identified_total", "proc_firefox_stat_read_failed_total",
        "proc_firefox_stat_invalid_total", "proc_firefox_cgroup_read_failed_total",
        "proc_firefox_cgroup_invalid_total", "proc_firefox_identity_changed_total",
    )
    return {key: 0 for key in keys}


def read_firefox_process(directory_fd: int, pid: int, uid: int, stats: dict[str, int]) -> ProcessObservation | None:
    comm_state, comm = read_proc_file(directory_fd, "comm")
    if comm_state != "PASS":
        stats["proc_current_uid_comm_read_failed_total"] += 1
        return None
    variant = process_variant(comm)
    if variant is None:
        return None
    stats["proc_firefox_processes_identified_total"] += 1

    stat_state, stat_text = read_proc_file(directory_fd, "stat")
    before = parse_proc_stat(stat_text, pid) if stat_state == "PASS" else None
    if stat_state != "PASS":
        stats["proc_firefox_stat_read_failed_total"] += 1
        return None
    if before is None:
        stats["proc_firefox_stat_invalid_total"] += 1
        return None

    cgroup_state, cgroup_text = read_proc_file(directory_fd, "cgroup")
    parts = parse_proc_cgroup(cgroup_text) if cgroup_state == "PASS" else None
    if cgroup_state != "PASS":
        stats["proc_firefox_cgroup_read_failed_total"] += 1
    elif parts is None:
        stats["proc_firefox_cgroup_invalid_total"] += 1

    after_state, after_text = read_proc_file(directory_fd, "stat")
    after = parse_proc_stat(after_text, pid) if after_state == "PASS" else None
    if after is None or before["starttime"] != after["starttime"]:
        stats["proc_firefox_identity_changed_total"] += 1
        return None

    slice_bucket, unit_bucket, unit_component = classify_cgroup(parts, uid)
    return ProcessObservation(
        pid=pid,
        starttime=int(before["starttime"]),
        process_variant=variant,
        slice_bucket=slice_bucket,
        unit_bucket=unit_bucket,
        unit_component=unit_component,
    )


def scan_proc_once(proc_root: Path = PROC_ROOT, uid: int | None = None) -> tuple[dict[str, int], list[ProcessObservation], str]:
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
            entries = sorted(name for name in os.listdir(root_fd) if name.isdigit())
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
                    observation = read_firefox_process(pid_fd, pid, effective_uid, stats)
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


def summarize(observations: list[ProcessObservation]) -> dict[str, Any]:
    unique = {(item.pid, item.starttime) for item in observations}
    return {
        "observations_total": len(observations),
        "unique_processes_total": len(unique),
        "variant": {name: sum(item.process_variant == name for item in observations) for name in ("FIREFOX", "FIREFOX_BIN")},
        "slice": {name: sum(item.slice_bucket == name for item in observations) for name in SLICE_BUCKETS},
        "unit": {name: sum(item.unit_bucket == name for item in observations) for name in UNIT_BUCKETS},
    }


def render_report(*, collected_at: str, scan_state: str, stats: dict[str, int], observations: list[ProcessObservation]) -> str:
    summary = summarize(observations)
    complete = (
        scan_state == "PASS"
        and stats["proc_root_read_failed_total"] == 0
        and stats["proc_entry_limit_exceeded_total"] == 0
        and stats["proc_firefox_stat_read_failed_total"] == 0
        and stats["proc_firefox_stat_invalid_total"] == 0
        and stats["proc_firefox_cgroup_read_failed_total"] == 0
        and stats["proc_firefox_cgroup_invalid_total"] == 0
        and stats["proc_firefox_identity_changed_total"] == 0
    )
    lines = [
        "AUDITORIA SANITIZADA — PROCESSOS FIREFOX E CGROUP V2",
        f"Coletado em UTC: {collected_at}",
        "Escopo: processos do UID efetivo do usuário; leitura pontual de comm, stat e cgroup em /proc.",
        "",
        "INTEGRIDADE DA VARREDURA",
        f"proc_scan_state: {scan_state}",
    ]
    for key, value in stats.items():
        lines.append(f"{key}: {value}")
    lines.extend([
        "",
        "PROCESSOS IDENTIFICADOS — CONTAGENS",
        f"firefox_process_observations_total: {summary['observations_total']}",
        f"firefox_unique_processes_total: {summary['unique_processes_total']}",
        "firefox_process_variant_distribution: " + ",".join(f"{key}={value}" for key, value in summary["variant"].items()),
        "",
        "DISTRIBUIÇÃO POR SLICE — AMOSTRAS DE PROCESSO",
        "firefox_slice_distribution: " + ",".join(f"{key}={value}" for key, value in summary["slice"].items()),
        "",
        "DISTRIBUIÇÃO POR UNIDADE — AMOSTRAS DE PROCESSO",
        "firefox_unit_distribution: " + ",".join(f"{key}={value}" for key, value in summary["unit"].items()),
        "",
        "PRIVACIDADE E ESCOPO",
        "process_names_or_executable_paths_written: NO",
        "pids_ppids_or_starttimes_written: NO",
        "command_lines_or_environment_written: NO",
        "cgroup_paths_or_unit_names_written: NO",
        "raw_proc_contents_written: NO",
        "systemd_commands_invoked: NO",
        "configuration_or_runtime_state_changed: NO",
        "processes_or_units_started_stopped_or_controlled: NO",
        f"RESULTADO_GLOBAL: {'PASS' if complete else 'REVIEW_REQUIRED'}",
        "",
        "INTERPRETAÇÃO",
        "- Somente comm exatamente igual a firefox ou firefox-bin é considerado; nomes inesperados não são inferidos.",
        "- Zero correspondências significa apenas que nenhum processo desta allowlist foi encontrado nesta fotografia.",
        "- O nome exato da unidade é exibido somente no terminal local; ele não é escrito neste relatório.",
        "- Os buckets OTHER_* indicam unidade/cgroup não reconhecidos e exigem revisão antes de qualquer alteração no catálogo.",
        "- A coleta não lê cmdline, environ, executáveis, arquivos do perfil, histórico ou conteúdo do usuário.",
        "- PASS indica leitura completa dentro dos limites, não prova que o Firefox esteja ausente quando a contagem é zero.",
        "",
    ])
    return "\n".join(lines)


def render_terminal_candidates(observations: list[ProcessObservation]) -> str:
    """Return a local-only view; never pass this text to write_report()."""
    candidates = sorted({(item.unit_component, item.unit_bucket, item.slice_bucket) for item in observations})
    lines = ["Unidades associadas aos processos Firefox encontrados (somente terminal; não gravadas):"]
    if not candidates:
        lines.append("  Nenhuma unidade identificável nesta fotografia.")
    for unit_component, unit_bucket, slice_bucket in candidates:
        lines.append(f"  unidade={unit_component or 'SEM_UNIDADE'} | tipo={unit_bucket} | slice={slice_bucket}")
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


def collect(proc_root: Path = PROC_ROOT, uid: int | None = None) -> tuple[str, list[ProcessObservation]]:
    effective_uid = os.getuid() if uid is None else uid
    stats, observations, state = scan_proc_once(proc_root, effective_uid)
    report = render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        scan_state=state,
        stats=stats,
        observations=observations,
    )
    return report, observations


def main() -> int:
    if os.getuid() == 0 or os.geteuid() == 0:
        print("ERRO: auditoria Firefox não concluída (usuário normal obrigatório).", file=sys.stderr)
        return 1
    try:
        report, observations = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria Firefox não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    if sys.stdout.isatty():
        print(render_terminal_candidates(observations))
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhum processo, unidade, cgroup ou configuração foi controlado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
