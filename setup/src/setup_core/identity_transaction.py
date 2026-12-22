"""Create-only transactions whose rollback is bound to file object identity.

This intentionally narrow primitive never updates or adopts an existing file.
It is suitable for fixed policy drop-ins with CREATE/KEEP semantics.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import stat
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .errors import ConflictError, TransactionError
from .filesystem import ensure_no_symlink_parents, fsync_directory
from .manifest import write_manifest
from .transaction import FileChange

MAX_OBJECT_BYTES = 1024 * 1024
TRANSACTION_KIND = "identity-create-only-v1"
ActivateCallback = Callable[[], None]
ValidateCallback = Callable[[], None]


@dataclass(frozen=True)
class ObjectIdentity:
    device: int
    inode: int
    uid: int
    gid: int
    mode: int
    size: int
    sha256: str

    @classmethod
    def capture(
        cls,
        path: Path,
        *,
        expected_nlink: int = 1,
    ) -> "ObjectIdentity":
        ensure_no_symlink_parents(path)
        before = path.lstat()
        if before.st_nlink != expected_nlink:
            raise ConflictError(f"Unexpected hard-link count for managed file: {path}")
        if not stat.S_ISREG(before.st_mode):
            raise ConflictError(f"Expected a regular file: {path}")
        if before.st_size > MAX_OBJECT_BYTES:
            raise ConflictError(f"File is too large to journal safely: {path}")

        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                raise ConflictError(f"File identity changed while opening: {path}")
            content = stream.read(MAX_OBJECT_BYTES + 1)
            after = os.fstat(stream.fileno())

        try:
            current = path.lstat()
        except OSError as exc:
            raise ConflictError(f"File disappeared while being inspected: {path}") from exc
        stable_fields = (
            "st_dev", "st_ino", "st_uid", "st_gid", "st_mode",
            "st_size", "st_nlink", "st_mtime_ns", "st_ctime_ns",
        )
        before_values = tuple(getattr(before, field) for field in stable_fields)
        after_values = tuple(getattr(after, field) for field in stable_fields)
        current_values = tuple(getattr(current, field) for field in stable_fields)
        if before_values != after_values or before_values != current_values:
            raise ConflictError(f"File changed while being inspected: {path}")
        if len(content) > MAX_OBJECT_BYTES:
            raise ConflictError(f"File is too large to journal safely: {path}")

        return cls(
            before.st_dev,
            before.st_ino,
            before.st_uid,
            before.st_gid,
            stat.S_IMODE(before.st_mode),
            len(content),
            hashlib.sha256(content).hexdigest(),
        )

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
    def from_json(cls, value: dict[str, Any]) -> "ObjectIdentity":
        keys = {"device", "inode", "uid", "gid", "mode", "size", "sha256"}
        if not isinstance(value, dict) or set(value) != keys:
            raise ConflictError("Malformed file identity in transaction manifest.")
        numeric = [value[key] for key in ("device", "inode", "uid", "gid", "mode", "size")]
        if any(not isinstance(item, int) or isinstance(item, bool) for item in numeric):
            raise ConflictError("Malformed numeric file identity in transaction manifest.")
        device, inode, uid, gid, mode, size = numeric
        digest = value["sha256"]
        if (
            device < 0 or inode <= 0 or uid < 0 or gid < 0
            or mode < 0 or mode > 0o7777 or size < 0 or size > MAX_OBJECT_BYTES
            or not isinstance(digest, str) or len(digest) != 64
            or any(char not in "0123456789abcdef" for char in digest)
        ):
            raise ConflictError("Out-of-range file identity in transaction manifest.")
        return cls(device, inode, uid, gid, mode, size, digest)

    def matches(self, path: Path, *, expected_nlink: int = 1) -> bool:
        try:
            return self.capture(path, expected_nlink=expected_nlink) == self
        except FileNotFoundError:
            return False


def _directory_identity(path: Path) -> dict[str, int]:
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ConflictError(f"Expected a directory: {path}")
    return {
        "device": info.st_dev,
        "inode": info.st_ino,
        "uid": info.st_uid,
        "gid": info.st_gid,
        "mode": stat.S_IMODE(info.st_mode),
    }


def _directory_matches(path: Path, expected: dict[str, Any]) -> bool:
    try:
        return _directory_identity(path) == expected
    except FileNotFoundError:
        return False


def _keep_record(identity: ObjectIdentity) -> dict[str, Any]:
    return {
        "sha256": identity.sha256,
        "size": identity.size,
        "uid": identity.uid,
        "gid": identity.gid,
        "mode": identity.mode,
    }


def _verify_keep(path: Path, expected: dict[str, Any]) -> None:
    actual = ObjectIdentity.capture(path)
    if _keep_record(actual) != expected:
        raise ConflictError(f"Pre-existing KEEP file changed: {path}")


class IdentityFileTransaction:
    """Journal CREATE objects by device/inode; exact existing files are KEEP."""

    def __init__(
        self,
        component: str,
        manifest_path: Path,
        logger: logging.Logger,
        *,
        allowed_roots: Iterable[Path],
    ) -> None:
        roots = tuple(Path(root).expanduser().absolute() for root in allowed_roots)
        if not roots:
            raise ValueError("At least one allowed_roots entry is required")
        self.component = component
        self.manifest_path = Path(manifest_path)
        self.logger = logger
        self.allowed_roots = roots
        for root in roots:
            ensure_no_symlink_parents(root)
            if not root.is_dir():
                raise ConflictError(f"Allowed transaction root must already exist: {root}")

    def _validate_target(self, path: Path) -> Path:
        candidate = Path(os.path.abspath(path.expanduser()))
        for root in self.allowed_roots:
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            ensure_no_symlink_parents(candidate)
            return candidate
        raise ConflictError(f"Transaction target is outside allowed roots: {candidate}")

    def _load(self) -> dict[str, Any] | None:
        path = self.manifest_path
        ensure_no_symlink_parents(path)
        try:
            before = path.lstat()
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise ConflictError("Could not inspect identity transaction manifest.") from exc
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid()
            or before.st_gid != os.getgid()
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_nlink != 1
            or before.st_size > 4 * 1024 * 1024
        ):
            raise ConflictError("Identity transaction manifest has unsafe type or metadata.")

        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(path, flags)
            with os.fdopen(fd, "rb") as stream:
                opened = os.fstat(stream.fileno())
                if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                    raise ConflictError("Identity transaction manifest changed while opening.")
                raw = stream.read(4 * 1024 * 1024 + 1)
                after = os.fstat(stream.fileno())
            current = path.lstat()
        except OSError as exc:
            raise ConflictError("Could not read identity transaction manifest safely.") from exc

        stable_fields = (
            "st_dev", "st_ino", "st_uid", "st_gid", "st_mode",
            "st_size", "st_nlink", "st_mtime_ns", "st_ctime_ns",
        )
        if (
            len(raw) > 4 * 1024 * 1024
            or tuple(getattr(before, key) for key in stable_fields)
            != tuple(getattr(after, key) for key in stable_fields)
            or tuple(getattr(before, key) for key in stable_fields)
            != tuple(getattr(current, key) for key in stable_fields)
        ):
            raise ConflictError("Identity transaction manifest changed during inspection.")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise ConflictError("Identity transaction manifest is invalid JSON.") from exc
        if (
            not isinstance(data, dict)
            or data.get("schema") != 1
            or data.get("component") != self.component
            or data.get("state") not in {"prepared", "committed", "rollback_failed"}
            or not isinstance(data.get("files"), dict)
        ):
            raise ConflictError("Identity transaction manifest schema or component is invalid.")
        if data.get("transaction_kind") != TRANSACTION_KIND:
            raise ConflictError("Unknown identity transaction manifest kind.")
        if not isinstance(data.get("metadata"), dict):
            raise ConflictError("Malformed identity transaction metadata.")
        files = data.get("files")
        directories = data.get("managed_directories")
        dir_identities = data.get("managed_directory_identities")
        kept_files = data.get("kept_files")
        if (
            not isinstance(directories, list)
            or any(not isinstance(item, str) for item in directories)
            or not isinstance(dir_identities, dict)
            or not isinstance(kept_files, dict)
        ):
            raise ConflictError("Malformed identity transaction manifest.")

        for key, entry in files.items():
            target = self._validate_target(Path(key))
            if str(target) != key:
                raise ConflictError("Non-canonical file path in identity transaction manifest.")
            if not isinstance(entry, dict) or set(entry) != {"identity", "staged_path"}:
                raise ConflictError("Malformed file entry in identity transaction manifest.")
            identity = entry["identity"]
            staged_value = entry["staged_path"]
            if identity is None:
                if data["state"] not in {"prepared", "rollback_failed"} or not isinstance(staged_value, str):
                    raise ConflictError("Identity is missing from a non-recoverable transaction entry.")
            else:
                ObjectIdentity.from_json(identity)
                if staged_value is not None and not isinstance(staged_value, str):
                    raise ConflictError("Malformed staging path in identity transaction manifest.")
            if staged_value is not None:
                stage = self._validate_target(Path(staged_value))
                if str(stage) != staged_value or stage.parent != target.parent:
                    raise ConflictError("Staging file must be canonical and beside its transaction target.")

        directory_set: set[Path] = set()
        for value in directories:
            path_value = self._validate_target(Path(value))
            if str(path_value) != value or path_value in directory_set:
                raise ConflictError("Invalid or duplicate managed directory in identity transaction manifest.")
            directory_set.add(path_value)
        if set(dir_identities) - {str(path_value) for path_value in directory_set}:
            raise ConflictError("Identity recorded for an unlisted managed directory.")
        for value in dir_identities.values():
            expected = {"device", "inode", "uid", "gid", "mode"}
            if (
                not isinstance(value, dict)
                or set(value) != expected
                or any(not isinstance(value[key], int) or isinstance(value[key], bool) for key in expected)
            ):
                raise ConflictError("Malformed managed-directory identity.")

        for key, record in kept_files.items():
            path_value = self._validate_target(Path(key))
            if str(path_value) != key:
                raise ConflictError("Non-canonical KEEP path in identity transaction manifest.")
            if (
                not isinstance(record, dict)
                or set(record) != {"sha256", "size", "uid", "gid", "mode"}
                or not isinstance(record["sha256"], str)
                or len(record["sha256"]) != 64
                or any(char not in "0123456789abcdef" for char in record["sha256"])
                or any(
                    not isinstance(record[field], int) or isinstance(record[field], bool)
                    for field in ("size", "uid", "gid", "mode")
                )
                or record["size"] < 0
                or record["size"] > MAX_OBJECT_BYTES
                or min(record["uid"], record["gid"], record["mode"]) < 0
                or record["mode"] > 0o7777
            ):
                raise ConflictError("Malformed pre-existing KEEP record.")
        if set(files) & set(kept_files):
            raise ConflictError("An object cannot be both CREATE-managed and KEEP-pre-existing.")
        return data

    def _write(self, data: dict[str, Any]) -> None:
        write_manifest(self.manifest_path, data)

    def _plan(
        self,
        changes: Iterable[FileChange],
    ) -> tuple[list[tuple[FileChange, Path, str]], list[Path]]:
        requested: dict[str, FileChange] = {}
        actions: list[tuple[FileChange, Path, str]] = []
        create_paths: list[Path] = []
        for change in changes:
            if change.content is None:
                raise ValueError("IdentityFileTransaction supports CREATE/KEEP only.")
            path = self._validate_target(change.path)
            key = str(path)
            if key in requested:
                raise ConflictError(f"Duplicate transaction target: {path}")
            requested[key] = FileChange(path, change.content, change.mode)

        for key, change in sorted(requested.items()):
            path = Path(key)
            try:
                current = ObjectIdentity.capture(path)
            except FileNotFoundError:
                action = "CREATE"
                create_paths.append(path)
            else:
                if (
                    current.sha256 == hashlib.sha256(change.content).hexdigest()
                    and current.size == len(change.content)
                    and current.mode == change.mode
                    and current.uid == os.getuid()
                    and current.gid == os.getgid()
                ):
                    action = "KEEP"
                else:
                    raise ConflictError(f"Target exists but is not an exact unowned KEEP file: {path}")
            actions.append((change, path, action))
        return actions, self._planned_directories(create_paths)

    def _planned_directories(self, paths: Iterable[Path]) -> list[Path]:
        missing: set[Path] = set()
        for path in paths:
            root = next(root for root in self.allowed_roots if path.is_relative_to(root))
            parent = path.parent
            while parent != root:
                ensure_no_symlink_parents(parent)
                if parent.exists():
                    if not parent.is_dir():
                        raise ConflictError(f"Expected a directory: {parent}")
                else:
                    missing.add(parent)
                if root not in parent.parents:
                    raise ConflictError(f"Path escaped allowed root: {path}")
                parent = parent.parent
        return sorted(missing, key=lambda item: (len(item.parts), str(item)))

    def _verify_existing_transaction(self, data: dict[str, Any], changes: Iterable[FileChange]) -> None:
        self.verify_managed(data)
        for path, expected in data["kept_files"].items():
            _verify_keep(Path(path), expected)
        requested_changes = {
            str(self._validate_target(change.path)): change
            for change in changes
        }
        if set(requested_changes) != set(data["files"]) | set(data["kept_files"]):
            raise ConflictError("Desired files do not match the committed identity transaction.")
        for key, change in requested_changes.items():
            expected = (
                ObjectIdentity.from_json(data["files"][key]["identity"]).to_json()
                if key in data["files"]
                else data["kept_files"][key]
            )
            desired_hash = hashlib.sha256(change.content).hexdigest()
            if (
                desired_hash != expected["sha256"]
                or len(change.content) != expected["size"]
                or change.mode != expected["mode"]
            ):
                raise ConflictError(f"Desired payload changed for committed target: {key}")

    def dry_run(self, changes: Iterable[FileChange]) -> list[tuple[Path, str]]:
        data = self._load()
        requested = list(changes)
        actions, _directories = self._plan(requested)
        if data is not None:
            if data["state"] != "committed":
                raise TransactionError(
                    f"Identity transaction is {data['state']}; inspect or recover it before continuing."
                )
            self._verify_existing_transaction(data, requested)
            return [
                (path, "MANAGED" if str(path) in data["files"] else "KEEP")
                for _change, path, _action in actions
            ]
        return [(path, action) for _change, path, action in actions]

    def status(self) -> dict[str, Any] | None:
        return self._load()

    def verify_managed(self, data: dict[str, Any] | None = None) -> None:
        current = data if data is not None else self._load()
        if current is None:
            return
        if current["state"] != "committed":
            raise TransactionError(f"Identity transaction is not committed: {current['state']}")
        for key, entry in current["files"].items():
            identity = ObjectIdentity.from_json(entry["identity"])
            if not identity.matches(self._validate_target(Path(key))):
                raise ConflictError(f"Python-managed file identity or content changed: {key}")

    def install(
        self,
        changes: Iterable[FileChange],
        *,
        metadata: dict[str, Any] | None = None,
        activate: ActivateCallback | None = None,
        validate: ValidateCallback | None = None,
        rollback_activate: ActivateCallback | None = None,
        rollback_validate: ValidateCallback | None = None,
    ) -> bool:
        requested = list(changes)
        existing = self._load()
        if existing is not None:
            if existing["state"] == "committed":
                self._verify_existing_transaction(existing, requested)
                return False
            if existing["state"] == "rollback_failed":
                raise TransactionError("A previous identity rollback is incomplete; inspect its manifest.")
            self.rollback(activate=rollback_activate, validate=rollback_validate)

        actions, planned_directories = self._plan(requested)
        creates = [(change, path) for change, path, action in actions if action == "CREATE"]
        keeps = {
            str(path): _keep_record(ObjectIdentity.capture(path))
            for _change, path, action in actions
            if action == "KEEP"
        }
        if not creates:
            self.logger.info("All target files are exact pre-existing KEEP objects.")
            return False

        metadata_payload = dict(metadata or {})
        metadata_payload.setdefault(
            "activation_required",
            activate is not None or rollback_activate is not None,
        )
        manifest: dict[str, Any] = {
            "schema": 1,
            "component": self.component,
            "state": "prepared",
            "transaction_kind": TRANSACTION_KIND,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "metadata": metadata_payload,
            "files": {},
            "kept_files": keeps,
            "managed_directories": [],
            "managed_directory_identities": {},
        }
        self._write(manifest)
        applied = False
        try:
            for directory in planned_directories:
                if directory.exists():
                    if not directory.is_dir() or directory.is_symlink():
                        raise ConflictError(f"Directory changed after preflight: {directory}")
                    continue
                manifest["managed_directories"].append(str(directory))
                self._write(manifest)
                try:
                    directory.mkdir(mode=0o755)
                except FileExistsError:
                    if directory.is_symlink() or not directory.is_dir():
                        raise ConflictError(f"Unsafe directory appeared during CREATE: {directory}")
                    manifest["managed_directories"].remove(str(directory))
                    self._write(manifest)
                    continue
                fsync_directory(directory.parent)
                manifest["managed_directory_identities"][str(directory)] = _directory_identity(directory)
                self._write(manifest)

            for change, path in creates:
                stage = path.parent / f".{path.name}.setup-stage-{secrets.token_hex(8)}"
                manifest["files"][str(path)] = {"identity": None, "staged_path": str(stage)}
                self._write(manifest)
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                fd = os.open(stage, flags, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(change.content)
                    stream.flush()
                    os.fchmod(stream.fileno(), change.mode)
                    os.fsync(stream.fileno())
                identity = ObjectIdentity.capture(stage)
                manifest["files"][str(path)]["identity"] = identity.to_json()
                self._write(manifest)

            for _change, path in creates:
                entry = manifest["files"][str(path)]
                stage = Path(entry["staged_path"])
                try:
                    applied = True
                    os.link(stage, path, follow_symlinks=False)
                except FileExistsError as exc:
                    raise ConflictError(f"Target appeared during CREATE; preserving it: {path}") from exc
                fsync_directory(path.parent)
                expected = ObjectIdentity.from_json(entry["identity"])
                if not expected.matches(path, expected_nlink=2) or not expected.matches(stage, expected_nlink=2):
                    raise ConflictError(f"Created file identity mismatch: {path}")
                stage.unlink()
                fsync_directory(stage.parent)
                if not expected.matches(path, expected_nlink=1):
                    raise ConflictError(f"Created file link count is unexpected after staging cleanup: {path}")
                entry["staged_path"] = None
                self._write(manifest)

            if activate is not None:
                activate()
            if validate is not None:
                validate()
            manifest["state"] = "committed"
            manifest["committed_at"] = datetime.now(timezone.utc).isoformat()
            self._write(manifest)
            self.logger.info("Identity transaction committed.")
            return True
        except Exception as exc:
            try:
                self.rollback(
                    activate=(
                        rollback_activate if rollback_activate is not None else activate
                    ) if applied else None,
                    validate=rollback_validate if applied else None,
                )
            except Exception as rollback_exc:
                raise TransactionError(
                    f"Install failed ({exc}); identity-safe rollback also failed ({rollback_exc})."
                ) from rollback_exc
            raise TransactionError(f"Install failed; created objects were rolled back: {exc}") from exc

    def rollback(
        self,
        *,
        activate: ActivateCallback | None = None,
        validate: ValidateCallback | None = None,
    ) -> bool:
        data = self._load()
        if data is None:
            self.logger.info("No identity transaction exists; preserving pre-existing files.")
            return False
        if data["state"] not in {"prepared", "committed", "rollback_failed"}:
            raise TransactionError("Unknown identity transaction state.")

        entries: list[tuple[Path, ObjectIdentity | None, Path | None]] = []
        target_effect_present = False
        for key, entry in sorted(data["files"].items()):
            target = self._validate_target(Path(key))
            identity_data = entry["identity"]
            staged = Path(entry["staged_path"]) if entry["staged_path"] is not None else None
            candidates = [candidate for candidate in (target, staged) if candidate is not None]
            present = [
                candidate
                for candidate in candidates
                if candidate.exists() or candidate.is_symlink()
            ]
            if target.exists() or target.is_symlink():
                target_effect_present = True
            if identity_data is None:
                identity = None
                if present:
                    raise ConflictError(
                        "Rollback refused because an existing object has no recorded identity."
                    )
            else:
                identity = ObjectIdentity.from_json(identity_data)
                if len(present) > 2:
                    raise ConflictError("Too many staging links exist for an identity-managed file.")
                expected_links = len(present)
                for candidate in present:
                    if not identity.matches(candidate, expected_nlink=expected_links):
                        raise ConflictError(
                            "Rollback refused because a file object or its hard-link count changed."
                        )
            entries.append((target, identity, staged))

        for value in data["managed_directories"]:
            directory = self._validate_target(Path(value))
            expected = data["managed_directory_identities"].get(str(directory))
            if directory.exists() or directory.is_symlink():
                if expected is None or not _directory_matches(directory, expected):
                    raise ConflictError(
                        "Rollback refused because directory identity is unknown or changed."
                    )

        metadata = data.get("metadata", {})
        activation_required = (
            isinstance(metadata, dict)
            and metadata.get("activation_required") is True
        )
        rolling = dict(data)
        rolling["state"] = "rollback_failed"
        rolling["rollback_started_at"] = datetime.now(timezone.utc).isoformat()
        rolling["activation_pending"] = bool(
            (target_effect_present and activation_required)
            or data.get("activation_pending", False)
        )
        self._write(rolling)
        failures: list[str] = []

        for target, identity, staged in reversed(entries):
            if identity is None:
                continue
            candidates = [candidate for candidate in (target, staged) if candidate is not None]
            for candidate in candidates:
                try:
                    if candidate.exists() or candidate.is_symlink():
                        remaining = sum(
                            1 for item in candidates
                            if item.exists() or item.is_symlink()
                        )
                        if not identity.matches(candidate, expected_nlink=remaining):
                            failures.append(f"object or hard-link count changed; preserving: {candidate}")
                            continue
                        candidate.unlink()
                        fsync_directory(candidate.parent)
                except Exception as exc:
                    failures.append(f"could not remove identity-verified object {candidate}: {exc}")

        for value in reversed(data["managed_directories"]):
            directory = self._validate_target(Path(value))
            if not directory.exists():
                continue
            expected = data["managed_directory_identities"].get(str(directory))
            if expected is None or not _directory_matches(directory, expected):
                failures.append(f"directory identity changed during rollback; preserving: {directory}")
                continue
            try:
                directory.rmdir()
                fsync_directory(directory.parent)
            except OSError as exc:
                failures.append(f"could not remove managed directory {directory}: {exc}")

        if rolling["activation_pending"]:
            if activate is None:
                failures.append("activation is pending but no recovery callback was supplied")
            else:
                try:
                    activate()
                    rolling["activation_pending"] = False
                    self._write(rolling)
                except Exception as exc:
                    failures.append(f"activation after rollback: {exc}")
        if validate is not None:
            try:
                validate()
            except Exception as exc:
                failures.append(f"post-rollback validation: {exc}")

        if failures:
            rolling["recovery_errors"] = failures
            self._write(rolling)
            raise TransactionError(
                "Identity rollback is incomplete; manifest retained: " + "; ".join(failures)
            )
        self.manifest_path.unlink(missing_ok=True)
        fsync_directory(self.manifest_path.parent)
        self.logger.info("Identity rollback completed; pre-existing KEEP files were preserved.")
        return True
