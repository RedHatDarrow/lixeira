#!/usr/bin/env python3
"""Sanitized read-only preflight for the phase-08 application scope catalogue."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import pwd
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
PHASE08 = SRC / "08_app_policy.py"
CATALOG = PROJECT_ROOT / "data" / "app-policy.toml"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "018_fase09_preflight_catalogo_scopes"
MINIMAL_PATH = "/usr/bin:/bin"
COMMAND_TIMEOUT = 30
MAX_OUTPUT_BYTES = 1024 * 1024
MAX_SNAPSHOT_FILE_BYTES = 8 * 1024 * 1024

EXPECTED_SCOPE_RULES = {
    "dolphin": ("app-org.kde.dolphin-.scope", "interactive", "app-org.kde.dolphin-validation.scope"),
    "ghostty": ("app-ghostty-surface-transient-.scope", "interactive", "app-ghostty-surface-transient-1234.scope"),
    "kando": ("app-menu.kando.Kando-.scope", "interactive", "app-menu.kando.Kando-validation.scope"),
    "kitty": ("kitty-.scope", "interactive", "kitty-validation-0.scope"),
}
EXPECTED_ACTION_COUNTS = {"CREATE": 1, "KEEP": 12, "UPDATE": 1, "REMOVE": 2}
ACTION_PATTERN = re.compile(r"^\s*\[(CREATE|KEEP|UPDATE|REMOVE)\](?:\s|$)")


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False
    output_limit: bool = False


def minimal_environment(home: Path) -> dict[str, str]:
    return {
        "PATH": MINIMAL_PATH,
        "HOME": str(home),
        "LANG": "C",
        "LC_ALL": "C",
        "PYTHONPATH": str(SRC),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SYSTEMD_PAGER": "",
        "SYSTEMD_COLORS": "0",
    }


def phase_command_argv(mode: str) -> list[str]:
    if mode not in {"status", "dry-run"}:
        raise ValueError("only status and dry-run are allowed")
    return [
        sys.executable,
        str(PHASE08),
        "sync",
        "--status" if mode == "status" else "--dry-run",
    ]


def run_command(argv: list[str], *, env: dict[str, str]) -> CommandResult:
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
            timeout=COMMAND_TIMEOUT,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(None, timed_out=True)
    except OSError:
        return CommandResult(None, spawn_error=True)
    output = result.stdout or ""
    if len(output.encode("utf-8", errors="replace")) > MAX_OUTPUT_BYTES:
        return CommandResult(result.returncode, output_limit=True)
    return CommandResult(result.returncode, output)


def command_state(result: CommandResult) -> str:
    if result.timed_out:
        return "TIMEOUT"
    if result.spawn_error:
        return "ERROR"
    if result.output_limit:
        return "OUTPUT_LIMIT"
    return "PASS" if result.returncode == 0 else "FAIL"


def parse_action_counts(output: str) -> dict[str, int]:
    counts = {action: 0 for action in ("CREATE", "KEEP", "UPDATE", "REMOVE")}
    for line in output.splitlines():
        match = ACTION_PATTERN.match(line)
        if match:
            counts[match.group(1)] += 1
    return counts


def plan_contract_state(counts: dict[str, int]) -> str:
    return "PASS" if counts == EXPECTED_ACTION_COUNTS else "REVIEW_REQUIRED"


def identity_journal_state(output: str) -> str:
    for line in output.splitlines():
        if line.strip().startswith("Transação identity-v3:"):
            if "state=committed" in line.casefold():
                return "COMMITTED"
            return "NOT_COMMITTED"
    return "NOT_CONFIRMED"


def load_catalogue() -> tuple[str, Any | None, dict[str, Any] | None]:
    if SRC.is_symlink() or not SRC.is_dir() or PHASE08.is_symlink() or not PHASE08.is_file():
        return "UNAVAILABLE", None, None
    try:
        if CATALOG.is_symlink() or not CATALOG.is_file():
            return "UNSAFE_PATH", None, None
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        spec = importlib.util.spec_from_file_location("phase09_preflight_phase08_policy", PHASE08)
        if spec is None or spec.loader is None:
            return "UNAVAILABLE", None, None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        catalogue = module.load_catalog(CATALOG)
        return "PASS", module, catalogue
    except Exception:
        return "INVALID", None, None


def validate_scope_mapping(
    module: Any, catalogue: dict[str, Any]
) -> tuple[str, dict[str, str]]:
    try:
        applications = {item["id"]: item for item in catalogue["applications"]}
        patterns = [
            ("scope", pattern, app["group"])
            for app in catalogue["applications"]
            for pattern in app.get("scope_units", [])
        ]
        desired, _unit_groups = module.build_desired(catalogue)
        actual_rules = {
            (app["id"], pattern, app["group"])
            for app in catalogue["applications"]
            for pattern in app.get("scope_units", [])
        }
        expected_rules = {
            (app_id, pattern, group_id)
            for app_id, (pattern, group_id, _sample) in EXPECTED_SCOPE_RULES.items()
        }
        if len(applications) != 12 or len(actual_rules) != 4 or actual_rules != expected_rules or len(desired) != 13:
            return "FAIL", desired
        for app_id, (pattern, group_id, sample_unit) in EXPECTED_SCOPE_RULES.items():
            app = applications.get(app_id)
            if app is None or app.get("group") != group_id:
                return "FAIL", desired
            if module.select_matching_pattern(sample_unit, "scope", patterns) != (pattern, group_id):
                return "FAIL", desired
            relative = f"{pattern}.d/{module.DROPIN_BASENAME}"
            content = desired.get(relative, "")
            group = catalogue["groups"][group_id]
            if f"Slice={group['slice']}" not in content or f"ManagedOOMPreference={group['oom_preference']}" not in content:
                return "FAIL", desired
        default_id = catalogue["default_group"]
        default_group = catalogue["groups"][default_id]
        generic_relative = f"app-.scope.d/{module.DEFAULT_DROPIN_BASENAME}"
        generic_content = desired.get(generic_relative, "")
        if f"Slice={default_group['slice']}" not in generic_content or f"ManagedOOMPreference={default_group['oom_preference']}" not in generic_content:
            return "FAIL", desired
        for app_id, sample_unit in (
            ("appmanager", "app-com.github.AppManager-validation.scope"),
            ("chromium", "app-org.chromium.Chromium-validation.scope"),
            ("vivaldi", "app-com.vivaldi.Vivaldi-validation.scope"),
        ):
            app = applications.get(app_id)
            if (
                app is None or app.get("group") != default_id or app.get("scope_units", []) != []
                or module.select_matching_pattern(sample_unit, "scope", patterns) is not None
                or not sample_unit.startswith("app-")
            ):
                return "FAIL", desired
        return "PASS", desired
    except Exception:
        return "FAIL", {}

def _add_systemd_path(paths: set[Path], root: Path, target: Path) -> None:
    target = target.absolute()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("target outside systemd root") from exc
    paths.add(target)
    parent = target.parent
    while True:
        paths.add(parent)
        if parent == root:
            break
        parent = parent.parent


def snapshot_targets(module: Any, desired: dict[str, str]) -> set[Path]:
    systemd_root = module.DEFAULT_SYSTEMD_DIR.expanduser().absolute()
    state_root = module.DEFAULT_STATE_DIR.expanduser().absolute()
    manifest_path = state_root / module.MANIFEST_NAME
    paths: set[Path] = {
        CATALOG,
        CATALOG.parent,
        systemd_root,
        state_root,
        state_root.parent,
        manifest_path,
        state_root / module.IDENTITY_TRANSACTION_NAME,
        state_root / module.TRANSACTION_NAME,
    }
    manifest = module.load_manifest(manifest_path)
    relative_paths = set(desired)
    if manifest is not None:
        relative_paths.update(manifest.get("files", {}))
    for relative in relative_paths:
        safe_relative = module.safe_relpath(relative)
        _add_systemd_path(paths, systemd_root, systemd_root / safe_relative)
    return paths


def capture_snapshot(paths: set[Path]) -> tuple[str, dict[str, tuple[Any, ...]]]:
    snapshot: dict[str, tuple[Any, ...]] = {}
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    cloexec = getattr(os, "O_CLOEXEC", 0)
    for path in sorted(paths, key=lambda item: str(item)):
        key = str(path)
        try:
            info = path.lstat()
        except FileNotFoundError:
            snapshot[key] = ("ABSENT",)
            continue
        except OSError:
            return "INCOMPLETE", {}
        if stat.S_ISLNK(info.st_mode):
            return "UNSAFE", {}
        base = (
            info.st_dev,
            info.st_ino,
            stat.S_IMODE(info.st_mode),
            info.st_uid,
            info.st_gid,
            info.st_nlink,
            info.st_size,
            info.st_mtime_ns,
            info.st_ctime_ns,
        )
        if stat.S_ISDIR(info.st_mode):
            snapshot[key] = ("DIRECTORY", *base)
            continue
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return "UNSAFE", {}
        if info.st_size > MAX_SNAPSHOT_FILE_BYTES:
            return "INCOMPLETE", {}
        try:
            fd = os.open(path, os.O_RDONLY | nofollow | cloexec)
        except OSError:
            return "UNSAFE", {}
        try:
            opened = os.fstat(fd)
            if (
                not stat.S_ISREG(opened.st_mode)
                or opened.st_dev != info.st_dev
                or opened.st_ino != info.st_ino
                or opened.st_nlink != 1
            ):
                return "CHANGED_DURING_CAPTURE", {}
            digest = hashlib.sha256()
            total = 0
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_SNAPSHOT_FILE_BYTES:
                    return "INCOMPLETE", {}
                digest.update(chunk)
            after = os.fstat(fd)
            if (
                after.st_dev != opened.st_dev
                or after.st_ino != opened.st_ino
                or after.st_size != opened.st_size
                or after.st_mtime_ns != opened.st_mtime_ns
                or after.st_ctime_ns != opened.st_ctime_ns
            ):
                return "CHANGED_DURING_CAPTURE", {}
            snapshot[key] = ("FILE", *base, digest.hexdigest())
        except OSError:
            return "INCOMPLETE", {}
        finally:
            os.close(fd)
    return "PASS", snapshot


def render_report(
    *,
    collected_at: str,
    catalogue_state: str,
    mapping_state: str,
    identity_state: str,
    status_state: str,
    dry_run_state: str,
    action_counts: dict[str, int],
    plan_state: str,
    snapshot_state: str,
    app_count: int,
    scope_rule_count: int,
) -> str:
    overall = (
        catalogue_state == "PASS"
        and mapping_state == "PASS"
        and identity_state == "COMMITTED"
        and status_state == "PASS"
        and dry_run_state == "PASS"
        and plan_state == "PASS"
        and snapshot_state == "PASS"
    )
    return "\n".join(
        [
            "PREFLIGHT SANITIZADO — CATÁLOGO DE SCOPES / FASE 09",
            f"Coletado em UTC: {collected_at}",
            "Escopo: validação do TOML, matcher de produção e sync --status/--dry-run.",
            "",
            "PRÉ-CONDIÇÕES",
            f"catalogue_validation: {catalogue_state}",
            f"scope_mapping_validation: {mapping_state}",
            f"catalogue_application_count: {app_count}",
            f"catalogue_scope_rule_count: {scope_rule_count}",
            f"identity_journal_state: {identity_state}",
            "",
            "FASE 08 — SOMENTE LEITURA",
            f"phase08_status: {status_state}",
            f"phase08_dry_run: {dry_run_state}",
            (
                "dry_run_action_counts: "
                f"CREATE={action_counts['CREATE']},"
                f"KEEP={action_counts['KEEP']},"
                f"UPDATE={action_counts['UPDATE']},"
                f"REMOVE={action_counts['REMOVE']}"
            ),
            f"dry_run_plan_contract: {plan_state}",
            f"read_only_snapshot: {snapshot_state}",
            "",
            "GARANTIAS DE ESCOPO",
            "raw_status_or_dry_run_output_written: NO",
            "host_paths_or_unit_names_written: NO",
            "dynamic_identifiers_or_pids_written: NO",
            "file_contents_or_hashes_written: NO",
            "install_or_rollback_attempted: NO",
            "systemd_daemon_reload_or_unit_control_attempted: NO",
            "persistent_configuration_or_runtime_state_changed: NO",
            "",
            "RESULTADO_GLOBAL: " + ("PASS" if overall else "REVIEW_REQUIRED"),
            "",
            "INTERPRETAÇÃO",
            "- O plano esperado é CREATE=1 (regra genérica app-.scope), KEEP=12, UPDATE=1 (manifesto) e REMOVE=2 (regras gráficas antigas de Chromium/Vivaldi). AppManager não estava no manifesto instalado e não conta como remoção.",
            "- Qualquer contagem diferente exige revisão; este coletor nunca aplica o plano.",
            "- PASS confirma apenas o preflight read-only. A instalação requer handoff separado.",
            "- Dolphin, Ghostty, Kando e Kitty permanecem como quatro exceções explícitas; demais unidades app-* usam graphical quando não há exceção.",
            "- Nenhuma unidade é iniciada, parada, recarregada ou modificada.",
            "",
        ]
    )


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home) or "\r" in str(home):
        raise RuntimeError("unsafe home context")

    catalogue_state, module, catalogue = load_catalogue()
    mapping_state = "NOT_RUN"
    desired: dict[str, str] = {}
    app_count = 0
    scope_rule_count = 0
    if catalogue_state == "PASS" and module is not None and catalogue is not None:
        mapping_state, desired = validate_scope_mapping(module, catalogue)
        app_count = len(catalogue.get("applications", []))
        scope_rule_count = sum(
            len(app.get("scope_units", [])) for app in catalogue.get("applications", [])
        )

    identity_state = "NOT_RUN"
    status_state = "NOT_RUN"
    dry_run_state = "NOT_RUN"
    plan_state = "NOT_RUN"
    snapshot_state = "NOT_RUN"
    action_counts = {action: 0 for action in ("CREATE", "KEEP", "UPDATE", "REMOVE")}

    if catalogue_state == "PASS" and mapping_state == "PASS" and module is not None:
        try:
            paths = snapshot_targets(module, desired)
        except Exception:
            paths = set()
            snapshot_state = "INCOMPLETE"
        if paths:
            before_state, before = capture_snapshot(paths)
        else:
            before_state, before = snapshot_state, {}
        if before_state == "PASS":
            env = minimal_environment(home)
            status_result = run_command(phase_command_argv("status"), env=env)
            dry_run_result = run_command(phase_command_argv("dry-run"), env=env)
            status_state = command_state(status_result)
            dry_run_state = command_state(dry_run_result)
            if status_state == "PASS":
                identity_state = identity_journal_state(status_result.output)
            action_counts = parse_action_counts(dry_run_result.output)
            plan_state = (
                plan_contract_state(action_counts)
                if dry_run_state == "PASS"
                else "NOT_RUN"
            )
            after_state, after = capture_snapshot(paths)
            if after_state != "PASS":
                snapshot_state = after_state
            else:
                snapshot_state = "PASS" if before == after else "CHANGED"
        else:
            snapshot_state = before_state

    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        catalogue_state=catalogue_state,
        mapping_state=mapping_state,
        identity_state=identity_state,
        status_state=status_state,
        dry_run_state=dry_run_state,
        action_counts=action_counts,
        plan_state=plan_state,
        snapshot_state=snapshot_state,
        app_count=app_count,
        scope_rule_count=scope_rule_count,
    )


def write_report(content: str) -> Path:
    absolute = Path(os.path.abspath(REPORT_DIR))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise OSError("unsafe report path")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = REPORT_DIR.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) & 0o022
    ):
        raise OSError("unsafe report directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    return path


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: preflight não concluído ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
