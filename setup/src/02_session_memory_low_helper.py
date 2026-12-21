#!/usr/bin/python3
"""Narrow privileged transaction for phase 02 system-manager drop-ins.

This helper accepts only apply/rollback. The target UID is taken from
PKEXEC_UID; paths and file contents are derived internally and cannot be
supplied by the invoking process.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import pwd
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

SYSTEM_USER_CONTENT = (
    "[Slice]\n"
    "# Experimental 4 GiB best-effort protection budget for this user tree.\n"
    "MemoryLow=4G\n"
)
SYSTEM_UID_CONTENT = (
    "[Slice]\n"
    "# Propagate the 4 GiB user-tree budget to this UID slice.\n"
    "MemoryLow=4G\n"
)
SYSTEM_MANAGER_CONTENT = (
    "[Service]\n"
    "# Propagate the 4 GiB budget into this user systemd manager.\n"
    "MemoryLow=4G\n"
)
SYSTEM_FILE_NAME = "30-desktop-memory-low-4g-test.conf"
SYSTEM_ROOT = Path("/etc/systemd/system")
STATE_ROOT = Path("/var/lib/hypr-setup/phase02")
COMPONENT = "02_session_memory_low_system"
EXPECTED_MODE = 0o644


class HelperError(RuntimeError):
    pass


def _lstat(path: Path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def _check_path(path: Path, *, final_may_be_missing: bool = True) -> None:
    """Reject symlinks and non-directory ancestors without following them."""
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for index, component in enumerate(absolute.parts[1:]):
        current = current / component
        info = _lstat(current)
        if info is None:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise HelperError(f"Symlink path component is not allowed: {current}")
        is_final = index == len(absolute.parts[1:]) - 1
        if not is_final and not stat.S_ISDIR(info.st_mode):
            raise HelperError(f"Expected a directory path component: {current}")
        if is_final and not final_may_be_missing and not stat.S_ISDIR(info.st_mode):
            raise HelperError(f"Expected a directory: {current}")


def _fsync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_json_atomic(path: Path, data: dict[str, Any], owner: tuple[int, int]) -> None:
    _check_path(path.parent, final_may_be_missing=False)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise HelperError(f"Unsafe transaction state directory: {path.parent}")
    parent_info = path.parent.stat()
    if (parent_info.st_uid, parent_info.st_gid) != owner:
        raise HelperError("Transaction state directory has unexpected ownership.")
    if stat.S_IMODE(parent_info.st_mode) & 0o077:
        raise HelperError("Transaction state directory must not be accessible by group or others.")
    _check_path(path)
    fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fchown(stream.fileno(), *owner)
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chown(path, *owner, follow_symlinks=False)
        os.chmod(path, 0o600, follow_symlinks=False)
        _fsync_directory(path.parent)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


class SystemDropinTransaction:
    """Own only the three exact system-manager drop-ins for one validated UID."""

    def __init__(
        self,
        uid: int,
        *,
        system_root: Path = SYSTEM_ROOT,
        state_root: Path = STATE_ROOT,
        owner: tuple[int, int] = (0, 0),
        reload_callback: Callable[[], None] | None = None,
        require_root: bool = True,
    ) -> None:
        if uid <= 0:
            raise HelperError("The target UID must be a non-root user.")
        self.uid = uid
        self.system_root = Path(system_root)
        self.state_root = Path(state_root)
        self.owner = owner
        self.reload_callback = reload_callback or self._reload_systemd
        self.require_root = require_root
        self.manifest_path = self.state_root / f"{uid}.json"
        # One root-owned lock serializes all UIDs because user.slice.d is global.
        self.lock_path = self.state_root / "global.lock"
        self.targets = (
            (
                Path("user.slice.d") / SYSTEM_FILE_NAME,
                SYSTEM_USER_CONTENT.encode("utf-8"),
            ),
            (
                Path(f"user-{uid}.slice.d") / SYSTEM_FILE_NAME,
                SYSTEM_UID_CONTENT.encode("utf-8"),
            ),
            (
                Path(f"user@{uid}.service.d") / SYSTEM_FILE_NAME,
                SYSTEM_MANAGER_CONTENT.encode("utf-8"),
            ),
        )

    def _reload_systemd(self) -> None:
        env = {
            **os.environ,
            "SYSTEMD_PAGER": "cat",
            "SYSTEMD_COLORS": "0",
            "LC_ALL": "C",
        }
        result = subprocess.run(
            ["/usr/bin/systemctl", "--no-pager", "daemon-reload"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            env=env,
            timeout=30,
            check=False,
            shell=False,
        )
        if result.returncode:
            raise HelperError(
                "system manager daemon-reload failed"
                + (f": {result.stdout.strip()}" if result.stdout else "")
            )

    def _target_path(self, relative: Path) -> Path:
        if relative.is_absolute() or ".." in relative.parts:
            raise HelperError("Internal target path escaped the fixed allowlist.")
        return self.system_root / relative

    def _inspect_directory(self, path: Path) -> None:
        _check_path(path, final_may_be_missing=True)
        info = _lstat(path)
        if info is None:
            return
        if not stat.S_ISDIR(info.st_mode):
            raise HelperError(f"System drop-in parent is not a directory: {path}")
        if (info.st_uid, info.st_gid) != self.owner:
            raise HelperError(f"System drop-in parent has unexpected ownership: {path}")
        if stat.S_IMODE(info.st_mode) & 0o022:
            raise HelperError(f"System drop-in parent is group/world writable: {path}")

    def preflight(self) -> list[tuple[Path, str]]:
        _check_path(self.system_root, final_may_be_missing=False)
        if self.require_root:
            for ancestor in reversed(self.system_root.parents):
                if ancestor == Path("/"):
                    continue
                info = _lstat(ancestor)
                if (
                    info is None
                    or not stat.S_ISDIR(info.st_mode)
                    or (info.st_uid, info.st_gid) != self.owner
                    or stat.S_IMODE(info.st_mode) & 0o022
                ):
                    raise HelperError(
                        f"System unit-directory ancestor has unsafe owner, type or mode: {ancestor}"
                    )
        root_info = self.system_root.stat()
        if (root_info.st_uid, root_info.st_gid) != self.owner:
            raise HelperError("The systemd unit directory has unexpected ownership.")
        if not stat.S_ISDIR(root_info.st_mode) or stat.S_IMODE(root_info.st_mode) & 0o022:
            raise HelperError("The systemd unit directory has unsafe type or permissions.")

        results: list[tuple[Path, str]] = []
        for relative, expected in self.targets:
            path = self._target_path(relative)
            parent = path.parent
            chain: list[Path] = []
            while parent != self.system_root and self.system_root in parent.parents:
                chain.append(parent)
                parent = parent.parent
            if parent != self.system_root:
                raise HelperError("Internal target path escaped the systemd unit directory.")
            for directory in reversed(chain):
                self._inspect_directory(directory)

            _check_path(path)
            info = _lstat(path)
            if info is None:
                results.append((path, "CREATE"))
                continue
            if not stat.S_ISREG(info.st_mode):
                raise HelperError(f"Refusing a non-regular system drop-in: {path}")
            if path.read_bytes() != expected:
                raise HelperError(f"Refusing to overwrite a different system drop-in: {path}")
            if (info.st_uid, info.st_gid) != self.owner or stat.S_IMODE(info.st_mode) != EXPECTED_MODE:
                raise HelperError(f"Exact system drop-in has unexpected ownership or mode: {path}")
            results.append((path, "KEEP"))
        return results

    def _ensure_state_root(self) -> None:
        _check_path(self.state_root, final_may_be_missing=True)
        missing: list[Path] = []
        current = self.state_root
        while not current.exists():
            missing.append(current)
            current = current.parent
        _check_path(current, final_may_be_missing=False)
        current_info = current.stat()
        if (current_info.st_uid, current_info.st_gid) != self.owner or not stat.S_ISDIR(current_info.st_mode):
            raise HelperError("Unsafe parent for privileged transaction state.")
        if self.require_root:
            ancestor = self.state_root.parent
            while ancestor != Path("/"):
                ancestor_info = _lstat(ancestor)
                if ancestor_info is not None:
                    if (
                        not stat.S_ISDIR(ancestor_info.st_mode)
                        or (ancestor_info.st_uid, ancestor_info.st_gid) != self.owner
                        or stat.S_IMODE(ancestor_info.st_mode) & 0o022
                    ):
                        raise HelperError(
                            f"Privileged transaction-state ancestor has unsafe owner, type or mode: {ancestor}"
                        )
                ancestor = ancestor.parent

        for directory in reversed(missing):
            directory.mkdir(mode=0o700 if directory == self.state_root else 0o755)
            os.chmod(directory, 0o700 if directory == self.state_root else 0o755)
            info = directory.stat()
            if (info.st_uid, info.st_gid) != self.owner:
                raise HelperError(f"Unexpected owner on transaction directory: {directory}")
            _fsync_directory(directory.parent)
        self.state_root.chmod(0o700)
        final_info = self.state_root.stat()
        if (final_info.st_uid, final_info.st_gid) != self.owner:
            raise HelperError("Privileged transaction state directory is not root-owned.")

    def _read_manifest(self) -> dict[str, Any] | None:
        _check_path(self.manifest_path)
        info = _lstat(self.manifest_path)
        if info is None:
            return None
        if not stat.S_ISREG(info.st_mode):
            raise HelperError("Privileged transaction manifest is not a regular file.")
        if (
            (info.st_uid, info.st_gid) != self.owner
            or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_nlink != 1
        ):
            raise HelperError("Privileged transaction manifest has unexpected ownership, mode or link count.")
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise HelperError("Privileged transaction manifest is unreadable or invalid.") from exc
        state = data.get("state") if isinstance(data, dict) else None
        if (
            not isinstance(data, dict)
            or type(data.get("schema")) is not int
            or data.get("schema") != 1
            or data.get("component") != COMPONENT
            or type(data.get("uid")) is not int
            or data.get("uid") != self.uid
            or not isinstance(state, str)
            or state not in {"prepared", "committed", "rollback_failed"}
            or not isinstance(data.get("files"), list)
            or not isinstance(data.get("directories"), list)
        ):
            raise HelperError("Privileged transaction manifest schema is invalid.")
        allowed_content = {relative.as_posix(): content for relative, content in self.targets}
        seen_files: set[str] = set()
        for entry in data["files"]:
            if not isinstance(entry, dict):
                raise HelperError("Privileged transaction manifest contains a malformed file entry.")
            relative = entry.get("relative")
            if not isinstance(relative, str) or relative not in allowed_content or relative in seen_files:
                raise HelperError("Privileged transaction manifest contains an unknown or duplicate target.")
            seen_files.add(relative)
            if entry.get("sha256") != hashlib.sha256(allowed_content[relative]).hexdigest():
                raise HelperError("Privileged transaction manifest target hash is invalid.")
            stage = entry.get("stage")
            if not isinstance(stage, str) or stage not in {"planned", "staged", "created"}:
                raise HelperError("Privileged transaction manifest has an invalid file stage.")
            dev, ino = entry.get("dev"), entry.get("ino")
            if any(value is not None and (type(value) is not int or value < 0) for value in (dev, ino)):
                raise HelperError("Privileged transaction manifest has invalid file identity metadata.")
            temp_name = entry.get("temp_name")
            expected_temp = rf"\.{re.escape(Path(relative).name)}\.hypr-setup-[0-9a-f]{{24}}\.tmp"
            if temp_name is not None and (
                not isinstance(temp_name, str) or re.fullmatch(expected_temp, temp_name) is None
            ):
                raise HelperError("Privileged transaction manifest has an invalid temporary filename.")
            if stage == "planned" and (dev is not None or ino is not None or temp_name is None):
                raise HelperError("Planned file entry has inconsistent recovery metadata.")
            if stage == "staged" and (dev is None or ino is None or temp_name is None):
                raise HelperError("Staged file entry has incomplete recovery metadata.")
            if stage == "created" and (dev is None or ino is None or temp_name is not None):
                raise HelperError("Created file entry has inconsistent recovery metadata.")
        if state == "committed" and any(entry.get("stage") != "created" for entry in data["files"]):
            raise HelperError("Committed system transaction contains an incomplete file entry.")

        allowed_directories = {
            parent.relative_to(self.system_root).as_posix()
            for relative, _content in self.targets
            for parent in (self.system_root / relative).parents
            if parent != self.system_root and self.system_root in parent.parents
        }
        seen_directories: set[str] = set()
        for entry in data["directories"]:
            if not isinstance(entry, dict):
                raise HelperError("Privileged transaction manifest contains a malformed directory entry.")
            relative = entry.get("relative")
            if (
                not isinstance(relative, str)
                or relative not in allowed_directories
                or relative in seen_directories
                or not isinstance(entry.get("created"), bool)
            ):
                raise HelperError("Privileged transaction manifest contains an unknown or duplicate directory.")
            seen_directories.add(relative)
            dev, ino = entry.get("dev"), entry.get("ino")
            if any(value is not None and (type(value) is not int or value < 0) for value in (dev, ino)):
                raise HelperError("Privileged transaction manifest has invalid directory identity metadata.")
            if (dev is None) != (ino is None):
                raise HelperError("Directory identity metadata is incomplete.")
            if entry["created"] != (dev is not None and ino is not None):
                raise HelperError("Directory creation state and identity metadata are inconsistent.")
        return data

    def _write_manifest(self, data: dict[str, Any]) -> None:
        _write_json_atomic(self.manifest_path, data, self.owner)

    def _assert_exclusive_uid(self) -> None:
        """Enforce one managed UID while a transaction owns the global user.slice drop-in."""
        for candidate in sorted(self.state_root.glob("*.json")):
            if candidate == self.manifest_path:
                continue
            match = re.fullmatch(r"([1-9][0-9]*)\.json", candidate.name)
            if match is None:
                raise HelperError(
                    f"Unexpected file in the privileged phase-02 journal directory: {candidate.name}"
                )
            other_uid = int(match.group(1))
            info = _lstat(candidate)
            if info is None:
                continue
            if (
                not stat.S_ISREG(info.st_mode)
                or (info.st_uid, info.st_gid) != self.owner
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1
            ):
                raise HelperError(
                    f"Another UID has an unsafe phase-02 journal; refusing a cross-user operation: {candidate}"
                )
            try:
                other = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                raise HelperError(
                    f"Another UID has an unreadable phase-02 journal; refusing a cross-user operation: {candidate}"
                ) from exc
            if (
                not isinstance(other, dict)
                or other.get("component") != COMPONENT
                or type(other.get("uid")) is not int
                or other.get("uid") != other_uid
                or not isinstance(other.get("state"), str)
                or other.get("state") not in {"prepared", "committed", "rollback_failed"}
            ):
                raise HelperError(
                    f"Another UID has an inconsistent phase-02 journal; refusing a cross-user operation: {candidate}"
                )
            raise HelperError(
                "Phase 02 manages a global user.slice drop-in and currently supports one managed UID at a time; "
                f"UID {other_uid} still owns an active transaction."
            )

    def _lock(self):
        self._ensure_state_root()
        _check_path(self.lock_path)
        fd = os.open(
            self.lock_path,
            os.O_RDWR | os.O_CREAT | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0),
            0o600,
        )
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or (info.st_uid, info.st_gid) != self.owner
        ):
            os.close(fd)
            raise HelperError("Privileged transaction lock has an unsafe type, link count or owner.")
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd

    def _created_directories(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        missing: set[str] = set()
        for relative, _content in self.targets:
            parent = (self.system_root / relative).parent
            while parent != self.system_root:
                if self.system_root not in parent.parents:
                    raise HelperError("System directory plan escaped its fixed root.")
                if not parent.exists():
                    missing.add(parent.relative_to(self.system_root).as_posix())
                parent = parent.parent
        return [
            {"relative": name, "created": False, "dev": None, "ino": None}
            for name in sorted(missing, key=lambda value: (len(Path(value).parts), value))
        ]

    def _target_content(self, relative: str) -> bytes:
        for target, content in self.targets:
            if target.as_posix() == relative:
                return content
        raise HelperError("Unknown system drop-in target in transaction journal.")

    def apply(self) -> bool:
        if self.require_root and os.geteuid() != 0:
            raise HelperError("The privileged system drop-in helper must run as root.")
        fd = self._lock()
        try:
            self._assert_exclusive_uid()
            previous = self._read_manifest()
            if previous is not None:
                if previous["state"] in {"prepared", "rollback_failed"}:
                    raise HelperError("An interrupted system transaction exists; run rollback first.")
                plan = self.preflight()
                if any(action != "KEEP" for _path, action in plan):
                    raise HelperError(
                        "A previously committed system drop-in is no longer exact; "
                        "refusing to recreate or overwrite it automatically."
                    )
                self._verify_committed(previous)
                return False

            plan = self.preflight()
            creates = [path for path, action in plan if action == "CREATE"]
            if not creates:
                return False

            directories = self._created_directories({})
            files = []
            for path in creates:
                relative = path.relative_to(self.system_root).as_posix()
                nonce = secrets.token_hex(12)
                files.append({
                    "relative": relative,
                    "sha256": hashlib.sha256(self._target_content(relative)).hexdigest(),
                    "temp_name": f".{path.name}.hypr-setup-{nonce}.tmp",
                    "dev": None,
                    "ino": None,
                    "stage": "planned",
                })
            data: dict[str, Any] = {
                "schema": 1,
                "component": COMPONENT,
                "uid": self.uid,
                "state": "prepared",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "files": files,
                "directories": directories,
            }
            self._write_manifest(data)
            changed = False
            try:
                for entry in data["directories"]:
                    directory = self.system_root / entry["relative"]
                    self._inspect_directory(directory)
                    if directory.exists():
                        continue
                    directory.mkdir(mode=0o755)
                    os.chmod(directory, 0o755)
                    info = directory.stat()
                    entry.update({"created": True, "dev": info.st_dev, "ino": info.st_ino})
                    _fsync_directory(directory.parent)
                    self._write_manifest(data)

                for entry in data["files"]:
                    target = self.system_root / entry["relative"]
                    _check_path(target.parent, final_may_be_missing=False)
                    _check_path(target)
                    if _lstat(target) is not None:
                        raise HelperError(f"System drop-in appeared after preflight: {target}")
                    temporary = target.parent / entry["temp_name"]
                    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                    temp_fd = os.open(temporary, flags, 0o600)
                    try:
                        with os.fdopen(temp_fd, "wb", closefd=False) as stream:
                            stream.write(self._target_content(entry["relative"]))
                            stream.flush()
                            os.fchown(stream.fileno(), *self.owner)
                            os.fchmod(stream.fileno(), EXPECTED_MODE)
                            os.fsync(stream.fileno())
                        info = os.fstat(temp_fd)
                    finally:
                        os.close(temp_fd)
                    entry.update({"dev": info.st_dev, "ino": info.st_ino, "stage": "staged"})
                    self._write_manifest(data)
                    os.link(temporary, target, follow_symlinks=False)
                    os.unlink(temporary)
                    _fsync_directory(target.parent)
                    entry.update({"temp_name": None, "stage": "created"})
                    self._write_manifest(data)
                    changed = True

                if changed:
                    self.reload_callback()
                data["state"] = "committed"
                data["committed_at"] = datetime.now(timezone.utc).isoformat()
                self._write_manifest(data)
                return True
            except Exception as exc:
                try:
                    self._rollback_data(data)
                except Exception as rollback_exc:
                    raise HelperError(
                        f"System drop-in transaction failed ({exc}); rollback incomplete ({rollback_exc})."
                    ) from exc
                raise HelperError(f"System drop-in transaction failed; previous state restored: {exc}") from exc
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _verify_committed(self, data: dict[str, Any]) -> None:
        for entry in data["files"]:
            path = self.system_root / entry["relative"]
            info = _lstat(path)
            if info is None or not stat.S_ISREG(info.st_mode):
                raise HelperError(f"Previously created system drop-in is missing: {path}")
            if (info.st_dev, info.st_ino) != (entry.get("dev"), entry.get("ino")):
                raise HelperError(f"Previously created system drop-in was replaced: {path}")
            if (
                path.read_bytes() != self._target_content(entry["relative"])
                or (info.st_uid, info.st_gid) != self.owner
                or stat.S_IMODE(info.st_mode) != EXPECTED_MODE
            ):
                raise HelperError(f"Previously created system drop-in was modified: {path}")

    def _rollback_data(self, data: dict[str, Any]) -> None:
        data["state"] = "rollback_failed"
        data["rollback_started_at"] = datetime.now(timezone.utc).isoformat()
        data.pop("recovery_errors", None)
        # A committed journal means systemd may still have the old configuration
        # cached even when a target was removed outside this transaction. Persist
        # the reload obligation before touching any target so a retry cannot lose it.
        data["reload_pending"] = bool(data.get("reload_pending") or data.get("files"))
        self._write_manifest(data)
        failures: list[str] = []

        for entry in reversed(data["files"]):
            relative = entry["relative"]
            target = self.system_root / relative
            expected = self._target_content(relative)
            temp_name = entry.get("temp_name")
            if temp_name:
                temporary = target.parent / temp_name
                temp_info = _lstat(temporary)
                if temp_info is not None:
                    same_identity = (
                        entry.get("dev") is not None
                        and (temp_info.st_dev, temp_info.st_ino) == (entry.get("dev"), entry.get("ino"))
                    )
                    exact_temp = (
                        stat.S_ISREG(temp_info.st_mode)
                        and temporary.read_bytes() == expected
                        and (temp_info.st_uid, temp_info.st_gid) == self.owner
                        and stat.S_IMODE(temp_info.st_mode) == EXPECTED_MODE
                    )
                    if (same_identity or entry.get("dev") is None) and exact_temp:
                        temporary.unlink()
                        _fsync_directory(temporary.parent)
                    else:
                        failures.append(f"temporary file changed externally: {temporary}")

            target_info = _lstat(target)
            if target_info is None:
                continue
            same_identity = (
                entry.get("dev") is not None
                and (target_info.st_dev, target_info.st_ino) == (entry.get("dev"), entry.get("ino"))
            )
            exact_target = (
                stat.S_ISREG(target_info.st_mode)
                and target.read_bytes() == expected
                and (target_info.st_uid, target_info.st_gid) == self.owner
                and stat.S_IMODE(target_info.st_mode) == EXPECTED_MODE
            )
            if same_identity and exact_target:
                target.unlink()
                _fsync_directory(target.parent)
            else:
                failures.append(f"target changed externally; preserving it: {target}")

        for entry in reversed(data["directories"]):
            if not entry.get("created"):
                continue
            directory = self.system_root / entry["relative"]
            info = _lstat(directory)
            if info is None:
                continue
            if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                failures.append(f"created directory changed type; preserving it: {directory}")
                continue
            if (info.st_dev, info.st_ino) != (entry.get("dev"), entry.get("ino")):
                failures.append(f"created directory was replaced; preserving it: {directory}")
                continue
            try:
                directory.rmdir()
                _fsync_directory(directory.parent)
            except OSError as exc:
                failures.append(f"created directory is not empty or cannot be removed: {directory}: {exc}")

        if data["reload_pending"]:
            try:
                self.reload_callback()
                data["reload_pending"] = False
                self._write_manifest(data)
            except Exception as exc:
                data["reload_pending"] = True
                failures.append(f"system daemon-reload after rollback failed: {exc}")

        if failures:
            data["recovery_errors"] = failures
            self._write_manifest(data)
            raise HelperError("; ".join(failures))

        self.manifest_path.unlink(missing_ok=True)
        _fsync_directory(self.state_root)

    def rollback(self) -> bool:
        if self.require_root and os.geteuid() != 0:
            raise HelperError("The privileged system drop-in helper must run as root.")
        fd = self._lock()
        try:
            self._assert_exclusive_uid()
            data = self._read_manifest()
            if data is None:
                # No journal is not proof that rollback completed: files may have
                # survived journal loss. Only an entirely absent target set is a
                # safe no-op, and daemon-reload still clears any stale manager cache.
                plan = self.preflight()
                if any(action == "KEEP" for _path, action in plan):
                    raise HelperError(
                        "The system transaction journal is missing while one or more fixed targets remain; "
                        "refusing to claim rollback completion."
                    )
                self.reload_callback()
                return False
            self._rollback_data(data)
            return True
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _main(argv: list[str]) -> int:
    if os.geteuid() != 0:
        print("ERROR: privileged helper must run as root.", file=sys.stderr)
        return 2
    executable = Path(os.path.abspath(__file__))
    try:
        for directory in reversed(executable.parents):
            if directory == Path("/"):
                continue
            directory_info = directory.lstat()
            if (
                not stat.S_ISDIR(directory_info.st_mode)
                or directory_info.st_uid != 0
                or directory_info.st_gid != 0
                or stat.S_IMODE(directory_info.st_mode) & 0o022
            ):
                raise HelperError("The helper executable has an unsafe parent directory.")
        info = executable.lstat()
    except (OSError, HelperError) as exc:
        print(f"ERROR: helper path validation failed: {exc}", file=sys.stderr)
        return 2
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != 0
        or info.st_gid != 0
        or stat.S_IMODE(info.st_mode) != 0o755
        or info.st_nlink != 1
    ):
        print("ERROR: helper must be a root-owned regular executable with mode 0755 and no hardlinks.", file=sys.stderr)
        return 2
    if len(argv) != 1 or argv[0] not in {"apply", "rollback"}:
        print("Usage: 02_session_memory_low_helper.py [apply|rollback]", file=sys.stderr)
        return 2
    try:
        raw_uid = os.environ.get("PKEXEC_UID", "")
        if not raw_uid.isascii() or not raw_uid.isdecimal():
            raise HelperError("PKEXEC_UID is missing or invalid; invoke this helper through pkexec.")
        uid = int(raw_uid)
        if uid <= 0:
            raise HelperError("The requesting UID must be a non-root user.")
        pwd.getpwuid(uid)
        transaction = SystemDropinTransaction(uid)
        if argv[0] == "apply":
            changed = transaction.apply()
            print("System-manager MemoryLow drop-ins applied." if changed else "System-manager drop-ins already exact.")
        else:
            changed = transaction.rollback()
            print("System-manager transaction rolled back." if changed else "No system-manager transaction to roll back.")
        return 0
    except (HelperError, OSError, KeyError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
