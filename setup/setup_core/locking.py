"""Process-safe component locks."""

from __future__ import annotations

import fcntl
import os
import stat
from pathlib import Path
from types import TracebackType
from typing import Self

from .errors import LockBusyError, InstallerError
from .filesystem import ensure_no_symlink_parents


class FileLock:
    def __init__(self, path: Path, *, blocking: bool = False) -> None:
        self.path = path
        self.blocking = blocking
        self._stream = None

    def __enter__(self) -> Self:
        ensure_no_symlink_parents(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.path.parent, 0o700)
        flags_open = os.O_CREAT | os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(self.path, flags_open, 0o600)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise InstallerError(f"Lock path is not a regular file: {self.path}")
        os.fchmod(fd, 0o600)
        self._stream = os.fdopen(fd, "r+", encoding="ascii")
        flags = fcntl.LOCK_EX | (0 if self.blocking else fcntl.LOCK_NB)
        try:
            fcntl.flock(self._stream.fileno(), flags)
        except BlockingIOError as exc:
            self._stream.close()
            self._stream = None
            raise LockBusyError(f"Another instance is already running (lock: {self.path}).") from exc
        except Exception:
            self._stream.close()
            self._stream = None
            raise
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._stream is not None:
            fcntl.flock(self._stream.fileno(), fcntl.LOCK_UN)
            self._stream.close()
            self._stream = None
