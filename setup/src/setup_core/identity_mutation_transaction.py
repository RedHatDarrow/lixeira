"""Identity-bound, fd-relative transactions for CREATE/KEEP/UPDATE/REMOVE.

Integrated into phase 08 app-policy synchronization. The identity-v3 journal
supports committed-generation handoff/rotation, crash recovery and
identity-bound rollback of files and parent directories.
"""
from __future__ import annotations

import fcntl
import json
import os
import secrets
import stat
from collections.abc import Iterable, Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import ConflictError, TransactionError
from .identity_mutation import (
    DirectoryChain,
    MutationObjectIdentity,
    capture_object_at,
    create_staged_file_at,
    fsync_directory_fd,
    link_no_replace_at,
    rename_exchange_at,
    rename_no_replace_at,
    validate_entry_name,
)

JOURNAL_KIND = "identity-mutation-v3"
JOURNAL_SCHEMA = 3
MAX_JOURNAL_BYTES = 1024 * 1024


@dataclass(frozen=True, slots=True)
class IdentityMutationRequest:
    path: Path
    operation: str
    expected_before: MutationObjectIdentity | None = None
    content: bytes | None = None
    mode: int = 0o644


ActivateCallback = Callable[[], None]
ValidateCallback = Callable[[], None]


def _identity(value: Any) -> MutationObjectIdentity | None:
    if value is None:
        return None
    return MutationObjectIdentity.from_json(value)


class IdentityMutationTransaction:
    """Apply identity-checked file and parent-directory mutations.

    The journal directory and allowed roots must already exist. Missing target
    parent directories are journaled and created top-down through dirfds.
    """

    def __init__(
        self,
        component: str,
        journal_path: Path,
        *,
        allowed_roots: Iterable[Path],
    ) -> None:
        if not isinstance(component, str) or not component.strip():
            raise ValueError("component must be a non-empty string")
        roots = tuple(Path(root).expanduser().absolute() for root in allowed_roots)
        if not roots:
            raise ValueError("At least one allowed root is required")
        self.component = component
        self.journal_path = Path(journal_path).expanduser().absolute()
        self.allowed_roots = roots
        if not self.journal_path.name:
            raise ValueError("journal_path must name a file")
        validate_entry_name(self.journal_path.name)
        self._validate_allowed(self.journal_path)
        self._journal_parent_identity: dict[str, int] | None = None
        self._verify_private_journal_parent()
        for root in roots:
            with DirectoryChain(root):
                pass

    def _validate_allowed(self, path: Path) -> Path:
        raw = Path(path).expanduser()
        if ".." in raw.parts:
            raise ConflictError("Transaction paths containing parent traversal are refused.")
        candidate = Path(os.path.abspath(raw))
        for root in self.allowed_roots:
            try:
                relative = candidate.relative_to(root)
            except ValueError:
                continue
            if not relative.parts:
                raise ConflictError("A transaction target cannot be an allowed-root directory.")
            for part in relative.parts:
                validate_entry_name(part)
            return candidate
        raise ConflictError(f"Transaction path is outside the allowed roots: {candidate}")

    def _validate_directory_path(self, path: Path) -> Path:
        raw = Path(path).expanduser()
        if ".." in raw.parts:
            raise ConflictError("Directory paths containing parent traversal are refused.")
        candidate = Path(os.path.abspath(raw))
        for root in self.allowed_roots:
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            return candidate
        raise ConflictError(f"Directory path is outside the allowed roots: {candidate}")

    @staticmethod
    def _valid_directory_identity(value: Any) -> bool:
        keys = {"device", "inode", "uid", "gid", "mode"}
        return (
            isinstance(value, dict)
            and set(value) == keys
            and all(isinstance(value[key], int) and not isinstance(value[key], bool) for key in keys)
            and value["device"] >= 0
            and value["inode"] > 0
            and min(value["uid"], value["gid"], value["mode"]) >= 0
            and value["mode"] <= 0o7777
        )

    @staticmethod
    def _directory_identity(dir_fd: int) -> dict[str, int]:
        info = os.fstat(dir_fd)
        return {
            "device": info.st_dev,
            "inode": info.st_ino,
            "uid": info.st_uid,
            "gid": info.st_gid,
            "mode": stat.S_IMODE(info.st_mode),
        }

    @staticmethod
    def _verify_directory_identity(dir_fd: int, expected: dict[str, int]) -> None:
        if IdentityMutationTransaction._directory_identity(dir_fd) != expected:
            raise ConflictError("A managed parent directory changed identity or metadata.")

    @contextmanager
    def _locked(self, *, exclusive: bool):
        chain = DirectoryChain(self.journal_path.parent)
        chain.__enter__()
        try:
            if self._journal_parent_identity is None:
                raise ConflictError("Journal parent identity was not initialized.")
            self._verify_directory_identity(chain.fd, self._journal_parent_identity)
            mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            try:
                fcntl.flock(chain.fd, mode | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise TransactionError("Another identity mutation is using this journal directory.") from exc
            yield
        finally:
            try:
                fcntl.flock(chain.fd, fcntl.LOCK_UN)
            finally:
                chain.close()

    def _verify_private_journal_parent(self) -> None:
        parent = self.journal_path.parent
        with DirectoryChain(parent) as chain:
            info = os.fstat(chain.fd)
            if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
                raise ConflictError("Journal directory must be an existing directory owned by the current user.")
            if (
                stat.S_IMODE(info.st_mode) & 0o077
                or not info.st_mode & stat.S_IWUSR
                or not info.st_mode & stat.S_IXUSR
            ):
                raise ConflictError("Journal directory must be private and owner-writable (normally mode 0700).")
            current = self._directory_identity(chain.fd)
            if self._journal_parent_identity is None:
                self._journal_parent_identity = current
            elif current != self._journal_parent_identity:
                raise ConflictError("Journal directory was replaced or its metadata changed.")

    def _open_parent(
        self,
        path: Path,
        expected_identity: dict[str, int] | None = None,
    ) -> tuple[DirectoryChain, str]:
        target = self._validate_allowed(path)
        chain = DirectoryChain(target.parent)
        try:
            chain.__enter__()
            chain.verify()
            if expected_identity is not None:
                self._verify_directory_identity(chain.fd, expected_identity)
            return chain, target.name
        except Exception:
            chain.close()
            raise

    def _capture(self, path: Path, *, expected_nlink: int = 1) -> MutationObjectIdentity | None:
        chain, name = self._open_parent(path)
        try:
            try:
                return capture_object_at(chain.fd, name, expected_nlink=expected_nlink)
            except FileNotFoundError:
                return None
        finally:
            chain.close()

    @staticmethod
    def _exists_at(dir_fd: int, name: str) -> bool:
        try:
            os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
            return True
        except FileNotFoundError:
            return False

    def _selected_root(self, target: Path) -> Path:
        candidates: list[Path] = []
        for root in self.allowed_roots:
            try:
                target.relative_to(root)
            except ValueError:
                continue
            candidates.append(root)
        if not candidates:
            raise ConflictError(f"Transaction path is outside the allowed roots: {target}")
        return max(candidates, key=lambda item: len(item.parts))

    def _plan_missing_parent_directories(
        self, requests: Iterable[IdentityMutationRequest]
    ) -> list[dict[str, Any]]:
        planned: dict[str, dict[str, Any]] = {}
        for request in requests:
            target = self._validate_allowed(request.path)
            root = self._selected_root(target)
            relative_parent = target.parent.relative_to(root)
            if not relative_parent.parts:
                continue
            current_path = root
            missing_parent = False
            with DirectoryChain(root) as chain:
                current_fd = chain.fd
                owned_fd: int | None = None
                try:
                    for component in relative_parent.parts:
                        child_path = current_path / component
                        if missing_parent:
                            planned.setdefault(
                                str(child_path),
                                {
                                    "path": str(child_path),
                                    "parent": str(current_path),
                                    "parent_identity": None,
                                    "identity": None,
                                    "stage_name": f".identity-dir-{secrets.token_hex(16)}",
                                },
                            )
                            current_path = child_path
                            continue
                        try:
                            entry = os.stat(component, dir_fd=current_fd, follow_symlinks=False)
                        except FileNotFoundError:
                            if request.operation != "CREATE":
                                raise ConflictError(
                                    f"Only CREATE may target a path below missing directories: {target}"
                                )
                            planned.setdefault(
                                str(child_path),
                                {
                                    "path": str(child_path),
                                    "parent": str(current_path),
                                    "parent_identity": self._directory_identity(current_fd),
                                    "identity": None,
                                    "stage_name": f".identity-dir-{secrets.token_hex(16)}",
                                },
                            )
                            missing_parent = True
                            current_path = child_path
                            continue
                        if not stat.S_ISDIR(entry.st_mode):
                            raise ConflictError(f"A target parent component is not a real directory: {child_path}")
                        flags = (
                            os.O_RDONLY
                            | os.O_DIRECTORY
                            | os.O_NOFOLLOW
                            | getattr(os, "O_CLOEXEC", 0)
                        )
                        try:
                            child_fd = os.open(component, flags, dir_fd=current_fd)
                        except OSError as exc:
                            raise ConflictError(f"Directory component changed while opening: {child_path}") from exc
                        opened = os.fstat(child_fd)
                        if (
                            not stat.S_ISDIR(opened.st_mode)
                            or (entry.st_dev, entry.st_ino) != (opened.st_dev, opened.st_ino)
                        ):
                            os.close(child_fd)
                            raise ConflictError(f"Directory component changed while opening: {child_path}")
                        if owned_fd is not None:
                            os.close(owned_fd)
                        owned_fd = child_fd
                        current_fd = child_fd
                        current_path = child_path
                finally:
                    if owned_fd is not None:
                        os.close(owned_fd)
            if missing_parent and request.operation != "CREATE":
                raise ConflictError(f"Only CREATE may create missing parent directories: {target}")
        return sorted(planned.values(), key=lambda item: (len(Path(item["path"]).parts), item["path"]))

    def _create_planned_directories(self, journal: dict[str, Any]) -> None:
        directory_by_path = {item["path"]: item for item in journal["directories"]}
        for item in journal["directories"]:
            parent_path = Path(item["parent"])
            if item["parent_identity"] is None:
                parent_item = directory_by_path.get(str(parent_path))
                if parent_item is None or parent_item["identity"] is None:
                    raise ConflictError(f"The parent directory has no journaled identity: {parent_path}")
                item["parent_identity"] = dict(parent_item["identity"])
                self._write_journal(journal)
            with DirectoryChain(parent_path) as parent:
                self._verify_directory_identity(parent.fd, item["parent_identity"])
                final_name = Path(item["path"]).name
                stage_name = item["stage_name"]
                os.mkdir(stage_name, 0o700, dir_fd=parent.fd)
                fsync_directory_fd(parent.fd)
                flags = (
                    os.O_RDONLY
                    | os.O_DIRECTORY
                    | os.O_NOFOLLOW
                    | getattr(os, "O_CLOEXEC", 0)
                )
                stage_fd = os.open(stage_name, flags, dir_fd=parent.fd)
                try:
                    stage_entry = os.stat(stage_name, dir_fd=parent.fd, follow_symlinks=False)
                    stage_opened = os.fstat(stage_fd)
                    if (
                        not stat.S_ISDIR(stage_entry.st_mode)
                        or not stat.S_ISDIR(stage_opened.st_mode)
                        or (stage_entry.st_dev, stage_entry.st_ino)
                        != (stage_opened.st_dev, stage_opened.st_ino)
                    ):
                        raise ConflictError(f"Staged directory identity mismatch: {stage_name}")
                    os.fchmod(stage_fd, 0o755)
                    os.fsync(stage_fd)
                    item["identity"] = self._directory_identity(stage_fd)
                    self._write_journal(journal)
                    # Keep the stage FD open across promotion. The final name is
                    # accepted only if it still points to this exact open object.
                    rename_no_replace_at(parent.fd, stage_name, final_name)
                    final_entry = os.stat(final_name, dir_fd=parent.fd, follow_symlinks=False)
                    final_opened = os.fstat(stage_fd)
                    if (
                        not stat.S_ISDIR(final_entry.st_mode)
                        or (final_entry.st_dev, final_entry.st_ino)
                        != (final_opened.st_dev, final_opened.st_ino)
                        or self._directory_identity(stage_fd) != item["identity"]
                    ):
                        raise ConflictError(f"Promoted directory identity mismatch: {item['path']}")
                finally:
                    os.close(stage_fd)

    def _bind_created_parent_identities(self, journal: dict[str, Any]) -> None:
        directories = {item["path"]: item for item in journal["directories"]}
        for operation in journal["operations"]:
            if operation["parent_identity"] is not None:
                continue
            parent_path = str(Path(operation["path"]).parent)
            directory = directories.get(parent_path)
            if directory is None or directory["identity"] is None:
                raise ConflictError(f"Target parent was not created by this transaction: {parent_path}")
            with DirectoryChain(parent_path) as parent:
                identity = self._directory_identity(parent.fd)
                if identity != directory["identity"]:
                    raise ConflictError(f"Created target parent changed identity: {parent_path}")
                operation["parent_identity"] = identity
                self._write_journal(journal)

    def _read_journal(self) -> tuple[dict[str, Any] | None, MutationObjectIdentity | None]:
        with DirectoryChain(self.journal_path.parent) as chain:
            if self._journal_parent_identity is None:
                raise ConflictError("Journal parent identity was not initialized.")
            self._verify_directory_identity(chain.fd, self._journal_parent_identity)
            try:
                journal_id = capture_object_at(chain.fd, self.journal_path.name)
            except FileNotFoundError:
                return None, None
            info = os.stat(self.journal_path.name, dir_fd=chain.fd, follow_symlinks=False)
            if (
                (info.st_dev, info.st_ino) != (journal_id.device, journal_id.inode)
                or info.st_uid != os.getuid()
                or info.st_gid != os.getgid()
                or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1
                or info.st_size > MAX_JOURNAL_BYTES
            ):
                raise ConflictError("Transaction journal has unsafe ownership, mode, link count, or size.")
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
            fd = os.open(self.journal_path.name, flags, dir_fd=chain.fd)
            try:
                opened = os.fstat(fd)
                if (opened.st_dev, opened.st_ino) != (journal_id.device, journal_id.inode):
                    raise ConflictError("Transaction journal changed while opening.")
                raw = bytearray()
                while len(raw) <= MAX_JOURNAL_BYTES:
                    block = os.read(fd, min(65536, MAX_JOURNAL_BYTES + 1 - len(raw)))
                    if not block:
                        break
                    raw.extend(block)
                after = os.fstat(fd)
            finally:
                os.close(fd)
            current = capture_object_at(chain.fd, self.journal_path.name)
            stable_fields = (
                "st_dev", "st_ino", "st_uid", "st_gid", "st_mode",
                "st_size", "st_nlink", "st_mtime_ns", "st_ctime_ns",
            )
            before_values = tuple(getattr(info, key) for key in stable_fields)
            opened_values = tuple(getattr(opened, key) for key in stable_fields)
            after_values = tuple(getattr(after, key) for key in stable_fields)
            if (
                current != journal_id
                or before_values != opened_values
                or before_values != after_values
                or (after.st_dev, after.st_ino) != (journal_id.device, journal_id.inode)
            ):
                raise ConflictError("Transaction journal changed during read.")
        if len(raw) > MAX_JOURNAL_BYTES:
            raise ConflictError("Transaction journal exceeds the supported size.")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ConflictError("Transaction journal is invalid JSON.") from exc
        self._validate_journal(data)
        return data, journal_id

    def _validate_journal(self, data: Any, *, _previous: bool = False) -> None:
        if (
            not isinstance(data, dict)
            or set(data) != {
                "schema", "kind", "component", "state", "created_at",
                "journal_parent_identity", "activation_required", "activation_pending",
                "generation_id", "previous_generation", "directories", "operations",
            }
            or data.get("schema") != JOURNAL_SCHEMA
            or data.get("kind") != JOURNAL_KIND
            or data.get("component") != self.component
            or not isinstance(data.get("generation_id"), str)
            or len(data.get("generation_id", "")) != 32
            or any(char not in "0123456789abcdef" for char in data.get("generation_id", ""))
            or data.get("state") not in {"prepared", "committed", "rollback_failed"}
            or (data.get("state") == "committed" and data.get("activation_pending"))
            or not isinstance(data.get("activation_required"), bool)
            or not isinstance(data.get("activation_pending"), bool)
            or (data.get("activation_pending") and not data.get("activation_required"))
            or not isinstance(data.get("directories"), list)
            or not isinstance(data.get("operations"), list)
        ):
            raise ConflictError("Transaction journal schema or component is invalid.")
        if self._journal_parent_identity is None or data.get("journal_parent_identity") != self._journal_parent_identity:
            raise ConflictError("Journal parent directory identity does not match its recorded identity.")

        previous_generation = data.get("previous_generation")
        if _previous and (
            data.get("state") != "committed"
            or data.get("activation_pending")
            or previous_generation is not None
        ):
            raise ConflictError("A previous generation must be a committed leaf journal.")
        if previous_generation is not None:
            if _previous:
                raise ConflictError("Nested previous generations are not supported.")
            self._validate_journal(previous_generation, _previous=True)
            if (
                previous_generation["generation_id"] == data["generation_id"]
                or previous_generation["journal_parent_identity"] != data["journal_parent_identity"]
            ):
                raise ConflictError("Previous generation identity or journal parent is inconsistent.")

        directory_paths: set[str] = set()
        directory_records: dict[str, dict[str, Any]] = {}
        staged_directory_paths: set[str] = set()
        previous_depth = 0
        for item in data["directories"]:
            keys = {"path", "parent", "parent_identity", "identity", "stage_name"}
            if not isinstance(item, dict) or set(item) != keys:
                raise ConflictError("Malformed directory entry in transaction journal.")
            if not isinstance(item["path"], str) or not isinstance(item["parent"], str):
                raise ConflictError("Malformed directory path in transaction journal.")
            path = self._validate_allowed(Path(item["path"]))
            parent = self._validate_directory_path(Path(item["parent"]))
            if str(path) != item["path"] or str(parent) != item["parent"] or path.parent != parent:
                raise ConflictError("Non-canonical or inconsistent directory path in transaction journal.")
            if item["path"] in directory_paths:
                raise ConflictError("Duplicate directory path in transaction journal.")
            if item["path"] in {str(Path(op.get("path", ""))) for op in data["operations"] if isinstance(op, dict)}:
                raise ConflictError("A transaction target cannot also be a managed directory.")
            depth = len(path.parts)
            if depth < previous_depth:
                raise ConflictError("Managed directories are not ordered parent-first.")
            previous_depth = depth
            parent_identity = item["parent_identity"]
            if parent_identity is not None and not self._valid_directory_identity(parent_identity):
                raise ConflictError("Malformed parent identity in directory journal entry.")
            identity = item["identity"]
            stage_name = item["stage_name"]
            if not isinstance(stage_name, str):
                raise ConflictError("Malformed staged-directory name in journal.")
            validate_entry_name(stage_name)
            prefix = ".identity-dir-"
            suffix = stage_name[len(prefix):] if stage_name.startswith(prefix) else ""
            if len(suffix) != 32 or any(char not in "0123456789abcdef" for char in suffix):
                raise ConflictError("Unsafe staged-directory name in journal.")
            staged_path = str(parent / stage_name)
            if staged_path in staged_directory_paths:
                raise ConflictError("Duplicate staged-directory path in journal.")
            staged_directory_paths.add(staged_path)
            if identity is not None and not self._valid_directory_identity(identity):
                raise ConflictError("Malformed created-directory identity in journal.")
            if identity is not None and parent_identity is None:
                raise ConflictError("A captured directory identity requires a captured parent identity.")
            if identity is None and data["state"] == "committed":
                raise ConflictError("A committed journal cannot contain an unrecorded directory identity.")
            if parent_identity is None and item["parent"] not in directory_paths:
                raise ConflictError("A planned directory parent is not listed before its child.")
            if item["parent"] in directory_records and parent_identity is not None:
                parent_record = directory_records[item["parent"]]
                if parent_record["identity"] is None or parent_identity != parent_record["identity"]:
                    raise ConflictError("Child directory parent identity differs from its parent record.")
            directory_paths.add(item["path"])
            directory_records[item["path"]] = item

        seen: set[str] = set()
        for item in data["operations"]:
            keys = {"path", "operation", "before", "after", "stage_name", "backup_name", "parent_identity"}
            if not isinstance(item, dict) or set(item) != keys:
                raise ConflictError("Malformed operation in transaction journal.")
            if not isinstance(item["path"], str) or not isinstance(item["operation"], str):
                raise ConflictError("Malformed path or operation type in transaction journal.")
            target = self._validate_allowed(Path(item["path"]))
            if str(target) != item["path"] or item["path"] in seen:
                raise ConflictError("Non-canonical or duplicate transaction target.")
            seen.add(item["path"])
            parent_identity = item["parent_identity"]
            op = item["operation"]
            if parent_identity is None:
                if op != "CREATE" or str(target.parent) not in directory_records:
                    raise ConflictError("Only a CREATE below a journaled new directory may lack parent identity.")
            elif not self._valid_directory_identity(parent_identity):
                raise ConflictError("Malformed parent-directory identity in transaction journal.")
            elif str(target.parent) in directory_records:
                parent_record_identity = directory_records[str(target.parent)]["identity"]
                if parent_record_identity is None or parent_identity != parent_record_identity:
                    raise ConflictError("Operation parent identity differs from its managed directory record.")
            if op not in {"CREATE", "KEEP", "UPDATE", "REMOVE"}:
                raise ConflictError("Unknown transaction operation.")
            before = _identity(item["before"])
            after = _identity(item["after"])
            if data["state"] == "committed" and parent_identity is None:
                raise ConflictError("A committed operation must have a recorded target-parent identity.")
            if op == "CREATE" and (before is not None or item["stage_name"] is None or item["backup_name"] is not None):
                raise ConflictError("Malformed CREATE journal entry.")
            if op in {"CREATE", "UPDATE"} and data["state"] == "committed" and after is None:
                raise ConflictError("A committed content mutation must have a recorded after identity.")
            if op == "KEEP" and (before is None or after is not None or item["stage_name"] is not None or item["backup_name"] is not None or parent_identity is None):
                raise ConflictError("Malformed KEEP journal entry.")
            if op == "UPDATE" and (before is None or item["stage_name"] is None or item["backup_name"] is not None or parent_identity is None):
                raise ConflictError("Malformed UPDATE journal entry.")
            if op == "REMOVE" and (before is None or after is not None or item["stage_name"] is not None or item["backup_name"] is None or parent_identity is None):
                raise ConflictError("Malformed REMOVE journal entry.")
            for name in (item["stage_name"], item["backup_name"]):
                if name is not None:
                    validate_entry_name(name)
            if op in {"CREATE", "UPDATE"} and after is not None and after.size > 1024 * 1024:
                raise ConflictError("Staged object exceeds supported size.")

    def _write_journal(self, data: dict[str, Any]) -> None:
        payload = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        if len(payload) > MAX_JOURNAL_BYTES:
            raise TransactionError("Transaction journal exceeds the supported size.")
        with DirectoryChain(self.journal_path.parent) as chain:
            self._verify_private_journal_parent()
            if self._journal_parent_identity is None:
                raise ConflictError("Journal parent identity was not initialized.")
            self._verify_directory_identity(chain.fd, self._journal_parent_identity)
            stage_name = f".{self.journal_path.name}.stage-{secrets.token_hex(8)}"
            staged_id = create_staged_file_at(chain.fd, stage_name, payload, mode=0o600)
            try:
                try:
                    old_id = capture_object_at(chain.fd, self.journal_path.name)
                except FileNotFoundError:
                    old_id = None
                if old_id is None:
                    link_no_replace_at(chain.fd, stage_name, self.journal_path.name)
                    if not staged_id.matches_at(chain.fd, self.journal_path.name, expected_nlink=2):
                        raise ConflictError("New journal identity failed verification.")
                    self._unlink_verified(chain.fd, stage_name, staged_id, expected_nlink=2)
                else:
                    rename_exchange_at(chain.fd, stage_name, self.journal_path.name)
                    if not staged_id.matches_at(chain.fd, self.journal_path.name):
                        raise ConflictError("Updated journal identity failed verification.")
                    if not old_id.matches_at(chain.fd, stage_name):
                        rename_exchange_at(chain.fd, stage_name, self.journal_path.name)
                        raise ConflictError("Previous journal identity changed during replacement.")
                    self._unlink_verified(chain.fd, stage_name, old_id)
                fsync_directory_fd(chain.fd)
            except Exception:
                try:
                    if staged_id.matches_at(chain.fd, stage_name):
                        self._unlink_verified(chain.fd, stage_name, staged_id)
                except Exception:
                    pass
                raise

    @staticmethod
    def _unlink_verified(
        dir_fd: int,
        name: str,
        identity: MutationObjectIdentity,
        *,
        expected_nlink: int = 1,
    ) -> None:
        validate_entry_name(name)
        if not identity.matches_at(dir_fd, name, expected_nlink=expected_nlink):
            raise ConflictError(f"Refusing to remove an object with an unexpected identity: {name}")
        quarantine = f".{name}.remove-{secrets.token_hex(8)}"
        rename_no_replace_at(dir_fd, name, quarantine)
        if not identity.matches_at(dir_fd, quarantine, expected_nlink=expected_nlink):
            try:
                rename_no_replace_at(dir_fd, quarantine, name)
            except Exception:
                pass
            raise ConflictError(f"Object changed while preparing identity-checked removal: {name}")
        os.unlink(quarantine, dir_fd=dir_fd)
        fsync_directory_fd(dir_fd)

    def _delete_journal(self, expected: MutationObjectIdentity) -> None:
        with DirectoryChain(self.journal_path.parent) as chain:
            if self._journal_parent_identity is None:
                raise ConflictError("Journal parent identity was not initialized.")
            self._verify_directory_identity(chain.fd, self._journal_parent_identity)
            self._unlink_verified(chain.fd, self.journal_path.name, expected)

    def _cleanup_generation_backups(self, generation: dict[str, Any]) -> None:
        """Remove only UPDATE/REMOVE backups of a fully superseded generation."""
        for operation in reversed(generation["operations"]):
            kind = operation["operation"]
            if kind == "UPDATE":
                backup_name = operation["stage_name"]
            elif kind == "REMOVE":
                backup_name = operation["backup_name"]
            else:
                continue
            before = _identity(operation["before"])
            if before is None or not isinstance(backup_name, str):
                raise ConflictError("Superseded generation has an incomplete backup identity.")
            target = Path(operation["path"])
            parent, _target_name = self._open_parent(target, operation["parent_identity"])
            try:
                # Absence is an idempotent result of cleanup interrupted after
                # unlink/fsync. A present but different inode is never adopted.
                if self._exists_at(parent.fd, backup_name):
                    if not before.matches_at(parent.fd, backup_name):
                        raise ConflictError(
                            f"Superseded backup identity changed; preserving: {target.parent / backup_name}"
                        )
                    self._unlink_verified(parent.fd, backup_name, before)
            finally:
                parent.close()

    def _finalize_previous_generation(self) -> bool:
        """Finish idempotent cleanup after the new generation is committed."""
        journal, _journal_id = self._read_journal()
        if journal is None or journal.get("previous_generation") is None:
            return False
        if journal["state"] != "committed":
            raise TransactionError("Previous-generation cleanup is allowed only after COMMITTED.")
        previous = journal["previous_generation"]
        self._cleanup_generation_backups(previous)
        journal["previous_generation"] = None
        self._write_journal(journal)
        return True

    def _normalize_requests(
        self, requests: Iterable[IdentityMutationRequest]
    ) -> list[IdentityMutationRequest]:
        result: list[IdentityMutationRequest] = []
        seen: set[str] = set()
        for request in requests:
            if not isinstance(request, IdentityMutationRequest):
                raise TypeError("requests must contain IdentityMutationRequest values")
            path = self._validate_allowed(request.path)
            key = str(path)
            if key in seen:
                raise ConflictError(f"Duplicate transaction target: {path}")
            if path == self.journal_path:
                raise ConflictError("A transaction cannot mutate its own journal path.")
            seen.add(key)
            if request.operation not in {"CREATE", "KEEP", "UPDATE", "REMOVE"}:
                raise ValueError(f"Unsupported transaction operation: {request.operation}")
            if request.operation in {"CREATE", "UPDATE"}:
                if not isinstance(request.content, bytes):
                    raise ValueError(f"{request.operation} requires bytes content")
                if len(request.content) > 1024 * 1024:
                    raise ConflictError("Desired file exceeds supported size.")
                if not isinstance(request.mode, int) or isinstance(request.mode, bool) or not 0 <= request.mode <= 0o7777:
                    raise ValueError("mode is outside the valid permission range")
            elif request.content is not None:
                raise ValueError(f"{request.operation} does not accept content")
            if request.operation == "CREATE" and request.expected_before is not None:
                raise ValueError("CREATE must not provide expected_before")
            if request.operation != "CREATE" and not isinstance(request.expected_before, MutationObjectIdentity):
                raise ValueError(f"{request.operation} requires an expected_before identity")
            result.append(IdentityMutationRequest(path, request.operation, request.expected_before, request.content, request.mode))
        targets = [item.path for item in result]
        for target in targets:
            if any(other != target and target in other.parents for other in targets):
                raise ConflictError("A transaction target cannot also be a parent directory of another target.")
        return sorted(result, key=lambda item: str(item.path))

    def dry_run(self, requests: Iterable[IdentityMutationRequest]) -> list[tuple[Path, str]]:
        with self._locked(exclusive=False):
            return self._dry_run_locked(requests)

    def _dry_run_locked(self, requests: Iterable[IdentityMutationRequest]) -> list[tuple[Path, str]]:
        journal, _journal_id = self._read_journal()
        if journal is not None:
            if journal["state"] != "committed":
                raise TransactionError("A previous identity mutation is incomplete; recover it before dry-run.")
            if journal.get("previous_generation") is not None:
                raise TransactionError("Committed generation backup cleanup is pending; run recover() before dry-run.")
        normalized = self._normalize_requests(requests)
        planned = self._plan_missing_parent_directories(normalized)
        planned_paths = {item["path"] for item in planned}
        output: list[tuple[Path, str]] = []
        for request in normalized:
            missing_parent = (
                str(request.path.parent) in planned_paths
                or any(str(parent) in planned_paths for parent in request.path.parent.parents)
            )
            if missing_parent:
                if request.operation != "CREATE":
                    raise ConflictError(f"Only CREATE may target a path below missing directories: {request.path}")
                current = None
            else:
                current = self._capture(request.path)
            if request.operation == "CREATE":
                if current is not None:
                    raise ConflictError(f"CREATE target already exists: {request.path}")
            elif current != request.expected_before:
                raise ConflictError(f"Target identity differs from expected_before: {request.path}")
            output.append((request.path, request.operation))
        return output

    def status(self) -> dict[str, Any] | None:
        with self._locked(exclusive=False):
            journal, _identity_value = self._read_journal()
            return journal

    def apply(
        self,
        requests: Iterable[IdentityMutationRequest],
        *,
        activate: ActivateCallback | None = None,
        validate: ValidateCallback | None = None,
        rollback_activate: ActivateCallback | None = None,
        rollback_validate: ValidateCallback | None = None,
    ) -> bool:
        with self._locked(exclusive=True):
            return self._apply_locked(
                requests,
                activate=activate,
                validate=validate,
                rollback_activate=rollback_activate,
                rollback_validate=rollback_validate,
            )

    def _apply_locked(
        self,
        requests: Iterable[IdentityMutationRequest],
        *,
        activate: ActivateCallback | None,
        validate: ValidateCallback | None,
        rollback_activate: ActivateCallback | None,
        rollback_validate: ValidateCallback | None,
    ) -> bool:
        existing, _existing_id = self._read_journal()
        if existing is not None and existing["state"] != "committed":
            raise TransactionError("A prior identity mutation is incomplete; recover or roll it back before applying another transaction.")
        if existing is not None and existing.get("previous_generation") is not None:
            self._finalize_previous_generation()
            existing, _existing_id = self._read_journal()
        previous_generation = (
            json.loads(json.dumps(existing, ensure_ascii=False))
            if existing is not None else None
        )
        normalized = self._normalize_requests(requests)
        if not normalized:
            return False

        planned_directories = self._plan_missing_parent_directories(normalized)
        planned_paths = {item["path"] for item in planned_directories}
        operations: list[dict[str, Any]] = []
        for request in normalized:
            target = request.path
            parent_path = str(target.parent)
            parent_missing = parent_path in planned_paths or any(
                str(parent) in planned_paths for parent in target.parent.parents
            )
            if parent_missing:
                if request.operation != "CREATE":
                    raise ConflictError(f"Only CREATE may target a path below missing directories: {target}")
                current = None
                parent_identity = None
            else:
                parent, name = self._open_parent(target)
                try:
                    current = capture_object_at(parent.fd, name) if self._exists_at(parent.fd, name) else None
                    parent_identity = self._directory_identity(parent.fd)
                finally:
                    parent.close()
            if request.operation == "CREATE":
                if current is not None:
                    raise ConflictError(f"CREATE target already exists: {target}")
            elif current != request.expected_before:
                raise ConflictError(f"Target identity differs from expected_before: {target}")
            if request.operation in {"CREATE", "UPDATE"}:
                stage_name = f".{target.name}.identity-{secrets.token_hex(8)}"
            else:
                stage_name = None
            if request.operation == "REMOVE":
                backup_name = f".{target.name}.identity-backup-{secrets.token_hex(8)}"
            else:
                backup_name = None
            operations.append({
                "path": str(target),
                "operation": request.operation,
                "before": current.to_json() if current else None,
                "parent_identity": parent_identity,
                "after": None,
                "stage_name": stage_name,
                "backup_name": backup_name,
            })

        journal: dict[str, Any] = {
            "schema": JOURNAL_SCHEMA,
            "kind": JOURNAL_KIND,
            "component": self.component,
            "state": "prepared",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "journal_parent_identity": dict(self._journal_parent_identity or {}),
            "activation_required": activate is not None or rollback_activate is not None,
            "activation_pending": False,
            "generation_id": secrets.token_hex(16),
            "previous_generation": previous_generation,
            "directories": planned_directories,
            "operations": operations,
        }
        self._write_journal(journal)
        try:
            self._create_planned_directories(journal)
            self._bind_created_parent_identities(journal)
            request_by_path = {str(item.path): item for item in normalized}
            for operation in journal["operations"]:
                if operation["operation"] not in {"CREATE", "UPDATE"}:
                    continue
                request = request_by_path[operation["path"]]
                parent, _name = self._open_parent(request.path, operation["parent_identity"])
                try:
                    staged_identity = create_staged_file_at(
                        parent.fd,
                        operation["stage_name"],
                        request.content or b"",
                        mode=request.mode,
                    )
                    operation["after"] = staged_identity.to_json()
                    self._write_journal(journal)
                finally:
                    parent.close()

            for operation in journal["operations"]:
                path = Path(operation["path"])
                parent, name = self._open_parent(path, operation["parent_identity"])
                try:
                    kind = operation["operation"]
                    before = _identity(operation["before"])
                    after = _identity(operation["after"])
                    if kind == "KEEP":
                        if before is None or not before.matches_at(parent.fd, name):
                            raise ConflictError(f"KEEP target changed before commit: {path}")
                    elif kind == "CREATE":
                        if after is None:
                            raise TransactionError("CREATE stage identity is missing from journal.")
                        if self._exists_at(parent.fd, name):
                            raise ConflictError(f"CREATE target appeared during transaction: {path}")
                        link_no_replace_at(parent.fd, operation["stage_name"], name)
                        if not after.matches_at(parent.fd, name, expected_nlink=2):
                            raise ConflictError(f"CREATE promotion identity mismatch: {path}")
                        self._unlink_verified(parent.fd, operation["stage_name"], after, expected_nlink=2)
                    elif kind == "UPDATE":
                        if before is None or after is None or not before.matches_at(parent.fd, name):
                            raise ConflictError(f"UPDATE target changed before exchange: {path}")
                        if not after.matches_at(parent.fd, operation["stage_name"]):
                            raise ConflictError(f"UPDATE stage identity changed: {path}")
                        rename_exchange_at(parent.fd, operation["stage_name"], name)
                        if not after.matches_at(parent.fd, name) or not before.matches_at(parent.fd, operation["stage_name"]):
                            if after.matches_at(parent.fd, name):
                                rename_exchange_at(parent.fd, operation["stage_name"], name)
                            raise ConflictError(f"UPDATE exchange identity mismatch: {path}")
                    elif kind == "REMOVE":
                        if before is None or not before.matches_at(parent.fd, name):
                            raise ConflictError(f"REMOVE target changed before rename: {path}")
                        rename_no_replace_at(parent.fd, name, operation["backup_name"])
                        if not before.matches_at(parent.fd, operation["backup_name"]):
                            if not self._exists_at(parent.fd, name):
                                rename_no_replace_at(parent.fd, operation["backup_name"], name)
                            raise ConflictError(f"REMOVE backup identity mismatch: {path}")
                finally:
                    parent.close()

            self._verify_applied_operations(journal)
            self._verify_applied_directories(journal)
            if activate is not None:
                journal["activation_pending"] = True
                self._write_journal(journal)
                activate()
            if validate is not None:
                validate()
            self._verify_applied_operations(journal)
            self._verify_applied_directories(journal)
            journal["state"] = "committed"
            journal["activation_pending"] = False
            self._write_journal(journal)
        except Exception as exc:
            try:
                self._rollback_locked(
                    activate=rollback_activate if rollback_activate is not None else activate,
                    validate=rollback_validate,
                )
            except Exception as rollback_exc:
                raise TransactionError(f"Mutation failed ({exc}); rollback also failed ({rollback_exc}).") from rollback_exc
            raise TransactionError(f"Mutation failed and was rolled back: {exc}") from exc

        if journal.get("previous_generation") is not None:
            try:
                self._finalize_previous_generation()
            except Exception as exc:
                raise TransactionError(
                    "The new generation is committed, but identity-checked cleanup of the previous generation is pending; run recover() before another apply or rollback."
                ) from exc
        return True

    def _verify_applied_operations(self, journal: dict[str, Any]) -> None:
        for operation in journal["operations"]:
            target = Path(operation["path"])
            parent, name = self._open_parent(target, operation["parent_identity"])
            try:
                kind = operation["operation"]
                before = _identity(operation["before"])
                after = _identity(operation["after"])
                target_exists = self._exists_at(parent.fd, name)
                stage_name = operation["stage_name"]
                backup_name = operation["backup_name"]
                stage_exists = stage_name is not None and self._exists_at(parent.fd, stage_name)
                backup_exists = backup_name is not None and self._exists_at(parent.fd, backup_name)
                if kind == "KEEP":
                    valid = before is not None and before.matches_at(parent.fd, name)
                elif kind == "CREATE":
                    valid = (
                        after is not None
                        and target_exists
                        and after.matches_at(parent.fd, name)
                        and not stage_exists
                    )
                elif kind == "UPDATE":
                    valid = (
                        before is not None
                        and after is not None
                        and target_exists
                        and after.matches_at(parent.fd, name)
                        and stage_exists
                        and before.matches_at(parent.fd, stage_name)
                    )
                else:  # REMOVE
                    valid = (
                        before is not None
                        and not target_exists
                        and backup_exists
                        and before.matches_at(parent.fd, backup_name)
                    )
                if not valid:
                    raise ConflictError(f"Transaction postcondition failed; preserving objects: {target}")
            finally:
                parent.close()

    def _verify_applied_directories(self, journal: dict[str, Any]) -> None:
        for item in journal["directories"]:
            parent_path = Path(item["parent"])
            with DirectoryChain(parent_path) as parent:
                self._verify_directory_identity(parent.fd, item["parent_identity"])
                final_name = Path(item["path"]).name
                if self._exists_at(parent.fd, item["stage_name"]):
                    raise ConflictError(f"Staged directory remains after promotion: {item['stage_name']}")
                expected = item["identity"]
                if expected is None:
                    raise ConflictError(f"Created directory identity is missing: {item['path']}")
                try:
                    entry = os.stat(final_name, dir_fd=parent.fd, follow_symlinks=False)
                except FileNotFoundError as exc:
                    raise ConflictError(f"Created directory disappeared before commit: {item['path']}") from exc
                if not stat.S_ISDIR(entry.st_mode):
                    raise ConflictError(f"Created directory was replaced by a non-directory: {item['path']}")
                flags = (
                    os.O_RDONLY
                    | os.O_DIRECTORY
                    | os.O_NOFOLLOW
                    | getattr(os, "O_CLOEXEC", 0)
                )
                try:
                    child_fd = os.open(final_name, flags, dir_fd=parent.fd)
                except OSError as exc:
                    raise ConflictError(f"Could not verify created directory without following symlinks: {item['path']}") from exc
                try:
                    opened = os.fstat(child_fd)
                    if (
                        (entry.st_dev, entry.st_ino) != (opened.st_dev, opened.st_ino)
                        or self._directory_identity(child_fd) != expected
                    ):
                        raise ConflictError(f"Created directory identity changed before commit: {item['path']}")
                finally:
                    os.close(child_fd)

    def _prepare_rollback_reanchor_locked(
        self, requests: Iterable[IdentityMutationRequest]
    ) -> None:
        """Persist the KEEP generation that must remain after rollback."""
        journal, _journal_id = self._read_journal()
        if journal is None or journal["state"] != "committed":
            raise TransactionError("A rollback reanchor requires a committed identity generation.")
        if journal.get("previous_generation") is not None:
            self._finalize_previous_generation()
            journal, _journal_id = self._read_journal()
            if journal is None or journal["state"] != "committed":
                raise TransactionError("Previous-generation cleanup did not complete before rollback.")

        normalized = self._normalize_requests(requests)
        if not normalized:
            return
        recorded = {item["path"]: item for item in journal["operations"]}
        anchor_operations: list[dict[str, Any]] = []
        for request in normalized:
            if request.operation != "KEEP":
                raise ValueError("A rollback reanchor may contain only KEEP requests.")
            previous = recorded.get(str(request.path))
            if previous is None or previous["operation"] not in {"KEEP", "UPDATE", "REMOVE"}:
                raise ConflictError("Rollback reanchor target is not a previously managed object.")
            before = _identity(previous["before"])
            if before is None or before != request.expected_before:
                raise ConflictError("Rollback reanchor identity differs from the recorded before object.")
            parent_identity = previous["parent_identity"]
            if parent_identity is None:
                raise ConflictError("Rollback reanchor target has no recorded parent identity.")
            anchor_operations.append({
                "path": str(request.path),
                "operation": "KEEP",
                "before": before.to_json(),
                "after": None,
                "stage_name": None,
                "backup_name": None,
                "parent_identity": parent_identity,
            })

        anchor_generation = {
            "schema": JOURNAL_SCHEMA,
            "kind": JOURNAL_KIND,
            "component": self.component,
            "state": "committed",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "journal_parent_identity": self._journal_parent_identity,
            "activation_required": False,
            "activation_pending": False,
            "generation_id": secrets.token_hex(16),
            "previous_generation": None,
            "directories": [],
            "operations": anchor_operations,
        }
        self._validate_journal(anchor_generation, _previous=True)
        # Keep the current journal recoverable until its objects have been
        # restored. Recovery promotes this committed KEEP target afterwards.
        journal["state"] = "rollback_failed"
        journal["previous_generation"] = anchor_generation
        self._write_journal(journal)

    def rollback(
        self,
        *,
        activate: ActivateCallback | None = None,
        validate: ValidateCallback | None = None,
        reanchor: Iterable[IdentityMutationRequest] | None = None,
    ) -> bool:
        with self._locked(exclusive=True):
            if reanchor is not None:
                self._prepare_rollback_reanchor_locked(reanchor)
            return self._rollback_locked(activate=activate, validate=validate)

    def _rollback_locked(
        self,
        *,
        activate: ActivateCallback | None,
        validate: ValidateCallback | None,
    ) -> bool:
        journal, journal_id = self._read_journal()
        if journal is None or journal_id is None:
            return False
        if journal["state"] == "committed" and journal.get("previous_generation") is not None:
            self._finalize_previous_generation()
            journal, journal_id = self._read_journal()
            if journal is None or journal_id is None:
                return False
        journal["state"] = "rollback_failed"
        if journal.get("activation_required"):
            journal["activation_pending"] = True
        self._write_journal(journal)
        failures: list[str] = []

        for operation in reversed(journal["operations"]):
            target = Path(operation["path"])
            parent: DirectoryChain | None = None
            try:
                if operation["parent_identity"] is None:
                    if operation["operation"] != "CREATE":
                        failures.append(f"Missing parent identity for non-CREATE target; preserving: {target}")
                    # CREATE cannot acquire a stage or affect its target until
                    # its parent identity has been persisted.
                    continue
                parent, name = self._open_parent(target, operation["parent_identity"])
                kind = operation["operation"]
                before = _identity(operation["before"])
                after = _identity(operation["after"])
                stage_name = operation["stage_name"]
                backup_name = operation["backup_name"]
                target_exists = self._exists_at(parent.fd, name)
                stage_exists = stage_name is not None and self._exists_at(parent.fd, stage_name)
                backup_exists = backup_name is not None and self._exists_at(parent.fd, backup_name)

                if kind == "KEEP":
                    if before is None or not before.matches_at(parent.fd, name):
                        failures.append(f"KEEP object changed; preserving: {target}")
                elif kind == "CREATE":
                    if after is None:
                        if stage_exists or target_exists:
                            failures.append(f"CREATE stage identity was never journaled; preserving: {target}")
                        continue
                    links = int(target_exists) + int(stage_exists)
                    if target_exists and not after.matches_at(parent.fd, name, expected_nlink=links):
                        failures.append(f"CREATE target identity changed; preserving: {target}")
                    elif stage_exists and not after.matches_at(parent.fd, stage_name, expected_nlink=links):
                        failures.append(f"CREATE stage identity changed; preserving: {target}")
                    else:
                        if target_exists:
                            self._unlink_verified(parent.fd, name, after, expected_nlink=links)
                        if stage_exists:
                            self._unlink_verified(parent.fd, stage_name, after)
                elif kind == "UPDATE":
                    if before is None:
                        failures.append(f"UPDATE before identity is missing; preserving: {target}")
                        continue
                    if after is None:
                        # Promotion cannot occur until the stage identity has
                        # been persisted. With no stage entry, an unchanged
                        # before object means this UPDATE never mutated target.
                        # An unknown stage or diverged target remains a conflict.
                        if stage_exists:
                            failures.append(f"UPDATE stage identity was never journaled; preserving: {target}")
                        elif not target_exists or not before.matches_at(parent.fd, name):
                            failures.append(f"UPDATE target diverged before promotion; preserving: {target}")
                        continue
                    if target_exists and stage_exists:
                        if after.matches_at(parent.fd, name) and before.matches_at(parent.fd, stage_name):
                            rename_exchange_at(parent.fd, name, stage_name)
                        elif not (before.matches_at(parent.fd, name) and after.matches_at(parent.fd, stage_name)):
                            failures.append(f"UPDATE objects diverged; preserving: {target}")
                    elif target_exists and not stage_exists:
                        if not before.matches_at(parent.fd, name):
                            failures.append(f"UPDATE target identity changed; preserving: {target}")
                    else:
                        failures.append(f"UPDATE target or backup missing; preserving: {target}")
                    if self._exists_at(parent.fd, stage_name):
                        if after.matches_at(parent.fd, stage_name):
                            self._unlink_verified(parent.fd, stage_name, after)
                        else:
                            failures.append(f"UPDATE new object backup changed; preserving: {target}")
                elif kind == "REMOVE":
                    if before is None:
                        failures.append(f"REMOVE identity missing; preserving: {target}")
                    elif target_exists and not backup_exists:
                        if not before.matches_at(parent.fd, name):
                            failures.append(f"REMOVE target identity changed; preserving: {target}")
                    elif not target_exists and backup_exists:
                        if before.matches_at(parent.fd, backup_name):
                            rename_no_replace_at(parent.fd, backup_name, name)
                        else:
                            failures.append(f"REMOVE backup identity changed; preserving: {target}")
                    else:
                        failures.append(f"REMOVE target/backup state is ambiguous; preserving: {target}")
            except Exception as exc:
                failures.append(f"{target}: {exc}")
            finally:
                if parent is not None:
                    parent.close()

        directory_records = {item["path"]: item for item in journal["directories"]}
        for item in reversed(journal["directories"]):
            directory_path = Path(item["path"])
            parent_path = Path(item["parent"])
            parent_identity = item["parent_identity"]
            expected_identity = item["identity"]
            if parent_identity is None:
                parent_record = directory_records.get(str(parent_path))
                if parent_record is not None:
                    parent_identity = parent_record["identity"]
            if parent_identity is None:
                # The parent is another planned directory whose identity was
                # never captured. Its own record will classify any remaining
                # object; do not traverse an unknown directory here.
                continue
            try:
                with DirectoryChain(parent_path) as parent:
                    self._verify_directory_identity(parent.fd, parent_identity)
                    final_name = directory_path.name
                    stage_name = item["stage_name"]
                    final_exists = self._exists_at(parent.fd, final_name)
                    stage_exists = self._exists_at(parent.fd, stage_name)
                    if expected_identity is None:
                        if final_exists or stage_exists:
                            failures.append(f"Directory exists but its identity was never journaled; preserving: {directory_path}")
                        continue

                    def matches_directory(name: str) -> bool:
                        try:
                            entry = os.stat(name, dir_fd=parent.fd, follow_symlinks=False)
                        except FileNotFoundError:
                            return False
                        if not stat.S_ISDIR(entry.st_mode):
                            return False
                        flags = (
                            os.O_RDONLY
                            | os.O_DIRECTORY
                            | os.O_NOFOLLOW
                            | getattr(os, "O_CLOEXEC", 0)
                        )
                        try:
                            fd = os.open(name, flags, dir_fd=parent.fd)
                        except OSError:
                            return False
                        try:
                            opened = os.fstat(fd)
                            return (
                                stat.S_ISDIR(opened.st_mode)
                                and (entry.st_dev, entry.st_ino) == (opened.st_dev, opened.st_ino)
                                and self._directory_identity(fd) == expected_identity
                            )
                        finally:
                            os.close(fd)

                    final_matches = final_exists and matches_directory(final_name)
                    stage_matches = stage_exists and matches_directory(stage_name)
                    if final_exists and stage_exists:
                        if stage_matches and not final_matches:
                            try:
                                os.rmdir(stage_name, dir_fd=parent.fd)
                                fsync_directory_fd(parent.fd)
                            except OSError as exc:
                                failures.append(f"Staged directory could not be removed; preserving: {stage_name}: {exc}")
                        else:
                            failures.append(f"Created directory and stage paths are both occupied; preserving: {directory_path}")
                        continue
                    if not final_exists and not stage_exists:
                        continue
                    candidate = final_name if final_exists else stage_name
                    matches = final_matches if final_exists else stage_matches
                    if not matches:
                        failures.append(f"Created directory identity changed; preserving: {directory_path}")
                        continue
                    try:
                        os.rmdir(candidate, dir_fd=parent.fd)
                        fsync_directory_fd(parent.fd)
                    except OSError as exc:
                        failures.append(f"Created directory is not empty or could not be removed; preserving: {directory_path}: {exc}")
            except Exception as exc:
                failures.append(f"{directory_path}: {exc}")

        if journal.get("activation_pending"):
            if activate is None:
                failures.append("activation is pending but no activation callback was supplied")
            else:
                try:
                    activate()
                    journal["activation_pending"] = False
                    self._write_journal(journal)
                except Exception as exc:
                    failures.append(f"activation retry failed: {exc}")
        if validate is not None:
            try:
                validate()
            except Exception as exc:
                failures.append(f"post-rollback validation failed: {exc}")

        if failures:
            journal["state"] = "rollback_failed"
            self._write_journal(journal)
            raise TransactionError("Identity rollback is incomplete; journal retained: " + "; ".join(failures))

        latest, latest_id = self._read_journal()
        if latest is not None and latest_id is not None:
            previous = latest.get("previous_generation")
            if previous is not None:
                # Promote the persisted recovery target only after every
                # operation from the current generation has been reversed.
                self._write_journal(previous)
            else:
                self._delete_journal(latest_id)
        return True

    def recover(
        self,
        *,
        activate: ActivateCallback | None = None,
        validate: ValidateCallback | None = None,
    ) -> bool:
        with self._locked(exclusive=True):
            journal, _journal_id = self._read_journal()
            if journal is None:
                return False
            if journal["state"] == "committed":
                return self._finalize_previous_generation()
            return self._rollback_locked(activate=activate, validate=validate)
