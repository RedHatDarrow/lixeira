#!/usr/bin/env python3
"""Guarded one-shot installer and sanitized post-check for phase 09 scopes."""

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

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BASE_COLLECTOR = PROJECT_ROOT / "tools" / "info" / "014_preflight_catalogo_scopes_readonly.py"
PHASE08 = PROJECT_ROOT / "src" / "08_app_policy.py"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "019_fase09_instalacao_catalogo_scopes"
COMMAND_TIMEOUT = 180
MAX_OUTPUT_BYTES = 262144
EXPECTED_APPLICATION_COUNT = 11
EXPECTED_SCOPE_RULE_COUNT = 6
EXPECTED_DROPIN_COUNT = 14
STATUS_PATTERN = re.compile(r"^\s*(EXACT|AUSENTE|ALTERADO)\b")
MANIFEST_PATTERN = re.compile(r"Manifesto identity-v3:\s+(\d+)\s+drop-ins gerenciados\.")
RESTART_WARNING = "já estava carregada antes da sincronização"


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False
    output_limit: bool = False


def load_preflight_module() -> Any:
    if BASE_COLLECTOR.is_symlink() or not BASE_COLLECTOR.is_file():
        raise RuntimeError("base preflight unavailable")
    spec = importlib.util.spec_from_file_location("phase09_scope_preflight_base", BASE_COLLECTOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("base preflight unavailable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def installation_environment(home: Path, base: Any | None = None) -> dict[str, str]:
    base = base or load_preflight_module()
    env = base.minimal_environment(home)
    # Preserve only the user-manager connection context needed by systemctl --user.
    for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "SYSTEMD_BUS_ADDRESS"):
        value = os.environ.get(key)
        if value and "\n" not in value and "\r" not in value:
            env[key] = value
    return env


def runtime_directory_state(env: dict[str, str]) -> str:
    raw = env.get("XDG_RUNTIME_DIR")
    if not raw:
        return "MISSING"
    path = Path(raw)
    try:
        info = path.lstat()
    except OSError:
        return "UNAVAILABLE"
    if (
        stat.S_ISLNK(info.st_mode)
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o077
    ):
        return "UNSAFE"
    return "READY"


def terminal_state() -> str:
    try:
        return "READY" if sys.stdin.isatty() and sys.stdout.isatty() else "NOT_INTERACTIVE"
    except (AttributeError, OSError):
        return "NOT_INTERACTIVE"


def user_manager_connection_state(env: dict[str, str]) -> str:
    result = run_command(
        ["systemctl", "--user", "--no-pager", "show-environment"],
        env=env,
    )
    return command_state(result)


def phase_command_argv(mode: str) -> list[str]:
    flags = {
        "status": "--status",
        "dry-run": "--dry-run",
        "install": "--install",
    }
    if mode not in flags:
        raise ValueError("unsupported phase-08 mode")
    return [sys.executable, str(PHASE08), "sync", flags[mode]]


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


def parse_status_counts(output: str) -> dict[str, int]:
    counts = {"EXACT": 0, "AUSENTE": 0, "ALTERADO": 0}
    for line in output.splitlines():
        match = STATUS_PATTERN.match(line)
        if match:
            counts[match.group(1)] += 1
    return counts


def manifest_dropin_count(output: str) -> int | None:
    for line in output.splitlines():
        match = MANIFEST_PATTERN.search(line)
        if match:
            return int(match.group(1))
    return None


def restart_advisory_count(output: str) -> int:
    return sum(RESTART_WARNING in line.casefold() for line in output.splitlines())


def install_gate_state(
    *,
    catalogue_state: str,
    catalogue_contract_state: str,
    mapping_state: str,
    pending_application_count: int,
    identity_state: str,
    status_state: str,
    dry_run_state: str,
    plan_state: str,
    snapshot_state: str,
    runtime_state: str,
    manager_connection_state: str,
    terminal: str,
) -> str:
    required = (
        catalogue_state == "PASS",
        catalogue_contract_state == "PASS",
        mapping_state == "PASS",
        pending_application_count == 0,
        identity_state == "COMMITTED",
        status_state == "PASS",
        dry_run_state == "PASS",
        plan_state == "PASS",
        snapshot_state == "PASS",
        runtime_state == "READY",
        manager_connection_state == "PASS",
        terminal == "READY",
    )
    return "READY" if all(required) else "BLOCKED"


def render_report(
    *,
    collected_at: str,
    catalogue_state: str,
    catalogue_contract_state: str,
    mapping_state: str,
    app_count: int,
    scope_rule_count: int,
    desired_dropin_count: int,
    pending_application_count: int,
    runtime_state: str,
    manager_connection_state: str,
    terminal: str,
    pre_status_state: str,
    pre_identity_state: str,
    dry_run_state: str,
    action_counts: dict[str, int],
    plan_state: str,
    pre_snapshot_state: str,
    install_attempted: bool,
    install_state: str,
    install_exit_code: int | None,
    reload_state: str,
    restart_warnings: int,
    post_status_state: str,
    post_identity_state: str,
    registered_count: int | None,
    post_counts: dict[str, int],
    post_snapshot_state: str,
) -> str:
    gate = install_gate_state(
        catalogue_state=catalogue_state,
        catalogue_contract_state=catalogue_contract_state,
        mapping_state=mapping_state,
        pending_application_count=pending_application_count,
        identity_state=pre_identity_state,
        status_state=pre_status_state,
        dry_run_state=dry_run_state,
        plan_state=plan_state,
        snapshot_state=pre_snapshot_state,
        runtime_state=runtime_state,
        manager_connection_state=manager_connection_state,
        terminal=terminal,
    )
    overall = (
        gate == "READY"
        and install_attempted
        and install_state == "PASS"
        and install_exit_code == 0
        and reload_state == "SUCCESS_CONFIRMED"
        and post_status_state == "PASS"
        and post_identity_state == "COMMITTED"
        and registered_count == EXPECTED_DROPIN_COUNT
        and post_counts == {"EXACT": EXPECTED_DROPIN_COUNT, "AUSENTE": 0, "ALTERADO": 0}
        and post_snapshot_state == "PASS"
    )
    return "\n".join(
        [
            "INSTALAÇÃO SANITIZADA — CATÁLOGO DE SCOPES / FASE 09",
            f"Coletado em UTC: {collected_at}",
            "Escopo: preflight imediato, uma chamada sync --install e pós-verificação read-only.",
            "",
            "PRÉ-CONDIÇÕES",
            f"catalogue_validation: {catalogue_state}",
            f"catalogue_contract_validation: {catalogue_contract_state}",
            f"scope_mapping_validation: {mapping_state}",
            f"catalogue_application_count: {app_count}",
            f"catalogue_scope_rule_count: {scope_rule_count}",
            f"desired_dropin_count: {desired_dropin_count}",
            f"pending_application_count: {pending_application_count}",
            f"user_manager_runtime_directory: {runtime_state}",
            f"user_manager_connection: {manager_connection_state}",
            f"interactive_terminal: {terminal}",
            "",
            "FASE 08 — PRÉ-INSTALAÇÃO READ-ONLY",
            f"phase08_status: {pre_status_state}",
            f"identity_journal_before: {pre_identity_state}",
            f"phase08_dry_run: {dry_run_state}",
            (
                "dry_run_action_counts: "
                f"CREATE={action_counts['CREATE']},"
                f"KEEP={action_counts['KEEP']},"
                f"UPDATE={action_counts['UPDATE']},"
                f"REMOVE={action_counts['REMOVE']}"
            ),
            f"dry_run_plan_contract: {plan_state}",
            f"preinstall_snapshot: {pre_snapshot_state}",
            f"installation_gate: {gate}",
            "",
            "APLICAÇÃO",
            f"install_attempted: {'YES' if install_attempted else 'NO'}",
            f"phase08_install: {install_state}",
            f"install_exit_code: {install_exit_code if install_exit_code is not None else 'UNKNOWN'}",
            f"phase08_daemon_reload: {reload_state}",
            f"loaded_unit_restart_advisory_count: {restart_warnings}",
            "",
            "PÓS-INSTALAÇÃO READ-ONLY",
            f"phase08_post_status: {post_status_state}",
            f"identity_journal_after: {post_identity_state}",
            f"manifest_registered_dropins: {registered_count if registered_count is not None else 'UNKNOWN'}",
            (
                "postinstall_dropin_states: "
                f"EXACT={post_counts['EXACT']},"
                f"AUSENTE={post_counts['AUSENTE']},"
                f"ALTERADO={post_counts['ALTERADO']}"
            ),
            f"postinstall_snapshot: {post_snapshot_state}",
            "",
            "GARANTIAS DE ESCOPO",
            "raw_command_output_written: NO",
            "host_paths_or_unit_names_written: NO",
            "dynamic_identifiers_or_pids_written: NO",
            "file_contents_or_hashes_written: NO",
            "explicit_rollback_or_recover_command_invoked: NO",
            "legacy_migration_command_invoked: NO",
            "phase08_transactional_compensation_on_failure: INTERNAL_PHASE08_BEHAVIOR",
            "phase08_install_may_reload_user_systemd_manager: YES",
            f"persistent_install_success_confirmed: {'YES' if install_state == 'PASS' and install_exit_code == 0 else 'NO_OR_UNCONFIRMED'}",
            "",
            "RESULTADO_GLOBAL: " + ("PASS" if overall else "REVIEW_REQUIRED"),
            "",
            "INTERPRETAÇÃO",
            "- O gate repete status/dry-run imediatamente antes da instalação, consulta show-environment do systemd --user e exige o plano 1 CREATE, 13 KEEP, 1 UPDATE e 0 REMOVE.",
            "- sync --install é chamado no máximo uma vez; a transação identity-v3 valida os objetos por identidade e executa daemon-reload/validação de unidades.",
            "- Em caso de falha, a fase 08 pode compensar a própria transação; este coletor não chama rollback nem recovery.",
            "- Unidades já carregadas antes da sincronização podem manter propriedades antigas; os avisos são contados, não identificados. Reinicie os aplicativos afetados para aplicar a política às novas instâncias.",
            "- PASS confirma o estado dos drop-ins e do journal; não afirma que processos em execução foram movidos retroativamente.",
            "- O plano incremental instala o prefixo de scope Ghostty comprovado; a pós-auditoria não infere cobertura do Firefox, que não teve match na fotografia anterior.",
            "",
        ]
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
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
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


def collect() -> tuple[str, str]:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home) or "\r" in str(home):
        raise RuntimeError("unsafe home context")

    base = load_preflight_module()
    env = installation_environment(home, base)
    runtime_state = runtime_directory_state(env)
    manager_connection_state = user_manager_connection_state(env)
    terminal = terminal_state()

    catalogue_state, module, catalogue = base.load_catalogue()
    mapping_state = "NOT_RUN"
    catalogue_contract_state = "NOT_RUN"
    desired: dict[str, str] = {}
    app_count = 0
    scope_rule_count = 0
    pending_count = -1
    if catalogue_state == "PASS" and module is not None and catalogue is not None:
        try:
            mapping_state, desired = base.validate_scope_mapping(module, catalogue)
            app_count = len(catalogue.get("applications", []))
            scope_rule_count = sum(
                len(app.get("scope_units", [])) for app in catalogue.get("applications", [])
            )
            pending_count = len(module.identify_pending(catalogue))
            catalogue_contract_state = (
                "PASS"
                if app_count == EXPECTED_APPLICATION_COUNT
                and scope_rule_count == EXPECTED_SCOPE_RULE_COUNT
                and len(desired) == EXPECTED_DROPIN_COUNT
                and pending_count == 0
                else "REVIEW_REQUIRED"
            )
        except Exception:
            mapping_state = "FAIL"
            catalogue_contract_state = "FAIL"

    pre_status_state = "NOT_RUN"
    pre_identity_state = "NOT_CONFIRMED"
    dry_run_state = "NOT_RUN"
    plan_state = "NOT_RUN"
    pre_snapshot_state = "NOT_RUN"
    action_counts = {"CREATE": 0, "KEEP": 0, "UPDATE": 0, "REMOVE": 0}
    paths: set[Path] = set()

    if catalogue_state == "PASS" and mapping_state == "PASS" and module is not None:
        try:
            paths = base.snapshot_targets(module, desired)
            before_state, before = base.capture_snapshot(paths)
        except Exception:
            before_state, before = "INCOMPLETE", {}
        if before_state == "PASS":
            status_result = run_command(phase_command_argv("status"), env=env)
            dry_run_result = run_command(phase_command_argv("dry-run"), env=env)
            pre_status_state = command_state(status_result)
            dry_run_state = command_state(dry_run_result)
            if pre_status_state == "PASS":
                pre_identity_state = base.identity_journal_state(status_result.output)
            action_counts = base.parse_action_counts(dry_run_result.output)
            if dry_run_state == "PASS":
                plan_state = base.plan_contract_state(action_counts)
            after_state, after = base.capture_snapshot(paths)
            if after_state == "PASS":
                pre_snapshot_state = "PASS" if before == after else "CHANGED"
            else:
                pre_snapshot_state = after_state
        else:
            pre_snapshot_state = before_state

    gate = install_gate_state(
        catalogue_state=catalogue_state,
        catalogue_contract_state=catalogue_contract_state,
        mapping_state=mapping_state,
        pending_application_count=pending_count,
        identity_state=pre_identity_state,
        status_state=pre_status_state,
        dry_run_state=dry_run_state,
        plan_state=plan_state,
        snapshot_state=pre_snapshot_state,
        runtime_state=runtime_state,
        manager_connection_state=manager_connection_state,
        terminal=terminal,
    )

    install_attempted = False
    install_result = CommandResult(None)
    install_state = "NOT_RUN"
    reload_state = "NOT_ATTEMPTED"
    restart_warnings = 0
    post_status_state = "NOT_RUN"
    post_identity_state = "NOT_CONFIRMED"
    registered_count: int | None = None
    post_counts = {"EXACT": 0, "AUSENTE": 0, "ALTERADO": 0}
    post_snapshot_state = "NOT_RUN"
    terminal_output = ""

    if gate == "READY":
        install_attempted = True
        install_result = run_command(phase_command_argv("install"), env=env)
        install_state = command_state(install_result)
        terminal_output = install_result.output
        restart_warnings = restart_advisory_count(install_result.output)
        if install_state == "PASS" and install_result.returncode == 0:
            reload_state = "SUCCESS_CONFIRMED"
        else:
            reload_state = "NOT_CONFIRMED"

        status_after = run_command(phase_command_argv("status"), env=env)
        post_status_state = command_state(status_after)
        if post_status_state == "PASS":
            post_identity_state = base.identity_journal_state(status_after.output)
            registered_count = manifest_dropin_count(status_after.output)
            post_counts = parse_status_counts(status_after.output)
        if paths:
            post_snapshot_state, _post_snapshot = base.capture_snapshot(paths)

    report = render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        catalogue_state=catalogue_state,
        catalogue_contract_state=catalogue_contract_state,
        mapping_state=mapping_state,
        app_count=app_count,
        scope_rule_count=scope_rule_count,
        desired_dropin_count=len(desired),
        pending_application_count=pending_count,
        runtime_state=runtime_state,
        manager_connection_state=manager_connection_state,
        terminal=terminal,
        pre_status_state=pre_status_state,
        pre_identity_state=pre_identity_state,
        dry_run_state=dry_run_state,
        action_counts=action_counts,
        plan_state=plan_state,
        pre_snapshot_state=pre_snapshot_state,
        install_attempted=install_attempted,
        install_state=install_state,
        install_exit_code=install_result.returncode,
        reload_state=reload_state,
        restart_warnings=restart_warnings,
        post_status_state=post_status_state,
        post_identity_state=post_identity_state,
        registered_count=registered_count,
        post_counts=post_counts,
        post_snapshot_state=post_snapshot_state,
    )
    return report, terminal_output


def main() -> int:
    try:
        report, terminal_output = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: instalação/preflight não concluído ({type(exc).__name__}).", file=sys.stderr)
        return 1
    if terminal_output:
        sys.stdout.write(terminal_output)
        sys.stdout.flush()
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
