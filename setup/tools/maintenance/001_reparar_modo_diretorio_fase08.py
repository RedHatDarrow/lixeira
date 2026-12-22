#!/usr/bin/env python3
"""Restore only the phase-08 private state directory mode, fail-closed."""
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
SRC = PROJECT_ROOT / "src"
INFO_DIR = PROJECT_ROOT / "tools" / "info"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "012_fase08_modo_privado"

if SRC.is_symlink() or not SRC.is_dir():
    raise RuntimeError("PROJECT_SOURCE_UNAVAILABLE")
sys.path.insert(0, str(SRC))

from setup_core.identity_mutation import DirectoryChain  # noqa: E402


class RepairRefused(Exception):
    """A precondition did not match the reviewed host evidence."""


def _load_module(path: Path, name: str):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("DIAGNOSTIC_TOOL_UNAVAILABLE")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("DIAGNOSTIC_TOOL_UNAVAILABLE")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


METADATA = _load_module(
    INFO_DIR / "011_inspecionar_metadados_fase08_readonly.py",
    "phase08_private_metadata_for_repair",
)
BASE = METADATA.BASE


def private_file_paths(state_dir: Path) -> dict[str, Path]:
    return {
        "manifest": state_dir / "manifest.json",
        "identity_journal": state_dir / "identity-transaction.json",
        "legacy_journal": state_dir / "last-transaction.json",
    }


def repair_private_state_directory(state_dir: Path, *, uid: int) -> dict[str, str]:
    """Apply mode 0700 to the existing directory only, after exact preconditions."""
    if uid == 0 or os.geteuid() == 0:
        raise RepairRefused("REGULAR_USER_REQUIRED")
    if BASE.has_symlink_component(state_dir):
        raise RepairRefused("UNSAFE_SYMLINK")

    ancestry = BASE.inspect_state_ancestry(state_dir, uid=uid)
    if ancestry != "PASS":
        raise RepairRefused("UNSAFE_ANCESTRY")

    state, owner, mode = BASE.inspect_private_state_details(state_dir, uid=uid)
    expected_files = {
        "manifest": "PASS",
        "identity_journal": "ABSENT",
        "legacy_journal": "PASS",
    }
    file_states = METADATA.inspect_private_files(state_dir, uid=uid)

    if owner != "EXPECTED":
        raise RepairRefused("DIRECTORY_OWNER_CHANGED")
    if file_states != expected_files:
        raise RepairRefused("PRIVATE_FILE_METADATA_CHANGED")
    if state not in {"UNSAFE_MODE", "PASS"}:
        raise RepairRefused("DIRECTORY_STATE_CHANGED")
    if state == "UNSAFE_MODE" and mode != "OTHER":
        raise RepairRefused("DIRECTORY_MODE_CLASS_CHANGED")
    if state == "PASS" and mode != "EXACT_0700":
        raise RepairRefused("DIRECTORY_MODE_CLASS_CHANGED")

    initial = state_dir.lstat()
    if not stat.S_ISDIR(initial.st_mode) or initial.st_uid != uid:
        raise RepairRefused("DIRECTORY_IDENTITY_CHANGED")

    file_paths = private_file_paths(state_dir)
    before_files = BASE.snapshot_paths(file_paths)
    action = "ALREADY_EXACT"

    with DirectoryChain(state_dir) as chain:
        chain.verify()
        opened = os.fstat(chain.fd)
        if (
            not stat.S_ISDIR(opened.st_mode)
            or (opened.st_dev, opened.st_ino) != (initial.st_dev, initial.st_ino)
            or opened.st_uid != initial.st_uid
            or opened.st_gid != initial.st_gid
            or stat.S_IMODE(opened.st_mode) != stat.S_IMODE(initial.st_mode)
        ):
            raise RepairRefused("DIRECTORY_IDENTITY_CHANGED")

        if state == "UNSAFE_MODE":
            if METADATA.inspect_private_files(state_dir, uid=uid) != expected_files:
                raise RepairRefused("PRIVATE_FILE_METADATA_CHANGED")
            os.fchmod(chain.fd, 0o700)
            action = "APPLIED"

        chain.verify()
        after_fd = os.fstat(chain.fd)
        if (
            not stat.S_ISDIR(after_fd.st_mode)
            or (after_fd.st_dev, after_fd.st_ino) != (initial.st_dev, initial.st_ino)
            or after_fd.st_uid != uid
            or after_fd.st_gid != initial.st_gid
            or stat.S_IMODE(after_fd.st_mode) != 0o700
        ):
            raise RepairRefused("DIRECTORY_POSTCONDITION_FAILED")

    current = state_dir.lstat()
    if (
        not stat.S_ISDIR(current.st_mode)
        or (current.st_dev, current.st_ino) != (initial.st_dev, initial.st_ino)
        or current.st_uid != uid
        or current.st_gid != initial.st_gid
        or stat.S_IMODE(current.st_mode) != 0o700
    ):
        raise RepairRefused("DIRECTORY_PATH_POSTCONDITION_FAILED")

    after_files = BASE.snapshot_paths(file_paths)
    if before_files != after_files:
        raise RepairRefused("PRIVATE_FILE_METADATA_CHANGED")

    final_state, final_owner, final_mode = BASE.inspect_private_state_details(
        state_dir, uid=uid
    )
    if (final_state, final_owner, final_mode) != ("PASS", "EXPECTED", "EXACT_0700"):
        raise RepairRefused("DIRECTORY_FINAL_PREFLIGHT_FAILED")
    if METADATA.inspect_private_files(state_dir, uid=uid) != expected_files:
        raise RepairRefused("PRIVATE_FILE_FINAL_PREFLIGHT_FAILED")

    return {
        "action": action,
        "directory_before": state,
        "directory_owner": owner,
        "directory_mode_before": mode,
        "directory_after": "PASS",
        "directory_mode_after": "EXACT_0700",
        "manifest_metadata": file_states["manifest"],
        "identity_journal_metadata": file_states["identity_journal"],
        "legacy_journal_metadata": file_states["legacy_journal"],
        "directory_identity_preserved": "PASS",
        "private_file_metadata_unchanged": "PASS",
    }


def render_report(result: dict[str, str], collected_at: str) -> str:
    return "\n".join([
        "MANUTENÇÃO RESTRITA — DIRETÓRIO PRIVADO DA FASE 08",
        f"Coletado em UTC: {collected_at}",
        "Escopo: correção condicional do modo do diretório de estado privado.",
        "",
        "PRÉ-CONDIÇÕES",
        f"phase08_state_directory_before: {result['directory_before']}",
        f"phase08_state_directory_owner: {result['directory_owner']}",
        f"phase08_state_directory_mode_before: {result['directory_mode_before']}",
        f"phase08_manifest_metadata_before: {result['manifest_metadata']}",
        f"phase08_identity_journal_metadata_before: {result['identity_journal_metadata']}",
        f"phase08_legacy_journal_metadata_before: {result['legacy_journal_metadata']}",
        "",
        "AÇÃO LIMITADA",
        f"phase08_directory_mode_action: {result['action']}",
        f"phase08_state_directory_after: {result['directory_after']}",
        f"phase08_state_directory_mode_after: {result['directory_mode_after']}",
        f"phase08_directory_identity_preserved: {result['directory_identity_preserved']}",
        f"phase08_private_file_metadata_unchanged: {result['private_file_metadata_unchanged']}",
        "",
        "GARANTIAS",
        "directory_owner_or_group_changed: NO",
        "private_file_contents_or_hashes_read: NO",
        "private_file_contents_or_metadata_changed: NO",
        "systemd_configuration_or_runtime_changed: NO",
        "phase08_status_or_dry_run_attempted: NO",
        "phase08_install_or_rollback_attempted: NO",
        "systemd_polkit_or_sudo_invoked: NO",
        "recursive_permission_change_attempted: NO",
        "",
        "RESULTADO: PASS",
        "",
    ])


def write_report(content: str) -> Path:
    if BASE.has_symlink_component(REPORT_DIR):
        raise OSError("unsafe report path")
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


def main() -> int:
    try:
        if os.getuid() == 0 or os.geteuid() == 0:
            raise RepairRefused("REGULAR_USER_REQUIRED")
        account = pwd.getpwuid(os.getuid())
        home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
        if (
            not home.is_absolute()
            or BASE.has_symlink_component(home)
            or not home.is_dir()
            or home.lstat().st_uid != os.getuid()
        ):
            raise RepairRefused("HOME_UNSAFE")
        state_dir = home / ".local" / "state" / "hypr-setup" / "app-policy"
        result = repair_private_state_directory(state_dir, uid=os.getuid())
        report = write_report(
            render_report(
                result,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            )
        )
    except RepairRefused as exc:
        print(f"MANUTENÇÃO BLOQUEADA: {exc}.", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"ERRO: manutenção não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1

    print(f"Relatório sanitizado: {report.relative_to(PROJECT_ROOT).as_posix()}")
    print(f"Modo do diretório privado: {result['directory_mode_after']}")
    print(f"Ação: {result['action']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
