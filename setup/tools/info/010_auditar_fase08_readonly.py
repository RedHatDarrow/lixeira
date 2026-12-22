#!/usr/bin/env python3
"""Sanitized, read-only host audit for the phase-08 app-policy component."""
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

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
TESTS = PROJECT_ROOT / "tests"
TOOLS = PROJECT_ROOT / "tools"
PHASE08 = SRC / "08_app_policy.py"
CATALOG = PROJECT_ROOT / "data" / "app-policy.toml"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "010_fase08_auditoria_somente_leitura"
TEST_TIMEOUT = 300
COMMAND_TIMEOUT = 180
MAX_TEST_IDENTIFIERS = 12
MAX_PRIVATE_FILE_BYTES = 8 * 1024 * 1024
PRIVATE_FILES = ("manifest.json", "identity-transaction.json", "last-transaction.json")
SNAPSHOT_FIELDS = (
    "st_dev", "st_ino", "st_mode", "st_uid", "st_gid",
    "st_nlink", "st_size", "st_mtime_ns", "st_ctime_ns",
)

TEST_HEADER_RE = re.compile(r"(?m)^(FAIL|ERROR): (.+)$")
SAFE_TEST_HEADER_RE = re.compile(
    r"(FAIL|ERROR): (test_[A-Za-z0-9_]+) \(([A-Za-z0-9_.]+)\)"
)
SAFE_EXCEPTION_RE = re.compile(
    r"(?m)^[ \t]*(?:[A-Za-z_][A-Za-z0-9_]*\.)*"
    r"([A-Z][A-Za-z0-9_]*(?:Error|Exception|Failure|Exit|Interrupt|Group|Iteration|Warning))(?::|$)"
)
STATUS_MARKER_RE = re.compile(r"(?m)^[ \t]*(EXACT|OK|AUSENTE|ALTERADO)\s+")


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False
    skipped: bool = False


@dataclass(frozen=True)
class TestIssue:
    kind: str
    identifier: str
    exception_type: str


def has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return True
        if stat.S_ISLNK(info.st_mode):
            return True
    return False


def inspect_state_ancestry(state_dir: Path, *, uid: int) -> str:
    """Classify existing components without following symlinks or exposing paths."""
    absolute = Path(os.path.abspath(state_dir))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            return "ABSENT"
        except OSError:
            return "UNREADABLE"
        if stat.S_ISLNK(info.st_mode):
            return "UNSAFE_SYMLINK"
        if not stat.S_ISDIR(info.st_mode):
            return "UNSAFE_TYPE"
        if info.st_uid not in {0, uid}:
            return "UNSAFE_OWNER"
        mode = stat.S_IMODE(info.st_mode)
        if mode & 0o022 and not (info.st_uid == 0 and mode & stat.S_ISVTX):
            return "UNSAFE_PERMISSIONS"
    return "PASS"


def inspect_private_state_details(
    state_dir: Path, *, uid: int
) -> tuple[str, str, str]:
    """Return a safe status plus owner/mode classifications, never numeric metadata."""
    if has_symlink_component(state_dir):
        return "UNSAFE_SYMLINK", "UNKNOWN", "UNKNOWN"
    try:
        directory = state_dir.lstat()
    except FileNotFoundError:
        return "ABSENT", "ABSENT", "ABSENT"
    except OSError:
        return "UNREADABLE", "UNKNOWN", "UNKNOWN"
    if not stat.S_ISDIR(directory.st_mode):
        return "UNSAFE_TYPE", "UNKNOWN", "UNKNOWN"

    owner_state = "EXPECTED" if directory.st_uid == uid else "OTHER"
    mode_state = "EXACT_0700" if stat.S_IMODE(directory.st_mode) == 0o700 else "OTHER"
    if owner_state != "EXPECTED" and mode_state != "EXACT_0700":
        return "UNSAFE_OWNER_AND_MODE", owner_state, mode_state
    if owner_state != "EXPECTED":
        return "UNSAFE_OWNER", owner_state, mode_state
    if mode_state != "EXACT_0700":
        return "UNSAFE_MODE", owner_state, mode_state

    for name in PRIVATE_FILES:
        path = state_dir / name
        if has_symlink_component(path):
            return "UNSAFE_SYMLINK", owner_state, mode_state
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return "UNREADABLE_PRIVATE_FILE", owner_state, mode_state
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != uid
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
            or info.st_size > MAX_PRIVATE_FILE_BYTES
        ):
            return "UNSAFE_PRIVATE_FILE", owner_state, mode_state
    return "PASS", owner_state, mode_state


def inspect_private_state(state_dir: Path, *, uid: int) -> str:
    return inspect_private_state_details(state_dir, uid=uid)[0]


def build_snapshot_paths(
    catalog_path: Path,
    state_dir: Path,
    systemd_dir: Path,
    desired: dict[str, str],
) -> dict[str, Path]:
    paths = {
        "catalogue": catalog_path,
        "catalogue_directory": catalog_path.parent,
        "state_directory": state_dir,
        "state_manifest": state_dir / "manifest.json",
        "state_identity_journal": state_dir / "identity-transaction.json",
        "state_legacy_journal": state_dir / "last-transaction.json",
        "state_catalog_backups": state_dir / "catalog-backups",
        "systemd_directory": systemd_dir,
        "systemd_prefix_probe_directory": systemd_dir / "app-.service.d",
        "systemd_prefix_probe": systemd_dir / "app-.service.d" / "10-prefix-probe.conf",
        "legacy_kando_scope_directory": systemd_dir / "app-menu.kando.Kando-.scope.d",
        "legacy_kando_scope": systemd_dir / "app-menu.kando.Kando-.scope.d" / "20-session-graphical.conf",
    }
    for index, relative in enumerate(sorted(desired), start=1):
        target = systemd_dir / Path(relative)
        paths[f"managed_directory_{index:02d}"] = target.parent
        paths[f"managed_dropin_{index:02d}"] = target
    return paths


def snapshot_paths(paths: dict[str, Path]) -> tuple[tuple[str, tuple], ...]:
    snapshot: list[tuple[str, tuple]] = []
    for label, path in sorted(paths.items()):
        if has_symlink_component(path):
            state = ("UNSAFE_PATH",)
        else:
            try:
                info = path.lstat()
            except FileNotFoundError:
                state = ("MISSING",)
            except OSError:
                state = ("UNREADABLE",)
            else:
                state = ("PRESENT", *(getattr(info, field) for field in SNAPSHOT_FIELDS))
        snapshot.append((label, state))
    return tuple(snapshot)


def phase_command_argv(
    mode: str,
    *,
    catalog_path: Path,
    state_dir: Path,
    systemd_dir: Path,
) -> list[str]:
    """Build only the two explicitly permitted read-only phase-08 invocations."""
    if mode not in {"status", "dry-run"}:
        raise ValueError("Only status and dry-run are permitted by this collector.")
    option = "--status" if mode == "status" else "--dry-run"
    return [
        sys.executable,
        str(PHASE08),
        "--catalog", str(catalog_path),
        "--state-dir", str(state_dir),
        "sync",
        option,
        "--systemd-dir", str(systemd_dir),
    ]


def minimal_environment(home: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "LC_ALL": "C",
        "LANG": "C",
        "PYTHONPATH": str(SRC),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SYSTEMD_PAGER": "cat",
        "SYSTEMD_COLORS": "0",
    }


def run_command(argv: list[str], *, env: dict[str, str], timeout: int) -> CommandResult:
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
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(None, timed_out=True)
    except OSError:
        return CommandResult(None, spawn_error=True)
    return CommandResult(result.returncode, result.stdout or "")


def result_state(result: CommandResult) -> str:
    if result.skipped:
        return "NOT_RUN"
    if result.timed_out:
        return "TIMEOUT"
    if result.spawn_error:
        return "ERROR"
    return "PASS" if result.returncode == 0 else "FAIL"


def test_count(output: str) -> int | None:
    matches = re.findall(r"Ran\s+(\d+)\s+tests?", output)
    return int(matches[-1]) if matches else None


def parse_test_issues(output: str) -> list[TestIssue]:
    headers = list(TEST_HEADER_RE.finditer(output))
    issues: list[TestIssue] = []
    for index, header in enumerate(headers):
        safe_header = SAFE_TEST_HEADER_RE.fullmatch(header.group(0))
        if safe_header is None:
            continue
        end = headers[index + 1].start() if index + 1 < len(headers) else len(output)
        block = output[header.start():end]
        exceptions = SAFE_EXCEPTION_RE.findall(block)
        issues.append(
            TestIssue(
                kind=safe_header.group(1),
                identifier=safe_header.group(3),
                exception_type=exceptions[-1] if exceptions else "UNKNOWN",
            )
        )
    return issues


def status_counts(output: str) -> dict[str, int]:
    counts = {"EXACT": 0, "AUSENTE": 0, "ALTERADO": 0}
    for marker in STATUS_MARKER_RE.findall(output):
        counts["EXACT" if marker == "OK" else marker] += 1
    return counts


def compile_python_sources() -> tuple[str, int, int]:
    count = 0
    failures = 0
    for root in (SRC, TESTS, TOOLS):
        if root.is_symlink() or not root.is_dir():
            return "FAIL", count, failures + 1
        for directory, dirs, names in os.walk(root, followlinks=False):
            safe_dirs = []
            for name in dirs:
                if (Path(directory) / name).is_symlink():
                    failures += 1
                else:
                    safe_dirs.append(name)
            dirs[:] = safe_dirs
            for name in names:
                if not name.endswith(".py"):
                    continue
                path = Path(directory) / name
                if path.is_symlink():
                    failures += 1
                    continue
                count += 1
                try:
                    compile(path.read_bytes(), str(path), "exec")
                except (OSError, SyntaxError, UnicodeError):
                    failures += 1
    return ("PASS" if failures == 0 and count else "FAIL"), count, failures


def load_phase_module():
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    spec = importlib.util.spec_from_file_location("phase08_readonly_component", PHASE08)
    if spec is None or spec.loader is None:
        raise RuntimeError("phase source unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def render_report(
    *,
    collected_at: str,
    compiled: tuple[str, int, int],
    tests: CommandResult,
    status: CommandResult,
    dry_run: CommandResult,
    private_state: str,
    state_owner: str,
    state_mode: str,
    state_ancestry: str,
    readonly_gate: str,
    manifest_present: bool,
    snapshot_state: str,
    changed_labels: tuple[str, ...],
    catalogue_state: str,
) -> str:
    compile_state, compile_count, compile_failures = compiled
    tests_state = result_state(tests)
    count = test_count(tests.output)
    if tests_state == "PASS" and (count is None or count < 1):
        tests_state = "FAIL"
    status_state = result_state(status)
    dry_state = result_state(dry_run)
    counts = status_counts(status.output)
    if counts["AUSENTE"] or counts["ALTERADO"]:
        managed_health = "DRIFT"
    elif counts["EXACT"]:
        managed_health = "EXACT"
    elif not manifest_present:
        managed_health = "NO_MANAGED_STATE"
    else:
        managed_health = "UNCLASSIFIED"
    issues = parse_test_issues(tests.output)
    failure_headers = len(TEST_HEADER_RE.findall(tests.output))
    private_ok = private_state in {"PASS", "ABSENT"}
    ancestry_ok = state_ancestry in {"PASS", "ABSENT"}
    overall = (
        compile_state == "PASS"
        and tests_state == "PASS"
        and catalogue_state == "PASS"
        and status_state == "PASS"
        and dry_state == "PASS"
        and private_ok
        and ancestry_ok
        and snapshot_state == "PASS"
        and managed_health in {"EXACT", "NO_MANAGED_STATE"}
    )

    lines = [
        "AUDITORIA SANITIZADA — FASE 08 / APP POLICY",
        f"Coletado em UTC: {collected_at}",
        "Escopo: compilação em memória, unittest, sync --status, sync --dry-run e snapshots antes/depois.",
        "",
        "VALIDAÇÃO DE CÓDIGO",
        f"python_compile: {compile_state}",
        f"python_sources_compiled: {compile_count}",
        f"python_compile_failures: {compile_failures}",
        f"unittest_result: {tests_state}",
        f"unittest_count: {count if count is not None else 'UNAVAILABLE'}",
        f"unittest_exit_code: {tests.returncode if tests.returncode is not None else 'UNAVAILABLE'}",
        f"python_runtime: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        f"unittest_issue_count: {len(issues)}",
    ]
    for index, issue in enumerate(issues[:MAX_TEST_IDENTIFIERS], start=1):
        lines.append(
            f"unittest_issue_{index:02d}: {issue.kind}|{issue.identifier}|{issue.exception_type}"
        )
    if len(issues) > MAX_TEST_IDENTIFIERS:
        lines.append(f"unittest_issues_omitted: {len(issues) - MAX_TEST_IDENTIFIERS}")
    if tests.returncode not in {None, 0} and not issues:
        lines.append("unittest_issue_diagnostic: UNCLASSIFIED")
    lines.extend([
        "",
        "FASE 08 — ESTADO PRIVADO",
        f"phase08_state_directory: {private_state}",
        f"phase08_state_directory_owner: {state_owner}",
        f"phase08_state_directory_mode: {state_mode}",
        f"phase08_state_ancestry: {state_ancestry}",
        f"phase08_manifest_present: {'YES' if manifest_present else 'NO'}",
        "",
        "FASE 08 — MODOS SOMENTE LEITURA",
        f"phase08_readonly_gate: {readonly_gate}",
        f"phase08_status: {status_state}",
        f"phase08_status_exit_code: {'NOT_RUN' if status.skipped else status.returncode if status.returncode is not None else 'UNAVAILABLE'}",
        f"phase08_managed_file_health: {managed_health}",
        f"phase08_managed_exact_count: {counts['EXACT']}",
        f"phase08_managed_missing_count: {counts['AUSENTE']}",
        f"phase08_managed_changed_count: {counts['ALTERADO']}",
        f"phase08_dry_run: {dry_state}",
        f"phase08_dry_run_exit_code: {'NOT_RUN' if dry_run.skipped else dry_run.returncode if dry_run.returncode is not None else 'UNAVAILABLE'}",
        "",
        "SNAPSHOT ANTES/DEPOIS",
        f"phase08_readonly_paths_unchanged: {snapshot_state}",
    ])
    for label in changed_labels[:20]:
        lines.append(f"changed_path_label: {label}")
    if len(changed_labels) > 20:
        lines.append(f"changed_path_labels_omitted: {len(changed_labels) - 20}")
    lines.extend([
        "",
        "GARANTIAS DE ESCOPO",
        "persistent_system_configuration_write_attempted: NO",
        "systemd_daemon_reload_or_unit_start_attempted: NO",
        "sync_install_or_rollback_attempted: NO",
        "polkit_or_sudo_invoked: NO",
        "subprocess_shell_used: NO",
        "raw_command_output_written: NO",
        "host_paths_or_user_identifiers_written: NO",
        "file_contents_or_hashes_written: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if overall else "FAIL"),
        "",
        "INTERPRETAÇÃO",
        "- A saída bruta dos subprocessos foi mantida somente em memória e descartada.",
        "- O relatório preserva apenas estados allowlisted, contagens, IDs estáticos de testes e tipos de exceção.",
        "- NO_MANAGED_STATE é compatível com um primeiro dry-run; não significa que a política esteja instalada.",
        "- O snapshot cobre catálogo, estado privado, journal, manifesto, diretórios e drop-ins relevantes.",
        "- NOT_RUN significa que o pré-flight bloqueou o subprocesso; não representa falha do comando phase-08.",
        "- Este diagnóstico não autoriza sync --install, sync --rollback ou execução do runner central.",
        "",
    ])
    return "\n".join(lines)


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    sys.dont_write_bytecode = True
    for directory in (SRC, TESTS, TOOLS):
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("project directory missing or unsafe")
    if PHASE08.is_symlink() or not PHASE08.is_file() or CATALOG.is_symlink() or not CATALOG.is_file():
        raise RuntimeError("phase source or catalogue unavailable")

    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if (
        not home.is_absolute()
        or has_symlink_component(home)
        or not home.is_dir()
        or home.lstat().st_uid != os.getuid()
    ):
        raise RuntimeError("home directory unavailable or unsafe")

    systemd_dir = home / ".config" / "systemd" / "user"
    state_dir = home / ".local" / "state" / "hypr-setup" / "app-policy"
    env = minimal_environment(home)
    compiled = compile_python_sources()
    tests = run_command(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        env=env,
        timeout=TEST_TIMEOUT,
    )

    state_ancestry = inspect_state_ancestry(state_dir, uid=os.getuid())
    private_state, state_owner, state_mode = inspect_private_state_details(
        state_dir, uid=os.getuid()
    )
    catalogue_state = "PASS"
    desired: dict[str, str] = {}
    try:
        phase = load_phase_module()
        data = phase.load_catalog(CATALOG)
        desired, _unit_groups = phase.build_desired(data)
    except Exception:
        catalogue_state = "INVALID"

    paths = build_snapshot_paths(CATALOG, state_dir, systemd_dir, desired)
    before = snapshot_paths(paths)
    if state_ancestry not in {"PASS", "ABSENT"}:
        readonly_gate = "BLOCKED_ANCESTRY"
    elif private_state not in {"PASS", "ABSENT"}:
        readonly_gate = "BLOCKED_PRIVATE_STATE"
    elif catalogue_state != "PASS":
        readonly_gate = "BLOCKED_CATALOGUE"
    else:
        readonly_gate = "EXECUTED"

    if readonly_gate == "EXECUTED":
        status = run_command(
            phase_command_argv(
                "status", catalog_path=CATALOG, state_dir=state_dir, systemd_dir=systemd_dir
            ),
            env=env,
            timeout=COMMAND_TIMEOUT,
        )
        dry_run = run_command(
            phase_command_argv(
                "dry-run", catalog_path=CATALOG, state_dir=state_dir, systemd_dir=systemd_dir
            ),
            env=env,
            timeout=COMMAND_TIMEOUT,
        )
    else:
        status = CommandResult(None, skipped=True)
        dry_run = CommandResult(None, skipped=True)
    after = snapshot_paths(paths)
    changed = tuple(
        label for (label, left), (other_label, right) in zip(before, after)
        if label == other_label and left != right
    )
    snapshot_state = "PASS" if before == after else "CHANGED"
    manifest_present = any(
        label == "state_manifest" and state and state[0] == "PRESENT"
        for label, state in before
    )
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        compiled=compiled,
        tests=tests,
        status=status,
        dry_run=dry_run,
        private_state=private_state,
        state_owner=state_owner,
        state_mode=state_mode,
        state_ancestry=state_ancestry,
        readonly_gate=readonly_gate,
        manifest_present=manifest_present,
        snapshot_state=snapshot_state,
        changed_labels=changed,
        catalogue_state=catalogue_state,
    )


def write_report(content: str) -> Path:
    absolute = Path(os.path.abspath(REPORT_DIR))
    if has_symlink_component(absolute):
        raise OSError("unsafe report path")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = REPORT_DIR.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise OSError("unsafe report directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        directory_fd = os.open(REPORT_DIR, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração persistente ou controle runtime do systemd foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
