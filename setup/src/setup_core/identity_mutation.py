"""Low-level Linux dirfd primitives for identity-safe file mutations.

This module intentionally contains no installer or transaction orchestration.
"""
from __future__ import annotations

import ctypes
import errno
import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .errors import ConflictError, TransactionError

MAX_OBJECT_BYTES = 1024 * 1024
RENAME_NOREPLACE = 1
RENAME_EXCHANGE = 2

try:
    _libc = ctypes.CDLL(None, use_errno=True)
    _renameat2 = _libc.renameat2
except AttributeError:  # pragma: no cover - depends on libc
    _renameat2 = None
else:
    _renameat2.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    _renameat2.restype = ctypes.c_int


def validate_entry_name(name: str) -> str:
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or "/" in name
        or (os.altsep is not None and os.altsep in name)
        or "\x00" in name
    ):
        raise ConflictError("Filesystem operations require a single safe entry name.")
    return name


class DirectoryChain:
    """Open every directory component without following symlinks and retain its FDs."""

    def __init__(self, path: Path) -> None:
        original = Path(path).expanduser()
        if ".." in original.parts:
            raise ConflictError("Directory paths containing parent traversal are refused.")
        self.path = Path(os.path.abspath(original))
        self._fds: list[int] = []
        self._names: list[str] = []

    @property
    def fd(self) -> int:
        if not self._fds:
            raise RuntimeError("DirectoryChain has not been entered.")
        return self._fds[-1]

    def __enter__(self) -> "DirectoryChain":
        if self._fds:
            raise RuntimeError("DirectoryChain cannot be entered twice.")
        if not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW"):
            raise TransactionError("This platform lacks O_DIRECTORY/O_NOFOLLOW support.")
        flags = (
            os.O_RDONLY
            | os.O_DIRECTORY
            | os.O_NOFOLLOW
            | getattr(os, "O_CLOEXEC", 0)
        )
        try:
            self._fds.append(os.open("/", flags))
            for component in self.path.parts[1:]:
                parent_fd = self._fds[-1]
                try:
                    child_fd = os.open(component, flags, dir_fd=parent_fd)
                except OSError as exc:
                    raise ConflictError(
                        f"Cannot open directory component without following symlinks: {component}"
                    ) from exc
                try:
                    entry = os.stat(component, dir_fd=parent_fd, follow_symlinks=False)
                    opened = os.fstat(child_fd)
                    if (
                        not stat.S_ISDIR(entry.st_mode)
                        or not stat.S_ISDIR(opened.st_mode)
                        or (entry.st_dev, entry.st_ino) != (opened.st_dev, opened.st_ino)
                    ):
                        raise ConflictError(
                            f"Directory component changed while opening: {component}"
                        )
                except Exception:
                    os.close(child_fd)
                    raise
                self._names.append(component)
                self._fds.append(child_fd)
            self.verify()
            return self
        except Exception:
            self.close()
            raise

    def verify(self) -> None:
        if len(self._fds) != len(self._names) + 1:
            raise RuntimeError("DirectoryChain is not open.")
        for index, component in enumerate(self._names):
            try:
                entry = os.stat(
                    component,
                    dir_fd=self._fds[index],
                    follow_symlinks=False,
                )
                opened = os.fstat(self._fds[index + 1])
            except OSError as exc:
                raise ConflictError(
                    f"Directory ancestry changed after opening: {self.path}"
                ) from exc
            if (
                not stat.S_ISDIR(entry.st_mode)
                or not stat.S_ISDIR(opened.st_mode)
                or (entry.st_dev, entry.st_ino) != (opened.st_dev, opened.st_ino)
            ):
                raise ConflictError(
                    f"Directory ancestry identity changed after opening: {self.path}"
                )

    def close(self) -> None:
        while self._fds:
            fd = self._fds.pop()
            try:
                os.close(fd)
            except OSError:
                pass
        self._names.clear()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()


@dataclass(frozen=True, slots=True)
class MutationObjectIdentity:
    device: int
    inode: int
    uid: int
    gid: int
    mode: int
    size: int
    sha256: str

    def to_json(self) -> dict[str, Any]:
        return {
            "device": self.device,
            "inode": self.inode,
            "uid": self.uid,
            "gid": self.gid,
            "mode": self.mode,
            "size": self.size,
            "sha256": self.sha256,
        }

    @classmethod
    def from_json(cls, value: dict[str, Any]) -> "MutationObjectIdentity":
        expected = {"device", "inode", "uid", "gid", "mode", "size", "sha256"}
        if not isinstance(value, dict) or set(value) != expected:
            raise ConflictError("Malformed object identity.")
        numeric = [
            value[key]
            for key in ("device", "inode", "uid", "gid", "mode", "size")
        ]
        if any(not isinstance(item, int) or isinstance(item, bool) for item in numeric):
            raise ConflictError("Malformed numeric object identity.")
        device, inode, uid, gid, mode, size = numeric
        digest = value["sha256"]
        if (
            device < 0
            or inode <= 0
            or uid < 0
            or gid < 0
            or mode < 0
            or mode > 0o7777
            or size < 0
            or size > MAX_OBJECT_BYTES
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise ConflictError("Out-of-range object identity.")
        return cls(device, inode, uid, gid, mode, size, digest)

    def matches_at(
        self,
        dir_fd: int,
        name: str,
        *,
        expected_nlink: int = 1,
    ) -> bool:
        try:
            return capture_object_at(
                dir_fd,
                name,
                expected_nlink=expected_nlink,
            ) == self
        except (FileNotFoundError, ConflictError):
            return False


def _stable_stat_values(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_uid,
        info.st_gid,
        info.st_mode,
        info.st_size,
        info.st_nlink,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def capture_object_at(
    dir_fd: int,
    name: str,
    *,
    expected_nlink: int = 1,
) -> MutationObjectIdentity:
    """Capture a regular file through dirfd and reject check/use identity races."""
    validate_entry_name(name)
    if (
        not isinstance(expected_nlink, int)
        or isinstance(expected_nlink, bool)
        or expected_nlink < 1
    ):
        raise ValueError("expected_nlink must be a positive integer.")
    try:
        before = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise ConflictError(f"Cannot inspect file entry: {name}") from exc

    if not stat.S_ISREG(before.st_mode):
        raise ConflictError(f"Expected a regular file: {name}")
    if before.st_nlink != expected_nlink:
        raise ConflictError(f"Unexpected hard-link count: {name}")
    if before.st_size > MAX_OBJECT_BYTES:
        raise ConflictError(f"File is too large to journal safely: {name}")

    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(name, flags, dir_fd=dir_fd)
    except OSError as exc:
        raise ConflictError(f"File changed while opening: {name}") from exc
    try:
        opened = os.fstat(fd)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)
        ):
            raise ConflictError(f"File identity changed while opening: {name}")
        chunks: list[bytes] = []
        total = 0
        while total <= MAX_OBJECT_BYTES:
            block = os.read(fd, min(65536, MAX_OBJECT_BYTES + 1 - total))
            if not block:
                break
            chunks.append(block)
            total += len(block)
        content = b"".join(chunks)
        after = os.fstat(fd)
    finally:
        os.close(fd)

    try:
        current = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
    except OSError as exc:
        raise ConflictError(f"File disappeared or changed while being inspected: {name}") from exc
    stable_before = _stable_stat_values(before)
    if (
        stable_before != _stable_stat_values(opened)
        or stable_before != _stable_stat_values(after)
        or stable_before != _stable_stat_values(current)
        or len(content) > MAX_OBJECT_BYTES
        or len(content) != before.st_size
    ):
        raise ConflictError(f"File changed while being inspected: {name}")

    return MutationObjectIdentity(
        device=before.st_dev,
        inode=before.st_ino,
        uid=before.st_uid,
        gid=before.st_gid,
        mode=stat.S_IMODE(before.st_mode),
        size=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
    )


def fsync_directory_fd(dir_fd: int) -> None:
    os.fsync(dir_fd)


def create_staged_file_at(
    dir_fd: int,
    name: str,
    content: bytes,
    *,
    mode: int = 0o644,
) -> MutationObjectIdentity:
    """Create and fsync a new file in an already-open destination directory."""
    validate_entry_name(name)
    if not isinstance(content, bytes):
        raise TypeError("content must be bytes.")
    if len(content) > MAX_OBJECT_BYTES:
        raise ConflictError("Staged file is too large.")
    if (
        not isinstance(mode, int)
        or isinstance(mode, bool)
        or mode < 0
        or mode > 0o7777
    ):
        raise ValueError("mode is outside the valid permission range.")
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    fd = os.open(name, flags, 0o600, dir_fd=dir_fd)
    try:
        view = memoryview(content)
        while view:
            written = os.write(fd, view)
            if written <= 0:
                raise OSError("Short write while creating staged file.")
            view = view[written:]
        os.fchmod(fd, mode)
        os.fsync(fd)
    except Exception:
        try:
            os.unlink(name, dir_fd=dir_fd)
            fsync_directory_fd(dir_fd)
        except OSError:
            pass
        raise
    finally:
        os.close(fd)
    fsync_directory_fd(dir_fd)
    return capture_object_at(dir_fd, name)


def link_no_replace_at(dir_fd: int, source_name: str, destination_name: str) -> None:
    validate_entry_name(source_name)
    validate_entry_name(destination_name)
    os.link(
        source_name,
        destination_name,
        src_dir_fd=dir_fd,
        dst_dir_fd=dir_fd,
        follow_symlinks=False,
    )
    fsync_directory_fd(dir_fd)


def _renameat2_at(
    source_dir_fd: int,
    source_name: str,
    destination_dir_fd: int,
    destination_name: str,
    flags: int,
) -> None:
    validate_entry_name(source_name)
    validate_entry_name(destination_name)
    if _renameat2 is None:
        raise TransactionError("renameat2 is unavailable; refusing an unsafe fallback.")
    result = _renameat2(
        source_dir_fd,
        os.fsencode(source_name),
        destination_dir_fd,
        os.fsencode(destination_name),
        flags,
    )
    if result != 0:
        error = ctypes.get_errno()
        message = os.strerror(error)
        if error == errno.EEXIST:
            raise FileExistsError(error, message, destination_name)
        if error == errno.ENOENT:
            raise FileNotFoundError(error, message, source_name)
        raise OSError(error, message, source_name, destination_name)
    fsync_directory_fd(source_dir_fd)
    if destination_dir_fd != source_dir_fd:
        fsync_directory_fd(destination_dir_fd)


def rename_no_replace_at(dir_fd: int, source_name: str, destination_name: str) -> None:
    """Rename one entry without replacing a destination that already exists."""
    _renameat2_at(
        dir_fd,
        source_name,
        dir_fd,
        destination_name,
        RENAME_NOREPLACE,
    )


def rename_exchange_at(dir_fd: int, first_name: str, second_name: str) -> None:
    """Atomically exchange two names on the same filesystem."""
    _renameat2_at(
        dir_fd,
        first_name,
        dir_fd,
        second_name,
        RENAME_EXCHANGE,
    )
