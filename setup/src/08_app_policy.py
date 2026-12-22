#!/usr/bin/env python3
# setup-runner: manual
"""Manage the systemd application-policy catalogue and generate user drop-ins.

No third-party Python packages are required (Python 3.11+ for tomllib).
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CATALOG = SCRIPT_DIR.parent / "data" / "app-policy.toml"
HOME = Path(os.environ.get("HOME", str(Path.home()))).expanduser()
DEFAULT_SYSTEMD_DIR = HOME / ".config/systemd/user"
DEFAULT_STATE_DIR = HOME / ".local/state/hypr-setup/app-policy"
DEFAULT_DROPIN_BASENAME = "10-cachyos-app-defaults.conf"
DROPIN_BASENAME = "90-cachyos-app-policy.conf"
MANIFEST_NAME = "manifest.json"
TRANSACTION_NAME = "last-transaction.json"
CATALOG_VERSION = 1
MANIFEST_VERSION = 1

# This is the exact legacy file created by 12_configurar-kando-session-slice.sh.
# It is removed only after the catalogue's Kando scope rule has been generated,
# and its content is preserved in the transaction/manifest for rollback.
LEGACY_KANDO_SCOPE_REL = "app-menu.kando.Kando-.scope.d/20-session-graphical.conf"
LEGACY_KANDO_SCOPE_CONTENT = "[Scope]\nSlice=session-graphical.slice\n"

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - guarded at runtime
    tomllib = None  # type: ignore[assignment]


class PolicyError(Exception):
    pass


def info(message: str) -> None:
    print(message)


def fail(message: str, code: int = 1) -> None:
    raise PolicyError(message)


def acquire_catalogue_lock(catalog_path: Path, *, exclusive: bool) -> int:
    """Lock the existing catalogue directory without creating a lock file."""
    directory = catalog_path.expanduser().absolute().parent
    flags = (
        os.O_RDONLY
        | getattr(os, "O_DIRECTORY", 0)
        | getattr(os, "O_CLOEXEC", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    try:
        fd = os.open(directory, flags)
    except OSError as exc:
        fail(f"Cannot open catalogue directory for coordination: {directory}: {exc}")
    lock_mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    try:
        fcntl.flock(fd, lock_mode | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        fail("Another app-policy operation is already using this catalogue.")
    except OSError as exc:
        os.close(fd)
        fail(f"Cannot lock catalogue directory {directory}: {exc}")
    return fd


def release_catalogue_lock(fd: int) -> None:
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def atomic_write(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        fail(f"Refusing to write through a symlinked directory: {path.parent}")
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
        try:
            dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        finally:
            raise


def safe_read_file(path: Path) -> str | None:
    if path.is_symlink():
        fail(f"Refusing to follow a symlink: {path}")
    if not path.exists():
        return None
    if not path.is_file():
        fail(f"Expected a regular file, found another object: {path}")
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        fail(f"Cannot read {path}: {exc}")


def safe_relpath(value: str) -> Path:
    rel = Path(value)
    if rel.is_absolute() or not value or ".." in rel.parts or rel.as_posix() != value:
        fail(f"Unsafe path in policy manifest: {value!r}")
    return rel


def toml_string(value: str) -> str:
    # JSON basic strings are valid TOML basic strings for the characters used here.
    return json.dumps(value, ensure_ascii=False)


def render_catalog(data: dict[str, Any]) -> str:
    lines = [
        "# Application placement policy — source of truth.",
        "# Edit with ./app-policy.py or edit this TOML and run sync --dry-run.",
        "# Generated systemd drop-ins must not be edited manually.",
        "",
        f"version = {CATALOG_VERSION}",
        f"default_group = {toml_string(data['default_group'])}",
        "",
    ]
    for group_id, group in data["groups"].items():
        lines.extend(
            [
                f"[groups.{group_id}]",
                f"slice = {toml_string(group['slice'])}",
                f"oom_preference = {toml_string(group['oom_preference'])}",
            ]
        )
        if group.get("description"):
            lines.append(f"description = {toml_string(group['description'])}")
        lines.append("")

    for app in sorted(data["applications"], key=lambda item: item["id"]):
        lines.extend(
            [
                "[[applications]]",
                f"id = {toml_string(app['id'])}",
                f"name = {toml_string(app['name'])}",
                f"group = {toml_string(app['group'])}",
                "service_units = [",
            ]
        )
        for unit in app.get("service_units", []):
            lines.append(f"    {toml_string(unit)},")
        lines.extend(["]", "scope_units = ["])
        for unit in app.get("scope_units", []):
            lines.append(f"    {toml_string(unit)},")
        lines.append("]")
        if app.get("notes"):
            lines.append(f"notes = {toml_string(app['notes'])}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def valid_unit_pattern(unit: str, kind: str) -> bool:
    if not isinstance(unit, str):
        return False
    suffix = ".service" if kind == "service" else ".scope" if kind == "scope" else None
    if suffix is None or not unit.endswith(suffix):
        return False
    if not re.fullmatch(r"(?:[A-Za-z0-9:_.@-]|\\x[0-9A-Fa-f]{2})+\.(?:service|scope)", unit):
        return False
    if unit in {"app-.service", "app-.scope"}:
        return False
    stem = unit[:-len(suffix)]
    if not stem or stem.count("@") > 1:
        return False
    # Any valid app-created systemd name is accepted, not just app-* names.
    # Exact units, @-templates and dash-prefix directories are supported;
    # shell globs and arbitrary regular expressions are deliberately rejected.
    return True


def pattern_class(pattern: str, kind: str) -> str:
    suffix = ".service" if kind == "service" else ".scope"
    stem = pattern[:-len(suffix)]
    if stem.endswith("@"):
        return "template"
    if stem.endswith("-"):
        return "prefix"
    return "exact"


def patterns_overlap(left: str, right: str, kind: str) -> bool:
    """Return whether two registered patterns can match the same unit name."""
    left_sample = sample_unit_for_pattern(left, kind)
    right_sample = sample_unit_for_pattern(right, kind)
    return (
        pattern_specificity(left_sample, right, kind) is not None
        or pattern_specificity(right_sample, left, kind) is not None
    )


def validate_catalog(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    allowed_root = {"version", "default_group", "groups", "applications"}
    unknown_root = set(data) - allowed_root
    if unknown_root:
        errors.append(f"Unknown top-level catalogue keys: {sorted(unknown_root)}")
    if data.get("version") != CATALOG_VERSION:
        errors.append(f"Unsupported catalogue version: {data.get('version')!r}")
    groups = data.get("groups")
    if not isinstance(groups, dict) or not groups:
        errors.append("[groups] must contain at least one group")
        groups = {}
    if data.get("default_group") not in groups:
        errors.append("default_group must reference a declared group")

    for group_id, group in groups.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", group_id):
            errors.append(f"Invalid group ID: {group_id!r}")
        if not isinstance(group, dict):
            errors.append(f"Group {group_id!r} must be a table")
            continue
        unknown_group = set(group) - {"slice", "oom_preference", "description"}
        if unknown_group:
            errors.append(f"Group {group_id!r} has unknown keys: {sorted(unknown_group)}")
        slice_name = group.get("slice")
        preference = group.get("oom_preference")
        if not isinstance(slice_name, str) or not re.fullmatch(r"[A-Za-z0-9_.@:-]+\.slice", slice_name):
            errors.append(f"Group {group_id!r} has an invalid slice name: {slice_name!r}")
        if preference not in {"none", "avoid", "omit"}:
            errors.append(f"Group {group_id!r} has invalid oom_preference: {preference!r}")

    applications = data.get("applications")
    if not isinstance(applications, list):
        errors.append("applications must be an array of tables")
        applications = []

    seen_ids: set[str] = set()
    seen_units: dict[tuple[str, str], tuple[str, str]] = {}
    for index, app in enumerate(applications):
        label = f"applications[{index}]"
        if not isinstance(app, dict):
            errors.append(f"{label} must be a table")
            continue
        unknown_app = set(app) - {"id", "name", "group", "service_units", "scope_units", "notes"}
        if unknown_app:
            errors.append(f"{label}: unknown keys: {sorted(unknown_app)}")
        app_id, name, group_id = app.get("id"), app.get("name"), app.get("group")
        if not isinstance(app_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]*", app_id):
            errors.append(f"{label}: invalid id {app_id!r}")
        elif app_id in seen_ids:
            errors.append(f"Duplicate application id: {app_id}")
        else:
            seen_ids.add(app_id)
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{label}: name must be a non-empty string")
        if group_id not in groups:
            errors.append(f"{label}: unknown group {group_id!r}")

        for kind, field in (("service", "service_units"), ("scope", "scope_units")):
            units = app.get(field, [])
            if not isinstance(units, list) or any(not isinstance(unit, str) for unit in units):
                errors.append(f"{label}: {field} must be an array of strings")
                continue
            if len(units) != len(set(units)):
                errors.append(f"{label}: duplicate entries in {field}")
            for unit in units:
                if not valid_unit_pattern(unit, kind):
                    errors.append(f"{label}: invalid {kind} unit/template/prefix: {unit!r}")
                    continue
                key = (kind, unit)
                if key in seen_units:
                    previous_app, previous_group = seen_units[key]
                    errors.append(
                        f"{kind} pattern {unit!r} is assigned more than once: "
                        f"{previous_app} ({previous_group}) and {app_id} ({group_id})"
                    )
                else:
                    seen_units[key] = (str(app_id), str(group_id))

    # Overlapping dash-prefix rules are safe when they assign different groups:
    # systemd explicitly documents that an equally named drop-in further down
    # the dash-prefix hierarchy overrides the more generic one. Mixed overlaps
    # (template vs dash-prefix, exact vs template/prefix) are rejected across
    # groups because their combined lookup order is not treated as an intuitive
    # "longest pattern wins" rule. Avoid ambiguity rather than guess.
    registered: list[tuple[str, str, str, str]] = []
    for app in applications:
        if not isinstance(app, dict):
            continue
        group_id = str(app.get("group", ""))
        app_id = str(app.get("id", "?"))
        for field, kind in (("service_units", "service"), ("scope_units", "scope")):
            for pattern in app.get(field, []) if isinstance(app.get(field, []), list) else []:
                if isinstance(pattern, str) and valid_unit_pattern(pattern, kind):
                    registered.append((kind, pattern, group_id, app_id))
    for index, (kind, left, left_group, left_app) in enumerate(registered):
        for other_kind, right, right_group, right_app in registered[index + 1:]:
            if kind != other_kind or left_group == right_group:
                continue
            if not patterns_overlap(left, right, kind):
                continue
            if pattern_class(left, kind) == "prefix" and pattern_class(right, kind) == "prefix":
                continue
            errors.append(
                f"Ambiguous overlapping {kind} rules across groups: {left!r} "
                f"({left_app}/{left_group}) and {right!r} ({right_app}/{right_group}). "
                "Use dash-prefix rules for hierarchical cross-group overrides, or make the unit patterns non-overlapping."
            )

    return errors


def load_catalog(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        fail(f"Refusing symlinked catalogue: {path}")
    if tomllib is None:
        fail("Python 3.11+ is required (the standard-library tomllib module is missing).")
    try:
        raw = path.read_bytes()
    except OSError as exc:
        fail(f"Cannot read catalogue {path}: {exc}")
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except Exception as exc:
        fail(f"Invalid TOML in {path}: {exc}")
    if not isinstance(data, dict):
        fail("Catalogue root must be a TOML table")
    errors = validate_catalog(data)
    if errors:
        fail("Catalogue validation failed:\n  - " + "\n  - ".join(errors))
    return data


def catalogue_backup(path: Path, state_dir: Path) -> None:
    if state_dir.is_symlink():
        fail(f"Refusing symlinked state directory: {state_dir}")
    if state_dir.exists() and not state_dir.is_dir():
        fail(f"State path is not a directory: {state_dir}")
    if not path.exists():
        return
    backup_dir = state_dir / "catalog-backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup = backup_dir / f"{path.name}.{stamp}.bak"
    shutil.copy2(path, backup)
    os.chmod(backup, 0o600)
    info(f"Backup do catálogo: {backup}")


def write_catalog(path: Path, state_dir: Path, data: dict[str, Any]) -> None:
    if path.is_symlink():
        fail(f"Refusing to modify a symlinked catalogue: {path}")
    errors = validate_catalog(data)
    if errors:
        fail("A alteração produziria um catálogo inválido:\n  - " + "\n  - ".join(errors))
    catalogue_backup(path, state_dir)
    atomic_write(path, render_catalog(data), 0o644)
    info(f"Catálogo atualizado: {path}")


def load_manifest(path: Path) -> dict[str, Any] | None:
    raw = safe_read_file(path)
    if raw is None:
        return None
    try:
        manifest = json.loads(raw)
    except json.JSONDecodeError as exc:
        fail(f"Manifesto inválido ({path}): {exc}")
    if not isinstance(manifest, dict) or manifest.get("format") != MANIFEST_VERSION:
        fail(f"Formato de manifesto desconhecido: {path}")
    if not isinstance(manifest.get("files"), dict) or not isinstance(manifest.get("legacy_removed", {}), dict):
        fail(f"Manifesto malformado: {path}")
    for rel, item in manifest["files"].items():
        safe_relpath(rel)
        if not isinstance(item, dict) or not isinstance(item.get("content"), str):
            fail(f"Entrada inválida no manifesto: {rel}")
        if item.get("sha256") != sha256_text(item["content"]):
            fail(f"Hash interno inválido no manifesto: {rel}")
    for rel, item in manifest.get("legacy_removed", {}).items():
        safe_relpath(rel)
        if not isinstance(item, dict) or not isinstance(item.get("content"), str):
            fail(f"Backup legado inválido no manifesto: {rel}")
        if item.get("sha256") != sha256_text(item["content"]):
            fail(f"Hash inválido no backup legado: {rel}")
    return manifest


def manifest_text(manifest: dict[str, Any]) -> str:
    return json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def transaction_text(transaction: dict[str, Any]) -> str:
    return json.dumps(transaction, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def target_path(root: Path, rel: str) -> Path:
    safe = safe_relpath(rel)
    target = root / safe
    # Resolve the parent only; the final file may not exist yet.
    try:
        target.parent.resolve(strict=False).relative_to(root.resolve(strict=False))
    except ValueError:
        fail(f"Drop-in path escapes the user systemd directory: {rel}")
    return target


def check_safe_parent(root: Path, target: Path, create: bool = False) -> None:
    if root.is_symlink():
        fail(f"Refusing symlinked systemd configuration directory: {root}")
    if root.exists() and not root.is_dir():
        fail(f"Systemd configuration path is not a directory: {root}")
    if create:
        root.mkdir(parents=True, exist_ok=True)
    relative_parent = target.parent.relative_to(root)
    current = root
    for part in relative_parent.parts:
        current = current / part
        if current.is_symlink():
            fail(f"Refusing symlinked drop-in directory: {current}")
        if current.exists() and not current.is_dir():
            fail(f"Drop-in path component is not a directory: {current}")
        if create and not current.exists():
            current.mkdir(mode=0o755)


def policy_content(unit_type: str, group: dict[str, str]) -> str:
    section = "Service" if unit_type == "service" else "Scope"
    return (
        "# Managed by setup/app-policy.py. Do not edit this generated file.\n"
        f"[{section}]\n"
        f"Slice={group['slice']}\n"
        f"ManagedOOMPreference={group['oom_preference']}\n"
    )


def sample_unit_for_pattern(pattern: str, kind: str) -> str:
    suffix = ".service" if kind == "service" else ".scope"
    stem = pattern[:-len(suffix)]
    if stem.endswith("@"):
        return f"{stem}policy-instance{suffix}"
    if stem.endswith("-"):
        return f"{stem}policy-instance{suffix}"
    return pattern


def needs_specific_default_override(
    pattern: str, patterns: list[tuple[str, str, str]], default_group: str
) -> bool:
    sample = sample_unit_for_pattern(pattern, "service")
    own_score = pattern_specificity(sample, pattern, "service")
    if own_score is None:
        return False
    for kind, other_pattern, other_group in patterns:
        if kind != "service" or other_group == default_group or other_pattern == pattern:
            continue
        other_score = pattern_specificity(sample, other_pattern, "service")
        if other_score is not None and other_score < own_score:
            return True
    return False


def build_desired(data: dict[str, Any]) -> tuple[dict[str, str], dict[tuple[str, str], str]]:
    default_id = data["default_group"]
    default_group = data["groups"][default_id]
    desired: dict[str, str] = {}
    unit_groups: dict[tuple[str, str], str] = {}
    catalog_patterns: list[tuple[str, str, str]] = []
    for app in data["applications"]:
        for unit in app.get("service_units", []):
            catalog_patterns.append(("service", unit, app["group"]))
        for unit in app.get("scope_units", []):
            catalog_patterns.append(("scope", unit, app["group"]))

    # Generic service rule: catches systemd-created app-*.service units from
    # Hyprland/runapp, KIO, and other launchers. This exact prefix rule was
    # experimentally confirmed on the target systemd 262 installation.
    generic_rel = f"app-.service.d/{DEFAULT_DROPIN_BASENAME}"
    desired[generic_rel] = policy_content("service", default_group)

    for app in data["applications"]:
        group_id = app["group"]
        group = data["groups"][group_id]
        for unit in app.get("service_units", []):
            unit_groups[("service", unit)] = group_id
            # Non-default groups always need a specific override. A default-group
            # pattern also needs one when a broader non-default dash-prefix rule
            # would otherwise capture it. These app-specific prefix rules share
            # one basename so systemd's documented dash-prefix precedence applies.
            generic_covers = unit.startswith("app-")
            if (
                group_id != default_id
                or not generic_covers
                or needs_specific_default_override(unit, catalog_patterns, default_id)
            ):
                desired[f"{unit}.d/{DROPIN_BASENAME}"] = policy_content("service", group)
        for unit in app.get("scope_units", []):
            unit_groups[("scope", unit)] = group_id
            # Generic scope-prefix handling has not been tested. Generate only
            # explicit scope/template/prefix rules listed in the catalogue.
            desired[f"{unit}.d/{DROPIN_BASENAME}"] = policy_content("scope", group)

    return desired, unit_groups


def identify_pending(data: dict[str, Any]) -> list[dict[str, str]]:
    default_id = data["default_group"]
    pending: list[dict[str, str]] = []
    for app in data["applications"]:
        if app["group"] != default_id and not app.get("service_units") and not app.get("scope_units"):
            pending.append({"id": app["id"], "name": app["name"], "group": app["group"]})
    return pending


def validate_existing_state(
    root: Path,
    old_manifest: dict[str, Any] | None,
    desired: dict[str, str],
    legacy_cleanup: dict[str, str],
) -> tuple[dict[str, str | None], dict[str, str | None]]:
    old_files = old_manifest["files"] if old_manifest else {}
    paths = set(old_files) | set(desired) | set(legacy_cleanup)
    before: dict[str, str | None] = {}
    after: dict[str, str | None] = {}

    for rel in sorted(paths):
        target = target_path(root, rel)
        check_safe_parent(root, target)
        current = safe_read_file(target)
        before[rel] = current

        if rel in old_files:
            expected_old = old_files[rel]["content"]
            if current is not None and current != expected_old:
                fail(
                    f"Arquivo gerenciado foi alterado externamente; preservando-o e abortando:\n"
                    f"  {target}\nRevise manualmente ou restaure o conteúdo esperado."
                )
        elif rel in desired and current is not None:
            fail(
                f"Conflito: o destino já existe e não pertence ao manifesto deste gerador:\n  {target}\n"
                "Nada será sobrescrito. Renomeie/revise o arquivo manualmente antes de sincronizar."
            )

        if rel in legacy_cleanup:
            expected_legacy = legacy_cleanup[rel]
            if current is not None and current != expected_legacy:
                fail(
                    f"Drop-in legado do Kando tem conteúdo inesperado; não será removido:\n  {target}"
                )
            after[rel] = None
        elif rel in desired:
            after[rel] = desired[rel]
        else:
            after[rel] = None

    return before, after


def pattern_specificity(unit: str, pattern: str, kind: str) -> int | None:
    suffix = ".service" if kind == "service" else ".scope"
    if not pattern.endswith(suffix) or not unit.endswith(suffix):
        return None
    if unit == pattern:
        return 1_000_000 + len(pattern)
    stem = pattern[:-len(suffix)]
    if stem.endswith("@"):  # template, e.g. app-qimgv@.service
        prefix = stem
        if unit.startswith(prefix) and len(unit) > len(prefix) + len(suffix):
            return 500_000 + len(prefix)
        return None
    if stem.endswith("-"):  # systemd dash-prefix drop-in, e.g. app-menu.kando.Kando-.scope
        if unit.startswith(stem) and len(unit) > len(stem) + len(suffix):
            return 100_000 + len(stem)
        return None
    return None


def select_matching_pattern(
    unit: str, kind: str, patterns: list[tuple[str, str, str]]
) -> tuple[str, str] | None:
    matches: list[tuple[int, str, str]] = []
    for pattern_kind, pattern, group_id in patterns:
        if pattern_kind != kind:
            continue
        score = pattern_specificity(unit, pattern, kind)
        if score is not None:
            matches.append((score, pattern, group_id))
    if not matches:
        return None
    best_score = max(item[0] for item in matches)
    best = [item for item in matches if item[0] == best_score]
    groups = {item[2] for item in best}
    if len(groups) > 1:
        fail(f"Unidade {unit} tem padrões igualmente específicos em grupos diferentes: {sorted(groups)}")
    _, pattern, group_id = best[0]
    return pattern, group_id


def systemctl_call(args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    command = ["systemctl", "--user", "--no-pager", *args]
    try:
        result = subprocess.run(command, text=True, capture_output=True, check=False)
    except FileNotFoundError:
        fail("systemctl não foi encontrado.")
    if check and result.returncode != 0:
        fail(f"Comando falhou ({shlex.join(command)}):\n{result.stderr.strip() or result.stdout.strip()}")
    return result


def list_user_units() -> list[str]:
    units: list[str] = []
    for unit_type in ("service", "scope"):
        result = systemctl_call(["list-units", "--all", f"--type={unit_type}", "--plain", "--no-legend"])
        for line in result.stdout.splitlines():
            fields = line.split()
            if fields:
                unit = fields[0]
                if unit.endswith(f".{unit_type}"):
                    units.append(unit)
    return sorted(set(units))


def show_unit_properties(unit: str) -> dict[str, str]:
    result = systemctl_call(
        ["show", unit, "-p", "Id", "-p", "MainPID", "-p", "ControlGroup", "-p", "Slice",
         "-p", "ManagedOOMPreference", "-p", "DropInPaths", "-p", "Description"],
        check=False,
    )
    props: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            props[key] = value
    return props


def validate_live_units(
    data: dict[str, Any],
    desired: dict[str, str],
    previously_loaded: set[str],
    systemd_dir: Path,
) -> list[str]:
    warnings: list[str] = []
    default_id = data["default_group"]
    default_group = data["groups"][default_id]
    patterns: list[tuple[str, str, str]] = []
    for app in data["applications"]:
        group = app["group"]
        for pattern in app.get("service_units", []):
            patterns.append(("service", pattern, group))
        for pattern in app.get("scope_units", []):
            patterns.append(("scope", pattern, group))

    for unit in list_user_units():
        unit_type = "service" if unit.endswith(".service") else "scope"
        match = select_matching_pattern(unit, unit_type, patterns)
        generic_service = unit_type == "service" and unit.startswith("app-")
        # The app-.service.d rule handles all app-*.service units. Other
        # launcher-specific names are verified only when explicitly catalogued.
        if match is None and not generic_service:
            continue
        group_id = match[1] if match else default_id
        expected_group = data["groups"][group_id]

        # Scopes have no generic rule; only explicit scope templates/prefixes
        # are managed and checked.
        if unit_type == "scope" and match is None:
            continue
        if match:
            pattern = match[0]
            specific_rel = f"{pattern}.d/{DROPIN_BASENAME}"
            if unit_type == "service" and unit.startswith("app-") and group_id == default_id and specific_rel not in desired:
                expected_rel = f"app-.service.d/{DEFAULT_DROPIN_BASENAME}"
            else:
                expected_rel = specific_rel
        else:
            expected_rel = f"app-.service.d/{DEFAULT_DROPIN_BASENAME}"

        props = show_unit_properties(unit)
        if not props.get("Id"):
            continue
        loaded_before = unit in previously_loaded
        expected_path = str(systemd_dir / expected_rel)
        dropins = props.get("DropInPaths", "").split()
        has_expected = expected_path in dropins
        values_match = (
            props.get("Slice") == expected_group["slice"]
            and props.get("ManagedOOMPreference") == expected_group["oom_preference"]
        )

        if loaded_before and (not has_expected or not values_match):
            warnings.append(
                f"{unit}: já estava carregada antes da sincronização; a próxima instância deverá receber "
                f"{expected_group['slice']} / {expected_group['oom_preference']} (reinicie o aplicativo para testar)."
            )
            continue
        if not has_expected or not values_match:
            fail(
                f"A política gerada não ficou efetiva em {unit}.\n"
                f"Esperado: Slice={expected_group['slice']}, "
                f"ManagedOOMPreference={expected_group['oom_preference']}, drop-in={expected_path}\n"
                f"Obtido: Slice={props.get('Slice')}, "
                f"ManagedOOMPreference={props.get('ManagedOOMPreference')}, "
                f"DropInPaths={props.get('DropInPaths')}"
            )
    return warnings


def current_file_state(root: Path, rel: str) -> str | None:
    return safe_read_file(target_path(root, rel))


def restore_transaction(
    root: Path,
    state_dir: Path,
    transaction: dict[str, Any],
    verify_after: bool = True,
) -> None:
    before = transaction.get("before_files")
    after = transaction.get("after_files")
    if not isinstance(before, dict) or not isinstance(after, dict) or set(before) != set(after):
        fail("Manifesto de rollback malformado; nenhuma alteração foi feita.")

    if verify_after:
        for rel in before:
            current = current_file_state(root, rel)
            if current != after[rel] and current != before[rel]:
                fail(
                    f"Rollback recusado: o arquivo mudou depois da sincronização e não corresponde "
                    f"nem ao estado anterior nem ao gerado:\n  {root / safe_relpath(rel)}"
                )

    for rel, content in before.items():
        target = target_path(root, rel)
        check_safe_parent(root, target, create=True)
        if content is None:
            if target.exists():
                target.unlink()
                try:
                    target.parent.rmdir()
                except OSError:
                    pass
        else:
            atomic_write(target, content, 0o644)

    previous_manifest_raw = transaction.get("previous_manifest_raw")
    manifest_path = state_dir / MANIFEST_NAME
    if previous_manifest_raw is None:
        manifest_path.unlink(missing_ok=True)
    else:
        atomic_write(manifest_path, previous_manifest_raw, 0o600)


def capture_loaded_app_units() -> set[str]:
    try:
        return set(list_user_units())
    except PolicyError:
        return set()


def sync_catalogue(
    data: dict[str, Any],
    catalog_path: Path,
    systemd_dir: Path,
    state_dir: Path,
    mode: str,
    no_reload: bool = False,
) -> int:
    manifest_path = state_dir / MANIFEST_NAME
    transaction_path = state_dir / TRANSACTION_NAME
    if state_dir.is_symlink():
        fail(f"Refusing symlinked state directory: {state_dir}")
    if mode == "install":
        state_dir.mkdir(parents=True, exist_ok=True)
    elif state_dir.exists() and not state_dir.is_dir():
        fail(f"State path is not a directory: {state_dir}")

    old_manifest = load_manifest(manifest_path)
    probe_file = systemd_dir / "app-.service.d" / "10-prefix-probe.conf"
    if probe_file.exists() or probe_file.is_symlink():
        fail(f"O drop-in experimental app-.service.d/10-prefix-probe.conf ainda existe: {probe_file}. Remova o teste antes de sincronizar.")
    desired, unit_groups = build_desired(data)
    pending = identify_pending(data)

    # Migrate the historical Kando scope file whenever present. Never delete
    # an unfamiliar/manual file; the exact expected content is checked below.
    legacy_cleanup = {LEGACY_KANDO_SCOPE_REL: LEGACY_KANDO_SCOPE_CONTENT}

    old_txn_raw = safe_read_file(transaction_path)
    old_txn = None
    if old_txn_raw:
        try:
            old_txn = json.loads(old_txn_raw)
        except json.JSONDecodeError:
            fail(f"Última transação de sincronização está corrompida: {transaction_path}")
        if not isinstance(old_txn, dict) or old_txn.get("format") != MANIFEST_VERSION:
            fail(f"Formato de transação desconhecido: {transaction_path}")
        if not old_txn.get("committed", False) and mode == "install":
            fail(
                "Há uma sincronização interrompida anteriormente. Execute `sync --rollback` "
                "antes de tentar outra instalação."
            )

    before, after = validate_existing_state(systemd_dir, old_manifest, desired, legacy_cleanup)

    info(f"Catálogo: {catalog_path}")
    info(f"Diretório systemd: {systemd_dir}")
    info(f"Regra genérica: {systemd_dir / 'app-.service.d' / DEFAULT_DROPIN_BASENAME}")
    info(f"Drop-ins desejados: {len(desired)}")
    info(f"Aplicativos cadastrados: {len(data['applications'])}")
    if pending:
        info("\nPENDÊNCIAS — aplicativos em grupo não padrão sem unidade systemd identificada:")
        for app in pending:
            info(f"  - {app['id']} ({app['name']}): grupo={app['group']}")
        info("  A instalação será bloqueada até registrar pelo menos uma service_units ou scope_units.")

    for rel, content in sorted(desired.items()):
        current = before.get(rel)
        action = "MANTER" if current == content else ("CRIAR" if current is None else "ATUALIZAR")
        info(f"\n[{action}] {systemd_dir / safe_relpath(rel)}")
        if mode == "dry-run":
            print(content, end="")

    removed = sorted(set((old_manifest or {}).get("files", {})) - set(desired))
    for rel in removed:
        info(f"[REMOVER] {systemd_dir / safe_relpath(rel)} (drop-in gerenciado que saiu do catálogo)")
    for rel in legacy_cleanup:
        if before.get(rel) is not None:
            info(f"[MIGRAR/REMOVER] {systemd_dir / safe_relpath(rel)} (drop-in legado conhecido do Kando)")

    if mode == "dry-run":
        info("\nDRY-RUN: nenhum arquivo foi alterado e daemon-reload não foi executado.")
        if pending:
            info("STATUS: ainda não está pronto para instalação; resolva os templates pendentes.")
        else:
            info("STATUS: catálogo completo; instalação disponível.")
        return 0

    if mode == "status":
        if old_manifest is None:
            info("Manifesto: ausente; nenhuma regra gerada está registrada como gerenciada.")
        else:
            info(f"Manifesto: válido; {len(old_manifest['files'])} drop-ins gerenciados.")
            for rel, item in sorted(old_manifest["files"].items()):
                target = target_path(systemd_dir, rel)
                current = safe_read_file(target)
                state = "OK" if current == item["content"] else ("AUSENTE" if current is None else "ALTERADO")
                info(f"  {state:8} {target}")
        if old_txn:
            info(f"Última transação: committed={old_txn.get('committed')} (rollback disponível)")
        return 0

    if pending:
        fail("Instalação bloqueada: há aplicativos prioritários sem nomes de unidades confirmados.")

    if no_reload and systemd_dir == DEFAULT_SYSTEMD_DIR:
        info("AVISO: --no-reload foi solicitado no diretório ativo do usuário; as regras não serão carregadas até daemon-reload.")

    previously_loaded = capture_loaded_app_units() if not no_reload else set()
    previous_manifest_raw = safe_read_file(manifest_path)
    transaction = {
        "format": MANIFEST_VERSION,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "committed": False,
        "previous_manifest_raw": previous_manifest_raw,
        "before_files": before,
        "after_files": after,
    }
    atomic_write(transaction_path, transaction_text(transaction), 0o600)

    try:
        for rel, content in sorted(desired.items()):
            target = target_path(systemd_dir, rel)
            check_safe_parent(systemd_dir, target, create=True)
            if before[rel] != content:
                atomic_write(target, content, 0o644)

        for rel, expected_after in sorted(after.items()):
            if expected_after is None and before[rel] is not None:
                target = target_path(systemd_dir, rel)
                target.unlink()
                try:
                    target.parent.rmdir()
                except OSError:
                    pass

        if not no_reload and systemd_dir == DEFAULT_SYSTEMD_DIR:
            systemctl_call(["daemon-reload"])

        new_legacy = dict((old_manifest or {}).get("legacy_removed", {}))
        for rel in legacy_cleanup:
            old_content = before.get(rel)
            if old_content is not None:
                new_legacy[rel] = {"sha256": sha256_text(old_content), "content": old_content}

        new_manifest = {
            "format": MANIFEST_VERSION,
            "catalog_sha256": sha256_bytes(catalog_path.read_bytes()),
            "dropin_basename": DROPIN_BASENAME,
            "default_group": data["default_group"],
            "files": {
                rel: {"sha256": sha256_text(content), "content": content}
                for rel, content in sorted(desired.items())
            },
            "legacy_removed": new_legacy,
        }
        atomic_write(manifest_path, manifest_text(new_manifest), 0o600)

        warnings: list[str] = []
        if not no_reload and systemd_dir == DEFAULT_SYSTEMD_DIR:
            warnings = validate_live_units(data, desired, previously_loaded, systemd_dir)
        for warning in warnings:
            info(f"AVISO: {warning}")

        transaction["committed"] = True
        atomic_write(transaction_path, transaction_text(transaction), 0o600)
        info("\nSUCCESS: drop-ins sincronizados a partir do catálogo.")
        if warnings:
            info("Unidades já carregadas podem precisar ser reiniciadas para receber a nova Slice.")
        info(f"Manifesto: {manifest_path}")
        info(f"Rollback da última sincronização: {transaction_path}")
        return 0
    except Exception as exc:
        info(f"ERRO durante sincronização: {exc}")
        info("Tentando restaurar o estado anterior...")
        try:
            restore_transaction(systemd_dir, state_dir, transaction, verify_after=False)
            if not no_reload and systemd_dir == DEFAULT_SYSTEMD_DIR:
                systemctl_call(["daemon-reload"])
            transaction_path.unlink(missing_ok=True)
            info("Rollback automático concluído.")
        except Exception as rollback_exc:
            info(f"ERRO: rollback automático incompleto: {rollback_exc}")
            info(f"Preserve o estado e execute `sync --rollback` após inspecionar: {transaction_path}")
        if isinstance(exc, PolicyError):
            raise
        raise PolicyError(str(exc))


def run_rollback(systemd_dir: Path, state_dir: Path, no_reload: bool = False) -> int:
    transaction_path = state_dir / TRANSACTION_NAME
    if state_dir.is_symlink():
        fail(f"Refusing symlinked state directory: {state_dir}")
    if not state_dir.exists():
        info("Não existe transação anterior para reverter.")
        return 0
    if not state_dir.is_dir():
        fail(f"State path is not a directory: {state_dir}")
    raw = safe_read_file(transaction_path)
    if raw is None:
        info("Não existe transação anterior para reverter.")
        return 0
    try:
        transaction = json.loads(raw)
    except json.JSONDecodeError as exc:
        fail(f"Arquivo de transação inválido: {exc}")
    if not isinstance(transaction, dict) or transaction.get("format") != MANIFEST_VERSION:
        fail("Formato de transação desconhecido; rollback recusado.")
    restore_transaction(systemd_dir, state_dir, transaction, verify_after=True)
    if not no_reload and systemd_dir == DEFAULT_SYSTEMD_DIR:
        systemctl_call(["daemon-reload"])
    transaction_path.unlink(missing_ok=True)
    info("Rollback da última sincronização concluído.")
    info("A fonte da verdade (app-policy.toml) não foi alterada.")
    return 0


def command_list_units() -> int:
    units = list_user_units()
    shown = 0
    info("Unidades do gerenciador do usuário relevantes para apps/sessão:")
    for unit in units:
        props = show_unit_properties(unit)
        slice_name = props.get("Slice", "")
        relevant_slice = (
            slice_name == "app.slice"
            or slice_name.startswith("app-")
            or slice_name == "session.slice"
            or slice_name.startswith("session-")
        )
        if not unit.startswith("app-") and not relevant_slice:
            continue
        shown += 1
        info(
            f"{unit}\n"
            f"  Slice={slice_name or '?'}  OOM={props.get('ManagedOOMPreference', '?')}\n"
            f"  MainPID={props.get('MainPID', '?')}  ControlGroup={props.get('ControlGroup', '?')}\n"
            f"  Description={props.get('Description', '?')}"
        )
    if shown == 0:
        info("Nenhuma unidade app-* ou localizada nas slices app/session foi encontrada.")
    return 0


def mutate_catalog(args: argparse.Namespace, catalog_path: Path, state_dir: Path) -> int:
    data = load_catalog(catalog_path)
    apps = data["applications"]
    by_id = {app["id"]: app for app in apps}

    if args.command == "list":
        width = max([len("ID")] + [len(app["id"]) for app in apps])
        info(f"{'ID'.ljust(width)}  {'GRUPO'.ljust(18)}  APLICATIVO / UNIDADES")
        info(f"{'-' * width}  {'-' * 18}  {'-' * 60}")
        for app in sorted(apps, key=lambda item: item["id"]):
            units = app.get("service_units", []) + app.get("scope_units", [])
            if units:
                unit_text = ", ".join(units)
            elif app["group"] == data["default_group"]:
                unit_text = "usa o padrão app-*.service; mapear explicitamente se gerar outro nome/scope"
            else:
                unit_text = "PENDENTE: identificar unidade systemd"
            info(f"{app['id'].ljust(width)}  {app['group'].ljust(18)}  {app['name']} — {unit_text}")
        return 0

    if args.command == "groups":
        for group_id, group in data["groups"].items():
            info(f"{group_id}: slice={group['slice']}, oom_preference={group['oom_preference']}")
            if group.get("description"):
                info(f"  {group['description']}")
        return 0

    if args.command == "validate":
        info(f"Catálogo válido: {len(apps)} aplicativos, {len(data['groups'])} grupos.")
        pending = identify_pending(data)
        if pending:
            info("Aplicativos prioritários ainda sem unidade mapeada:")
            for app in pending:
                info(f"  - {app['id']} ({app['name']}) → {app['group']}")
        return 0

    if args.command == "add":
        if args.id in by_id:
            fail(f"Aplicativo já cadastrado: {args.id}")
        if args.group not in data["groups"]:
            fail(f"Grupo desconhecido: {args.group}")
        app = {
            "id": args.id,
            "name": args.name,
            "group": args.group,
            "service_units": args.service_unit or [],
            "scope_units": args.scope_unit or [],
        }
        if args.notes:
            app["notes"] = args.notes
        apps.append(app)
    elif args.command == "remove":
        if args.id not in by_id:
            fail(f"Aplicativo não encontrado: {args.id}")
        if not args.yes:
            answer = input(f"Remover {args.id} ({by_id[args.id]['name']}) do catálogo? [y/N] ").strip().lower()
            if answer not in {"y", "yes", "s", "sim"}:
                info("Cancelado; catálogo inalterado.")
                return 0
        data["applications"] = [app for app in apps if app["id"] != args.id]
    elif args.command == "set-group":
        if args.id not in by_id:
            fail(f"Aplicativo não encontrado: {args.id}")
        if args.group not in data["groups"]:
            fail(f"Grupo desconhecido: {args.group}")
        by_id[args.id]["group"] = args.group
    elif args.command == "rename":
        if args.id not in by_id:
            fail(f"Aplicativo não encontrado: {args.id}")
        by_id[args.id]["name"] = args.name
    elif args.command == "add-unit":
        if args.id not in by_id:
            fail(f"Aplicativo não encontrado: {args.id}")
        field = "service_units" if args.kind == "service" else "scope_units"
        if not valid_unit_pattern(args.unit, args.kind):
            fail(f"Nome de unidade/template inválido para {args.kind}: {args.unit}")
        for app in apps:
            if args.unit in app.get("service_units", []) or args.unit in app.get("scope_units", []):
                fail(f"A unidade/padrão já está associado ao aplicativo {app['id']}.")
        by_id[args.id].setdefault(field, []).append(args.unit)
    elif args.command == "remove-unit":
        if args.id not in by_id:
            fail(f"Aplicativo não encontrado: {args.id}")
        field = "service_units" if args.kind == "service" else "scope_units"
        if args.unit not in by_id[args.id].get(field, []):
            fail(f"Unidade/padrão não encontrado em {args.id}: {args.unit}")
        by_id[args.id][field].remove(args.unit)
    else:
        fail(f"Comando de catálogo não suportado: {args.command}")

    write_catalog(catalog_path, state_dir, data)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gerencia o catálogo de políticas de aplicativos e sincroniza drop-ins systemd.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Exemplos:\n"
            "  app-policy.py list\n"
            "  app-policy.py add --id nautilus --name 'Files (Nautilus)' --group interactive\n"
            "  app-policy.py add-unit nautilus service 'app-Hyprland-org.gnome.Nautilus@.service'\n"
            "  app-policy.py set-group nautilus graphical\n"
            "  app-policy.py remove nautilus --yes\n"
            "  app-policy.py sync --dry-run\n"
            "  app-policy.py sync --install\n"
            "  app-policy.py units\n"
        ),
    )
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="Caminho do app-policy.toml")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR, help="Estado, manifesto e backups")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="Lista aplicativos e mapeamentos")
    sub.add_parser("groups", help="Lista grupos e políticas")
    sub.add_parser("validate", help="Valida o catálogo")
    sub.add_parser("units", help="Descobre unidades de aplicativos carregadas no gerenciador do usuário")

    add = sub.add_parser("add", help="Adiciona um aplicativo")
    add.add_argument("--id", required=True)
    add.add_argument("--name", required=True)
    add.add_argument("--group", required=True)
    add.add_argument("--service-unit", action="append", default=[])
    add.add_argument("--scope-unit", action="append", default=[])
    add.add_argument("--notes")

    remove = sub.add_parser("remove", help="Remove um aplicativo do catálogo")
    remove.add_argument("id")
    remove.add_argument("--yes", action="store_true", help="Não solicitar confirmação")

    set_group = sub.add_parser("set-group", help="Move um aplicativo para outro grupo")
    set_group.add_argument("id")
    set_group.add_argument("group")

    rename = sub.add_parser("rename", help="Altera o nome descritivo de um aplicativo")
    rename.add_argument("id")
    rename.add_argument("name")

    add_unit = sub.add_parser("add-unit", help="Associa um template/unidade/prefixo ao aplicativo")
    add_unit.add_argument("id")
    add_unit.add_argument("kind", choices=("service", "scope"))
    add_unit.add_argument("unit")

    remove_unit = sub.add_parser("remove-unit", help="Remove uma associação de unidade")
    remove_unit.add_argument("id")
    remove_unit.add_argument("kind", choices=("service", "scope"))
    remove_unit.add_argument("unit")

    sync = sub.add_parser("sync", help="Gera, atualiza e remove os drop-ins gerenciados")
    mode = sync.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--install", action="store_true")
    mode.add_argument("--status", action="store_true")
    mode.add_argument("--rollback", action="store_true")
    sync.add_argument("--systemd-dir", type=Path, default=DEFAULT_SYSTEMD_DIR)
    sync.add_argument("--no-reload", action="store_true", help=argparse.SUPPRESS)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    catalog_path = args.catalog.expanduser()
    state_dir = args.state_dir.expanduser()
    lock_fd: int | None = None

    try:
        if args.command != "units":
            if args.command == "sync":
                exclusive = bool(args.install or args.rollback)
            else:
                exclusive = args.command in {"add", "remove", "set-group", "rename", "add-unit", "remove-unit"}
            lock_fd = acquire_catalogue_lock(catalog_path, exclusive=exclusive)

        if args.command == "units":
            return command_list_units()
        if args.command in {"list", "groups", "validate", "add", "remove", "set-group", "rename", "add-unit", "remove-unit"}:
            return mutate_catalog(args, catalog_path, state_dir)

        systemd_dir = args.systemd_dir.expanduser()
        if args.rollback:
            return run_rollback(systemd_dir, state_dir, no_reload=args.no_reload)
        data = load_catalog(catalog_path)
        mode = "dry-run" if args.dry_run else "install" if args.install else "status"
        return sync_catalogue(data, catalog_path, systemd_dir, state_dir, mode, no_reload=args.no_reload)
    except PolicyError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrompido pelo usuário.", file=sys.stderr)
        return 130
    finally:
        if lock_fd is not None:
            release_catalogue_lock(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
