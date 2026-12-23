#!/usr/bin/env python3
"""Sanitized, read-only diagnostic of cgroup v2 IO-controller propagation."""
from __future__ import annotations

import importlib.util
import os
import pwd
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
PHASE08 = SRC / "08_app_policy.py"
CATALOG = PROJECT_ROOT / "data" / "app-policy.toml"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "021_diagnosticar_io_controller"
CGROUP_ROOT = Path("/sys/fs/cgroup")
MINIMAL_PATH = "/usr/bin:/bin"
COMMAND_TIMEOUT = 20
MAX_OUTPUT_BYTES = 512 * 1024
MAX_FILE_BYTES = 4096
MAX_LIST_LINES = 4096
MAX_MATCHED_UNITS = 128

CGROUP_FILES = frozenset({"cgroup.controllers", "cgroup.subtree_control"})
DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
FILE_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)

SLICE_SUFFIXES: dict[str, tuple[str, ...]] = {
    "SESSION": ("session.slice",),
    "SESSION_GRAPHICAL": ("session.slice", "session-graphical.slice"),
    "APP": ("app.slice",),
    "APP_GRAPHICAL": ("app.slice", "app-graphical.slice"),
    "APP_INTERACTIVE": ("app.slice", "app-interactive.slice"),
}
SLICE_CODES = {
    "session.slice": "SESSION",
    "session-graphical.slice": "SESSION_GRAPHICAL",
    "app.slice": "APP",
    "app-graphical.slice": "APP_GRAPHICAL",
    "app-interactive.slice": "APP_INTERACTIVE",
}
TARGETS = (
    "CGROUP_ROOT",
    "USER_SLICE",
    "USER_UID_SLICE",
    "USER_MANAGER_SERVICE",
    "SESSION",
    "SESSION_GRAPHICAL",
    "APP",
    "APP_GRAPHICAL",
    "APP_INTERACTIVE",
)
UNIT_PROPERTIES = ("Id", "ActiveState", "Slice", "ControlGroup")
CONTROLLER_TOKEN = re.compile(r"\+?[a-z][a-z0-9_]{0,63}\Z")
CGROUP_COMPONENT = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\Z")
UNIT_TOKEN = re.compile(r"(?:[A-Za-z0-9_.:@-]|\\x[0-9A-Fa-f]{2})+\.(?:slice|scope|service)\Z")


def minimal_environment(home: Path) -> dict[str, str]:
    env = {
        "PATH": MINIMAL_PATH,
        "HOME": str(home),
        "LANG": "C",
        "LC_ALL": "C",
        "SYSTEMD_PAGER": "",
        "SYSTEMD_COLORS": "0",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        value = os.environ.get(key, "")
        if value and len(value) <= 2048 and "\n" not in value and "\r" not in value:
            env[key] = value
    return env


def environment_state(env: dict[str, str]) -> str:
    runtime = env.get("XDG_RUNTIME_DIR", "")
    bus = env.get("DBUS_SESSION_BUS_ADDRESS", "")
    if not runtime.startswith("/"):
        return "INCOMPLETE"
    if bus and not bus.startswith(("unix:", "tcp:", "nonce-tcp:")):
        return "INCOMPLETE"
    return "READY"


def run_command(argv: list[str], *, env: dict[str, str], timeout: int = COMMAND_TIMEOUT) -> tuple[str, str]:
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
        return "TIMEOUT", ""
    except OSError:
        return "ERROR", ""
    output = result.stdout or ""
    if len(output.encode("utf-8", errors="replace")) > MAX_OUTPUT_BYTES:
        return "OUTPUT_LIMIT", ""
    return ("PASS" if result.returncode == 0 else "FAIL"), output


def show_argv(unit: str, properties: tuple[str, ...] = UNIT_PROPERTIES) -> list[str]:
    if not UNIT_TOKEN.fullmatch(unit):
        raise ValueError("invalid unit")
    if not properties or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9]+", key) for key in properties):
        raise ValueError("invalid property allowlist")
    argv = ["systemctl", "--user", "--no-pager", "show"]
    for key in properties:
        argv.extend(("-p", key))
    argv.extend(("--", unit))
    return argv


def list_argv(unit_type: str) -> list[str]:
    if unit_type not in {"scope", "service"}:
        raise ValueError("invalid unit type")
    return [
        "systemctl", "--user", "--no-pager", "list-units", "--all",
        f"--type={unit_type}", "--no-legend", "--plain",
    ]


def parse_unit_listing(output: str, suffix: str) -> list[str]:
    if suffix not in {".scope", ".service"}:
        raise ValueError("invalid unit suffix")
    found: set[str] = set()
    for line in output.splitlines()[:MAX_LIST_LINES]:
        fields = line.split()
        if fields and fields[0].endswith(suffix) and UNIT_TOKEN.fullmatch(fields[0]):
            found.add(fields[0])
    return sorted(found)


def parse_properties(output: str, required: tuple[str, ...]) -> dict[str, str] | None:
    allowed = set(required)
    values: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key not in allowed:
            continue
        if key in values:
            return None
        values[key] = value
    return values if allowed.issubset(values) else None


def parse_controller_list(output: str, *, allow_prefix: bool) -> frozenset[str] | None:
    """Parse controller names only; subtree_control may prefix tokens with '+'."""
    text = output.strip()
    if not text:
        return frozenset()
    fields = text.split()
    values: set[str] = set()
    for token in fields:
        if token.startswith("+") and not allow_prefix:
            return None
        if not CONTROLLER_TOKEN.fullmatch(token):
            return None
        name = token[1:] if token.startswith("+") else token
        if name in values:
            return None
        values.add(name)
    return frozenset(values)


def safe_control_group(value: str, expected_root: str | None = None) -> tuple[str, ...] | None:
    if not isinstance(value, str) or not value.startswith("/") or len(value) > 2048:
        return None
    parts = tuple(value.split("/")[1:])
    if not parts or any(not part or part in {".", ".."} or not CGROUP_COMPONENT.fullmatch(part) for part in parts):
        return None
    if parts[0] != "user.slice":
        return None
    if expected_root is not None:
        root = safe_control_group(expected_root)
        if root is None or len(parts) < len(root) or parts[: len(root)] != root:
            return None
    return parts


def target_parts(uid: int) -> dict[str, tuple[str, ...]]:
    if not isinstance(uid, int) or uid <= 0:
        raise ValueError("invalid uid")
    root = ("user.slice", f"user-{uid}.slice", f"user@{uid}.service")
    if not all(CGROUP_COMPONENT.fullmatch(part) for part in root):
        raise ValueError("unsafe uid-derived path component")
    result: dict[str, tuple[str, ...]] = {
        "CGROUP_ROOT": (),
        "USER_SLICE": ("user.slice",),
        "USER_UID_SLICE": ("user.slice", f"user-{uid}.slice"),
        "USER_MANAGER_SERVICE": root,
    }
    for code, suffix in SLICE_SUFFIXES.items():
        result[code] = root + suffix
    return result


def read_cgroup_file(parts: tuple[str, ...], filename: str) -> tuple[str, str]:
    if filename not in CGROUP_FILES:
        raise ValueError("cgroup file not allowlisted")
    if any(not CGROUP_COMPONENT.fullmatch(part) for part in parts):
        return "UNSAFE_PATH", ""
    try:
        directory_fd = os.open(CGROUP_ROOT, DIR_FLAGS)
    except FileNotFoundError:
        return "MISSING", ""
    except OSError:
        return "UNAVAILABLE", ""
    try:
        for part in parts:
            next_fd = os.open(part, DIR_FLAGS, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
        file_fd = os.open(filename, FILE_FLAGS, dir_fd=directory_fd)
        try:
            before = os.fstat(file_fd)
            if not stat.S_ISREG(before.st_mode):
                return "UNSAFE_TYPE", ""
            chunks: list[bytes] = []
            total = 0
            while True:
                block = os.read(file_fd, min(1024, MAX_FILE_BYTES + 1 - total))
                if not block:
                    break
                chunks.append(block)
                total += len(block)
                if total > MAX_FILE_BYTES:
                    return "OUTPUT_LIMIT", ""
            after = os.fstat(file_fd)
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                return "CHANGED_DURING_READ", ""
            try:
                return "PASS", b"".join(chunks).decode("ascii").strip()
            except UnicodeError:
                return "INVALID_ENCODING", ""
        finally:
            os.close(file_fd)
    except FileNotFoundError:
        return "MISSING", ""
    except OSError:
        return "UNAVAILABLE", ""
    finally:
        os.close(directory_fd)


def load_catalogue() -> tuple[str, Any | None, dict[str, Any] | None, list[tuple[str, str, str]]]:
    if SRC.is_symlink() or not SRC.is_dir() or PHASE08.is_symlink() or not PHASE08.is_file():
        return "UNAVAILABLE", None, None, []
    if CATALOG.is_symlink() or not CATALOG.is_file():
        return "UNSAFE_PATH", None, None, []
    try:
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        spec = importlib.util.spec_from_file_location("io_controller_phase08_policy", PHASE08)
        if spec is None or spec.loader is None:
            return "UNAVAILABLE", None, None, []
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        catalogue = module.load_catalog(CATALOG)
        patterns: list[tuple[str, str, str]] = []
        for app in catalogue.get("applications", []):
            for unit in app.get("service_units", []):
                patterns.append(("service", unit, app["group"]))
            for unit in app.get("scope_units", []):
                patterns.append(("scope", unit, app["group"]))
        return "PASS", module, catalogue, patterns
    except Exception:
        return "INVALID", None, None, []


def catalogue_group(
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
    unit: str,
    unit_type: str,
) -> tuple[str, str | None]:
    match = module.select_matching_pattern(unit, unit_type, patterns)
    if match is not None:
        return "EXPLICIT", match[1]
    if unit_type == "service" and unit.startswith("app-"):
        return "DEFAULT_SERVICE", catalogue.get("default_group")
    return "UNDECLARED", None


def expected_parent_code(props: dict[str, str], cgroup: str, manager_root: tuple[str, ...]) -> str | None:
    code = SLICE_CODES.get(props.get("Slice", ""))
    if code is None or code not in SLICE_SUFFIXES:
        return None
    parts = safe_control_group(cgroup, "/" + "/".join(manager_root))
    if parts is None:
        return None
    expected = manager_root + SLICE_SUFFIXES[code]
    if len(parts) != len(expected) + 1 or parts[: len(expected)] != expected:
        return None
    return code


def scan_units(
    unit_type: str,
    *,
    env: dict[str, str],
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
    manager_root: tuple[str, ...],
) -> dict[str, Any]:
    state, listing = run_command(list_argv(unit_type), env=env)
    result: dict[str, Any] = {
        "scan_state": state,
        "matched_total": 0,
        "active_total": 0,
        "inactive_total": 0,
        "query_failed_total": 0,
        "parent_verified_total": 0,
        "parent_unverified_total": 0,
        "active_by_parent": {code: 0 for code in SLICE_SUFFIXES},
    }
    if state != "PASS":
        return result
    if len(listing.splitlines()) > MAX_LIST_LINES:
        result["scan_state"] = "OUTPUT_LIMIT"
        return result
    candidates: list[str] = []
    for unit in parse_unit_listing(listing, "." + unit_type):
        if unit_type == "service" and not unit.startswith("app-"):
            continue
        _, group = catalogue_group(module, catalogue, patterns, unit, unit_type)
        if group is not None:
            candidates.append(unit)
    if len(candidates) > MAX_MATCHED_UNITS:
        result["scan_state"] = "MATCH_LIMIT"
        return result
    result["matched_total"] = len(candidates)
    for unit in candidates:
        qstate, raw = run_command(show_argv(unit), env=env)
        if qstate != "PASS":
            result["query_failed_total"] += 1
            continue
        props = parse_properties(raw, UNIT_PROPERTIES)
        if props is None or props.get("Id") != unit:
            result["query_failed_total"] += 1
            continue
        active_state = props.get("ActiveState")
        if active_state != "active":
            if active_state == "inactive":
                result["inactive_total"] += 1
            else:
                result["query_failed_total"] += 1
            continue
        result["active_total"] += 1
        parent_code = expected_parent_code(props, props.get("ControlGroup", ""), manager_root)
        if parent_code is None:
            result["parent_unverified_total"] += 1
        else:
            result["parent_verified_total"] += 1
            result["active_by_parent"][parent_code] += 1
    return result


def controller_state(read_state: str, controllers: frozenset[str] | None) -> str:
    if read_state == "INVALID":
        return "INVALID"
    if read_state != "PASS":
        return "UNAVAILABLE"
    if controllers is None:
        return "INVALID"
    return "YES" if "io" in controllers else "NO"


def render_target(code: str, item: dict[str, Any]) -> list[str]:
    return [
        f"{code.lower()}_controllers_read: {item['controllers_read']}",
        f"{code.lower()}_subtree_control_read: {item['subtree_control_read']}",
        f"{code.lower()}_io_available_for_children: {item['io_available']}",
        f"{code.lower()}_io_enabled_for_children: {item['io_enabled']}",
        f"{code.lower()}_active_catalogued_units: {item.get('active_catalogued_units', 0)}",
    ]


def render_report(
    *,
    collected_at: str,
    environment: str,
    catalogue_state: str,
    manager_root_state: str,
    cgroup_state: str,
    targets: dict[str, dict[str, Any]],
    scans: dict[str, dict[str, Any]],
) -> str:
    active_by_parent = {code: 0 for code in SLICE_SUFFIXES}
    for item in scans.values():
        for code, count in item["active_by_parent"].items():
            active_by_parent[code] += count
    for code in SLICE_SUFFIXES:
        targets[code]["active_catalogued_units"] = active_by_parent[code]

    lines = [
        "DIAGNOSTICO SANITIZADO — PROPAGACAO DO CONTROLADOR IO EM CGROUP V2",
        f"Coletado em UTC: {collected_at}",
        "Escopo: leitura de cgroup v2 e consultas somente leitura de unidades systemd do usuario.",
        "",
        "PRE-CONDICOES",
        f"user_manager_environment: {environment}",
        f"catalogue_validation: {catalogue_state}",
        f"user_manager_root: {manager_root_state}",
        f"cgroup_v2: {cgroup_state}",
        "",
        "HIERARQUIA FIXA",
    ]
    for code in TARGETS:
        lines.extend(render_target(code, targets[code]))
    lines.extend(["", "UNIDADES CATALOGADAS — SOMENTE CONTAGENS"])
    for unit_type in ("scope", "service"):
        item = scans[unit_type]
        lines.extend([
            f"{unit_type}_scan: {item['scan_state']}",
            f"{unit_type}_matched_total: {item['matched_total']}",
            f"{unit_type}_active_total: {item['active_total']}",
            f"{unit_type}_inactive_total: {item['inactive_total']}",
            f"{unit_type}_query_failed_total: {item['query_failed_total']}",
            f"{unit_type}_active_parent_verified_total: {item['parent_verified_total']}",
            f"{unit_type}_active_parent_unverified_total: {item['parent_unverified_total']}",
        ])
    for code in SLICE_SUFFIXES:
        lines.append(f"active_catalogued_units_by_parent_{code.lower()}: {active_by_parent[code]}")
    complete = (
        environment == "READY"
        and catalogue_state == "PASS"
        and manager_root_state == "READY"
        and cgroup_state == "READY"
        and all(item["controllers_read"] == "PASS" and item["subtree_control_read"] == "PASS" for item in targets.values())
        and all(item["scan_state"] == "PASS" and item["query_failed_total"] == 0 and item["parent_unverified_total"] == 0 for item in scans.values())
    )
    lines.extend([
        "",
        "GARANTIAS DE PRIVACIDADE E ESCOPO",
        "unit_names_written: NO",
        "dynamic_unit_identifiers_or_pids_written: NO",
        "unit_descriptions_or_process_arguments_written: NO",
        "control_group_paths_or_user_ids_written: NO",
        "device_numbers_or_device_names_written: NO",
        "raw_systemd_output_written: NO",
        "raw_cgroup_file_contents_written: NO",
        "environment_values_written: NO",
        "system_manager_or_root_commands_invoked: NO",
        "controller_enable_disable_or_write_attempted: NO",
        "io_weight_or_policy_changed: NO",
        "unit_start_stop_restart_or_property_set_attempted: NO",
        "persistent_configuration_changed: NO",
        "runtime_configuration_changed: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if complete else "REVIEW_REQUIRED"),
        "",
        "INTERPRETACAO",
        "- cgroup.controllers indica controladores disponiveis para habilitacao naquele cgroup; cgroup.subtree_control indica os habilitados para controlar os filhos imediatos.",
        "- O diagnostico apenas leu os arquivos e nao tentou habilitar/desabilitar controladores.",
        "- IO em NO significa ausencia no conjunto observado; UNAVAILABLE/INVALID nao equivalem a NO.",
        "- A contagem por slice inclui somente unidades catalogadas ativas cujo ControlGroup corresponde exatamente a um filho direto da slice esperada.",
        "- Nenhum nome de unidade, identificador dinamico, PID, caminho, dispositivo ou conteudo bruto e preservado.",
        "- PASS significa coleta completa e estruturalmente consistente; nao significa que IO esteja habilitado.",
        "",
    ])
    return "\n".join(lines)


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
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o022:
        raise OSError("unsafe report directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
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


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home) or "\r" in str(home):
        raise RuntimeError("unsafe home context")
    env = minimal_environment(home)
    environment = environment_state(env)
    catalogue_state, module, catalogue, patterns = load_catalogue()
    cgroup_state = "READY" if CGROUP_ROOT.is_dir() and (CGROUP_ROOT / "cgroup.controllers").is_file() else "UNAVAILABLE"
    targets: dict[str, dict[str, Any]] = {}
    for code in TARGETS:
        targets[code] = {
            "controllers_read": "NOT_RUN",
            "subtree_control_read": "NOT_RUN",
            "io_available": "UNAVAILABLE",
            "io_enabled": "UNAVAILABLE",
            "active_catalogued_units": 0,
        }
    scans = {
        key: {
            "scan_state": "NOT_RUN", "matched_total": 0, "active_total": 0,
            "inactive_total": 0, "query_failed_total": 0,
            "parent_verified_total": 0, "parent_unverified_total": 0,
            "active_by_parent": {code: 0 for code in SLICE_SUFFIXES},
        }
        for key in ("scope", "service")
    }
    manager_root_state = "NOT_RUN"
    manager_root_parts: tuple[str, ...] | None = None
    if environment == "READY" and catalogue_state == "PASS" and cgroup_state == "READY":
        state, raw = run_command(show_argv("-.slice", ("Id", "ControlGroup")), env=env)
        if state == "PASS":
            props = parse_properties(raw, ("Id", "ControlGroup"))
            expected = ("user.slice", f"user-{os.getuid()}.slice", f"user@{os.getuid()}.service")
            observed = safe_control_group(props.get("ControlGroup", "")) if props else None
            if props and props.get("Id") == "-.slice" and observed == expected:
                manager_root_state = "READY"
                manager_root_parts = expected
            else:
                manager_root_state = "MISMATCH"
        else:
            manager_root_state = state
        paths = target_parts(os.getuid())
        for code in TARGETS:
            if code != "CGROUP_ROOT" and manager_root_state != "READY":
                continue
            parts = paths[code]
            targets[code]["controllers_read"], raw_controllers = read_cgroup_file(parts, "cgroup.controllers")
            targets[code]["subtree_control_read"], raw_subtree = read_cgroup_file(parts, "cgroup.subtree_control")
            parsed_controllers = parse_controller_list(raw_controllers, allow_prefix=False) if targets[code]["controllers_read"] == "PASS" else None
            parsed_subtree = parse_controller_list(raw_subtree, allow_prefix=True) if targets[code]["subtree_control_read"] == "PASS" else None
            if targets[code]["controllers_read"] == "PASS" and parsed_controllers is None:
                targets[code]["controllers_read"] = "INVALID"
            if targets[code]["subtree_control_read"] == "PASS" and parsed_subtree is None:
                targets[code]["subtree_control_read"] = "INVALID"
            targets[code]["io_available"] = controller_state(targets[code]["controllers_read"], parsed_controllers)
            targets[code]["io_enabled"] = controller_state(targets[code]["subtree_control_read"], parsed_subtree)
        if manager_root_state == "READY" and manager_root_parts is not None:
            for unit_type in ("scope", "service"):
                scans[unit_type] = scan_units(
                    unit_type, env=env, module=module, catalogue=catalogue,
                    patterns=patterns, manager_root=manager_root_parts,
                )
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        environment=environment,
        catalogue_state=catalogue_state,
        manager_root_state=manager_root_state,
        cgroup_state=cgroup_state,
        targets=targets,
        scans=scans,
    )


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: diagnostico IO nao concluido ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatorio sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhum controlador, peso, unidade, cgroup ou politica foi alterado.")
    return 0 if "RESULTADO_GLOBAL: PASS" in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
