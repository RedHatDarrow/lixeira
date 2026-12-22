#!/usr/bin/env python3
"""Sanitized, read-only metadata audit for phase-08 private state objects."""
from __future__ import annotations

import importlib.util
import os
import pwd
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True

PROJECT_ROOT = Path(__file__).absolute().parents[2]
BASE_PATH = PROJECT_ROOT / "tools" / "info" / "010_auditar_fase08_readonly.py"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "011_fase08_metadados_privados"
PRIVATE_FILES = {
    "manifest": "manifest.json",
    "identity_journal": "identity-transaction.json",
    "legacy_journal": "last-transaction.json",
}
SAFE_FILE_STATES = {"PASS", "ABSENT"}

BASE_SPEC = importlib.util.spec_from_file_location("phase08_readonly_base", BASE_PATH)
if BASE_SPEC is None or BASE_SPEC.loader is None:
    raise RuntimeError("base collector unavailable")
BASE = importlib.util.module_from_spec(BASE_SPEC)
sys.modules[BASE_SPEC.name] = BASE
BASE_SPEC.loader.exec_module(BASE)


def inspect_private_file(path: Path, *, uid: int) -> str:
    """Inspect metadata only; never open or read the file."""
    if BASE.has_symlink_component(path):
        return "UNSAFE_SYMLINK"
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "ABSENT"
    except OSError:
        return "UNREADABLE"
    if not stat.S_ISREG(info.st_mode):
        return "UNSAFE_TYPE"
    if info.st_uid != uid:
        return "UNSAFE_OWNER"
    if stat.S_IMODE(info.st_mode) != 0o600:
        return "UNSAFE_MODE"
    if info.st_nlink != 1:
        return "UNSAFE_LINK_COUNT"
    if info.st_size > BASE.MAX_PRIVATE_FILE_BYTES:
        return "UNSAFE_SIZE"
    return "PASS"


def inspect_private_files(state_dir: Path, *, uid: int) -> dict[str, str]:
    """Classify each private record even when the parent directory mode is wrong."""
    unknown = {label: "UNKNOWN" for label in PRIVATE_FILES}
    if BASE.has_symlink_component(state_dir):
        return unknown
    try:
        info = state_dir.lstat()
    except FileNotFoundError:
        return {label: "ABSENT" for label in PRIVATE_FILES}
    except OSError:
        return {label: "UNREADABLE" for label in PRIVATE_FILES}
    if not stat.S_ISDIR(info.st_mode):
        return unknown
    return {
        label: inspect_private_file(state_dir / name, uid=uid)
        for label, name in PRIVATE_FILES.items()
    }


def snapshot_state_paths(state_dir: Path) -> tuple:
    paths = {
        "state_directory": state_dir,
        "state_manifest": state_dir / PRIVATE_FILES["manifest"],
        "state_identity_journal": state_dir / PRIVATE_FILES["identity_journal"],
        "state_legacy_journal": state_dir / PRIVATE_FILES["legacy_journal"],
    }
    return BASE.snapshot_paths(paths)


def render_report(
    *,
    collected_at: str,
    compiled: tuple[str, int, int],
    tests_state: str,
    tests_count: int | None,
    private_state: str,
    owner_state: str,
    mode_state: str,
    ancestry_state: str,
    file_states: dict[str, str],
    snapshot_state: str,
) -> str:
    metadata_ok = (
        private_state in {"PASS", "ABSENT"}
        and all(value in SAFE_FILE_STATES for value in file_states.values())
    )
    compile_state, source_count, compile_failures = compiled
    collection_ok = (
        compile_state == "PASS"
        and tests_state == "PASS"
        and tests_count is not None
        and tests_count > 0
        and ancestry_state in {"PASS", "ABSENT"}
        and snapshot_state == "PASS"
    )
    return "\n".join([
        "AUDITORIA SANITIZADA — METADADOS PRIVADOS DA FASE 08",
        f"Coletado em UTC: {collected_at}",
        "Escopo: compilação em memória, unittest, metadados lstat e snapshot antes/depois.",
        "",
        "VALIDAÇÃO DO COLETOR E DO PROJETO",
        f"python_compile: {compile_state}",
        f"python_sources_compiled: {source_count}",
        f"python_compile_failures: {compile_failures}",
        f"unittest_result: {tests_state}",
        f"unittest_count: {tests_count if tests_count is not None else 'UNAVAILABLE'}",
        f"python_runtime: {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "",
        "DIRETÓRIO PRIVADO",
        f"phase08_state_directory: {private_state}",
        f"phase08_state_directory_owner: {owner_state}",
        f"phase08_state_directory_mode: {mode_state}",
        f"phase08_state_ancestry: {ancestry_state}",
        "",
        "METADADOS DOS ARQUIVOS PRIVADOS",
        f"phase08_manifest_metadata: {file_states['manifest']}",
        f"phase08_identity_journal_metadata: {file_states['identity_journal']}",
        f"phase08_legacy_journal_metadata: {file_states['legacy_journal']}",
        "",
        "SNAPSHOT ANTES/DEPOIS",
        f"phase08_private_metadata_paths_unchanged: {snapshot_state}",
        "",
        "GARANTIAS DE ESCOPO",
        "private_file_contents_or_hashes_read: NO",
        "persistent_system_configuration_write_attempted: NO",
        "private_state_owner_or_mode_changed: NO",
        "systemd_daemon_reload_or_unit_start_attempted: NO",
        "phase08_status_or_dry_run_attempted: NO",
        "sync_install_or_rollback_attempted: NO",
        "polkit_or_sudo_invoked: NO",
        "subprocess_shell_used: NO",
        "raw_command_output_written: NO",
        "host_paths_or_user_identifiers_written: NO",
        "",
        "RESULTADO_COLETA: " + ("PASS" if collection_ok else "FAIL"),
        "RESULTADO_METADADOS_PRIVADOS: " + ("PASS" if metadata_ok else "FAIL"),
        "",
        "INTERPRETAÇÃO",
        "- Os estados dos arquivos vêm somente de lstat; nenhum conteúdo foi aberto.",
        "- PASS exige arquivo regular, owner esperado, modo 0600 e link count 1.",
        "- UNKNOWN significa que a estrutura não permitiu classificar o objeto com segurança.",
        "- A coleta não corrige permissões, ownership ou conteúdo e não autoriza instalação.",
        "",
    ])


def write_report(content: str) -> Path:
    if BASE.has_symlink_component(REPORT_DIR):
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
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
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
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    for directory in (BASE.SRC, BASE.TESTS, BASE.TOOLS):
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("project directory missing or unsafe")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if (
        not home.is_absolute()
        or BASE.has_symlink_component(home)
        or not home.is_dir()
        or home.lstat().st_uid != os.getuid()
    ):
        raise RuntimeError("home directory unavailable or unsafe")

    state_dir = home / ".local" / "state" / "hypr-setup" / "app-policy"
    compiled = BASE.compile_python_sources()
    tests = BASE.run_command(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        env=BASE.minimal_environment(home),
        timeout=BASE.TEST_TIMEOUT,
    )
    tests_state = BASE.result_state(tests)
    tests_count = BASE.test_count(tests.output)
    if tests_state == "PASS" and (tests_count is None or tests_count < 1):
        tests_state = "FAIL"

    ancestry_state = BASE.inspect_state_ancestry(state_dir, uid=os.getuid())
    private_state, owner_state, mode_state = BASE.inspect_private_state_details(
        state_dir, uid=os.getuid()
    )
    file_states = inspect_private_files(state_dir, uid=os.getuid())
    before = snapshot_state_paths(state_dir)
    after = snapshot_state_paths(state_dir)
    snapshot_state = "PASS" if before == after else "CHANGED"
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        compiled=compiled,
        tests_state=tests_state,
        tests_count=tests_count,
        private_state=private_state,
        owner_state=owner_state,
        mode_state=mode_state,
        ancestry_state=ancestry_state,
        file_states=file_states,
        snapshot_state=snapshot_state,
    )


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: diagnóstico não concluído ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração do host foi modificada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
