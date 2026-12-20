#!/usr/bin/env python3
"""Run the Python base tests and inspect OOMD paths outside the current UID.

Run as the regular desktop user:
    python3 tools/migration/002_validar_base_python_e_oomd.py

The report destination is relative to this script. This collector runs unit tests,
in-memory syntax compilation, CLI help, and read-only system inspection. It does
not install policies or reload/restart services.
"""
from __future__ import annotations

import os
import pwd
import re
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
REPORT_RELATIVE_PATH = Path("../../log/migration/002_validacao_base_python_e_oomd.txt")
CGROUP_ROOT = Path("/sys/fs/cgroup")
TIMEOUT = 240

ENV = os.environ.copy()
ENV.update({
    "PYTHONDONTWRITEBYTECODE": "1",
    "PYTHONUNBUFFERED": "1",
    "SYSTEMD_PAGER": "cat",
    "SYSTEMD_COLORS": "0",
    "PAGER": "cat",
    "LC_ALL": "C",
})
ENV["PYTHONPATH"] = os.pathsep.join(
    value for value in (str(SRC_DIR), ENV.get("PYTHONPATH", "")) if value
)


def section(lines: list[str], title: str) -> None:
    lines.extend(["", "=" * 78, title, "=" * 78])


def run_command(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = TIMEOUT,
) -> tuple[int | None, str]:
    if not argv:
        return 2, "Comando vazio."
    if shutil.which(str(argv[0])) is None:
        return 127, f"Executável não encontrado: {argv[0]}"
    try:
        result = subprocess.run(
            list(argv),
            cwd=str(cwd) if cwd else None,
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
        return 126, f"Erro de execução: {exc}"


def capture(
    lines: list[str],
    title: str,
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = TIMEOUT,
) -> tuple[int | None, str]:
    code, output = run_command(argv, cwd=cwd, timeout=timeout)
    lines.extend([
        "",
        f"### {title}",
        "$ " + shlex.join([str(item) for item in argv]),
        f"Exit status: {code}",
        output if output else "[sem saída]",
    ])
    return code, output


def compile_python_sources(lines: list[str]) -> None:
    section(lines, "Compilação sintática em memória — sem gerar __pycache__")
    paths = [
        SRC_DIR / "setup.py",
        SRC_DIR / "06_oomd_tuning.py",
        *sorted((SRC_DIR / "setup_core").glob("*.py")),
        *sorted((PROJECT_ROOT / "tests").glob("*.py")),
        *sorted(SCRIPT_DIR.glob("*.py")),
    ]
    failures: list[str] = []
    for path in paths:
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except Exception as exc:
            failures.append(f"{path.relative_to(PROJECT_ROOT)}: {type(exc).__name__}: {exc}")
    lines.append(f"Arquivos verificados: {len(paths)}")
    if failures:
        lines.extend(["FALHAS:", *failures])
    else:
        lines.append("Resultado: todos os arquivos compilaram sem gerar bytecode.")


def collect_external_oomd_users(lines: list[str]) -> None:
    section(lines, "Identificação de caminhos OOMD fora do UID atual")
    code, dump = capture(lines, "oomctl dump", ["oomctl", "--no-pager", "dump"], timeout=60)
    if code != 0:
        lines.append("Não foi possível inspecionar os caminhos OOMD.")
        return
    current_uid = os.getuid()
    uids = sorted({
        int(value)
        for value in re.findall(r"/user\.slice/user-(\d+)\.slice(?:/|$)", dump)
        if int(value) != current_uid
    })
    lines.append(f"UID atual: {current_uid}")
    lines.append(f"UIDs externos citados no oomctl dump: {uids or 'nenhum'}")
    for uid in uids:
        lines.extend(["", f"--- UID {uid} ---"])
        try:
            entry = pwd.getpwuid(uid)
            lines.append(f"passwd: usuário={entry.pw_name} uid={entry.pw_uid} home={entry.pw_dir} shell={entry.pw_shell}")
        except KeyError:
            lines.append("passwd: nenhum usuário local encontrado para este UID")
        except Exception as exc:
            lines.append(f"passwd: erro de consulta: {exc}")

        _unit_code, unit_output = capture(
            lines,
            f"Unidades system carregadas relacionadas ao UID {uid}",
            ["systemctl", "--no-pager", "list-units", "--all", "--type=slice", "--no-legend", "--plain"],
        )
        matching_units = [
            item.split()[0]
            for item in unit_output.splitlines()
            if item.split() and re.search(rf"^user-{uid}\.slice$", item.split()[0])
        ]
        lines.extend(["Unidades correspondentes:", *(matching_units or ["nenhuma user-UID.slice carregada"])])
        for unit in matching_units:
            capture(
                lines,
                f"Propriedades de {unit}",
                [
                    "systemctl", "--no-pager", "show",
                    "-p", "ActiveState", "-p", "SubState", "-p", "ControlGroup",
                    "-p", "ManagedOOMSwap", "-p", "ManagedOOMMemoryPressure", "--", unit,
                ],
            )

        user_dir = CGROUP_ROOT / "user.slice" / f"user-{uid}.slice"
        try:
            resolved_root = CGROUP_ROOT.resolve()
            resolved = user_dir.resolve(strict=True)
            resolved.relative_to(resolved_root)
            lines.append(f"cgroup directory: presente ({resolved})")
        except FileNotFoundError:
            lines.append(f"cgroup directory: ausente ({user_dir})")
        except (OSError, ValueError) as exc:
            lines.append(f"cgroup directory: não foi possível verificar: {exc}")

        monitored_paths = sorted({
            value for value in re.findall(r"^\s*Path:\s*(/user\.slice/user-\d+\.slice[^\s]*)", dump, re.MULTILINE)
            if value.startswith(f"/user.slice/user-{uid}.slice")
        })
        lines.append(f"Cgroups desse UID citados pelo oomctl: {len(monitored_paths)}")
        for cgroup_path in monitored_paths:
            decoded_path = re.sub(r"\\x([0-9A-Fa-f]{2})", lambda match: chr(int(match.group(1), 16)), cgroup_path)
            candidate = CGROUP_ROOT / decoded_path.lstrip("/")
            try:
                resolved_candidate = candidate.resolve(strict=True)
                resolved_candidate.relative_to(CGROUP_ROOT.resolve())
            except FileNotFoundError:
                lines.append(f"AUSENTE: {cgroup_path}")
                continue
            except (OSError, ValueError) as exc:
                lines.append(f"CAMINHO NÃO VALIDADO: {cgroup_path}: {exc}")
                continue
            lines.append(f"PRESENTE: {cgroup_path}")
            for filename in ("memory.current", "memory.low", "memory.swap.current", "cgroup.events"):
                file_path = resolved_candidate / filename
                try:
                    value = file_path.read_text(encoding="utf-8").strip()
                except OSError:
                    continue
                lines.append(f"  {filename}: {value}")

        capture(
            lines,
            f"loginctl user-status {uid}",
            ["loginctl", "--no-pager", "user-status", str(uid)],
            timeout=30,
        )


def inspect_phase06_log_safety(lines: list[str]) -> None:
    section(lines, "Verificação estática de exposição do ambiente")
    phase06 = SRC_DIR / "06_oomd_tuning.py"
    systemd_module = SRC_DIR / "setup_core" / "systemd.py"
    phase_text = phase06.read_text(encoding="utf-8")
    systemd_text = systemd_module.read_text(encoding="utf-8")
    checks = {
        "fase 06 não chama show_environment": "show_environment(" not in phase_text,
        "cliente systemd não expõe show_environment": "def show_environment(" not in systemd_text,
    }
    for label, ok in checks.items():
        lines.append(f"{'OK' if ok else 'FALHA'}: {label}")
    if not all(checks.values()):
        lines.append("Atenção: a validação pode voltar a registrar variáveis do ambiente da sessão.")


def collect_phase06(lines: list[str]) -> None:
    section(lines, "Fase 06 — status e dry-run após a correção de logging")
    phase06 = SRC_DIR / "06_oomd_tuning.py"
    for mode in ("--status", "--dry-run"):
        capture(
            lines,
            f"06_oomd_tuning.py {mode}",
            [sys.executable, str(phase06), mode],
            cwd=SRC_DIR,
            timeout=150,
        )


def resolve_report_path() -> Path:
    log_root = PROJECT_ROOT / "log"
    migration_dir = log_root / "migration"
    if log_root.is_symlink() or migration_dir.is_symlink():
        raise RuntimeError("Recusando escrita: log/ ou log/migration/ é symlink.")
    base = SCRIPT_DIR / REPORT_RELATIVE_PATH
    if base.parent.resolve() != migration_dir.resolve():
        raise RuntimeError("REPORT_RELATIVE_PATH não resolve para setup/log/migration.")
    migration_dir.mkdir(parents=True, exist_ok=True)
    candidate = base
    if candidate.is_symlink():
        raise RuntimeError(f"Destino é symlink: {candidate}")
    if candidate.exists():
        if not candidate.is_file():
            raise RuntimeError(f"Destino não é arquivo regular: {candidate}")
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S_%f")
        candidate = candidate.with_name(f"{candidate.stem}_{stamp}{candidate.suffix}")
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
    lines: list[str] = [
        "# 002 — Validação da base Python e identificação de caminhos OOMD externos",
        f"Data local: {datetime.now().astimezone().isoformat()}",
        f"Projeto: {PROJECT_ROOT}",
        f"Script: {Path(__file__).resolve()}",
        f"UID real/efetivo: {os.getuid()}/{os.geteuid()}",
        f"Python: {sys.executable}",
        f"Versão: {sys.version.replace(os.linesep, ' ')}",
        f"Kernel: {os.uname().release}",
        "",
        "ESCOPO: testes isolados, compilação em memória e consultas somente leitura.",
        "Nenhuma instalação, alteração de política ou daemon-reload será executado.",
        "As fases 06 --status/--dry-run podem atualizar somente seus logs e lock locais.",
    ]
    try:
        section(lines, "CLI help — sem alterar configurações")
        capture(lines, "setup.py --help", [sys.executable, str(SRC_DIR / "setup.py"), "--help"], cwd=SRC_DIR)
        capture(lines, "06_oomd_tuning.py --help", [sys.executable, str(SRC_DIR / "06_oomd_tuning.py"), "--help"], cwd=SRC_DIR)

        compile_python_sources(lines)

        section(lines, "Suíte automatizada")
        capture(
            lines,
            "python -m unittest discover -s tests -v",
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=PROJECT_ROOT,
            timeout=TIMEOUT,
        )

        inspect_phase06_log_safety(lines)
        collect_phase06(lines)
        collect_external_oomd_users(lines)

        lines.extend(["", "=" * 78, "FIM DO RELATÓRIO", "Revise dados locais antes de publicar este arquivo.", ""])
        output = resolve_report_path()
        write_report(output, "\n".join(lines))
        print(f"Relatório salvo em: {output}")
        return 0
    except Exception as exc:
        print(f"Falha ao gerar o relatório: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
