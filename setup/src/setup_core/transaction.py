"""Journaled, recoverable file transactions for installer components."""

from __future__ import annotations

import logging
import os
import stat
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .errors import ConflictError, TransactionError
from .filesystem import (
    FileSnapshot,
    desired_snapshot,
    ensure_no_symlink_parents,
    restore_snapshot,
)
from .manifest import load_manifest, write_manifest

ReloadCallback = Callable[[], None]
VerifyCallback = Callable[[], None]


@dataclass(frozen=True)
class FileChange:
    path: Path
    content: bytes | None
    mode: int = 0o644

    @classmethod
    def text(cls, path: Path, content: str, mode: int = 0o644) -> "FileChange":
        return cls(path, content.encode("utf-8"), mode)


@dataclass
class PlannedFile:
    path: Path
    operation_before: FileSnapshot
    managed_before: FileSnapshot
    after: FileSnapshot


class FileTransaction:
    """Owns one component's managed files and preserves their original state."""

    def __init__(
        self,
        component: str,
        manifest_path: Path,
        logger: logging.Logger,
        *,
        allowed_roots: tuple[Path, ...] | list[Path],
    ) -> None:
        if not allowed_roots:
            raise ValueError("At least one allowed_roots entry is required")
        self.component = component
        self.manifest_path = manifest_path
        self.logger = logger
        self.allowed_roots = tuple(Path(root).expanduser().absolute() for root in allowed_roots)
        for root in self.allowed_roots:
            ensure_no_symlink_parents(root)
            if not root.is_dir():
                raise ConflictError(f"Allowed transaction root must already exist as a directory: {root}")

    def _validate_target(self, path: Path) -> Path:
        candidate = Path(os.path.abspath(path.expanduser()))
        for root in self.allowed_roots:
            try:
                candidate.relative_to(root)
                return candidate
            except ValueError:
                continue
        raise ConflictError(
            f"Transaction target is outside the component's allowed directories: {candidate}"
        )

    def _manifest_directories(self, data: dict[str, Any] | None) -> list[str]:
        if data is None:
            return []
        values = data.get("managed_directories", [])
        if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
            raise ConflictError("Malformed managed_directories entry in transaction manifest.")
        normalized: list[str] = []
        for value in values:
            directory = self._validate_target(Path(value))
            ensure_no_symlink_parents(directory)
            if directory.exists() and not directory.is_dir():
                raise ConflictError(f"Managed directory path is no longer a directory: {directory}")
            normalized.append(str(directory))
        return sorted(set(normalized))

    def _existing(self) -> dict[str, Any] | None:
        data = load_manifest(self.manifest_path, self.component)
        if data and data["state"] == "rollback_failed":
            raise TransactionError(
                f"A previous rollback for {self.component} is incomplete. "
                f"Retry --rollback or inspect {self.manifest_path}."
            )
        if data and data["state"] == "prepared":
            raise TransactionError(
                f"An interrupted transaction exists for {self.component}. "
                f"Run --rollback before retrying installation."
            )
        self._manifest_directories(data)
        return data

    def _planned_directories(self, paths: Iterable[Path]) -> list[Path]:
        missing: set[Path] = set()
        for path in paths:
            root = next(root for root in self.allowed_roots if path.is_relative_to(root))
            parent = path.parent
            while parent != root:
                if parent.is_symlink():
                    raise ConflictError(f"Refusing a symlinked directory: {parent}")
                if parent.exists():
                    if not parent.is_dir():
                        raise ConflictError(f"Expected a directory, found another file type: {parent}")
                else:
                    missing.add(parent)
                if root not in parent.parents:
                    raise ConflictError(f"Path escaped its allowed root while planning directories: {path}")
                parent = parent.parent
        return sorted(missing, key=lambda item: (len(item.parts), str(item)))

    @staticmethod
    def _remove_empty_directories(
        directories: Iterable[Path],
        identities: dict[str, dict[str, int]] | None = None,
    ) -> list[str]:
        failures: list[str] = []
        expected_identities = identities or {}
        for directory in reversed(list(directories)):
            expected = expected_identities.get(str(directory))
            # Older manifests contain paths only. Without an inode snapshot,
            # leaving an empty directory is safer than deleting a replacement.
            if not isinstance(expected, dict):
                continue
            try:
                ensure_no_symlink_parents(directory)
            except ConflictError as exc:
                failures.append(str(exc))
                continue
            try:
                info = directory.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                failures.append(f"could not inspect managed directory {directory}: {exc}")
                continue
            if not stat.S_ISDIR(info.st_mode):
                failures.append(f"managed directory changed type; preserving it: {directory}")
                continue
            actual = {
                "dev": info.st_dev,
                "ino": info.st_ino,
                "uid": info.st_uid,
                "gid": info.st_gid,
                "mode": stat.S_IMODE(info.st_mode),
            }
            if actual != expected:
                failures.append(f"managed directory identity or metadata changed; preserving it: {directory}")
                continue
            try:
                directory.rmdir()
            except OSError as exc:
                failures.append(f"could not remove directory (not empty or inaccessible): {directory}: {exc}")
        return failures

    def _plan(
        self, changes: Iterable[FileChange]
    ) -> tuple[list[PlannedFile], dict[str, Any] | None, list[Path]]:
        old = self._existing()
        old_files = old["files"] if old else {}
        requested: dict[str, FileChange] = {}
        for change in changes:
            path = self._validate_target(change.path)
            key = str(path)
            if key in requested:
                raise ConflictError(f"Duplicate transaction target: {path}")
            requested[key] = FileChange(path, change.content, change.mode)

        # Files from an earlier committed generation that disappeared from the
        # new desired set are removed transactionally, then restored by rollback.
        for key in old_files:
            old_path = self._validate_target(Path(key))
            if key not in requested:
                requested[key] = FileChange(old_path, None)

        plan: list[PlannedFile] = []
        for key, change in sorted(requested.items()):
            current = FileSnapshot.capture(change.path)
            previous = old_files.get(key)
            if previous is not None:
                managed_before = FileSnapshot.from_json(previous["managed_before"])
                expected_after = FileSnapshot.from_json(previous["after"])
                if not current.matches(expected_after):
                    raise ConflictError(
                        "Managed file was changed outside this installer; refusing to overwrite it:\n"
                        f"  {change.path}"
                    )
            else:
                managed_before = current
            after = desired_snapshot(change.path, change.content, change.mode)
            if previous is None and current.exists and not current.matches(after):
                raise ConflictError(
                    "Target already exists with different content and is not managed by this installer; "
                    f"refusing to overwrite it:\n  {change.path}"
                )
            plan.append(PlannedFile(change.path, current, managed_before, after))
        directories = self._planned_directories(item.path for item in plan if item.after.exists)
        return plan, old, directories

    @staticmethod
    def _entries(plan: list[PlannedFile]) -> dict[str, Any]:
        return {
            str(item.path): {
                "operation_before": item.operation_before.to_json(),
                "managed_before": item.managed_before.to_json(),
                "after": item.after.to_json(),
            }
            for item in plan
        }

    def dry_run(self, changes: Iterable[FileChange]) -> list[tuple[Path, str]]:
        plan, _, directories = self._plan(changes)
        for directory in directories:
            self.logger.info("[MKDIR] %s", directory)
        output: list[tuple[Path, str]] = []
        for item in plan:
            if item.operation_before.matches(item.after):
                action = "KEEP"
            elif not item.operation_before.exists and item.after.exists:
                action = "CREATE"
            elif item.operation_before.exists and not item.after.exists:
                action = "REMOVE"
            else:
                action = "UPDATE"
            output.append((item.path, action))
        return output

    def _restore_operation_before(
        self,
        plan: list[PlannedFile],
        old: dict[str, Any] | None,
        activate: ReloadCallback | None,
        created_directories: list[Path],
        created_directory_identities: dict[str, dict[str, int]],
    ) -> None:
        failures: list[str] = []
        for item in reversed(plan):
            try:
                current = FileSnapshot.capture(item.path)
                if current.matches(item.operation_before):
                    continue
                if not current.matches(item.after):
                    failures.append(
                        f"{item.path}: changed externally during the transaction; preserving current content"
                    )
                    continue
                restore_snapshot(item.path, item.operation_before)
            except Exception as exc:  # recovery must continue for other targets
                failures.append(f"{item.path}: {exc}")
        failures.extend(self._remove_empty_directories(created_directories, created_directory_identities))
        if activate is not None:
            try:
                activate()
            except Exception as exc:
                failures.append(f"activation after rollback: {exc}")
        for item in plan:
            try:
                if not FileSnapshot.capture(item.path).matches(item.operation_before):
                    failures.append(f"verification mismatch after rollback: {item.path}")
            except Exception as exc:
                failures.append(f"verification failed for {item.path}: {exc}")
        if failures:
            recovery = {
                "schema": 1,
                "component": self.component,
                "state": "rollback_failed",
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "operation_created_directories": [str(path) for path in created_directories],
                "operation_created_directory_identities": dict(created_directory_identities),
                "rollback_directories": [str(path) for path in created_directories],
                "rollback_directory_identities": dict(created_directory_identities),
                "managed_directories": [
                    *[str(path) for path in (old or {}).get("managed_directories", [])],
                    *[str(path) for path in created_directories],
                ],
                "managed_directory_identities": {
                    **(old or {}).get("managed_directory_identities", {}),
                    **created_directory_identities,
                },
                "files": {
                    str(item.path): {
                        "operation_before": item.operation_before.to_json(),
                        "managed_before": item.managed_before.to_json(),
                        "after": item.after.to_json(),
                        "recovery_target": item.operation_before.to_json(),
                    }
                    for item in plan
                },
                "previous_manifest": old,
                "recovery_errors": failures,
            }
            write_manifest(self.manifest_path, recovery)
            raise TransactionError(
                "Automatic rollback was incomplete. The recovery manifest was retained at "
                f"{self.manifest_path}: " + "; ".join(failures)
            )
        if old is None:
            self.manifest_path.unlink(missing_ok=True)
        else:
            write_manifest(self.manifest_path, old)

    def install(
        self,
        changes: Iterable[FileChange],
        *,
        activate: ReloadCallback | None = None,
        validate: VerifyCallback | None = None,
    ) -> None:
        plan, old, planned_directories = self._plan(changes)
        if not plan:
            self.logger.info("No managed file changes are required.")
            if validate:
                validate()
            return
        for item in plan:
            action = "KEEP" if item.operation_before.matches(item.after) else (
                "CREATE" if not item.operation_before.exists and item.after.exists else "UPDATE"
            )
            self.logger.info("[%s] %s", action, item.path)

        old_directories = self._manifest_directories(old)
        created_directories: list[Path] = []
        created_directory_identities: dict[str, dict[str, int]] = {}
        prepared = {
            "schema": 1,
            "component": self.component,
            "state": "prepared",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": self._entries(plan),
            "managed_directories": old_directories,
            "operation_created_directories": [],
            "operation_created_directory_identities": {},
            "previous_manifest": old,
        }
        write_manifest(self.manifest_path, prepared)
        first_effect = False
        try:
            for directory in planned_directories:
                if directory.is_symlink():
                    raise ConflictError(f"A symlink appeared after preflight: {directory}")
                if directory.exists():
                    if not directory.is_dir():
                        raise ConflictError(f"A non-directory path appeared after preflight: {directory}")
                    continue
                directory.mkdir(mode=0o755)
                created_directories.append(directory)
                info = directory.lstat()
                created_directory_identities[str(directory)] = {
                    "dev": info.st_dev,
                    "ino": info.st_ino,
                    "uid": info.st_uid,
                    "gid": info.st_gid,
                    "mode": stat.S_IMODE(info.st_mode),
                }
                first_effect = True
                prepared["operation_created_directories"] = [str(path) for path in created_directories]
                prepared["operation_created_directory_identities"] = dict(created_directory_identities)
                write_manifest(self.manifest_path, prepared)

            for item in plan:
                if item.operation_before.matches(item.after):
                    continue
                # Detect a concurrent edit between preflight and application.
                if not FileSnapshot.capture(item.path).matches(item.operation_before):
                    raise ConflictError(f"Target changed after preflight: {item.path}")
                # Mark before the atomic operation: os.replace/unlink may have
                # succeeded even if a later fsync raises an exception.
                first_effect = True
                restore_snapshot(item.path, item.after)
            if activate is not None:
                activate()
            if validate is not None:
                validate()
        except Exception as exc:
            self.logger.exception("Transaction failed; restoring the state captured before this attempt.")
            try:
                if first_effect or activate is not None:
                    self._restore_operation_before(
                        plan, old, activate, created_directories, created_directory_identities
                    )
                else:
                    if old is None:
                        self.manifest_path.unlink(missing_ok=True)
                    else:
                        write_manifest(self.manifest_path, old)
            except Exception as rollback_exc:
                raise TransactionError(f"Install failed ({exc}); rollback also failed ({rollback_exc}).") from exc
            raise TransactionError(f"Install failed; previous state was restored: {exc}") from exc

        committed_files = {
            str(item.path): {
                "managed_before": item.managed_before.to_json(),
                "after": item.after.to_json(),
            }
            for item in plan
        }
        committed = {
            "schema": 1,
            "component": self.component,
            "state": "committed",
            "committed_at": datetime.now(timezone.utc).isoformat(),
            "managed_directories": sorted(set(old_directories + [str(path) for path in created_directories])),
            "managed_directory_identities": {
                **(old or {}).get("managed_directory_identities", {}),
                **created_directory_identities,
            },
            "files": committed_files,
        }
        try:
            write_manifest(self.manifest_path, committed)
        except Exception as exc:
            # Configuration is active but not journaled as committed. Try to
            # restore the exact pre-operation state instead of claiming success.
            self.logger.exception("Could not commit manifest; rolling back applied changes.")
            self._restore_operation_before(
                plan, old, activate, created_directories, created_directory_identities
            )
            raise TransactionError(f"Files were applied but the commit record failed; restored prior state: {exc}") from exc
        self.logger.info("Transaction committed and verified.")

    def status(self) -> dict[str, Any] | None:
        return load_manifest(self.manifest_path, self.component)

    def rollback(self, *, activate: ReloadCallback | None = None, validate: VerifyCallback | None = None) -> bool:
        data = load_manifest(self.manifest_path, self.component)
        if data is None:
            self.logger.info("No committed transaction exists; nothing to roll back.")
            return False
        if data["state"] not in {"prepared", "committed", "rollback_failed"}:
            raise TransactionError("Only committed or interrupted rollback transactions can be rolled back.")
        files = data["files"]
        snapshots: list[tuple[Path, FileSnapshot, FileSnapshot, FileSnapshot]] = []
        for key, entry in sorted(files.items()):
            path = self._validate_target(Path(key))
            current = FileSnapshot.capture(path)
            expected_after = FileSnapshot.from_json(entry["after"])
            if data["state"] == "prepared":
                target_data = entry.get("operation_before", entry["managed_before"])
            else:
                target_data = entry.get("recovery_target", entry["managed_before"])
            previous_state = FileSnapshot.from_json(target_data)
            if not (current.matches(expected_after) or current.matches(previous_state)):
                raise ConflictError(f"Rollback refused because a managed file changed externally: {path}")
            snapshots.append((path, previous_state, expected_after, current))

        if data["state"] == "committed":
            directories_to_remove = list(data.get("managed_directories", []))
            directory_identities = data.get("managed_directory_identities", {})
        elif data["state"] == "prepared":
            directories_to_remove = list(data.get("operation_created_directories", []))
            directory_identities = data.get("operation_created_directory_identities", {})
        else:
            directories_to_remove = list(
                data.get("rollback_directories", data.get("operation_created_directories", []))
            )
            directory_identities = data.get(
                "rollback_directory_identities",
                data.get("operation_created_directory_identities", {}),
            )
        safe_directories = [self._validate_target(Path(value)) for value in directories_to_remove]
        for directory in safe_directories:
            ensure_no_symlink_parents(directory)
        rolling = dict(data)
        rolling["state"] = "rollback_failed"
        rolling["rollback_started_at"] = datetime.now(timezone.utc).isoformat()
        rolling["rollback_directories"] = [str(path) for path in safe_directories]
        rolling["rollback_directory_identities"] = dict(directory_identities)
        rolling["files"] = {
            str(path): {
                "managed_before": target.to_json(),
                "after": expected_after.to_json(),
                "recovery_target": target.to_json(),
                "operation_before": operation_before.to_json(),
            }
            for path, target, expected_after, operation_before in snapshots
        }
        write_manifest(self.manifest_path, rolling)
        failures: list[str] = []
        for path, before, expected_after, _current in reversed(snapshots):
            try:
                current = FileSnapshot.capture(path)
                if current.matches(before):
                    continue
                if not current.matches(expected_after):
                    failures.append(
                        f"{path}: changed externally during rollback; preserving current content"
                    )
                    continue
                restore_snapshot(path, before)
            except Exception as exc:
                failures.append(f"{path}: {exc}")
        failures.extend(self._remove_empty_directories(safe_directories, directory_identities))
        if activate is not None:
            try:
                activate()
            except Exception as exc:
                failures.append(f"activation: {exc}")
        for path, before, _expected_after, _current in snapshots:
            try:
                if not FileSnapshot.capture(path).matches(before):
                    failures.append(f"verification mismatch: {path}")
            except Exception as exc:
                failures.append(f"verification failed for {path}: {exc}")
        for directory in safe_directories:
            if str(directory) not in directory_identities:
                continue
            if directory.exists() or directory.is_symlink():
                failures.append(f"managed directory remains after rollback: {directory}")
        if validate is not None and not failures:
            try:
                validate()
            except Exception as exc:
                failures.append(f"post-rollback validation: {exc}")
        if failures:
            rolling["recovery_errors"] = failures
            write_manifest(self.manifest_path, rolling)
            raise TransactionError(
                f"Rollback is incomplete; recovery manifest retained at {self.manifest_path}: "
                + "; ".join(failures)
            )
        previous_manifest = data.get("previous_manifest") if data["state"] in {"prepared", "rollback_failed"} else None
        if previous_manifest is None:
            self.manifest_path.unlink(missing_ok=True)
        else:
            write_manifest(self.manifest_path, previous_manifest)
        self.logger.info("Rollback completed; the previous file state was restored and verified.")
        return True
