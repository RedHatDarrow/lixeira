#!/usr/bin/env python3
"""Validate the new setup.py runner against the current CachyOS session.

Run as the regular desktop user:
    python3 tools/migration/003_validar_runner_setup.py

This collector runs only setup.py --status and --dry-run. The central runner
does not support --auto-install and requires an interactive terminal for
--install. The runner may update diagnostic logs, a lock file, and private
state-directory metadata. No setup step is installed and no systemd policy is
changed.
"""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
SRC_DIR = PROJECT_ROOT / "src"
REPORT_RELATIVE_PATH = Path("../../log/migration/003_runner_setup_real.txt")
TIMEOUT = 180

ENV = os.environ.copy()
ENV.update({
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONUNBUFFERED": "1",
    "SYSTEMD_PAGER": "cat",
    "SYSTEMD_COLORS": "0",
    "PAGER": "cat",
    "LC_ALL": "C",
})


def run_command(argv: Sequence[str], *, timeout: int = TIMEOUT) -> tuple[int | None, str]:
    if not argv:
        return 2, "Comando vazio."
    if shutil.which(str(argv[0])) is None:
        return 127, f"Executável não encontrado: {argv[0]}"
    try:
        result = subprocess.run(
            list(argv),
            cwd=SRC_DIR,
            env=ENV,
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
        return result.returncode, (result.stdout or "").rstrip()
    except subprocess.TimeoutExpired as exc:
        raw = exc.stdout or ""
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="replace")
        return 124, str(raw) + f"\n[timeout após {timeout}s]"
    except OSError as exc:
        return 126, f"Erro ao executar comando: {exc}"


def capture(lines: list[str], title: str, argv: Sequence[str]) -> int | None:
    code, output = run_command(argv)
    lines.extend([
        "",
        f"### {title}",
        "$ " + shlex.join([str(item) for item in argv]),
        f"Exit status: {code}",
        output if output else "[sem saída]",
    ])
    return code


def resolve_report_path() -> Path:
    log_root = PROJECT_ROOT / "log"
    migration_dir = log_root / "migration"
    if log_root.is_symlink() or migration_dir.is_symlink():
        raise RuntimeError("Recusando escrita: log/ ou log/migration/ é symlink.")
    base = SCRIPT_DIR / REPORT_RELATIVE_PATH
    if base.parent.resolve() != migration_dir.resolve():
        raise RuntimeError("REPORT_RELATIVE_PATH não resolve para setup/log/migration.")
    migration_dir.mkdir(parents=True, exist_ok=True)
    if base.is_symlink():
        raise RuntimeError(f"Destino é symlink: {base}")
    if not base.exists():
        return base
    if not base.is_file():
        raise RuntimeError(f"Destino não é arquivo regular: {base}")
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S_%f")
    candidate = base.with_name(f"{base.stem}_{stamp}{base.suffix}")
    sequence = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = base.with_name(f"{base.stem}_{stamp}_{sequence}{base.suffix}")
        sequence += 1
    return candidate


def write_report(path: Path, content: str) -> None:
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def main() -> int:
    lines = [
        "# 003 — Validação do runner Python no CachyOS",
        f"Data local: {datetime.now().astimezone().isoformat()}",
        f"Projeto: {PROJECT_ROOT}",
        f"Script: {Path(__file__).resolve()}",
        f"UID real/efetivo: {os.getuid()}/{os.geteuid()}",
        f"Python: {sys.executable}",
        f"Versão: {sys.version.replace(os.linesep, ' ')}",
        f"Kernel: {os.uname().release}",
        "",
        "ESCOPO: executar setup.py --status e setup.py --dry-run.",
        "Nenhum modo de instalação é chamado por este coletor.",
        "O runner exige chamada manual de --install em terminal interativo e rejeita --auto-install.",
        "A fase 06 está registrada; sua instalação depende da chamada manual do runner.",
        "O runner pode atualizar logs, lock e metadados privados em ~/.local/state/hypr-setup/.",
        "Nenhuma configuração de sistema ou drop-in deve ser alterado.",
    ]
    try:
        if os.geteuid() == 0:
            raise RuntimeError("Execute como usuário normal, sem sudo.")
        if not (SRC_DIR / "setup.py").is_file():
            raise RuntimeError(f"Runner não encontrado: {SRC_DIR / 'setup.py'}")

        lines.extend([
            "",
            "==============================================================================",
            "Runner — status",
            "==============================================================================",
        ])
        status_code = capture(
            lines,
            "setup.py --status",
            [sys.executable, str(SRC_DIR / "setup.py"), "--status"],
        )

        lines.extend([
            "",
            "==============================================================================",
            "Runner — dry-run",
            "==============================================================================",
        ])
        dry_run_code = capture(
            lines,
            "setup.py --dry-run",
            [sys.executable, str(SRC_DIR / "setup.py"), "--dry-run"],
        )

        lines.extend([
            "",
            "==============================================================================",
            "Resumo",
            "==============================================================================",
            f"setup.py --status: exit {status_code}",
            f"setup.py --dry-run: exit {dry_run_code}",
            "Nenhum modo de instalação foi chamado.",
            "",
            "FIM DO RELATÓRIO",
            "Revise dados locais antes de publicar este arquivo.",
            "",
        ])
        output = resolve_report_path()
        write_report(output, "\n".join(lines))
        print(f"Relatório salvo em: {output}")
        return 0 if status_code == 0 and dry_run_code == 0 else 2
    except Exception as exc:
        print(f"Falha ao gerar relatório: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
