#!/usr/bin/env python3
"""Read-only, sanitized inspection of every systemd user.control drop-in."""
from __future__ import annotations

import os
import pwd
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "003_fase01_user_control_completo"
SYSTEMCTL = Path("/usr/bin/systemctl")
TIMEOUT_SECONDS = 12
MAX_DROPIN_BYTES = 64 * 1024
EXPECTED = {"MemorySwapMax": "0", "CPUWeight": "500"}


def has_symlink_component(path: Path) -> bool:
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


def decode_systemd_path(value: str) -> str:
    return re.sub(r"\\x([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), value)


def parse_dropin_paths(raw_paths: str) -> list[Path]:
    paths = []
    for token in raw_paths.split():
        candidate = Path(decode_systemd_path(token))
        if candidate.is_absolute():
            paths.append(candidate)
    return paths


def classify_control_paths(paths: list[Path], *, home: Path, config_home: Path,
                            runtime_dir: Path) -> tuple[dict[str, list[Path]], int]:
    categories = {
        "persistent_xdg": [], "persistent_default": [],
        "runtime_expected": [], "other_origin": [],
    }
    control_paths = [p for p in paths if "user.control" in p.parts]
    roots = {
        # Check the default root first because it is also the XDG root when
        # XDG_CONFIG_HOME is unset or equals ~/.config.
        "persistent_default": home / ".config" / "systemd" / "user.control",
        "persistent_xdg": config_home / "systemd" / "user.control",
        "runtime_expected": runtime_dir / "systemd" / "user.control",
    }
    for path in control_paths:
        for name, root in roots.items():
            if path.is_relative_to(root):
                categories[name].append(path)
                break
        else:
            categories["other_origin"].append(path)
    return categories, len(paths) - len(control_paths)


def property_state(files: list[Path], property_name: str) -> str:
    values: list[str] = []
    for path in files:
        if (".." in path.parts or path.parent.name != "session.slice.d"
                or has_symlink_component(path)):
            return "INCOMPLETE_UNSAFE_OR_UNREADABLE"
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_DROPIN_BYTES:
                return "INCOMPLETE_UNSAFE_OR_UNREADABLE"
            content = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return "INCOMPLETE_UNSAFE_OR_UNREADABLE"
        in_slice = False
        for line in content.splitlines():
            value = line.strip()
            if not value or value.startswith(("#", ";")):
                continue
            if value.startswith("[") and value.endswith("]"):
                in_slice = value[1:-1].strip() == "Slice"
            elif in_slice and "=" in value:
                key, candidate = value.split("=", 1)
                if key.strip() == property_name:
                    values.append(candidate.strip())
    if not values:
        return "ABSENT"
    return "EXPECTED" if all(v == EXPECTED[property_name] for v in values) else "DIFFERENT"


def minimal_environment(uid: int, home: Path, runtime_dir: Path,
                        config_home: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin", "HOME": str(home), "LC_ALL": "C",
        "SYSTEMD_PAGER": "cat", "SYSTEMD_COLORS": "0",
        "XDG_RUNTIME_DIR": str(runtime_dir), "XDG_CONFIG_HOME": str(config_home),
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime_dir}/bus",
    }


def query_session_slice(uid: int, home: Path, runtime_dir: Path,
                        config_home: Path) -> tuple[int, dict[str, str]]:
    if not SYSTEMCTL.is_file():
        return 127, {}
    argv = [str(SYSTEMCTL), "--user", "--no-pager", "show",
            "-p", "LoadState", "-p", "ActiveState", "-p", "NeedDaemonReload",
            "-p", "MemorySwapMax", "-p", "CPUWeight", "-p", "DropInPaths",
            "--", "session.slice"]
    try:
        result = subprocess.run(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
            env=minimal_environment(uid, home, runtime_dir, config_home),
            timeout=TIMEOUT_SECONDS, check=False, shell=False,
        )
    except subprocess.TimeoutExpired:
        return 124, {}
    except OSError:
        return 126, {}
    if result.returncode:
        return result.returncode, {}
    properties = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            properties[key] = value
    return 0, properties


def choose_report_path() -> Path:
    if has_symlink_component(REPORT_DIR):
        raise OSError("diretório de relatório inseguro")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    candidate = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    index = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}_{index}.txt"
        index += 1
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
        home = Path(pwd.getpwuid(uid).pw_dir)
    except KeyError as exc:
        raise RuntimeError("não foi possível resolver o diretório pessoal") from exc
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("diretório pessoal indisponível")
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{uid}"))
    if not runtime.is_absolute() or has_symlink_component(runtime):
        runtime = Path(f"/run/user/{uid}")
    config = Path(os.environ.get("XDG_CONFIG_HOME", str(home / ".config")))
    if not config.is_absolute():
        config = home / ".config"

    code, properties = query_session_slice(uid, home, runtime, config)
    paths = parse_dropin_paths(properties.get("DropInPaths", ""))
    categories, ordinary_count = classify_control_paths(
        paths, home=home, config_home=config, runtime_dir=runtime)
    controls = [path for group in categories.values() for path in group]
    values = ({key: property_state(controls, key) for key in EXPECTED}
              if code == 0 else {key: "UNAVAILABLE" for key in EXPECTED})

    lines = [
        "DIAGNÓSTICO SANITIZADO — SESSION.SLICE / USER.CONTROL COMPLETO",
        f"Coletado em UTC: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "Modo: somente leitura; apenas este relatório é criado.", "",
        "PRIVACIDADE E ESCOPO",
        "- Não registra nome, UID/GID, hostname, HOME, XDG paths ou caminhos completos.",
        "- Classifica qualquer DropInPath com o componente user.control, independente da raiz.",
        "- Lê somente arquivos user.control listados pelo systemd; valida tipo, tamanho e symlinks.",
        "- Não executa set-property, daemon-reload, restart, install, rollback, sudo ou pkexec.", "",
        "ESTADO EFETIVO REPORTADO PELO SYSTEMD", f"query_exit_status: {code}",
    ]
    for prop in ("LoadState", "ActiveState", "NeedDaemonReload", "MemorySwapMax", "CPUWeight"):
        lines.append(f"{prop}: {properties.get(prop, 'UNAVAILABLE')}")
    lines.extend(["", "CLASSIFICAÇÃO DOS DROP-INS", f"user_control_total_count: {len(controls)}"])
    for name, group in categories.items():
        lines.append(f"user_control_{name}_count: {len(group)}")
    lines.append(f"other_dropins_count: {ordinary_count}")
    lines.append(f"user_control_MemorySwapMax: {values['MemorySwapMax']}")
    lines.append(f"user_control_CPUWeight: {values['CPUWeight']}")
    lines.extend([
        "", "INTERPRETAÇÃO",
        "- ABSENT indica que nenhum DropInPath user.control foi reportado para session.slice.",
        "- EXPECTED indica que todas as declarações legíveis coincidem com a política aprovada.",
        "- DIFFERENT indica ao menos uma declaração divergente; nada foi alterado.",
        "- INCOMPLETE_UNSAFE_OR_UNREADABLE exige inspeção local; caminhos e conteúdo foram omitidos.",
        "- other_origin identifica user.control fora dos diretórios XDG esperados; não presume ownership.",
        "- Os demais DropInPaths não são user.control e não são lidos por este coletor.", "",
    ])
    return "\n".join(lines)


def main() -> int:
    try:
        content = collect()
        report = write_report(content)
    except (OSError, RuntimeError) as exc:
        print(f"ERRO: diagnóstico não concluído: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {report.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração ou unidade systemd foi alterada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
