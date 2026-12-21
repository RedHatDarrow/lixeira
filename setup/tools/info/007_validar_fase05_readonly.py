#!/usr/bin/env python3
"""Sanitized read-only host validation for phase 05."""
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

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
TESTS = PROJECT_ROOT / "tests"
TOOLS = PROJECT_ROOT / "tools"
PHASE05 = SRC / "05_memory_sysctl.py"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "005_fase05_validacao_somente_leitura"


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False


def has_symlink_component(path: Path) -> bool:
    current = Path(path.anchor)
    for part in path.parts[1:]:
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
    """Compile Python files in memory without creating bytecode."""
    compiled = failures = 0
    for root in roots:
        if root.is_symlink() or not root.is_dir():
            failures += 1
            continue
        walk_errors: list[None] = []

        def on_walk_error(_error: OSError) -> None:
            walk_errors.append(None)

        for directory, child_dirs, filenames in os.walk(
            root, topdown=True, followlinks=False, onerror=on_walk_error
        ):
            current = Path(directory)
            safe_dirs = []
            for name in child_dirs:
                path = current / name
                try:
                    info = path.lstat()
                except OSError:
                    failures += 1
                    continue
                if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                    safe_dirs.append(name)
                else:
                    failures += 1
            child_dirs[:] = safe_dirs

            for filename in filenames:
                if not filename.endswith(".py"):
                    continue
                path = current / filename
                try:
                    info = path.lstat()
                    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                        failures += 1
                        continue
                    compile(path.read_bytes(), "<project-python-source>", "exec", dont_inherit=True)
                    compiled += 1
                except (OSError, SyntaxError, UnicodeError, ValueError):
                    failures += 1
        failures += len(walk_errors)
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


def classify_command(result: CommandResult) -> tuple[str, str]:
    if result.timed_out:
        return "TIMEOUT", "TIME_LIMIT"
    if result.spawn_error:
        return "ERROR", "PROCESS_START_FAILED"
    if result.returncode == 0:
        return "PASS", "NONE"
    return "FAIL", "NONZERO_EXIT"


def test_count(output: str) -> int | None:
    matches = re.findall(r"Ran\s+(\d+)\s+tests?", output)
    return int(matches[-1]) if matches else None


def render_report(
    *,
    compiled: int,
    compile_failures: int,
    tests: CommandResult,
    status: CommandResult,
    dry_run: CommandResult,
    collected_at: str | None = None,
) -> str:
    compile_state = "PASS" if compiled > 0 and compile_failures == 0 else "FAIL"
    tests_state, tests_reason = classify_command(tests)
    count = test_count(tests.output)
    if tests_state == "PASS" and (count is None or count < 1):
        tests_state, tests_reason = "FAIL", "TEST_COUNT_UNAVAILABLE"
    status_state, status_reason = classify_command(status)
    dry_state, dry_reason = classify_command(dry_run)
    overall_pass = (
        compile_state == "PASS"
        and tests_state == "PASS"
        and status_state == "PASS"
        and dry_state == "PASS"
    )

    lines = [
        "VALIDAÇÃO SANITIZADA — FASE 05 / SYSCTL + UDEV",
        f"Coletado em UTC: {collected_at or datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "Modo: compilação em memória, suíte completa, --status e --dry-run.",
        "",
        "PRIVACIDADE",
        "- Nome, UID/GID, hostname, HOME, caminhos pessoais, ambiente e credenciais não são registrados.",
        "- stdout/stderr completos são descartados; somente estados, códigos e contagens permanecem.",
        "- Testes e modos somente leitura podem criar logs/locks privados e arquivos temporários.",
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
        "VALIDAÇÃO REAL DA FASE 05",
        f"phase05_status: {status_state}",
        f"phase05_status_exit_code: {status.returncode if status.returncode is not None else 'UNAVAILABLE'}",
        f"phase05_status_reason: {status_reason}",
        f"phase05_dry_run: {dry_state}",
        f"phase05_dry_run_exit_code: {dry_run.returncode if dry_run.returncode is not None else 'UNAVAILABLE'}",
        f"phase05_dry_run_reason: {dry_reason}",
        "",
        "GARANTIAS DE ESCOPO",
        "persistent_system_configuration_write_attempted: NO",
        "runtime_sysctl_write_attempted: NO",
        "udev_event_trigger_attempted: NO",
        "udev_reload_attempted: NO",
        "active_zram_control_attempted: NO",
        "pkexec_invoked: NO",
        "install_or_rollback_attempted: NO",
        "systemd_reload_restart_or_reboot_attempted: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if overall_pass else "FAIL"),
        "",
        "INTERPRETAÇÃO",
        "- PASS exige compilação, suíte completa e ambos os modos somente leitura aprovados.",
        "- --status exige os dois arquivos aprovados presentes e íntegros; ausência ou divergência é FAIL.",
        "- --dry-run valida o plano sem instalar arquivos nem chamar o helper privilegiado.",
        "- FAIL exige revisão; este coletor não corrige o estado do host.",
        "",
    ]
    return "\n".join(lines)


def write_report(content: str) -> Path:
    if has_symlink_component(REPORT_DIR):
        raise OSError("unsafe report path")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = REPORT_DIR.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise OSError("unsafe report directory")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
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
        raise RuntimeError("regular user required")
    for directory in (SRC, TESTS, TOOLS):
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("project directory is missing or unsafe")
    if PHASE05.is_symlink() or not PHASE05.is_file():
        raise RuntimeError("phase 05 source is unavailable")

    try:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError as exc:
        raise RuntimeError("local account is unavailable") from exc
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("home directory is unavailable")

    env = minimal_environment(home)
    compiled, compile_failures = compile_sources((SRC, TESTS, TOOLS))
    tests = run_command(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        env=env,
        timeout=300,
    )
    status = run_command(
        [sys.executable, str(PHASE05), "--status"],
        env=env,
        timeout=240,
    )
    dry_run = run_command(
        [sys.executable, str(PHASE05), "--dry-run"],
        env=env,
        timeout=240,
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
    except Exception as exc:
        print(f"ERRO: coleta não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração persistente ou estado ativo do zram foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
