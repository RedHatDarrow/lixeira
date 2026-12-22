"""Identity-bound, fd-relative transactions for CREATE/KEEP/UPDATE/REMOVE.

This layer deliberately requires existing target parent directories. It does not
create systemd drop-in directories or integrate with phase 08 yet.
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

JOURNAL_KIND = "identity-mutation-v1"
JOURNAL_SCHEMA = 1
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
    """Apply identity-checked file mutations with a recoverable JSON journal.

    The journal directory and every target parent must already exist. Targets
    are constrained to caller-supplied roots and are always accessed through
    retained DirectoryChain descriptors.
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

    def _validate_journal(self, data: Any) -> None:
        if (
            not isinstance(data, dict)
            or set(data) != {
                "schema", "kind", "component", "state", "created_at",
                "journal_parent_identity", "activation_required", "activation_pending", "operations",
            }
            or data.get("schema") != JOURNAL_SCHEMA
            or data.get("kind") != JOURNAL_KIND
            or data.get("component") != self.component
            or data.get("state") not in {"prepared", "committed", "rollback_failed"}
            or not isinstance(data.get("activation_required"), bool)
            or not isinstance(data.get("activation_pending"), bool)
            or (data.get("activation_pending") and not data.get("activation_required"))
            or not isinstance(data.get("operations"), list)
        ):
            raise ConflictError("Transaction journal schema or component is invalid.")
        if self._journal_parent_identity is None or data.get("journal_parent_identity") != self._journal_parent_identity:
            raise ConflictError("Journal parent directory identity does not match its recorded identity.")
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
            identity_keys = {"device", "inode", "uid", "gid", "mode"}
            if (
                not isinstance(parent_identity, dict)
                or set(parent_identity) != identity_keys
                or any(
                    not isinstance(parent_identity[key], int) or isinstance(parent_identity[key], bool)
                    for key in identity_keys
                )
                or parent_identity["device"] < 0
                or parent_identity["inode"] <= 0
                or min(parent_identity["uid"], parent_identity["gid"], parent_identity["mode"]) < 0
                or parent_identity["mode"] > 0o7777
            ):
                raise ConflictError("Malformed parent-directory identity in transaction journal.")
            op = item["operation"]
            if op not in {"CREATE", "KEEP", "UPDATE", "REMOVE"}:
                raise ConflictError("Unknown transaction operation.")
            before = _identity(item["before"])
            after = _identity(item["after"])
            if op == "CREATE" and (before is not None or item["stage_name"] is None or item["backup_name"] is not None):
                raise ConflictError("Malformed CREATE journal entry.")
            if op == "KEEP" and (before is None or after is not None or item["stage_name"] is not None or item["backup_name"] is not None):
                raise ConflictError("Malformed KEEP journal entry.")
            if op == "UPDATE" and (before is None or item["stage_name"] is None or item["backup_name"] is not None):
                raise ConflictError("Malformed UPDATE journal entry.")
            if op == "REMOVE" and (before is None or after is not None or item["stage_name"] is not None or item["backup_name"] is None):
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
        return sorted(result, key=lambda item: str(item.path))

    def dry_run(self, requests: Iterable[IdentityMutationRequest]) -> list[tuple[Path, str]]:
        with self._locked(exclusive=False):
            return self._dry_run_locked(requests)

    def _dry_run_locked(self, requests: Iterable[IdentityMutationRequest]) -> list[tuple[Path, str]]:
        journal, _journal_id = self._read_journal()
        if journal is not None:
            raise TransactionError("A previous identity mutation journal exists; rollback or inspect it first.")
        output: list[tuple[Path, str]] = []
        for request in self._normalize_requests(requests):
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
        if existing is not None:
            raise TransactionError("A prior identity mutation journal exists; rollback it before applying another transaction.")
        normalized = self._normalize_requests(requests)
        if not normalized:
            return False

        operations: list[dict[str, Any]] = []
        for request in normalized:
            target = request.path
            parent, name = self._open_parent(target)
            try:
                current = capture_object_at(parent.fd, name) if self._exists_at(parent.fd, name) else None
                if request.operation == "CREATE":
                    if current is not None:
                        raise ConflictError(f"CREATE target already exists: {target}")
                elif current != request.expected_before:
                    raise ConflictError(f"Target identity differs from expected_before: {target}")
                if request.operation in {"CREATE", "UPDATE"}:
                    stage_name = f".{name}.identity-{secrets.token_hex(8)}"
                else:
                    stage_name = None
                if request.operation == "REMOVE":
                    backup_name = f".{name}.identity-backup-{secrets.token_hex(8)}"
                else:
                    backup_name = None
                operations.append({
                    "path": str(target),
                    "operation": request.operation,
                    "before": current.to_json() if current else None,
                    "parent_identity": self._directory_identity(parent.fd),
                    "after": None,
                    "stage_name": stage_name,
                    "backup_name": backup_name,
                })
            finally:
                parent.close()

        journal: dict[str, Any] = {
            "schema": JOURNAL_SCHEMA,
            "kind": JOURNAL_KIND,
            "component": self.component,
            "state": "prepared",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "journal_parent_identity": dict(self._journal_parent_identity or {}),
            "activation_required": activate is not None or rollback_activate is not None,
            "activation_pending": False,
            "operations": operations,
        }
        self._write_journal(journal)
        try:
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
            if activate is not None:
                journal["activation_pending"] = True
                self._write_journal(journal)
                activate()
            if validate is not None:
                validate()
            self._verify_applied_operations(journal)
            journal["state"] = "committed"
            journal["activation_pending"] = False
            self._write_journal(journal)
            return True
        except Exception as exc:
            try:
                self._rollback_locked(
                    activate=rollback_activate if rollback_activate is not None else activate,
                    validate=rollback_validate,
                )
            except Exception as rollback_exc:
                raise TransactionError(f"Mutation failed ({exc}); rollback also failed ({rollback_exc}).") from rollback_exc
            raise TransactionError(f"Mutation failed and was rolled back: {exc}") from exc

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

    def rollback(
        self,
        *,
        activate: ActivateCallback | None = None,
        validate: ValidateCallback | None = None,
    ) -> bool:
        with self._locked(exclusive=True):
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
        journal["state"] = "rollback_failed"
        if journal.get("activation_required"):
            journal["activation_pending"] = True
        self._write_journal(journal)
        failures: list[str] = []

        for operation in reversed(journal["operations"]):
            target = Path(operation["path"])
            parent: DirectoryChain | None = None
            try:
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
            if journal is None or journal["state"] == "committed":
                return False
            return self._rollback_locked(activate=activate, validate=validate)
