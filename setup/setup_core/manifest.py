"""Versioned transaction-manifest persistence."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .errors import ConflictError, InstallerError
from .filesystem import ensure_no_symlink_parents, fsync_directory

MANIFEST_SCHEMA = 1


def load_manifest(path: Path, component: str) -> dict[str, Any] | None:
    ensure_no_symlink_parents(path)
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise InstallerError(f"Cannot read transaction manifest {path}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConflictError(f"Transaction manifest is invalid JSON: {path}") from exc
    if not isinstance(data, dict) or data.get("schema") != MANIFEST_SCHEMA or data.get("component") != component:
        raise ConflictError(f"Transaction manifest schema/component mismatch: {path}")
    if data.get("state") not in {"prepared", "committed", "rollback_failed"}:
        raise ConflictError(f"Unknown transaction state in {path}")
    if not isinstance(data.get("files"), dict):
        raise ConflictError(f"Malformed files table in {path}")
    return data


def write_manifest(path: Path, data: dict[str, Any]) -> None:
    ensure_no_symlink_parents(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    payload = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o600)
        os.replace(temp_path, path)
        os.chmod(path, 0o600)
        fsync_directory(path.parent)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
