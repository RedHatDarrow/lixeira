#!/usr/bin/env python3
"""Diagnóstico sanitizado de overrides user.control para session.slice.

Somente consulta systemctl show e lê os drop-ins user.control que o próprio
systemd informa como carregados. Não altera configuração nem unidades.
O único efeito de escrita é criar um relatório sanitizado em log/info/.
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
REPORT_PREFIX = "002_fase01_runtime_user_control"
SYSTEMCTL = Path("/usr/bin/systemctl")
TIMEOUT_SECONDS = 12
MAX_DROPIN_BYTES = 64 * 1024
EXPECTED = {"MemorySwapMax": "0", "CPUWeight": "500"}


def has_symlink_component(path: Path) -> bool:
    """Treat symlinks and uninspectable components as unsafe."""
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for component in absolute.parts[1:]:
        current /= component
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            continue
        except OSError:
            return True
        if stat.S_ISLNK(mode):
            return True
    return False


def minimal_environment(uid: int, home: Path, runtime_dir: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "LC_ALL": "C",
        "SYSTEMD_PAGER": "cat",
        "SYSTEMD_COLORS": "0",
        "XDG_RUNTIME_DIR": str(runtime_dir),
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime_dir}/bus",
    }


def query_session_slice(uid: int, home: Path, runtime_dir: Path) -> tuple[int | None, dict[str, str]]:
    if not SYSTEMCTL.is_file():
        return 127, {}
    command = [
        str(SYSTEMCTL), "--user", "--no-pager", "show",
        "-p", "LoadState", "-p", "ActiveState", "-p", "NeedDaemonReload",
        "-p", "MemorySwapMax", "-p", "CPUWeight", "-p", "DropInPaths",
        "--", "session.slice",
    ]
    try:
        result = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=minimal_environment(uid, home, runtime_dir),
            timeout=TIMEOUT_SECONDS,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return 124, {}
    except OSError:
        return 126, {}
    if result.returncode != 0:
        return result.returncode, {}
    properties: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            properties[key] = value
    return 0, properties


def classify_paths(
    raw_paths: str,
    roots: dict[str, Path],
) -> tuple[dict[str, list[Path]], int]:
    classified = {name: [] for name in roots}
    unknown = 0
    for raw in raw_paths.split():
        candidate = Path(raw)
        if not candidate.is_absolute():
            unknown += 1
            continue
        matched = False
        for name, directory in roots.items():
            if candidate.parent == directory:
                classified[name].append(candidate)
                matched = True
                break
        if not matched:
            unknown += 1
    return classified, unknown


def property_values(files: list[Path], property_name: str) -> tuple[list[str], int]:
    values: list[str] = []
    unsafe = 0
    for path in files:
        if has_symlink_component(path):
            unsafe += 1
            continue
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_DROPIN_BYTES:
                unsafe += 1
                continue
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            unsafe += 1
            continue
        in_slice_section = False
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", ";")):
                continue
            if stripped.startswith("[") and stripped.endswith("]"):
                in_slice_section = stripped[1:-1].strip() == "Slice"
                continue
            if in_slice_section and "=" in stripped:
                key, value = stripped.split("=", 1)
                if key.strip() == property_name:
                    values.append(value.strip())
    return values, unsafe


def value_state(files: list[Path], property_name: str) -> str:
    values, unsafe = property_values(files, property_name)
    if unsafe:
        return "INCOMPLETE_UNSAFE_OR_UNREADABLE"
    if not values:
        return "ABSENT"
    if all(value == EXPECTED[property_name] for value in values):
        return "EXPECTED"
    return "DIFFERENT"


def choose_report_path() -> Path:
    if has_symlink_component(REPORT_DIR):
        raise OSError("diretório de relatório inseguro")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    candidate = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    sequence = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}_{sequence}.txt"
        sequence += 1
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
    if uid == 0 or os.geteuid() == 0:
        raise RuntimeError("execute como usuário normal, sem sudo")
    try:
        home_text = pwd.getpwuid(uid).pw_dir
    except KeyError as exc:
        raise RuntimeError("não foi possível resolver o diretório pessoal") from exc
    home = Path(home_text)
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("diretório pessoal indisponível")

    runtime_text = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{uid}")
    runtime_dir = Path(runtime_text)
    if not runtime_dir.is_absolute() or has_symlink_component(runtime_dir):
        runtime_dir = Path(f"/run/user/{uid}")
    config_text = os.environ.get("XDG_CONFIG_HOME", str(home / ".config"))
    config_home = Path(config_text)
    if not config_home.is_absolute():
        config_home = home / ".config"

    roots = {
        "persistent_user_config": config_home / "systemd" / "user" / "session.slice.d",
        "persistent_user_control": config_home / "systemd" / "user.control" / "session.slice.d",
        "runtime_user_control": runtime_dir / "systemd" / "user.control" / "session.slice.d",
        "runtime_user_config": runtime_dir / "systemd" / "user" / "session.slice.d",
    }
    query_code, properties = query_session_slice(uid, home, runtime_dir)
    classified, unknown_count = classify_paths(properties.get("DropInPaths", ""), roots)
    control_files = {
        "persistent_user_control": classified["persistent_user_control"],
        "runtime_user_control": classified["runtime_user_control"],
    }

    lines = [
        "DIAGNÓSTICO SANITIZADO — SESSION.SLICE / USER.CONTROL",
        f"Coletado em UTC: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "Modo: somente leitura; apenas este relatório é criado.",
        "",
        "PRIVACIDADE E ESCOPO",
        "- Não registra nome, UID/GID, hostname, HOME, XDG_RUNTIME_DIR ou caminhos completos.",
        "- Não enumera diretórios; classifica apenas DropInPaths retornados pelo systemd.",
        "- Lê somente arquivos listados em user.control, após validar caminho, tipo e symlinks.",
        "- Não executa set-property, daemon-reload, restart, install, rollback, sudo ou pkexec.",
        "",
        "ESTADO EFETIVO REPORTADO PELO SYSTEMD",
        f"query_exit_status: {query_code}",
    ]
    for prop in ("LoadState", "ActiveState", "NeedDaemonReload", "MemorySwapMax", "CPUWeight"):
        lines.append(f"{prop}: {properties.get(prop, 'UNAVAILABLE')}")

    lines.extend(["", "CLASSIFICAÇÃO DOS DROP-INS CARREGADOS"])
    for name in roots:
        lines.append(f"{name}_count: {len(classified[name])}")
    lines.append(f"unknown_or_other_dropins_count: {unknown_count}")

    for category, files in control_files.items():
        lines.append("")
        lines.append(f"{category}_MemorySwapMax: {value_state(files, 'MemorySwapMax')}")
        lines.append(f"{category}_CPUWeight: {value_state(files, 'CPUWeight')}")

    lines.extend([
        "",
        "INTERPRETAÇÃO",
        "- EXPECTED indica que os valores encontrados nos arquivos dessa camada coincidem com a política aprovada.",
        "- ABSENT indica que essa camada não declara a propriedade consultada.",
        "- DIFFERENT indica ao menos uma declaração divergente; não foi alterada.",
        "- INCOMPLETE_UNSAFE_OR_UNREADABLE exige inspeção local; o conteúdo não foi incluído no relatório.",
        "- A presença de runtime_user_control pode explicar valores efetivos originados por set-property --runtime.",
        "- Este diagnóstico não conclui sozinho qual camada deve ser removida ou alterada.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except (OSError, RuntimeError) as exc:
        print(f"ERRO: diagnóstico não concluído: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração ou unidade systemd foi alterada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
