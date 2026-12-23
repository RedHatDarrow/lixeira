#!/usr/bin/env python3
"""Sanitized, read-only diagnosis after a failed phase-08 legacy migration."""
from __future__ import annotations

import argparse
import importlib.util
import os
import pwd
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
TOOLS_INFO = PROJECT_ROOT / "tools" / "info"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "017_fase08_migracao_identity"
PHASE08_PATH = SRC / "08_app_policy.py"
BASE_COLLECTOR_PATH = TOOLS_INFO / "010_auditar_fase08_readonly.py"
TIMEOUT_SECONDS = 120


def load_module(path: Path, name: str):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("PROJECT_COMPONENT_UNAVAILABLE")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("PROJECT_COMPONENT_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


if SRC.is_symlink() or not SRC.is_dir():
    raise RuntimeError("PROJECT_SOURCE_UNAVAILABLE")
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
PHASE = load_module(PHASE08_PATH, "phase08_migration_failure_probe")
BASE = load_module(BASE_COLLECTOR_PATH, "phase08_migration_failure_base")

LEGACY_MANIFEST_REQUIRED = {
    "format", "catalog_sha256", "dropin_basename", "default_group", "files"
}
LEGACY_MANIFEST_OPTIONAL = {"legacy_removed"}


def classify_manifest_shape(manifest: Any) -> str:
    """Return a fixed schema classification; never return field names or values."""
    if not isinstance(manifest, dict):
        return "INVALID"
    keys = set(manifest)
    if manifest.get("transaction_kind") == PHASE.IDENTITY_TRANSACTION_KIND:
        return "IDENTITY_V3"
    if not LEGACY_MANIFEST_REQUIRED.issubset(keys):
        return "MISSING_REQUIRED_FIELDS"
    if keys - (LEGACY_MANIFEST_REQUIRED | LEGACY_MANIFEST_OPTIONAL):
        return "UNKNOWN_FIELDS"
    if manifest.get("transaction_kind") is not None:
        return "UNEXPECTED_TRANSACTION_KIND"
    return "EXACT_LEGACY_SCHEMA"


def classify_migration_exception(exc: BaseException) -> str:
    """Map implementation exceptions to stable codes without preserving messages."""
    message = str(exc)
    known = (
        ("Private legacy state metadata or content differs", "PRIVATE_STATE_IDENTITY_MISMATCH"),
        ("Managed drop-in changed during legacy migration preflight", "MANAGED_DROPIN_MISMATCH"),
        ("Cannot capture private legacy state identity safely", "PRIVATE_STATE_CAPTURE_FAILED"),
        ("Both legacy manifest and transaction must exist", "LEGACY_STATE_FILE_MISSING"),
        ("Unknown legacy app-policy transaction format", "LEGACY_TRANSACTION_SCHEMA_MISMATCH"),
        ("Legacy migration plan differs", "MIGRATION_PLAN_CONTRACT_MISMATCH"),
        ("A previous identity mutation is incomplete", "IDENTITY_JOURNAL_INCOMPLETE"),
        ("Committed generation backup cleanup is pending", "IDENTITY_CLEANUP_PENDING"),
        ("Target identity differs from expected_before", "IDENTITY_TARGET_CHANGED"),
        ("Identity journal", "IDENTITY_JOURNAL_CONFLICT"),
        ("Legacy state is not an exact no-op", "LEGACY_STATE_NOT_EXACT"),
    )
    for needle, code in known:
        if needle in message:
            return code
    if isinstance(exc, PermissionError):
        return "ACCESS_DENIED"
    if isinstance(exc, FileNotFoundError):
        return "REQUIRED_OBJECT_MISSING"
    if isinstance(exc, PHASE.PolicyError):
        return "POLICY_PREFLIGHT_REJECTED"
    if isinstance(exc, PHASE.ConflictError):
        return "IDENTITY_TRANSACTION_CONFLICT"
    if type(exc).__name__ == "TransactionError":
        return "IDENTITY_TRANSACTION_ERROR"
    return "UNCLASSIFIED_EXCEPTION"


def verify_migration_plan(
    plan: list[tuple[Path, str]], desired: dict[str, str], systemd_dir: Path, state_dir: Path
) -> str:
    expected: dict[str, str] = {
        str((systemd_dir / relative).expanduser().absolute()): "KEEP"
        for relative in desired
    }
    expected[str((state_dir / PHASE.MANIFEST_NAME).expanduser().absolute())] = "UPDATE"
    expected[str((state_dir / PHASE.TRANSACTION_NAME).expanduser().absolute())] = "REMOVE"
    actual = {str(path): operation for path, operation in plan}
    return "PASS" if actual == expected and len(plan) == len(expected) else "CONTRACT_MISMATCH"

def classify_current_preflight(
    checks: dict[str, str],
    *,
    status_state: str,
    dry_run_state: str,
    snapshot_state: str,
) -> str:
    """Classify only a fully verified exact legacy state as review-ready."""
    if checks.get("manifest_schema") == "IDENTITY_V3":
        return "IDENTITY_V3_PRESENT_NOT_A_LEGACY_MIGRATION_CANDIDATE"

    required_pass = (
        checks.get("state_ancestry") == "PASS"
        and checks.get("private_state") == "PASS"
        and checks.get("catalogue") == "PASS"
        and checks.get("manifest_schema") == "EXACT_LEGACY_SCHEMA"
        and checks.get("legacy_state_exactness") == "PASS"
        and checks.get("private_identity_capture") == "PASS"
        and checks.get("identity_dry_run_plan") == "PASS"
    )
    private_metadata_exact = (
        checks.get("private_manifest_metadata") == "PASS"
        and checks.get("legacy_journal_metadata") == "PASS"
        and checks.get("identity_journal_metadata") == "ABSENT"
    )
    readonly_checks_pass = (
        status_state == "PASS"
        and dry_run_state == "PASS"
        and snapshot_state == "PASS"
    )
    return (
        "PASS"
        if required_pass and private_metadata_exact and readonly_checks_pass
        else "BLOCKED"
    )


def classify_migration_result(
    migration_exit_code: int | None,
    checks: dict[str, str],
    *,
    current_preflight: str,
    status_state: str,
    dry_run_state: str,
    snapshot_state: str,
) -> str:
    """Classify the attempted migration from its exit code and verified post-state."""
    if migration_exit_code is None:
        return (
            "PASS_CURRENT_STATE_READY_FOR_REVIEW"
            if current_preflight == "PASS" and status_state == "PASS"
            and dry_run_state == "PASS" and snapshot_state == "PASS"
            else "REVIEW_REQUIRED"
        )
    schema = checks.get("manifest_schema")
    journal_state = checks.get("identity_journal_state")
    readonly_pass = status_state == "PASS" and dry_run_state == "PASS" and snapshot_state == "PASS"
    if schema == "IDENTITY_V3":
        if journal_state in {"PREPARED", "ROLLBACK_FAILED"}:
            return "IDENTITY_V3_TRANSACTION_PENDING_MANUAL_REVIEW"
        if journal_state == "COMMITTED" and readonly_pass:
            return (
                "MIGRATION_COMMITTED_AND_READONLY_VERIFIED"
                if migration_exit_code == 0
                else "IDENTITY_V3_COMMITTED_NONZERO_EXIT_REVIEW"
            )
        return "IDENTITY_V3_STATE_REVIEW_REQUIRED"
    if schema == "EXACT_LEGACY_SCHEMA" and current_preflight == "PASS":
        return (
            "MIGRATION_EXIT_ZERO_BUT_LEGACY_STATE_REMAINS"
            if migration_exit_code == 0
            else "MIGRATION_NOT_COMMITTED_LEGACY_STATE_REMAINS"
        )
    return "REVIEW_REQUIRED"




def inspect_private_files(state_dir: Path, *, uid: int) -> dict[str, str]:
    """Classify the three private state files by lstat metadata only."""
    paths = {
        "manifest": state_dir / PHASE.MANIFEST_NAME,
        "legacy_journal": state_dir / PHASE.TRANSACTION_NAME,
        "identity_journal": state_dir / PHASE.IDENTITY_TRANSACTION_NAME,
    }
    states: dict[str, str] = {}
    for label, path in paths.items():
        if BASE.has_symlink_component(path):
            states[label] = "UNSAFE_SYMLINK"
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            states[label] = "ABSENT"
            continue
        except OSError:
            states[label] = "UNREADABLE"
            continue

        safe = (
            stat.S_ISREG(info.st_mode)
            and info.st_uid == uid
            and info.st_gid == os.getgid()
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_nlink == 1
            and info.st_size <= BASE.MAX_PRIVATE_FILE_BYTES
        )
        states[label] = "PASS" if safe else "UNSAFE_METADATA"
    return states



def run_readonly_cli(mode: str, catalog: Path, state_dir: Path, systemd_dir: Path) -> str:
    if mode not in {"status", "dry-run"}:
        return "NOT_PERMITTED"
    option = "--status" if mode == "status" else "--dry-run"
    argv = [
        sys.executable, str(PHASE08_PATH),
        "--catalog", str(catalog),
        "--state-dir", str(state_dir),
        "sync", option,
        "--systemd-dir", str(systemd_dir),
    ]
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(Path.home()),
        "LC_ALL": "C",
        "LANG": "C",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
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
            timeout=TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return "TIMEOUT"
    except OSError:
        return "PROCESS_START_FAILED"
    return "PASS" if result.returncode == 0 else "NONZERO_EXIT"


def render_report(
    *,
    collected_at: str,
    checks: dict[str, str],
    desired_count: int,
    status_state: str,
    dry_run_state: str,
    snapshot_state: str,
    current_preflight: str,
    historical_failure: str,
    migration_exit_code: int | None = None,
) -> str:
    overall = classify_migration_result(
        migration_exit_code, checks,
        current_preflight=current_preflight,
        status_state=status_state,
        dry_run_state=dry_run_state,
        snapshot_state=snapshot_state,
    )
    allowed_check_keys = {
        "state_ancestry", "private_state", "state_directory_owner", "state_directory_mode",
        "private_manifest_metadata", "legacy_journal_metadata", "identity_journal_metadata",
        "catalogue", "manifest_schema", "legacy_state_exactness", "private_identity_capture",
        "identity_dry_run_plan", "identity_journal_state",
    }
    lines = [
        "DIAGNÓSTICO SANITIZADO — RESULTADO DA TRANSIÇÃO LEGACY→IDENTITY-V3",
        f"Coletado em UTC: {collected_at}",
        "Escopo: resultado da CLI opt-in e verificação somente leitura pós-operação.",
        "",
        "CLASSIFICAÇÕES DO ESTADO ATUAL",
    ]
    for key in sorted(allowed_check_keys):
        value = checks.get(key, "NOT_CHECKED")
        safe_value = value if isinstance(value, str) and re.fullmatch(r"[A-Z0-9_]+", value) else "UNCLASSIFIED"
        lines.append(f"{key}: {safe_value}")
    lines.extend([
        f"managed_dropin_count_expected: {desired_count}",
        f"migration_command_invoked: {'YES' if migration_exit_code is not None else 'NO'}",
        f"migration_command_exit_code: {migration_exit_code if migration_exit_code is not None else 'NOT_RUN'}",
        f"phase08_status: {status_state}",
        f"phase08_dry_run: {dry_run_state}",
        f"readonly_snapshot: {snapshot_state}",
        f"current_migration_preflight: {current_preflight}",
        f"historical_failure_cause: {historical_failure}",
        "",
        "GARANTIAS",
        f"catalogue_or_managed_dropins_changed: {'NO' if migration_exit_code is None else 'NO_BY_MIGRATION_CONTRACT'}",
        f"private_state_or_journal_changed_during_migration: {'NO' if migration_exit_code is None else 'NOT_MEASURED_BY_POSTCHECK'}",
        f"identity_transaction_apply_attempted: {'NO' if migration_exit_code is None else 'NOT_MEASURED_BY_POSTCHECK'}",
        f"migration_confirmation_requested: {'NO' if migration_exit_code is None else 'NOT_MEASURED_BY_POSTCHECK'}",
        "read_only_collector_changed_state: NO",
        "install_or_rollback_attempted: NO",
        "systemd_reload_or_unit_control_attempted: NO",
        "polkit_or_sudo_invoked: NO",
        "raw_command_output_or_exception_messages_written: NO",
        "host_paths_user_ids_pids_or_environment_written: NO",
        "private_file_contents_or_hashes_written: NO",
        "",
        f"RESULTADO_GLOBAL: {overall}",
        "",
        "INTERPRETAÇÃO",
        "- O código de saída é recebido do wrapper; stdout/stderr da CLI não são armazenados no relatório.",
        "- A mensagem da CLI e o código de motivo sanitizado aparecem somente no terminal local.",
        "- MIGRATION_COMMITTED_AND_READONLY_VERIFIED exige manifesto identity-v3, journal COMMITTED, status/dry-run e snapshot PASS.",
        "- Uma transação PREPARED ou ROLLBACK_FAILED exige revisão manual; este coletor não executa recover nem rollback.",
        "- A causa histórica da tentativa 014 continua não reconstruível a partir do relatório 014.",
        "- Nenhuma ação de recuperação é iniciada automaticamente.",
        "",
    ])
    return "\n".join(lines)


def collect(migration_exit_code: int | None = None) -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("REGULAR_USER_REQUIRED")
    if migration_exit_code is not None and (
        type(migration_exit_code) is not int or not 0 <= migration_exit_code <= 255
    ):
        raise RuntimeError("INVALID_MIGRATION_EXIT_CODE")
    try:
        account = pwd.getpwuid(os.getuid())
    except KeyError as exc:
        raise RuntimeError("LOCAL_ACCOUNT_UNAVAILABLE") from exc
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if (
        not home.is_absolute()
        or BASE.has_symlink_component(home)
        or not home.is_dir()
        or home.lstat().st_uid != os.getuid()
    ):
        raise RuntimeError("HOME_UNSAFE")

    catalog = PROJECT_ROOT / "data" / "app-policy.toml"
    systemd_dir = home / ".config" / "systemd" / "user"
    state_dir = home / ".local" / "state" / "hypr-setup" / "app-policy"
    checks = {
        "state_ancestry": BASE.inspect_state_ancestry(state_dir, uid=os.getuid()),
        "private_state": "NOT_CHECKED",
        "state_directory_owner": "NOT_CHECKED",
        "state_directory_mode": "NOT_CHECKED",
        "private_manifest_metadata": "NOT_CHECKED",
        "legacy_journal_metadata": "NOT_CHECKED",
        "identity_journal_metadata": "NOT_CHECKED",
        "catalogue": "NOT_CHECKED",
        "manifest_schema": "NOT_CHECKED",
        "legacy_state_exactness": "NOT_CHECKED",
        "private_identity_capture": "NOT_RUN",
        "identity_dry_run_plan": "NOT_RUN",
        "identity_journal_state": "NOT_RUN",
    }
    private, owner, mode = BASE.inspect_private_state_details(state_dir, uid=os.getuid())
    checks["private_state"] = private
    checks["state_directory_owner"] = owner
    checks["state_directory_mode"] = mode
    file_states = inspect_private_files(state_dir, uid=os.getuid())
    checks["private_manifest_metadata"] = file_states.get("manifest", "UNKNOWN")
    checks["legacy_journal_metadata"] = file_states.get("legacy_journal", "UNKNOWN")
    checks["identity_journal_metadata"] = file_states.get("identity_journal", "UNKNOWN")

    desired: dict[str, str] = {}
    data: dict[str, Any] | None = None
    manifest: dict[str, Any] | None = None
    if catalog.is_symlink() or not catalog.is_file():
        checks["catalogue"] = "UNSAFE_OR_MISSING"
    else:
        try:
            data = PHASE.load_catalog(catalog)
            desired, _unit_groups = PHASE.build_desired(data)
            checks["catalogue"] = "PASS"
        except Exception as exc:
            checks["catalogue"] = classify_migration_exception(exc)

    safe_state_dir = checks["state_ancestry"] == "PASS" and private == "PASS"
    old_transaction: dict[str, Any] | None = None
    if safe_state_dir and checks["catalogue"] == "PASS" and data is not None:
        if file_states.get("manifest") == "PASS":
            try:
                manifest = PHASE.load_manifest(state_dir / PHASE.MANIFEST_NAME)
                checks["manifest_schema"] = classify_manifest_shape(manifest)
            except Exception as exc:
                checks["manifest_schema"] = classify_migration_exception(exc)
        elif file_states.get("manifest") == "ABSENT":
            checks["manifest_schema"] = "ABSENT"
        else:
            checks["manifest_schema"] = "MANIFEST_METADATA_UNSAFE"

        if checks["manifest_schema"] == "IDENTITY_V3":
            checks["legacy_state_exactness"] = "NOT_LEGACY_STATE"
            if file_states.get("legacy_journal") != "ABSENT":
                checks["identity_journal_state"] = "LEGACY_JOURNAL_COEXISTS_OR_UNSAFE"
            elif file_states.get("identity_journal") != "PASS":
                checks["identity_journal_state"] = "IDENTITY_JOURNAL_METADATA_UNSAFE"
            else:
                try:
                    transaction = PHASE._identity_transaction(systemd_dir, state_dir)
                    journal = transaction.status()
                    journal_state = journal.get("state") if isinstance(journal, dict) else None
                    checks["identity_journal_state"] = (
                        journal_state.upper()
                        if journal_state in {"prepared", "committed", "rollback_failed"}
                        else "INVALID_OR_EMPTY"
                    )
                except Exception as exc:
                    checks["identity_journal_state"] = classify_migration_exception(exc)
        elif checks["manifest_schema"] == "EXACT_LEGACY_SCHEMA":
            if file_states.get("legacy_journal") != "PASS":
                checks["legacy_state_exactness"] = "LEGACY_JOURNAL_METADATA_UNSAFE_OR_ABSENT"
            elif file_states.get("identity_journal") != "ABSENT":
                checks["legacy_state_exactness"] = "IDENTITY_JOURNAL_COEXISTS_OR_UNSAFE"
            else:
                try:
                    old_transaction = PHASE._read_legacy_transaction(
                        state_dir / PHASE.TRANSACTION_NAME
                    )
                    if manifest is None or old_transaction is None:
                        checks["legacy_state_exactness"] = "LEGACY_STATE_FILE_MISSING"
                    else:
                        exact = PHASE._legacy_state_is_exact(
                            manifest, old_transaction, catalog, systemd_dir, data, desired
                        )
                        checks["legacy_state_exactness"] = "PASS" if exact else "LEGACY_STATE_NOT_EXACT"
                    if checks["legacy_state_exactness"] == "PASS":
                        try:
                            requests = PHASE._build_legacy_migration_requests(
                                manifest, data, catalog, desired, systemd_dir, state_dir
                            )
                            checks["private_identity_capture"] = "PASS"
                            transaction = PHASE._identity_transaction(systemd_dir, state_dir)
                            plan = transaction.dry_run(requests)
                            checks["identity_dry_run_plan"] = verify_migration_plan(
                                plan, desired, systemd_dir, state_dir
                            )
                        except Exception as exc:
                            code = classify_migration_exception(exc)
                            if checks["private_identity_capture"] == "NOT_RUN":
                                checks["private_identity_capture"] = code
                            else:
                                checks["identity_dry_run_plan"] = code
                except Exception as exc:
                    checks["legacy_state_exactness"] = classify_migration_exception(exc)
        else:
            checks["legacy_state_exactness"] = "MANIFEST_NOT_A_KNOWN_LEGACY_SCHEMA"
    elif checks["state_ancestry"] != "PASS":
        checks["legacy_state_exactness"] = "BLOCKED_UNSAFE_ANCESTRY"
    elif private != "PASS":
        checks["legacy_state_exactness"] = "BLOCKED_PRIVATE_STATE"

    snapshot_paths = {
        "catalogue": catalog,
        "state_directory": state_dir,
        "manifest": state_dir / PHASE.MANIFEST_NAME,
        "legacy_journal": state_dir / PHASE.TRANSACTION_NAME,
        "identity_journal": state_dir / PHASE.IDENTITY_TRANSACTION_NAME,
    }
    snapshot_paths.update({
        f"managed_{index:02d}": systemd_dir / relative
        for index, relative in enumerate(sorted(desired), start=1)
    })
    before = BASE.snapshot_paths(snapshot_paths)
    if safe_state_dir:
        status_state = run_readonly_cli("status", catalog, state_dir, systemd_dir)
        dry_run_state = run_readonly_cli("dry-run", catalog, state_dir, systemd_dir)
    else:
        status_state = "NOT_RUN_UNSAFE_PRIVATE_STATE"
        dry_run_state = "NOT_RUN_UNSAFE_PRIVATE_STATE"
    after = BASE.snapshot_paths(snapshot_paths)
    snapshot_state = "PASS" if before == after else "CHANGED"

    current_preflight = classify_current_preflight(
        checks,
        status_state=status_state,
        dry_run_state=dry_run_state,
        snapshot_state=snapshot_state,
    )
    historical_failure = "NOT_RECONSTRUCTABLE_FROM_REPORT_014"
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        checks=checks,
        desired_count=len(desired),
        status_state=status_state,
        dry_run_state=dry_run_state,
        snapshot_state=snapshot_state,
        current_preflight=current_preflight,
        historical_failure=historical_failure,
        migration_exit_code=migration_exit_code,
    )


def write_report(content: str) -> Path:
    if BASE.has_symlink_component(REPORT_DIR):
        raise OSError("UNSAFE_REPORT_PATH")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = REPORT_DIR.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise OSError("UNSAFE_REPORT_DIRECTORY")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        directory_fd = os.open(REPORT_DIR, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except BaseException:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verifica em modo somente leitura o resultado da transição legacy→identity-v3."
    )
    parser.add_argument(
        "--migration-exit-code",
        type=int,
        choices=range(256),
        help="Código de saída da chamada interativa sync --migrate-legacy.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_argument_parser().parse_args(argv)
    try:
        report = collect(migration_exit_code=args.migration_exit_code)
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: diagnóstico não concluído ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("A coleta posterior executou somente status/dry-run e não tentou recuperação.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
