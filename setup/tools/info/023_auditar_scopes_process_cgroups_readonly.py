#!/usr/bin/env python3
"""Sanitized, read-only correlation of unknown user-systemd scopes with /proc."""
from __future__ import annotations

import importlib.util
import os
import pwd
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
INFO_DIR = PROJECT_ROOT / "tools" / "info"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "027_auditar_scopes_process_cgroups"
PROC_ROOT = Path("/proc")
MINIMAL_PATH = "/usr/bin:/bin"
COMMAND_TIMEOUT = 20
MAX_OUTPUT_BYTES = 512 * 1024
MAX_SCOPE_CANDIDATES = 128
MAX_PROC_ENTRIES = 32768
MAX_PROC_FILE_BYTES = 8192
MAX_TERMINAL_LABELS = 12

DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
UNIT_COMPONENT_RE = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\.scope\Z")
COMM_LABEL_RE = re.compile(r"[A-Za-z0-9_.+-]{1,15}\Z")

SCOPE_PROPERTIES = ("Id", "ActiveState", "ControlGroup")
SCOPE_ROOT_BUCKET = ("user.slice",)
ASSOCIATION_BUCKETS = ("WITH_PROCESS", "WITHOUT_PROCESS", "AMBIGUOUS", "UNVERIFIED")


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False
    output_limit: bool = False


@dataclass(frozen=True)
class ScopeCandidate:
    unit: str
    control_group: tuple[str, ...] | None
    query_state: str


@dataclass(frozen=True)
class ProcessAssociation:
    pid: int
    starttime: int
    unit: str
    comm_label: str


def load_collector(path: Path, module_name: str) -> Any:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("collector dependency unavailable")
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("collector dependency unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


SCOPE_AUDIT = load_collector(
    INFO_DIR / "012_auditar_scopes_transitorios_readonly.py",
    "scope_process_audit_scope_patterns",
)
PROC_AUDIT = load_collector(
    INFO_DIR / "022_auditar_firefox_proc_cgroups_readonly.py",
    "scope_process_audit_proc_helpers",
)


def minimal_environment(home: Path) -> dict[str, str]:
    env = {
        "PATH": MINIMAL_PATH,
        "HOME": str(home),
        "LANG": "C",
        "LC_ALL": "C",
        "SYSTEMD_PAGER": "",
        "SYSTEMD_COLORS": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        value = os.environ.get(key, "")
        if value and len(value) <= 2048 and "\n" not in value and "\r" not in value:
            env[key] = value
    return env


def environment_state(env: dict[str, str]) -> str:
    runtime = env.get("XDG_RUNTIME_DIR", "")
    bus = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    if not runtime.startswith("/"):
        return "INCOMPLETE"
    if bus and not bus.startswith(("unix:", "tcp:", "nonce-tcp:")):
        return "INCOMPLETE"
    return "READY"


def run_command(argv: list[str], *, env: dict[str, str]) -> CommandResult:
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
            timeout=COMMAND_TIMEOUT,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(None, timed_out=True)
    except OSError:
        return CommandResult(None, spawn_error=True)
    output = result.stdout or ""
    if len(output.encode("utf-8", errors="replace")) > MAX_OUTPUT_BYTES:
        return CommandResult(result.returncode, output_limit=True)
    return CommandResult(result.returncode, output)


def command_state(result: CommandResult) -> str:
    if result.timed_out:
        return "TIMEOUT"
    if result.spawn_error:
        return "ERROR"
    if result.output_limit:
        return "OUTPUT_LIMIT"
    return "PASS" if result.returncode == 0 else "FAIL"


def list_scopes_command() -> list[str]:
    return [
        "systemctl", "--user", "--no-pager", "list-units",
        "--type=scope", "--no-legend", "--plain",
    ]


def show_scope_command(unit: str) -> list[str]:
    if not isinstance(unit, str) or not UNIT_COMPONENT_RE.fullmatch(unit):
        raise ValueError("invalid scope identifier")
    argv = ["systemctl", "--user", "--no-pager", "show"]
    for prop in SCOPE_PROPERTIES:
        argv.extend(("-p", prop))
    argv.extend(("--", unit))
    return argv


def parse_scope_properties(output: str) -> dict[str, str] | None:
    values: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in SCOPE_PROPERTIES:
            if key in values:
                return None
            values[key] = value
    if not set(SCOPE_PROPERTIES).issubset(values):
        return None
    return values


def parse_control_group(value: str, uid: int, unit: str) -> tuple[str, ...] | None:
    if (
        not isinstance(value, str)
        or not value.startswith("/")
        or len(value) > 4096
        or "\n" in value
        or "\r" in value
        or value.endswith("/")
    ):
        return None
    parts = value.split("/")[1:]
    if (
        not parts
        or any(not part or part in {".", ".."} or not PROC_AUDIT.CGROUP_COMPONENT_RE.fullmatch(part) for part in parts)
        or tuple(parts[:3]) != PROC_AUDIT.user_cgroup_root(uid)
        or parts[-1] != unit
        or len(parts) <= 3
    ):
        return None
    return tuple(parts)


def resolve_unknown_scopes(
    *, env: dict[str, str], uid: int
) -> tuple[str, list[ScopeCandidate], dict[str, int]]:
    stats = {
        "scope_units_listed_total": 0,
        "scope_known_allowlist_total": 0,
        "scope_unknown_candidates_total": 0,
        "scope_query_passed_total": 0,
        "scope_query_failed_total": 0,
        "scope_control_group_invalid_total": 0,
        "scope_outside_user_tree_total": 0,
        "scope_duplicate_control_group_total": 0,
        "scope_candidate_limit_exceeded_total": 0,
    }
    listed = run_command(list_scopes_command(), env=env)
    state = command_state(listed)
    if state != "PASS":
        return state, [], stats
    lines = listed.output.splitlines()
    if len(lines) > SCOPE_AUDIT.MAX_LIST_LINES:
        return "OUTPUT_LIMIT", [], stats
    units = SCOPE_AUDIT.parse_unit_listing(listed.output, ".scope")
    stats["scope_units_listed_total"] = len(units)
    unknown: list[str] = []
    for unit in units:
        if unit == "init.scope":
            continue
        if SCOPE_AUDIT.identify_family(unit, "scope") is None:
            if not UNIT_COMPONENT_RE.fullmatch(unit):
                stats["scope_query_failed_total"] += 1
                continue
            unknown.append(unit)
        else:
            stats["scope_known_allowlist_total"] += 1
    stats["scope_unknown_candidates_total"] = len(unknown)
    if len(unknown) > MAX_SCOPE_CANDIDATES:
        stats["scope_candidate_limit_exceeded_total"] = len(unknown) - MAX_SCOPE_CANDIDATES
        return "MATCH_LIMIT", [], stats

    candidates: list[ScopeCandidate] = []
    for unit in unknown:
        try:
            result = run_command(show_scope_command(unit), env=env)
        except ValueError:
            stats["scope_query_failed_total"] += 1
            continue
        if command_state(result) != "PASS":
            stats["scope_query_failed_total"] += 1
            continue
        values = parse_scope_properties(result.output)
        if values is None or values["Id"] != unit or values["ActiveState"] != "active":
            stats["scope_query_failed_total"] += 1
            continue
        control_group = parse_control_group(values["ControlGroup"], uid, unit)
        if control_group is None:
            stats["scope_control_group_invalid_total"] += 1
            if values["ControlGroup"].startswith("/"):
                parts = values["ControlGroup"].split("/")[1:]
                if tuple(parts[:3]) != PROC_AUDIT.user_cgroup_root(uid):
                    stats["scope_outside_user_tree_total"] += 1
            continue
        stats["scope_query_passed_total"] += 1
        candidates.append(ScopeCandidate(unit, control_group, "READY"))

    path_counts: dict[tuple[str, ...], int] = {}
    for item in candidates:
        assert item.control_group is not None
        path_counts[item.control_group] = path_counts.get(item.control_group, 0) + 1
    duplicated = {path for path, count in path_counts.items() if count > 1}
    if duplicated:
        stats["scope_duplicate_control_group_total"] = sum(path_counts[path] for path in duplicated)
        candidates = [
            ScopeCandidate(item.unit, None, "AMBIGUOUS")
            if item.control_group in duplicated else item
            for item in candidates
        ]
    return "PASS", candidates, stats


def empty_proc_stats() -> dict[str, int]:
    keys = (
        "proc_root_read_failed_total",
        "proc_entries_seen_total",
        "proc_entry_limit_exceeded_total",
        "proc_process_directory_open_failed_total",
        "proc_process_directory_vanished_total",
        "proc_current_uid_cgroup_read_failed_total",
        "proc_current_uid_cgroup_invalid_total",
        "proc_matching_processes_total",
        "proc_matching_process_stat_read_failed_total",
        "proc_matching_process_stat_invalid_total",
        "proc_matching_process_comm_read_failed_total",
        "proc_matching_process_identity_changed_total",
        "proc_matching_process_cgroup_changed_total",
        "proc_matching_process_ambiguous_total",
    )
    return {key: 0 for key in keys}


def path_matches_scope(process_path: tuple[str, ...], scope_path: tuple[str, ...]) -> bool:
    return len(process_path) >= len(scope_path) and process_path[:len(scope_path)] == scope_path


def safe_comm_label(value: str) -> str:
    return value if COMM_LABEL_RE.fullmatch(value) else "LABEL_NOT_DISPLAYED"


def scan_proc_once(
    candidates: list[ScopeCandidate],
    proc_root: Path = PROC_ROOT,
    uid: int | None = None,
) -> tuple[dict[str, int], list[ProcessAssociation], str]:
    effective_uid = os.getuid() if uid is None else uid
    stats = empty_proc_stats()
    observations: list[ProcessAssociation] = []
    by_path: dict[tuple[str, ...], list[ScopeCandidate]] = {}
    for item in candidates:
        if item.query_state == "READY" and item.control_group is not None:
            by_path.setdefault(item.control_group, []).append(item)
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
            except FileNotFoundError:
                stats["proc_process_directory_vanished_total"] += 1
                continue
            except (ValueError, OSError):
                stats["proc_process_directory_open_failed_total"] += 1
                continue
            try:
                info = os.fstat(pid_fd)
                if not stat.S_ISDIR(info.st_mode) or info.st_uid != effective_uid:
                    continue
                cgroup_state, cgroup_text = PROC_AUDIT.read_proc_file(pid_fd, "cgroup")
                parts = PROC_AUDIT.parse_proc_cgroup(cgroup_text) if cgroup_state == "PASS" else None
                if cgroup_state != "PASS":
                    if cgroup_state != "MISSING":
                        stats["proc_current_uid_cgroup_read_failed_total"] += 1
                    continue
                if parts is None:
                    stats["proc_current_uid_cgroup_invalid_total"] += 1
                    continue
                matches = [
                    item for scope_path, items in by_path.items()
                    if path_matches_scope(parts, scope_path)
                    for item in items
                ]
                if not matches:
                    continue
                if len(matches) != 1:
                    stats["proc_matching_process_ambiguous_total"] += 1
                    continue

                before_state, before_text = PROC_AUDIT.read_proc_file(pid_fd, "stat")
                before = PROC_AUDIT.parse_proc_stat(before_text, pid) if before_state == "PASS" else None
                if before is None:
                    if before_state != "MISSING":
                        stats["proc_matching_process_stat_read_failed_total"] += 1
                    else:
                        stats["proc_matching_process_stat_invalid_total"] += 1
                    continue
                comm_state, comm = PROC_AUDIT.read_proc_file(pid_fd, "comm")
                if comm_state != "PASS":
                    stats["proc_matching_process_comm_read_failed_total"] += 1
                    continue
                after_cgroup_state, after_cgroup_text = PROC_AUDIT.read_proc_file(pid_fd, "cgroup")
                after_parts = PROC_AUDIT.parse_proc_cgroup(after_cgroup_text) if after_cgroup_state == "PASS" else None
                after_state, after_text = PROC_AUDIT.read_proc_file(pid_fd, "stat")
                after = PROC_AUDIT.parse_proc_stat(after_text, pid) if after_state == "PASS" else None
                if after is None or after["starttime"] != before["starttime"]:
                    stats["proc_matching_process_identity_changed_total"] += 1
                    continue
                if after_cgroup_state != "PASS" or after_parts != parts:
                    stats["proc_matching_process_cgroup_changed_total"] += 1
                    continue
                item = matches[0]
                observations.append(
                    ProcessAssociation(
                        pid=pid,
                        starttime=int(before["starttime"]),
                        unit=item.unit,
                        comm_label=safe_comm_label(comm),
                    )
                )
                stats["proc_matching_processes_total"] += 1
            except OSError:
                stats["proc_process_directory_open_failed_total"] += 1
            finally:
                os.close(pid_fd)
        state = "PARTIAL" if stats["proc_entry_limit_exceeded_total"] else "PASS"
        return stats, observations, state
    finally:
        os.close(root_fd)


def association_summary(
    candidates: list[ScopeCandidate],
    observations: list[ProcessAssociation],
) -> dict[str, int]:
    process_counts: dict[str, set[tuple[int, int]]] = {}
    for item in observations:
        process_counts.setdefault(item.unit, set()).add((item.pid, item.starttime))
    ready = [item for item in candidates if item.query_state == "READY"]
    with_process = sum(bool(process_counts.get(item.unit)) for item in ready)
    return {
        "scope_candidates_ready_total": len(ready),
        "scope_candidates_with_process_total": with_process,
        "scope_candidates_without_process_total": len(ready) - with_process,
        "scope_process_association_total": sum(len(value) for value in process_counts.values()),
    }


def render_report(
    *,
    collected_at: str,
    environment_state_value: str,
    scope_list_state: str,
    scope_stats: dict[str, int],
    candidates: list[ScopeCandidate],
    proc_scan_state: str,
    proc_stats: dict[str, int],
    observations: list[ProcessAssociation],
) -> str:
    association = association_summary(candidates, observations)
    complete = (
        environment_state_value == "READY"
        and scope_list_state == "PASS"
        and proc_scan_state == "PASS"
        and all(value == 0 for key, value in scope_stats.items() if key.endswith(("failed_total", "invalid_total", "outside_user_tree_total", "duplicate_control_group_total", "limit_exceeded_total")))
        and all(value == 0 for key, value in proc_stats.items() if key.endswith(("failed_total", "invalid_total", "changed_total", "ambiguous_total", "limit_exceeded_total")))
    )
    lines = [
        "AUDITORIA SANITIZADA — SCOPES NÃO CLASSIFICADOS E PROCESSOS CGROUP V2",
        f"Coletado em UTC: {collected_at}",
        "Escopo: scopes ativos não reconhecidos pela allowlist atual; associação pontual por ControlGroup e /proc do usuário efetivo.",
        "",
        "PRÉ-CONDIÇÕES E ENUMERAÇÃO",
        f"user_manager_environment: {environment_state_value}",
        f"scope_list_state: {scope_list_state}",
    ]
    for key, value in scope_stats.items():
        lines.append(f"{key}: {value}")
    lines.extend([
        "",
        "CORRELAÇÃO COM PROCESSOS",
        f"proc_scan_state: {proc_scan_state}",
    ])
    for key, value in proc_stats.items():
        lines.append(f"{key}: {value}")
    lines.extend([
        f"scope_candidates_ready_total: {association['scope_candidates_ready_total']}",
        f"scope_candidates_with_process_total: {association['scope_candidates_with_process_total']}",
        f"scope_candidates_without_process_total: {association['scope_candidates_without_process_total']}",
        f"scope_process_association_total: {association['scope_process_association_total']}",
        "",
        "PRIVACIDADE E ESCOPO",
        "unit_names_written: NO",
        "process_comm_labels_written: NO",
        "pids_ppids_or_starttimes_written: NO",
        "control_group_paths_or_user_ids_written: NO",
        "command_lines_or_environment_written: NO",
        "raw_systemctl_or_proc_contents_written: NO",
        "configuration_or_runtime_state_changed: NO",
        "processes_or_units_started_stopped_or_controlled: NO",
        f"RESULTADO_GLOBAL: {'PASS' if complete else 'REVIEW_REQUIRED'}",
        "",
        "INTERPRETAÇÃO",
        "- A correlação exige correspondência por componentes do ControlGroup; não usa nomes parecidos nem prefixos heurísticos.",
        "- Uma associação comprova apenas a localização do processo no cgroup observado nesta fotografia.",
        "- O campo comm é curto, pode ser truncado ou alterado pela aplicação e não identifica necessariamente o produto ou sua finalidade.",
        "- Os nomes das unidades e rótulos comm são exibidos somente no terminal local interativo; nunca são gravados.",
        "- Scopes sem processo associado, caminhos duplicados ou falhas permanecem sem atribuição.",
        "- Nenhuma associação autoriza automaticamente mudança em data/app-policy.toml.",
        "",
    ])
    return "\n".join(lines)


def render_terminal_candidates(
    candidates: list[ScopeCandidate],
    observations: list[ProcessAssociation],
) -> str:
    by_unit: dict[str, set[str]] = {}
    for item in observations:
        by_unit.setdefault(item.unit, set()).add(item.comm_label)
    lines = [
        "ASSOCIAÇÕES LOCAIS — SOMENTE TERMINAL; NÃO SÃO GRAVADAS",
        "comm é o rótulo curto do processo, não uma identificação garantida do aplicativo.",
    ]
    ready = [item for item in candidates if item.query_state == "READY"]
    if not ready:
        lines.append("Nenhum scope não classificado pôde ser correlacionado nesta fotografia.")
    for item in ready:
        labels = sorted(by_unit.get(item.unit, set()))
        shown = labels[:MAX_TERMINAL_LABELS]
        label_text = ", ".join(shown) if shown else "nenhum processo associado"
        if len(labels) > MAX_TERMINAL_LABELS:
            label_text += ", …"
        lines.append(f"scope={item.unit} | processos={len([x for x in observations if x.unit == item.unit])} | comm={label_text}")
    ambiguous = sum(item.query_state == "AMBIGUOUS" for item in candidates)
    if ambiguous:
        lines.append(f"Scopes com ControlGroup ambíguo: {ambiguous} (não associados).")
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
    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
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


def collect(proc_root: Path = PROC_ROOT) -> tuple[str, list[ScopeCandidate], list[ProcessAssociation]]:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home):
        raise RuntimeError("unsafe home context")
    env = minimal_environment(home)
    env_state = environment_state(env)
    scope_stats = {
        "scope_units_listed_total": 0,
        "scope_known_allowlist_total": 0,
        "scope_unknown_candidates_total": 0,
        "scope_query_passed_total": 0,
        "scope_query_failed_total": 0,
        "scope_control_group_invalid_total": 0,
        "scope_outside_user_tree_total": 0,
        "scope_duplicate_control_group_total": 0,
        "scope_candidate_limit_exceeded_total": 0,
    }
    proc_stats = empty_proc_stats()
    candidates: list[ScopeCandidate] = []
    observations: list[ProcessAssociation] = []
    scope_state = "NOT_RUN"
    proc_state = "NOT_RUN"
    if env_state == "READY":
        scope_state, candidates, scope_stats = resolve_unknown_scopes(env=env, uid=os.getuid())
        if scope_state == "PASS":
            proc_stats, observations, proc_state = scan_proc_once(candidates, proc_root, os.getuid())
    report = render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        environment_state_value=env_state,
        scope_list_state=scope_state,
        scope_stats=scope_stats,
        candidates=candidates,
        proc_scan_state=proc_state,
        proc_stats=proc_stats,
        observations=observations,
    )
    return report, candidates, observations


def main() -> int:
    try:
        report, candidates, observations = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria de scopes não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    if sys.stdout.isatty():
        print(render_terminal_candidates(candidates, observations))
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhum processo, unidade, cgroup, catálogo ou configuração foi controlado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
