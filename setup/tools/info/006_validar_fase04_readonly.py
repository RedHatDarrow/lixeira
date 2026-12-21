#!/usr/bin/env python3
"""Sanitized read-only validation of phase 04 on the CachyOS host."""
from __future__ import annotations

import os
import pwd
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC = PROJECT_ROOT / "src"
TESTS = PROJECT_ROOT / "tests"
TOOLS = PROJECT_ROOT / "tools"
PHASE04 = SRC / "04_zram_memory_tuning.py"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "004_fase04_validacao_somente_leitura"
TIMEOUT_TESTS = 240
TIMEOUT_PHASE = 150
NOT_INSTALLED_TEXT = "the approved persistent zram configuration is not installed"


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str
    timed_out: bool = False
    spawn_error: bool = False


def _lstat(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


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


def compile_sources(roots: tuple[Path, ...]) -> tuple[int, int]:
    """Compile source bytes in memory; never create __pycache__ or .pyc files."""
    compiled = 0
    failures = 0
    for root in roots:
        if not root.is_dir() or root.is_symlink():
            failures += 1
            continue
        for directory, child_dirs, filenames in os.walk(root, topdown=True, followlinks=False):
            current = Path(directory)
            kept_dirs = []
            for name in child_dirs:
                path = current / name
                try:
                    info = path.lstat()
                except OSError:
                    failures += 1
                    continue
                if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                    kept_dirs.append(name)
                else:
                    failures += 1
            child_dirs[:] = kept_dirs
            for filename in filenames:
                if not filename.endswith(".py"):
                    continue
                path = current / filename
                try:
                    info = path.lstat()
                    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                        failures += 1
                        continue
                    source = path.read_bytes()
                    compile(source, "<project-python-source>", "exec", dont_inherit=True)
                    compiled += 1
                except (OSError, SyntaxError, UnicodeError, ValueError):
                    failures += 1
    return compiled, failures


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


def run_command(argv: list[str], *, cwd: Path, env: dict[str, str],
                timeout: int) -> CommandResult:
    try:
        result = subprocess.run(
            argv,
            cwd=cwd,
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
        return CommandResult(None, "", timed_out=True)
    except OSError:
        return CommandResult(None, "", spawn_error=True)
    return CommandResult(result.returncode, result.stdout)


def test_count(output: str) -> int | None:
    matches = re.findall(r"Ran\s+(\d+)\s+tests?", output)
    return int(matches[-1]) if matches else None


def classify_status(result: CommandResult) -> tuple[str, str]:
    if result.timed_out:
        return "TIMEOUT", "TIME_LIMIT"
    if result.spawn_error:
        return "ERROR", "PROCESS_START_FAILED"
    if result.returncode == 0:
        return "PASS", "NONE"
    if NOT_INSTALLED_TEXT in result.output.casefold():
        return "NOT_INSTALLED", "CONFIG_ABSENT"
    return "FAIL", "UNCLASSIFIED_READ_ONLY_CHECK_FAILURE"


def classify_command(result: CommandResult) -> tuple[str, str]:
    if result.timed_out:
        return "TIMEOUT", "TIME_LIMIT"
    if result.spawn_error:
        return "ERROR", "PROCESS_START_FAILED"
    if result.returncode == 0:
        return "PASS", "NONE"
    return "FAIL", "NONZERO_EXIT"


def render_report(*, compiled: int, compile_failures: int,
                  tests: CommandResult, status: CommandResult,
                  dry_run: CommandResult, collected_at: str | None = None) -> str:
    compile_state = "PASS" if compiled > 0 and compile_failures == 0 else "FAIL"
    tests_state, tests_reason = classify_command(tests)
    status_state, status_reason = classify_status(status)
    dry_state, dry_reason = classify_command(dry_run)
    count = test_count(tests.output)
    overall_pass = (
        compile_state == "PASS"
        and tests_state == "PASS"
        and status_state in {"PASS", "NOT_INSTALLED"}
        and dry_state == "PASS"
    )
    if not overall_pass:
        overall = "FAIL"
    elif status_state == "NOT_INSTALLED":
        overall = "PASS_CONFIG_ABSENT"
    else:
        overall = "PASS"

    lines = [
        "VALIDAÇÃO SANITIZADA — FASE 04 / ZRAM",
        f"Coletado em UTC: {collected_at or datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "Modo: compilação em memória, testes automatizados, --status e --dry-run.",
        "",
        "PRIVACIDADE E LIMITES",
        "- Não registra nome, UID/GID, hostname, HOME, caminhos pessoais ou variáveis de ambiente.",
        "- Não registra conteúdo de arquivos, linhas de comando de processos ou estatísticas detalhadas do dispositivo.",
        "- Os textos completos de stdout/stderr são descartados; somente estados, códigos e contagens sanitizadas permanecem.",
        "- Os modos --status e --dry-run podem criar logs/locks locais e diretórios temporários de teste; não alteram configuração persistente do sistema.",
        "",
        "VALIDAÇÃO DE CÓDIGO",
        f"python_sources_compiled_in_memory: {compiled}",
        f"compile_failures: {compile_failures}",
        f"compile_result: {compile_state}",
        f"unittest_result: {tests_state}",
        f"unittest_count: {count if count is not None else 'UNAVAILABLE'}",
        f"unittest_exit_code: {tests.returncode if tests.returncode is not None else 'UNAVAILABLE'}",
        f"unittest_reason: {tests_reason}",
        "",
        "VALIDAÇÃO REAL DA FASE 04",
        f"phase04_status: {status_state}",
        f"phase04_status_exit_code: {status.returncode if status.returncode is not None else 'UNAVAILABLE'}",
        f"phase04_status_reason: {status_reason}",
        f"phase04_dry_run: {dry_state}",
        f"phase04_dry_run_exit_code: {dry_run.returncode if dry_run.returncode is not None else 'UNAVAILABLE'}",
        f"phase04_dry_run_reason: {dry_reason}",
        "",
        "GARANTIAS DE ESCOPO",
        "system_configuration_write_attempted: NO",
        "zram_runtime_control_attempted: NO",
        "pkexec_invoked: NO",
        "daemon_reload_or_restart_attempted: NO",
        "install_or_rollback_attempted: NO",
        "",
        "RESULTADO_GLOBAL: " + overall,
        "",
        "INTERPRETAÇÃO",
        "- PASS confirma compilação, suíte completa e ambos os modos somente leitura no estado observado.",
        "- PASS_CONFIG_ABSENT significa que o --status identificou ausência do drop-in aprovado; o dry-run ainda passou.",
        "- NOT_INSTALLED não autoriza instalação automática; é apenas o estado observado.",
        "- FAIL exige revisar a causa localmente antes de qualquer instalação ou migração seguinte.",
        "- Nenhuma ação de instalação, rollback, reinício ou alteração do zram ativo faz parte deste coletor.",
        "",
    ]
    return "\n".join(lines)


def choose_report_path() -> Path:
    if has_symlink_component(REPORT_DIR):
        raise OSError("diretório de relatório inseguro")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    candidate = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    suffix = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}_{suffix}.txt"
        suffix += 1
    return candidate


def write_report(content: str) -> Path:
    path = choose_report_path()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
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


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("execute como usuário normal, sem sudo")
    if not PHASE04.is_file() or PHASE04.is_symlink():
        raise RuntimeError("fase 04 Python indisponível")

    try:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError as exc:
        raise RuntimeError("não foi possível resolver o diretório pessoal") from exc
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("diretório pessoal indisponível")

    env = minimal_environment(home)
    compiled, compile_failures = compile_sources((SRC, TESTS, TOOLS))
    tests = run_command(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=PROJECT_ROOT, env=env, timeout=TIMEOUT_TESTS,
    )
    status = run_command(
        [sys.executable, str(PHASE04), "--status"],
        cwd=PROJECT_ROOT, env=env, timeout=TIMEOUT_PHASE,
    )
    dry_run = run_command(
        [sys.executable, str(PHASE04), "--dry-run"],
        cwd=PROJECT_ROOT, env=env, timeout=TIMEOUT_PHASE,
    )
    return render_report(
        compiled=compiled,
        compile_failures=compile_failures,
        tests=tests,
        status=status,
        dry_run=dry_run,
    )


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except (OSError, RuntimeError) as exc:
        print(f"ERRO: coleta não concluída: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração persistente ou estado do zram ativo foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
