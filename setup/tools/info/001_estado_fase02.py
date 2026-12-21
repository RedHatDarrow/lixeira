#!/usr/bin/env python3
"""Coleta sanitizada do estado da fase 02; não altera o sistema.

O único efeito de escrita é gerar um relatório sanitizado em log/info/.
Nenhum conteúdo de arquivo, identificador de usuário, caminho real ou
informação de processo/ambiente é incluído no relatório.
"""
from __future__ import annotations

import os
import pwd
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_BASENAME = "001_estado_fase02.txt"

SYSTEM_NAME = "30-desktop-memory-low-4g-test.conf"
USER_NAME = "30-desktop-memory-low-4g-test.conf"
FOUR_GIB = 4 * 1024**3
ONE_GIB = 1 * 1024**3
CGROUP_ROOT = Path("/sys/fs/cgroup")
SYSTEMCTL = Path("/usr/bin/systemctl")


SYSTEM_PAYLOADS = (
    "[Slice]\n"
    "# Experimental 4 GiB best-effort protection budget for this user tree.\n"
    "MemoryLow=4G\n"
)
UID_SLICE_PAYLOAD = (
    "[Slice]\n"
    "# Propagate the 4 GiB user-tree budget to this UID slice.\n"
    "MemoryLow=4G\n"
)
USER_MANAGER_PAYLOAD = (
    "[Service]\n"
    "# Propagate the 4 GiB budget into this user systemd manager.\n"
    "MemoryLow=4G\n"
)
SESSION_PAYLOAD = (
    "[Slice]\n"
    "# Experimental protection target for the complete graphical session subtree.\n"
    "MemoryLow=1G\n"
)
SESSION_GRAPHICAL_PAYLOAD = (
    "[Slice]\n"
    "# Experimental protection target for the graphical shell subtree.\n"
    "MemoryLow=1G\n"
)


def has_symlink_component(path: Path) -> bool:
    """Return True for a symlink or an uninspectable path component."""
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current = current / component
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            continue
        except OSError:
            return True
        if stat.S_ISLNK(mode):
            return True
    return False


def inspect_managed_file(
    path: Path,
    expected: str,
    *,
    owner: str,
    uid: int,
    gid: int,
) -> str:
    """Report only fixed classifications; never return file content or IDs."""
    if has_symlink_component(path):
        return "content=unsafe_path metadata=unavailable"

    try:
        info = path.lstat()
    except FileNotFoundError:
        return "content=missing metadata=unavailable"
    except OSError:
        return "content=unavailable metadata=unavailable"

    if not stat.S_ISREG(info.st_mode):
        return "content=not_regular metadata=unavailable"

    try:
        content_matches = path.read_bytes() == expected.encode("utf-8")
    except OSError:
        return "content=unreadable metadata=unavailable"

    if owner == "root":
        owner_matches = info.st_uid == 0 and info.st_gid == 0
    else:
        owner_matches = info.st_uid == uid and info.st_gid == gid

    mode_matches = stat.S_IMODE(info.st_mode) == 0o644
    return (
        f"content={'exact' if content_matches else 'different'} "
        f"owner={'expected' if owner_matches else 'unexpected'} "
        f"mode={'0644' if mode_matches else 'unexpected'}"
    )


def minimal_environment(uid: int) -> dict[str, str]:
    """Do not inherit or inspect the user's environment."""
    runtime_dir = f"/run/user/{uid}"
    return {
        "PATH": "/usr/bin:/bin",
        "LC_ALL": "C",
        "SYSTEMD_PAGER": "cat",
        "SYSTEMD_COLORS": "0",
        "XDG_RUNTIME_DIR": runtime_dir,
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime_dir}/bus",
    }


def query_unit(manager: str, unit: str, uid: int) -> tuple[str, str]:
    """Return numeric MemoryLow and cgroup memory.low; never expose ControlGroup."""
    if not SYSTEMCTL.is_file():
        return "unavailable", "unavailable"

    argv = [str(SYSTEMCTL)]
    if manager == "user":
        argv.append("--user")
    argv.extend(
        [
            "--no-pager",
            "show",
            "-p",
            "MemoryLow",
            "-p",
            "ControlGroup",
            "--",
            unit,
        ]
    )

    try:
        result = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=minimal_environment(uid),
            timeout=8,
            check=False,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unavailable", "unavailable"

    if result.returncode != 0:
        return "unavailable", "unavailable"

    properties: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            if key in {"MemoryLow", "ControlGroup"}:
                properties[key] = value

    memory_low = properties.get("MemoryLow", "")
    if not memory_low.isdecimal():
        memory_low = "unavailable"

    live_value = read_cgroup_memory_low(properties.get("ControlGroup", ""))
    return memory_low, live_value


def read_cgroup_memory_low(control_group: str) -> str:
    """Read only memory.low under the fixed cgroup root; never return its path."""
    if not control_group.startswith("/") or "\x00" in control_group:
        return "unavailable"

    parts = control_group.split("/")
    if any(part in {"", ".", ".."} for part in parts[1:]) or not parts[1:]:
        return "unavailable"

    target = CGROUP_ROOT.joinpath(*parts[1:], "memory.low")
    if has_symlink_component(target):
        return "unavailable"

    try:
        value = target.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return "unavailable"

    return value if value.isdecimal() else "unavailable"


def build_file_checks(uid: int, gid: int, home: Path) -> list[tuple[str, Path, str, str]]:
    """Fixed allowlist of the five phase-02 drop-ins."""
    return [
        (
            "system.user.slice.dropin",
            Path("/etc/systemd/system/user.slice.d") / SYSTEM_NAME,
            SYSTEM_PAYLOADS,
            "root",
        ),
        (
            "system.current_user.slice.dropin",
            Path("/etc/systemd/system") / f"user-{uid}.slice.d" / SYSTEM_NAME,
            UID_SLICE_PAYLOAD,
            "root",
        ),
        (
            "system.current_user_manager.dropin",
            Path("/etc/systemd/system") / f"user@{uid}.service.d" / SYSTEM_NAME,
            USER_MANAGER_PAYLOAD,
            "root",
        ),
        (
            "user.session.slice.dropin",
            home / ".config/systemd/user/session.slice.d" / USER_NAME,
            SESSION_PAYLOAD,
            "user",
        ),
        (
            "user.session_graphical.slice.dropin",
            home / ".config/systemd/user/session-graphical.slice.d" / USER_NAME,
            SESSION_GRAPHICAL_PAYLOAD,
            "user",
        ),
    ]


def build_unit_checks(uid: int) -> list[tuple[str, str, str, int]]:
    """Unit names containing the runtime UID remain internal to this function."""
    return [
        ("system.user.slice", "system", "user.slice", FOUR_GIB),
        ("system.current_user.slice", "system", f"user-{uid}.slice", FOUR_GIB),
        ("system.current_user_manager", "system", f"user@{uid}.service", FOUR_GIB),
        ("user.session.slice", "user", "session.slice", ONE_GIB),
        ("user.session_graphical.slice", "user", "session-graphical.slice", ONE_GIB),
    ]


def choose_report_path() -> Path:
    """Create a new report name; never replace a previous collection."""
    if has_symlink_component(REPORT_DIR):
        raise OSError("unsafe report directory")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)

    first = REPORT_DIR / REPORT_BASENAME
    if not first.exists() and not first.is_symlink():
        return first

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = REPORT_DIR / f"004_estado_fase02_{stamp}.txt"
    suffix = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = REPORT_DIR / f"004_estado_fase02_{stamp}_{suffix}.txt"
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
    uid = os.getuid()
    gid = os.getgid()
    if uid == 0 or os.geteuid() == 0:
        raise RuntimeError("execute como usuário normal da sessão")

    try:
        home_text = pwd.getpwuid(uid).pw_dir
    except KeyError as exc:
        raise RuntimeError("não foi possível resolver o diretório do usuário atual") from exc

    home = Path(home_text)
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("o diretório pessoal não está disponível para a coleta")

    lines = [
        "DIAGNÓSTICO SANITIZADO — FASE 02 / MEMORYLOW",
        f"Coletado em UTC: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "Modo: somente leitura no sistema; apenas este relatório é criado.",
        "",
        "PRIVACIDADE",
        "- Não inclui nome/UID/GID do usuário, hostname ou identificadores de máquina.",
        "- Não inclui caminhos pessoais ou caminhos ControlGroup concretos.",
        "- Não inclui conteúdo de arquivos, processos, argumentos ou variáveis de ambiente.",
        "- A coleta consulta somente os cinco drop-ins conhecidos e cinco unidades fixas.",
        "",
        "ARQUIVOS GERENCIADOS",
    ]

    for label, path, expected, owner in build_file_checks(uid, gid, home):
        result = inspect_managed_file(path, expected, owner=owner, uid=uid, gid=gid)
        lines.append(f"{label}: {result}")

    lines.extend(["", "MEMORYLOW EFETIVO"])
    for label, manager, unit, expected in build_unit_checks(uid):
        systemd_value, cgroup_value = query_unit(manager, unit, uid)
        lines.append(
            f"{label}: "
            f"expected_bytes={expected} "
            f"systemd.MemoryLow_bytes={systemd_value} "
            f"cgroup.memory.low_bytes={cgroup_value}"
        )

    lines.extend(
        [
            "",
            "ESCOPO",
            "A coleta não executa install, rollback, daemon-reload, restart, set-property, pkexec ou sudo.",
            "Valores indisponíveis indicam que o manager/unidade/cgroup não pôde ser consultado; não são substituídos por suposições.",
            "O conteúdo dos cinco arquivos foi comparado em memória com os valores esperados, mas nunca é impresso.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except (OSError, RuntimeError) as exc:
        # Messages are deliberately generic and never contain local paths or IDs.
        print(f"ERRO: coleta não concluída: {exc}", file=sys.stderr)
        return 1

    relative = path.relative_to(PROJECT_ROOT).as_posix()
    print(f"Relatório sanitizado criado: {relative}")
    print("Nenhuma configuração ou unidade do sistema foi alterada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
