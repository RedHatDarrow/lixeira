#!/usr/bin/env python3
"""Coleta sanitizada dos pontos conhecidos de inicialização do setup Hyprland.

Somente lê arquivos de configuração do usuário em diretórios allowlist.
O único efeito de escrita é criar um relatório sanitizado em log/migration/.
"""
from __future__ import annotations

import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home()
REPORT_DIR = PROJECT_ROOT / "log" / "migration"
REPORT_BASENAME = "005_hyprland_setup_autostart.txt"
MAX_FILE_BYTES = 512 * 1024
MAX_FILES = 5000
MAX_MATCH_LENGTH = 320

MATCH_PATTERN = re.compile(
    r"(?i)(?:\bsetup\.py\b|\bsetup\.sh\b|hypr-setup|\.config/hypr/setup)"
)
SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*=\s*"
    r"(?:(?:\"[^\"]*\")|(?:'[^']*')|[^\s]+)"
)
CLI_SECRET_PATTERN = re.compile(
    r"(?i)(--?(?:password|passwd|token|secret|api[-_]?key)(?:=|\s+))"
    r"(?:\"[^\"]*\"|'[^']*'|[^\s]+)"
)
ALLOWED_SUFFIXES = {
    ".conf", ".ini", ".service", ".desktop", ".sh", ".lua", ".toml",
    ".fish", ".profile", ".bashrc", ".zshrc", ".yaml", ".yml",
}
ALLOWED_NAMES = {
    ".profile", ".bash_profile", ".bashrc", ".zprofile", ".zshrc", ".xprofile",
}
SKIP_DIRS = {".git", "__pycache__", "cache", "caches", "node_modules"}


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


def search_roots() -> list[tuple[str, Path]]:
    """Fixed user startup/config locations; no whole-home scan."""
    return [
        ("hypr", HOME / ".config/hypr"),
        ("uwsm", HOME / ".config/uwsm"),
        ("systemd-user", HOME / ".config/systemd/user"),
        ("systemd-user-local", HOME / ".local/share/systemd/user"),
        ("autostart", HOME / ".config/autostart"),
        ("fish-conf", HOME / ".config/fish/conf.d"),
    ]


def candidate_files() -> tuple[list[Path], list[tuple[str, str]]]:
    files: list[Path] = []
    root_states: list[tuple[str, str]] = []
    seen: set[Path] = set()

    for label, root in search_roots():
        if has_symlink_component(root):
            root_states.append((label, "ignored_symlink_path"))
            continue
        if not root.exists():
            root_states.append((label, "not_present"))
            continue
        if not root.is_dir():
            root_states.append((label, "not_directory"))
            continue

        before = len(files)
        for base, directories, names in os.walk(root, topdown=True, followlinks=False):
            base_path = Path(base)
            directories[:] = [
                name for name in directories
                if name not in SKIP_DIRS and not (base_path / name).is_symlink()
            ]
            for name in names:
                path = base_path / name
                if path.suffix.lower() not in ALLOWED_SUFFIXES and path.name not in ALLOWED_NAMES:
                    continue
                if path in seen or path.is_symlink():
                    continue
                try:
                    info = path.lstat()
                except OSError:
                    continue
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
                    continue
                seen.add(path)
                files.append(path)
                if len(files) >= MAX_FILES:
                    break
            if len(files) >= MAX_FILES:
                break
        root_states.append((label, f"scanned_candidates={len(files) - before}"))

    for name in (".profile", ".bash_profile", ".bashrc", ".zprofile", ".zshrc", ".xprofile"):
        path = HOME / name
        if path in seen or path.is_symlink():
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and info.st_size <= MAX_FILE_BYTES:
            seen.add(path)
            files.append(path)

    return files[:MAX_FILES], root_states


def sanitise_line(line: str) -> str:
    value = line.strip().replace(str(HOME), "$HOME")
    value = SECRET_PATTERN.sub(lambda match: f"{match.group(1)}=<redacted>", value)
    value = CLI_SECRET_PATTERN.sub(lambda match: f"{match.group(1)}<redacted>", value)
    if len(value) > MAX_MATCH_LENGTH:
        value = value[:MAX_MATCH_LENGTH] + " …[truncated]"
    return value


def collect_matches(files: list[Path]) -> list[str]:
    matches: list[str] = []
    for path in files:
        if has_symlink_component(path):
            continue
        try:
            with path.open("r", encoding="utf-8", errors="replace") as stream:
                for line_number, line in enumerate(stream, start=1):
                    if not MATCH_PATTERN.search(line):
                        continue
                    relative = "~/" + path.relative_to(HOME).as_posix()
                    stripped = line.lstrip()
                    kind = "commented" if stripped.startswith(("#", ";", "//")) else "candidate"
                    matches.append(
                        f"- {kind} {relative}:{line_number}: {sanitise_line(line)}"
                    )
        except (OSError, UnicodeError, ValueError):
            continue
    return matches


def choose_report_path() -> Path:
    if has_symlink_component(REPORT_DIR):
        raise OSError("diretório de relatório inseguro")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)

    first = REPORT_DIR / REPORT_BASENAME
    if not first.exists() and not first.is_symlink():
        return first

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = REPORT_DIR / f"005_hyprland_setup_autostart_{stamp}.txt"
    suffix = 1
    while candidate.exists() or candidate.is_symlink():
        candidate = REPORT_DIR / f"005_hyprland_setup_autostart_{stamp}_{suffix}.txt"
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


def main() -> int:
    if os.geteuid() == 0:
        print("ERRO: execute como usuário normal, sem sudo.", file=sys.stderr)
        return 1

    try:
        files, root_states = candidate_files()
        matches = collect_matches(files)
        lines = [
            "DIAGNÓSTICO SANITIZADO — AUTOSTART DO SETUP HYPRLAND",
            f"Coletado em UTC: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
            "Modo: somente leitura das configurações; apenas este relatório é criado.",
            "",
            "ESCOPO",
            "- Busca limitada a diretórios allowlist do usuário e arquivos de perfil conhecidos.",
            "- Não percorre todo o diretório pessoal nem lê conteúdo de processos/ambiente.",
            "- Caminhos pessoais são relativos a HOME; valores semelhantes a credenciais são removidos.",
            "- Arquivos symlink, não regulares ou maiores que 512 KiB são ignorados.",
            "",
            "DIRETÓRIOS",
        ]
        lines.extend(f"- {label}: {state}" for label, state in root_states)
        lines.extend(["", "REFERÊNCIAS ENCONTRADAS"])
        lines.extend(matches if matches else ["Nenhuma referência correspondente encontrada no escopo pesquisado."])
        lines.extend([
            "",
            "LIMITES",
            "Este resultado não prova ausência de mecanismos fora dos diretórios pesquisados,",
            "de chamadas indiretas com nomes não correspondentes ou de configuração system-wide.",
            "Nenhum autostart foi removido, editado ou desativado por esta coleta.",
            "",
        ])
        report = write_report("\n".join(lines))
    except (OSError, RuntimeError) as exc:
        print(f"ERRO: coleta não concluída: {type(exc).__name__}", file=sys.stderr)
        return 1

    print(f"Relatório sanitizado criado: {report.relative_to(PROJECT_ROOT).as_posix()}")
    print(f"Referências encontradas: {len(matches)}")
    print("Nenhuma configuração de inicialização foi alterada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
