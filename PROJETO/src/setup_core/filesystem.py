"""Conservative filesystem primitives for configuration transactions."""

from __future__ import annotations

import base64
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ConflictError, InstallerError


def ensure_no_symlink_parents(path: Path) -> None:
    path = path.absolute()
    for parent in reversed(path.parents):
        if parent.is_symlink():
            raise ConflictError(f"Refusing to follow symlinked parent directory: {parent}")
    if path.is_symlink():
        raise ConflictError(f"Refusing to follow symlink: {path}")


@dataclass(frozen=True)
class FileSnapshot:
    exists: bool
    content: bytes = b""
    mode: int = 0o644
    uid: int = -1
    gid: int = -1

    @classmethod
    def capture(cls, path: Path) -> "FileSnapshot":
        ensure_no_symlink_parents(path)
        try:
            info = path.lstat()
        except FileNotFoundError:
            return cls(False)
        if not stat.S_ISREG(info.st_mode):
            raise ConflictError(f"Expected a regular file or missing path, found another file type: {path}")
        try:
            content = path.read_bytes()
        except OSError as exc:
            raise InstallerError(f"Cannot read {path}: {exc}") from exc
        return cls(True, content, stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid)

    def to_json(self) -> dict[str, Any]:
        return {
            "exists": self.exists,
            "content_b64": base64.b64encode(self.content).decode("ascii") if self.exists else "",
            "mode": self.mode,
            "uid": self.uid,
            "gid": self.gid,
        }

    @classmethod
    def from_json(cls, value: dict[str, Any]) -> "FileSnapshot":
        if not isinstance(value, dict) or set(value) != {"exists", "content_b64", "mode", "uid", "gid"}:
            raise ConflictError("Malformed file snapshot in transaction manifest.")
        if not isinstance(value["exists"], bool):
            raise ConflictError("Malformed exists flag in file snapshot.")
        try:
            content = base64.b64decode(value["content_b64"], validate=True)
            mode = int(value["mode"])
            uid = int(value["uid"])
            gid = int(value["gid"])
        except (ValueError, TypeError) as exc:
            raise ConflictError("Malformed file metadata in transaction manifest.") from exc
        if mode < 0 or mode > 0o7777 or uid < -1 or gid < -1:
            raise ConflictError("Out-of-range file metadata in transaction manifest.")
        if not value["exists"] and content:
            raise ConflictError("Missing-file snapshot unexpectedly contains file content.")
        return cls(value["exists"], content, mode, uid, gid)

    def matches(self, other: "FileSnapshot") -> bool:
        return self == other


def fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def restore_snapshot(path: Path, snapshot: FileSnapshot) -> None:
    """Restore a regular-file snapshot atomically; missing snapshots remove the file."""
    ensure_no_symlink_parents(path)
    if not snapshot.exists:
        try:
            current = path.lstat()
        except FileNotFoundError:
            return
        if not stat.S_ISREG(current.st_mode):
            raise ConflictError(f"Refusing to remove non-regular path during rollback: {path}")
        path.unlink()
        fsync_directory(path.parent)
        return

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "wb", closefd=True) as stream:
            stream.write(snapshot.content)
            stream.flush()
            os.fsync(stream.fileno())
            if snapshot.uid >= 0 and snapshot.gid >= 0:
                current = os.fstat(stream.fileno())
                if (current.st_uid, current.st_gid) != (snapshot.uid, snapshot.gid):
                    os.fchown(stream.fileno(), snapshot.uid, snapshot.gid)
            # chown can clear set-id bits, so apply the original mode last.
            os.fchmod(stream.fileno(), snapshot.mode)
            os.fsync(stream.fileno())
        os.replace(temp_path, path)
        fsync_directory(path.parent)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def desired_snapshot(path: Path, content: bytes | None, mode: int = 0o644) -> FileSnapshot:
    current = FileSnapshot.capture(path)
    if content is None:
        return FileSnapshot(False)
    if current.exists and current.content == content:
        # Exact existing content is KEEP: preserve its metadata instead of
        # rewriting a file that predates this installer's ownership record.
        return current
    uid = current.uid if current.exists else os.getuid()
    gid = current.gid if current.exists else os.getgid()
    return FileSnapshot(True, content, mode, uid, gid)
