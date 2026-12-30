#!/usr/bin/env python3
"""Sanitized, read-only audit of selected transient user-systemd units."""
from __future__ import annotations

import importlib.util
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
REPORT_PREFIX = "013_auditar_scopes_transitorios"
MINIMAL_PATH = "/usr/bin:/bin"
COMMAND_TIMEOUT = 20
MAX_OUTPUT_BYTES = 512 * 1024
MAX_LIST_LINES = 4096
MAX_MATCHED_UNITS = 128

SCOPE_PATTERNS = {
    "appmanager": (re.compile(r"^app-com\.github\.AppManager-[A-Za-z0-9_.:@-]+\.scope$"),),
    "dolphin": (re.compile(r"^app-org\.kde\.dolphin-[0-9]+\.scope$"),),
    "ghostty": (re.compile(r"^app-ghostty-surface-transient-[0-9]+\.scope$"),),
    "kitty": (re.compile(r"^kitty-[0-9]+-[0-9]+\.scope$"),),
    "vivaldi": (re.compile(r"^app-com\.vivaldi\.Vivaldi-[0-9]+\.scope$"),),
    "chromium": (
        re.compile(r"^app-org\.chromium\.Chromium-[0-9]+\.scope$"),
        re.compile(r"^app-org\.chromium\.chromium-[0-9]+\.scope$"),
        re.compile(r"^app-com\.google\.Chrome-[0-9]+\.scope$"),
        re.compile(r"^app-chromium-[0-9]+\.scope$"),
    ),
    "firefox": (
        re.compile(r"^app-org\.mozilla\.firefox-[0-9]+\.scope$"),
        re.compile(r"^app-firefox-[0-9]+\.scope$"),
    ),
    "kando": (re.compile(r"^app-menu\.kando\.Kando-[0-9]+\.scope$"),),
}

SERVICE_PATTERNS = {
    "dolphin": (re.compile(r"^app-Hyprland-dolphin@[^/]+\.service$"),),
    "ghostty": (re.compile(r"^app-Hyprland-ghostty@[^/]+\.service$"),),
    "kitty": (re.compile(r"^app-Hyprland-kitty@[^/]+\.service$"),),
    "vivaldi": (re.compile(r"^app-Hyprland-vivaldi-stable@[^/]+\.service$"),),
    "firefox": (
        re.compile(r"^app-Hyprland-firefox@[^/]+\.service$"),
        re.compile(r"^app-Hyprland-firefox-stable@[^/]+\.service$"),
    ),
    "chromium": (re.compile(r"^app-Hyprland-chromium@[^/]+\.service$"),),
    "kando": (re.compile(r"^app-Hyprland-kando@[^/]+\.service$"),),
    "rofi": (re.compile(r"^app-Hyprland-rofi@[^/]+\.service$"),),
}

VARIANT_CODES = {
    ("scope", "chromium"): (
        "ORG_CHROMIUM_CAPITALIZED",
        "ORG_CHROMIUM_LOWERCASE",
        "GOOGLE_CHROME_APP_ID",
        "SHORT_CHROMIUM_NAME",
    ),
    ("scope", "firefox"): (
        "ORG_MOZILLA_FIREFOX",
        "SHORT_FIREFOX_NAME",
    ),
    ("service", "firefox"): (
        "FIREFOX_SERVICE",
        "FIREFOX_STABLE_SERVICE",
    ),
}

SLICE_CODES = {
    "app.slice": "APP",
    "app-graphical.slice": "APP_GRAPHICAL",
    "app-interactive.slice": "APP_INTERACTIVE",
    "session.slice": "SESSION",
    "session-graphical.slice": "SESSION_GRAPHICAL",
}
OOM_CODES = {"none": "NONE", "avoid": "AVOID", "omit": "OMIT"}
ACTIVE_CODES = {
    "active": "ACTIVE",
    "inactive": "INACTIVE",
    "failed": "FAILED",
    "activating": "ACTIVATING",
    "deactivating": "DEACTIVATING",
    "reloading": "RELOADING",
}
LOAD_CODES = {"loaded": "LOADED", "not-found": "NOT_FOUND", "masked": "MASKED"}
QUERY_PROPERTIES = ("Id", "LoadState", "ActiveState", "Slice", "ManagedOOMPreference")
FAMILIES = ("appmanager", "dolphin", "ghostty", "kitty", "vivaldi", "chromium", "firefox", "kando", "rofi", "generic_scope")
SLICE_BUCKETS = ("APP", "APP_GRAPHICAL", "APP_INTERACTIVE", "SESSION", "SESSION_GRAPHICAL", "UNSET", "OTHER")
OOM_BUCKETS = ("NONE", "AVOID", "OMIT", "UNSET", "OTHER")
CATALOGUE_BUCKETS = ("EXPLICIT", "DEFAULT_SERVICE", "DEFAULT_SCOPE", "UNDECLARED", "ERROR")
ALIGNMENT_BUCKETS = ("ALIGNED", "DIVERGENT", "UNDECLARED", "UNVERIFIED")


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False
    output_limit: bool = False


@dataclass(frozen=True)
class UnitObservation:
    family: str
    query_state: str
    load_state: str = "UNAVAILABLE"
    active_state: str = "UNAVAILABLE"
    slice_code: str = "UNAVAILABLE"
    oom_code: str = "UNAVAILABLE"
    catalogue_code: str = "UNDECLARED"
    alignment_code: str = "UNVERIFIED"
    variant_code: str = "SINGLE_PATTERN"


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


def run_command(argv: list[str], *, env: dict[str, str], timeout: int = COMMAND_TIMEOUT) -> CommandResult:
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


def parse_unit_listing(output: str, suffix: str) -> list[str]:
    """Keep only first-column unit IDs; descriptions and other columns are discarded."""
    found: set[str] = set()
    for line in output.splitlines()[:MAX_LIST_LINES]:
        fields = line.split()
        if fields and fields[0].endswith(suffix):
            found.add(fields[0])
    return sorted(found)


def identify_family(unit: str, unit_type: str) -> str | None:
    patterns = SCOPE_PATTERNS if unit_type == "scope" else SERVICE_PATTERNS
    for family, family_patterns in patterns.items():
        if any(pattern.fullmatch(unit) for pattern in family_patterns):
            return family
    if unit_type == "scope" and unit.startswith("app-"):
        stem = unit[:-len(".scope")] if unit.endswith(".scope") else ""
        valid_name = re.fullmatch(r"(?:[A-Za-z0-9:_.@-]|\\x[0-9A-Fa-f]{2})+\.scope", unit)
        if stem.startswith("app-") and len(stem) > 4 and not stem.endswith("-") and valid_name:
            return "generic_scope"
    return None

def variant_code(unit: str, unit_type: str, family: str) -> str:
    """Return a fixed allowlist code; never persist a dynamic unit identifier."""
    patterns_by_family = SCOPE_PATTERNS if unit_type == "scope" else SERVICE_PATTERNS
    codes = VARIANT_CODES.get((unit_type, family))
    if codes is None:
        return "SINGLE_PATTERN"
    patterns = patterns_by_family.get(family, ())
    if len(patterns) != len(codes):
        return "UNCLASSIFIED"
    matches = [
        code for code, pattern in zip(codes, patterns)
        if pattern.fullmatch(unit)
    ]
    return matches[0] if len(matches) == 1 else "UNCLASSIFIED"


def list_command(unit_type: str) -> list[str]:
    if unit_type not in {"scope", "service"}:
        raise ValueError("unsupported unit type")
    return [
        "systemctl", "--user", "--no-pager", "list-units", "--all",
        f"--type={unit_type}", "--no-legend", "--plain",
    ]


def show_command(unit: str) -> list[str]:
    if not unit.endswith((".scope", ".service")) or "\x00" in unit or "\n" in unit:
        raise ValueError("invalid unit identifier")
    argv = ["systemctl", "--user", "--no-pager", "show"]
    for prop in QUERY_PROPERTIES:
        argv.extend(("-p", prop))
    argv.extend(("--", unit))
    return argv


def parse_properties(output: str) -> dict[str, str] | None:
    values: dict[str, str] = {}
    for line in output.splitlines():
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key in QUERY_PROPERTIES:
            if key in values:
                return None
            values[key] = value
    if not set(QUERY_PROPERTIES).issubset(values):
        return None
    return values


def slice_code(value: str) -> str:
    if value == "":
        return "UNSET"
    return SLICE_CODES.get(value, "OTHER")


def oom_code(value: str) -> str:
    if value == "":
        return "UNSET"
    return OOM_CODES.get(value, "OTHER")


def active_code(value: str) -> str:
    if value == "":
        return "UNAVAILABLE"
    return ACTIVE_CODES.get(value, "OTHER")


def load_code(value: str) -> str:
    if value == "":
        return "UNAVAILABLE"
    return LOAD_CODES.get(value, "OTHER")


def load_catalogue() -> tuple[str, Any | None, Any | None, list[tuple[str, str, str]]]:
    if SRC.is_symlink() or not SRC.is_dir() or PHASE08.is_symlink() or not PHASE08.is_file():
        return "UNAVAILABLE", None, None, []
    try:
        if CATALOG.is_symlink() or not CATALOG.is_file():
            return "UNSAFE_PATH", None, None, []
        if str(SRC) not in sys.path:
            sys.path.insert(0, str(SRC))
        spec = importlib.util.spec_from_file_location("scope_audit_phase08_policy", PHASE08)
        if spec is None or spec.loader is None:
            return "UNAVAILABLE", None, None, []
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        validated = module.load_catalog(CATALOG)
        patterns: list[tuple[str, str, str]] = []
        for app in validated.get("applications", []):
            group = app.get("group")
            for pattern in app.get("service_units", []):
                patterns.append(("service", pattern, group))
            for pattern in app.get("scope_units", []):
                patterns.append(("scope", pattern, group))
        return "PASS", module, validated, patterns
    except Exception:
        return "INVALID", None, None, []


def catalogue_expectation(
    unit: str,
    unit_type: str,
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
) -> tuple[str, str, str]:
    group_id: str | None = None
    code = "UNDECLARED"
    try:
        match = module.select_matching_pattern(unit, unit_type, patterns)
    except Exception:
        return "ERROR", "OTHER", "OTHER"
    if match is not None:
        group_id = match[1]
        code = "EXPLICIT"
    elif unit.startswith("app-") and unit_type in {"service", "scope"}:
        group_id = catalogue.get("default_group")
        code = "DEFAULT_SERVICE" if unit_type == "service" else "DEFAULT_SCOPE"
    if group_id is None:
        return code, "UNSET", "UNSET"
    groups = catalogue.get("groups", {})
    group = groups.get(group_id, {}) if isinstance(groups, dict) else {}
    return code, slice_code(group.get("slice", "")), oom_code(group.get("oom_preference", ""))

def observe_unit(
    unit: str,
    unit_type: str,
    family: str,
    *,
    env: dict[str, str],
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
) -> UnitObservation:
    detected_variant = variant_code(unit, unit_type, family)
    result = run_command(show_command(unit), env=env)
    if command_state(result) != "PASS":
        return UnitObservation(family, command_state(result), variant_code=detected_variant)
    values = parse_properties(result.output)
    if values is None:
        return UnitObservation(family, "INVALID_PROPERTIES", variant_code=detected_variant)
    if values["Id"] != unit:
        return UnitObservation(family, "IDENTITY_MISMATCH", variant_code=detected_variant)
    slice_value = slice_code(values["Slice"])
    oom_value = oom_code(values["ManagedOOMPreference"])
    cat_code, expected_slice, expected_oom = catalogue_expectation(
        unit, unit_type, module, catalogue, patterns
    )
    if cat_code == "ERROR":
        alignment = "UNVERIFIED"
    elif cat_code == "UNDECLARED":
        alignment = "UNDECLARED"
    elif slice_value in {"UNAVAILABLE", "OTHER"} or oom_value in {"UNAVAILABLE", "OTHER"}:
        alignment = "UNVERIFIED"
    else:
        alignment = "ALIGNED" if (slice_value, oom_value) == (expected_slice, expected_oom) else "DIVERGENT"
    return UnitObservation(
        family=family,
        query_state="PASS",
        load_state=load_code(values["LoadState"]),
        active_state=active_code(values["ActiveState"]),
        slice_code=slice_value,
        oom_code=oom_value,
        catalogue_code=cat_code,
        alignment_code=alignment,
        variant_code=detected_variant,
    )


def scan_units(
    unit_type: str,
    *,
    env: dict[str, str],
    module: Any,
    catalogue: dict[str, Any],
    patterns: list[tuple[str, str, str]],
) -> tuple[str, list[UnitObservation], int]:
    listed = run_command(list_command(unit_type), env=env)
    state = command_state(listed)
    if state != "PASS":
        return state, [], 0
    if len(listed.output.splitlines()) > MAX_LIST_LINES:
        return "OUTPUT_LIMIT", [], 0
    suffix = "." + unit_type
    units = parse_unit_listing(listed.output, suffix)
    matched: list[tuple[str, str]] = []
    unclassified = 0
    for unit in units:
        family = identify_family(unit, unit_type)
        if family is not None:
            matched.append((unit, family))
        elif unit_type == "scope" and unit != "init.scope":
            unclassified += 1
    if len(matched) > MAX_MATCHED_UNITS:
        return "MATCH_LIMIT", [], unclassified
    observations = [
        observe_unit(
            unit,
            unit_type,
            family,
            env=env,
            module=module,
            catalogue=catalogue,
            patterns=patterns,
        )
        for unit, family in matched
    ]
    return "PASS", observations, unclassified


def aggregate(observations: list[UnitObservation], unit_type: str) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for family in FAMILIES:
        records = [item for item in observations if item.family == family]
        counts = {
            "count": len(records),
            "query_failed": sum(item.query_state != "PASS" for item in records),
            "active": sum(item.active_state == "ACTIVE" for item in records),
            "inactive": sum(item.active_state == "INACTIVE" for item in records),
            "failed": sum(item.active_state == "FAILED" for item in records),
            "catalogue_explicit": sum(item.catalogue_code == "EXPLICIT" for item in records),
            "catalogue_default_service": sum(item.catalogue_code == "DEFAULT_SERVICE" for item in records),
            "catalogue_default_scope": sum(item.catalogue_code == "DEFAULT_SCOPE" for item in records),
            "catalogue_undeclared": sum(item.catalogue_code == "UNDECLARED" for item in records),
            "alignment_aligned": sum(item.alignment_code == "ALIGNED" for item in records),
            "alignment_divergent": sum(item.alignment_code == "DIVERGENT" for item in records),
            "alignment_undeclared": sum(item.alignment_code == "UNDECLARED" for item in records),
            "alignment_unverified": sum(item.alignment_code == "UNVERIFIED" for item in records),
        }
        for bucket in SLICE_BUCKETS:
            counts["slice_" + bucket.lower()] = sum(item.slice_code == bucket for item in records)
        for bucket in OOM_BUCKETS:
            counts["oom_" + bucket.lower()] = sum(item.oom_code == bucket for item in records)
        variants = VARIANT_CODES.get((unit_type, family))
        if variants is not None:
            for bucket in (*variants, "UNCLASSIFIED"):
                counts["variant_" + bucket.lower()] = sum(
                    item.variant_code == bucket for item in records
                )
        result[family] = counts
    return result


def render_report(
    *,
    collected_at: str,
    environment: str,
    catalogue_state: str,
    scope_state: str,
    scope_observations: list[UnitObservation],
    unclassified_scopes: int,
    service_state: str,
    service_observations: list[UnitObservation],
) -> str:
    scope_counts = aggregate(scope_observations, "scope")
    service_counts = aggregate(service_observations, "service")
    query_failures = sum(x["query_failed"] for x in scope_counts.values()) + sum(
        x["query_failed"] for x in service_counts.values()
    )
    overall = (
        environment == "READY"
        and catalogue_state == "PASS"
        and scope_state == "PASS"
        and service_state == "PASS"
        and query_failures == 0
    )
    lines = [
        "AUDITORIA SANITIZADA — SCOPES E SERVIÇOS TRANSITÓRIOS",
        f"Coletado em UTC: {collected_at}",
        "Escopo: systemd --user; somente unidades carregadas que correspondem a padrões allowlisted.",
        "",
        "PRÉ-CONDIÇÕES",
        f"user_manager_environment: {environment}",
        f"catalogue_validation: {catalogue_state}",
        "",
        "SCOPES",
        f"scope_scan: {scope_state}",
        f"scope_matched_total: {len(scope_observations)}",
        f"scope_unclassified_total: {unclassified_scopes}",
        "",
    ]
    for family in FAMILIES:
        counts = scope_counts[family]
        lines.append(f"scope_{family}_count: {counts['count']}")
        lines.append(f"scope_{family}_query_failed: {counts['query_failed']}")
        variants = VARIANT_CODES.get(("scope", family))
        if variants is not None:
            lines.append(
                f"scope_{family}_variant_distribution: " +
                ",".join(
                    f"{code}={counts['variant_' + code.lower()]}"
                    for code in (*variants, "UNCLASSIFIED")
                )
            )
        lines.append(f"scope_{family}_active: {counts['active']}")
        lines.append(f"scope_{family}_inactive: {counts['inactive']}")
        lines.append(f"scope_{family}_failed: {counts['failed']}")
        lines.append(f"scope_{family}_catalogue_explicit: {counts['catalogue_explicit']}")
        lines.append(f"scope_{family}_catalogue_default: {counts['catalogue_default_scope']}")
        lines.append(f"scope_{family}_catalogue_undeclared: {counts['catalogue_undeclared']}")
        lines.append(f"scope_{family}_policy_aligned: {counts['alignment_aligned']}")
        lines.append(f"scope_{family}_policy_divergent: {counts['alignment_divergent']}")
        lines.append(
            f"scope_{family}_slice_distribution: " +
            ",".join(f"{key}={counts['slice_' + key.lower()]}" for key in SLICE_BUCKETS)
        )
        lines.append(
            f"scope_{family}_oom_distribution: " +
            ",".join(f"{key}={counts['oom_' + key.lower()]}" for key in OOM_BUCKETS)
        )
    lines.extend(["", "SERVIÇOS", f"service_scan: {service_state}", f"service_matched_total: {len(service_observations)}", ""])
    for family in FAMILIES:
        counts = service_counts[family]
        lines.append(f"service_{family}_count: {counts['count']}")
        lines.append(f"service_{family}_query_failed: {counts['query_failed']}")
        lines.append(f"service_{family}_active: {counts['active']}")
        variants = VARIANT_CODES.get(("service", family))
        if variants is not None:
            lines.append(
                f"service_{family}_variant_distribution: " +
                ",".join(
                    f"{code}={counts['variant_' + code.lower()]}"
                    for code in (*variants, "UNCLASSIFIED")
                )
            )
        lines.append(f"service_{family}_catalogue_explicit: {counts['catalogue_explicit']}")
        lines.append(f"service_{family}_catalogue_default: {counts['catalogue_default_service']}")
        lines.append(f"service_{family}_policy_aligned: {counts['alignment_aligned']}")
        lines.append(f"service_{family}_policy_divergent: {counts['alignment_divergent']}")
        lines.append(
            f"service_{family}_slice_distribution: " +
            ",".join(f"{key}={counts['slice_' + key.lower()]}" for key in SLICE_BUCKETS)
        )
        lines.append(
            f"service_{family}_oom_distribution: " +
            ",".join(f"{key}={counts['oom_' + key.lower()]}" for key in OOM_BUCKETS)
        )
    lines.extend([
        "",
        "GARANTIAS DE PRIVACIDADE E ESCOPO",
        "unit_names_written: NO",
        "dynamic_unit_identifiers_or_pids_written: NO",
        "unit_descriptions_or_process_arguments_written: NO",
        "control_group_paths_or_environment_values_written: NO",
        "raw_systemctl_output_written: NO",
        "non_allowlisted_unit_names_written: NO",
        "unit_variant_codes_written: FIXED_ALLOWLIST_ENUMS_ONLY",
        "system_manager_or_root_commands_invoked: NO",
        "persistent_configuration_or_runtime_state_changed: NO",
        "install_or_rollback_attempted: NO",
        "RESULTADO_GLOBAL: " + ("PASS" if overall else "FAIL"),
        "",
        "INTERPRETAÇÃO",
        "- A coleta é uma fotografia das unidades carregadas no gerenciador do usuário neste instante.",
        "- Contagem zero significa apenas que nenhum match estava carregado nesta coleta; não prova ausência histórica.",
        "- Chromium/Firefox usam distribuições de variantes com códigos fixos; nenhum identificador dinâmico é preservado.",
        "- Scopes app-* sem override explícito usam o grupo default_group e são contabilizados como DEFAULT_SCOPE; serviços app-* usam DEFAULT_SERVICE.",
        "- Unidades fora de app- sem padrão explícito continuam não declaradas; nomes/IDs dinâmicos não são gravados.",
        "- Diferenças entre Slice/ManagedOOMPreference e a política do catálogo são evidência para revisão, não uma autorização para alterar o TOML.",
        "- A auditoria observa unidades systemd; não enumera processos KIO nem infere workers sem unidade allowlisted.",
        "- Unidades não reconhecidas são descartadas individualmente; somente a contagem agregada de scopes não classificados é preservada.",
        "- Nenhuma unidade é iniciada, parada, recarregada ou modificada.",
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


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    account = pwd.getpwuid(os.getuid())
    home = Path(os.environ.get("HOME") or account.pw_dir).expanduser()
    if not home.is_absolute() or "\n" in str(home):
        raise RuntimeError("unsafe home context")
    env = minimal_environment(home)
    env_status = environment_state(env)
    catalogue_state, module, catalogue, patterns = load_catalogue()
    if env_status != "READY" or catalogue_state != "PASS":
        return render_report(
            collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            environment=env_status,
            catalogue_state=catalogue_state,
            scope_state="NOT_RUN",
            scope_observations=[],
            unclassified_scopes=0,
            service_state="NOT_RUN",
            service_observations=[],
        )
    scope_state, scope_observations, unclassified = scan_units(
        "scope", env=env, module=module, catalogue=catalogue, patterns=patterns
    )
    service_state, service_observations, _ = scan_units(
        "service", env=env, module=module, catalogue=catalogue, patterns=patterns
    )
    return render_report(
        collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        environment=env_status,
        catalogue_state=catalogue_state,
        scope_state=scope_state,
        scope_observations=scope_observations,
        unclassified_scopes=unclassified,
        service_state=service_state,
        service_observations=service_observations,
    )


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: auditoria não concluída ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma unidade, configuração persistente ou controle runtime foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
