#!/usr/bin/env python3
"""Read-only CachyOS collector for the Python installer / OOMD phase 06 validation.

Run as the regular desktop user:
    python3 tools/migration/001_coletar_estado_cachyos_fase06.py

The report path is relative to this script, not to the current working directory.
The collector does not install, repair, reload, restart, or modify system policy.
The phase-06 --status/--dry-run commands may update only their normal diagnostic
logs and lock metadata under ~/.local/state/hypr-setup.
"""
from __future__ import annotations

import json
import os
import platform
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parents[1]
SRC_DIR = PROJECT_ROOT / "src"
LOG_RELATIVE_PATH = Path("../../log/migration/001_estado_cachyos_fase06.txt")
PHASE06_SCRIPT = SRC_DIR / "06_oomd_tuning.py"
CGROUP_ROOT = Path("/sys/fs/cgroup")
MAX_COMMAND_OUTPUT = 60_000
COMMAND_TIMEOUT = 30

ENV = os.environ.copy()
ENV.update({
    "SYSTEMD_PAGER": "cat",
    "SYSTEMD_COLORS": "0",
    "SYSTEMD_EDITOR": "true",
    "PAGER": "cat",
    "LC_ALL": "C",
})


def section(lines: list[str], title: str) -> None:
    lines.extend(["", "=" * 78, title, "=" * 78])


def decode_output(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def run_command(
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = COMMAND_TIMEOUT,
) -> tuple[int | None, str]:
    if not argv:
        return 2, "Comando vazio."
    if shutil.which(str(argv[0])) is None:
        return 127, f"Executável não encontrado no PATH: {argv[0]}"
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
        output = result.stdout or ""
        if len(output) > MAX_COMMAND_OUTPUT:
            output = output[:MAX_COMMAND_OUTPUT] + "\n[saída truncada pelo coletor]\n"
        return result.returncode, output.rstrip()
    except subprocess.TimeoutExpired as exc:
        output = decode_output(exc.stdout)
        return 124, (output + "\n[timeout após %d segundos]" % timeout).strip()
    except OSError as exc:
        return 126, f"Falha ao executar o comando: {exc}"


def capture(
    lines: list[str],
    title: str,
    argv: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = COMMAND_TIMEOUT,
) -> tuple[int | None, str]:
    code, output = run_command(argv, cwd=cwd, timeout=timeout)
    lines.extend([
        "",
        f"### {title}",
        "$ " + shlex.join([str(item) for item in argv]),
        f"Exit status: {code if code is not None else 'indisponível'}",
        output if output else "[sem saída]",
    ])
    return code, output


def parse_properties(output: str) -> dict[str, str]:
    properties: dict[str, str] = {}
    for line in output.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            properties[key] = value
    return properties


def show_unit(
    lines: list[str],
    manager: str,
    unit: str,
    properties: Sequence[str],
) -> dict[str, str]:
    argv = ["systemctl"]
    if manager == "user":
        argv.append("--user")
    argv.extend(["--no-pager", "show"])
    for prop in properties:
        argv.extend(["-p", prop])
    argv.extend(["--", unit])
    code, output = capture(lines, f"systemd {manager}: {unit}", argv)
    return parse_properties(output) if code == 0 else {}


def list_units(
    lines: list[str],
    manager: str,
    unit_type: str,
) -> list[str]:
    argv = ["systemctl"]
    if manager == "user":
        argv.append("--user")
    argv.extend([
        "--no-pager", "list-units", "--all",
        f"--type={unit_type}", "--no-legend", "--plain",
    ])
    code, output = capture(lines, f"systemd {manager}: unidades {unit_type}", argv)
    if code != 0:
        return []
    units: list[str] = []
    for line in output.splitlines():
        fields = line.split()
        if fields:
            units.append(fields[0])
    return units


def inspect_project_files(lines: list[str]) -> None:
    section(lines, "Drop-ins gerenciados pela fase 06")
    home = Path.home()
    paths = [
        home / ".config/systemd/user/slice.d/20-desktop-oomd-baseline.conf",
        home / ".config/systemd/user/app.slice.d/30-desktop-oomd-monitor.conf",
        home / ".config/systemd/user/app-.scope.d/10-desktop-oomd-defaults.conf",
    ]
    for path in paths:
        lines.extend(["", f"--- {path} ---"])
        try:
            info = path.lstat()
        except FileNotFoundError:
            lines.append("[AUSENTE]")
            continue
        except OSError as exc:
            lines.append(f"[ERRO AO INSPECIONAR: {exc}]")
            continue
        if stat.S_ISLNK(info.st_mode):
            lines.append("[SYMLINK: conteúdo não lido]")
            continue
        if not stat.S_ISREG(info.st_mode):
            lines.append("[NÃO É ARQUIVO REGULAR: conteúdo não lido]")
            continue
        lines.append(
            f"mode={stat.S_IMODE(info.st_mode):04o} uid={info.st_uid} gid={info.st_gid} "
            f"bytes={info.st_size}"
        )
        try:
            lines.append(path.read_text(encoding="utf-8", errors="replace").rstrip())
        except OSError as exc:
            lines.append(f"[ERRO DE LEITURA: {exc}]")


def inspect_manifest(lines: list[str]) -> None:
    section(lines, "Manifesto local da transação da fase 06")
    path = Path.home() / ".local/state/hypr-setup/transactions/06_oomd_tuning.json"
    lines.append(f"Path: {path}")
    try:
        info = path.lstat()
    except FileNotFoundError:
        lines.append("Estado: ausente")
        return
    except OSError as exc:
        lines.append(f"Erro ao inspecionar: {exc}")
        return
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        lines.append("Estado: tipo de arquivo não aceito; conteúdo não lido")
        return
    lines.append(
        f"mode={stat.S_IMODE(info.st_mode):04o} uid={info.st_uid} gid={info.st_gid} "
        f"bytes={info.st_size}"
    )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        lines.append(f"Manifesto não pôde ser interpretado: {exc}")
        return
    if not isinstance(data, dict):
        lines.append("Manifesto inválido: raiz não é objeto JSON")
        return
    for key in ("schema", "component", "state", "created_at", "updated_at"):
        if key in data:
            lines.append(f"{key}: {data[key]}")
    files = data.get("files", {})
    if isinstance(files, dict):
        lines.append(f"Arquivos registrados: {len(files)}")
        for filename in sorted(files):
            lines.append(f"  - {filename}")
    else:
        lines.append("Campo files: formato inesperado")


def inspect_cgroups(
    lines: list[str],
    unit_contexts: list[tuple[str, str, dict[str, str]]],
) -> None:
    section(lines, "Valores de cgroup v2 associados às unidades consultadas")
    files = (
        "memory.low",
        "memory.current",
        "memory.min",
        "memory.max",
        "memory.events",
        "memory.pressure",
        "cgroup.controllers",
        "cgroup.subtree_control",
    )
    root = CGROUP_ROOT.resolve()
    seen: set[Path] = set()
    for manager, unit, props in unit_contexts:
        control_group = props.get("ControlGroup", "")
        if not control_group.startswith("/") or control_group == "/":
            continue
        relative = Path(control_group.lstrip("/"))
        if ".." in relative.parts:
            lines.append(f"[CAMINHO INVÁLIDO] {manager}:{unit}: {control_group}")
            continue
        candidate = CGROUP_ROOT / relative
        try:
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, ValueError):
            continue
        if resolved in seen or not resolved.is_dir():
            continue
        seen.add(resolved)
        lines.extend(["", f"--- {manager}:{unit} -> {control_group} ---"])
        for filename in files:
            target = resolved / filename
            if not target.exists():
                continue
            try:
                value = target.read_text(encoding="utf-8", errors="replace").strip()
            except OSError as exc:
                value = f"[ERRO DE LEITURA: {exc}]"
            lines.append(f"{filename}: {value}")


def collect_systemd(lines: list[str]) -> list[tuple[str, str, dict[str, str]]]:
    unit_contexts: list[tuple[str, str, dict[str, str]]] = []
    common_properties = (
        "ControlGroup",
        "ManagedOOMSwap",
        "ManagedOOMMemoryPressure",
        "ManagedOOMMemoryPressureLimit",
        "ManagedOOMMemoryPressureDurationUSec",
        "ManagedOOMPreference",
        "MemoryLow",
        "CPUWeight",
        "IOWeight",
    )
    oomd_properties = ("ManagedOOMSwap", "ManagedOOMMemoryPressure")

    section(lines, "Estado geral do systemd e systemd-oomd")
    capture(lines, "Versão do systemd", ["systemctl", "--no-pager", "--version"])
    capture(lines, "Estado do gerenciador system", ["systemctl", "--no-pager", "is-system-running"])
    capture(lines, "Estado do serviço systemd-oomd", ["systemctl", "--no-pager", "is-active", "systemd-oomd"])
    capture(
        lines,
        "Estado da unidade systemd-oomd.service",
        ["systemctl", "--no-pager", "show", "-p", "ActiveState", "-p", "SubState", "--", "systemd-oomd.service"],
    )

    uid = os.getuid()
    section(lines, "Ancestros no gerenciador system")
    for unit in ("-.slice", "user.slice", f"user-{uid}.slice", f"user@{uid}.service"):
        props = show_unit(lines, "system", unit, oomd_properties)
        unit_contexts.append(("system", unit, props))

    if os.geteuid() == 0:
        section(lines, "Gerenciador do usuário")
        lines.append("COLETA PARCIAL: execute este script como o usuário normal da sessão, não como root/sudo.")
        return unit_contexts

    section(lines, "Gerenciador systemd do usuário")
    capture(
        lines,
        "Estado do gerenciador user",
        ["systemctl", "--user", "--no-pager", "is-system-running"],
    )
    user_units = (
        "-.slice",
        "app.slice",
        "session.slice",
        "session-graphical.slice",
        "app-graphical.slice",
        "app-interactive.slice",
    )
    seen_units: set[str] = set()
    for unit in user_units:
        props = show_unit(lines, "user", unit, common_properties)
        unit_contexts.append(("user", unit, props))
        seen_units.add(unit)

    slices = list_units(lines, "user", "slice")
    for unit in slices:
        if unit in seen_units:
            continue
        props = show_unit(lines, "user", unit, common_properties)
        unit_contexts.append(("user", unit, props))
        seen_units.add(unit)

    scopes = list_units(lines, "user", "scope")
    app_scopes = [unit for unit in scopes if unit.startswith("app-") and unit.endswith(".scope")]
    lines.extend(["", f"Scopes app-*.scope encontrados: {len(app_scopes)}"])
    max_scopes = 100
    if len(app_scopes) > max_scopes:
        lines.append(f"Somente os primeiros {max_scopes} serão consultados.")
    for unit in app_scopes[:max_scopes]:
        props = show_unit(
            lines,
            "user",
            unit,
            ("ControlGroup", "ManagedOOMSwap", "ManagedOOMMemoryPressure", "ManagedOOMPreference"),
        )
        unit_contexts.append(("user", unit, props))

    section(lines, "Topologia de monitoramento do oomd")
    capture(lines, "oomctl dump", ["oomctl", "--no-pager", "dump"], timeout=45)
    return unit_contexts


def collect_phase06_cli(lines: list[str]) -> None:
    section(lines, "Validação integrada da fase 06 — modos somente leitura")
    if os.geteuid() == 0:
        lines.append("PULADO: a fase 06 exige execução como usuário normal, não root.")
        return
    if not PHASE06_SCRIPT.is_file():
        lines.append(f"PULADO: script não encontrado: {PHASE06_SCRIPT}")
        return
    for mode in ("--status", "--dry-run"):
        capture(
            lines,
            f"06_oomd_tuning.py {mode}",
            [sys.executable, str(PHASE06_SCRIPT), mode],
            cwd=SRC_DIR,
            timeout=120,
        )


def collect_cgroup_filesystem(lines: list[str]) -> None:
    section(lines, "Controladores cgroup v2")
    for filename in ("cgroup.controllers", "cgroup.subtree_control"):
        path = CGROUP_ROOT / filename
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            value = f"[ERRO DE LEITURA: {exc}]"
        lines.append(f"{path}: {value}")


def resolve_report_path() -> Path:
    log_dir = PROJECT_ROOT / "log"
    migration_dir = log_dir / "migration"
    if log_dir.is_symlink() or migration_dir.is_symlink():
        raise RuntimeError("Recusando gravar o relatório: log/ ou log/migration/ é symlink.")
    report_path = (SCRIPT_DIR / LOG_RELATIVE_PATH).resolve()
    expected_dir = migration_dir.resolve()
    if report_path.parent != expected_dir:
        raise RuntimeError("O caminho relativo do relatório não resolve para setup/log/migration.")
    expected_dir.mkdir(parents=True, exist_ok=True)
    if report_path.is_symlink():
        raise RuntimeError(f"Destino existente é symlink: {report_path}")
    if report_path.exists():
        if not report_path.is_file():
            raise RuntimeError(f"Destino existente não é um arquivo regular: {report_path}")
        stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S_%f")
        candidate = report_path.with_name(f"{report_path.stem}_{stamp}{report_path.suffix}")
        suffix = 1
        while candidate.exists() or candidate.is_symlink():
            candidate = report_path.with_name(
                f"{report_path.stem}_{stamp}_{suffix}{report_path.suffix}"
            )
            suffix += 1
        report_path = candidate
    return report_path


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
        "# 001 — Estado do CachyOS para validação da base Python / fase 06",
        f"Data local: {datetime.now().astimezone().isoformat()}",
        f"Projeto: {PROJECT_ROOT}",
        f"Script: {Path(__file__).resolve()}",
        f"UID real: {os.getuid()}",
        f"UID efetivo: {os.geteuid()}",
        f"Python: {sys.executable}",
        f"Versão Python: {sys.version.replace(os.linesep, ' ')}",
        f"Plataforma: {platform.platform()}",
        f"Kernel: {platform.release()}",
        "",
        "ESCOPO: coleta de leitura. Nenhuma política é instalada ou modificada.",
        "Os modos --status e --dry-run da fase 06 podem atualizar apenas logs/lock",
        "do próprio instalador em ~/.local/state/hypr-setup/.",
    ]

    try:
        section(lines, "Distribuição")
        os_release = Path("/etc/os-release")
        try:
            lines.append(os_release.read_text(encoding="utf-8").rstrip())
        except OSError as exc:
            lines.append(f"Não foi possível ler {os_release}: {exc}")

        section(lines, "Executáveis disponíveis")
        for name in ("python3", "systemctl", "oomctl", "pkexec", "pkaction"):
            lines.append(f"{name}: {shutil.which(name) or 'não encontrado'}")
        lines.append(f"XDG_RUNTIME_DIR definido: {'sim' if os.environ.get('XDG_RUNTIME_DIR') else 'não'}")
        lines.append(f"DBUS_SESSION_BUS_ADDRESS definido: {'sim' if os.environ.get('DBUS_SESSION_BUS_ADDRESS') else 'não'}")

        collect_cgroup_filesystem(lines)
        unit_contexts = collect_systemd(lines)
        inspect_cgroups(lines, unit_contexts)
        inspect_project_files(lines)
        inspect_manifest(lines)
        collect_phase06_cli(lines)

        lines.extend([
            "",
            "=" * 78,
            "FIM DO RELATÓRIO",
            "Este arquivo foi gerado localmente. Revise antes de publicar no GitHub.",
            "",
        ])
        report_path = resolve_report_path()
        write_report(report_path, "\n".join(lines))
        print(f"Relatório salvo em: {report_path}")
        return 0
    except Exception as exc:
        print(f"Falha ao gerar o relatório: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
