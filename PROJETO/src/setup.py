#!/usr/bin/env python3
"""Explicit, dependency-aware runner for migrated Python setup steps."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from setup_core.cli import Mode, add_mode_arguments, parse_mode
from setup_core.errors import InstallerError
from setup_core.logging_config import configure_logging
from setup_core.locking import FileLock
from setup_core.filesystem import ensure_no_symlink_parents

ROOT = Path(__file__).resolve().parent
STATE_DIR = Path.home() / ".local/state/hypr-setup"
RUNNER_STATE = STATE_DIR / "runner"
STAMPS_DIR = RUNNER_STATE / "steps"


@dataclass(frozen=True)
class Step:
    filename: str
    automatic: bool
    dependencies: tuple[str, ...] = ()
    reason: str = ""

    @property
    def path(self) -> Path:
        return ROOT / self.filename


# The registry is the sole source of automatic execution. The runner never
# discovers scripts from the filesystem and never executes legacy Bash files.
STEP_REGISTRY: tuple[Step, ...] = (
    Step(
        filename="06_oomd_tuning.py",
        automatic=False,
        reason="Política de encerramento por pressão de memória; instalação explicitamente manual.",
    ),
)


def validate_registry() -> None:
    names = {step.filename for step in STEP_REGISTRY}
    if len(names) != len(STEP_REGISTRY):
        raise InstallerError("Duplicate setup-step entry in the registry.")
    by_name = {step.filename: step for step in STEP_REGISTRY}
    earlier_steps: set[str] = set()
    for step in STEP_REGISTRY:
        if Path(step.filename).name != step.filename or not step.filename.endswith(".py"):
            raise InstallerError(f"Setup steps must be direct-child Python files: {step.filename!r}")
        if not step.path.is_file() or step.path.is_symlink():
            raise InstallerError(f"Registered setup step is missing or unsafe: {step.path}")
        unknown = set(step.dependencies) - names
        if unknown:
            raise InstallerError(f"Step {step.filename} has unknown dependencies: {sorted(unknown)}")
        later_dependencies = set(step.dependencies) - earlier_steps
        if later_dependencies:
            raise InstallerError(
                f"Dependencies must appear before {step.filename} in the registry: {sorted(later_dependencies)}"
            )
        manual_dependencies = [name for name in step.dependencies if not by_name[name].automatic]
        if step.automatic and manual_dependencies:
            raise InstallerError(
                f"Automatic step {step.filename} cannot depend on manual steps: {manual_dependencies}"
            )
        earlier_steps.add(step.filename)


def read_machine_id() -> str:
    path = Path("/etc/machine-id")
    try:
        value = path.read_text(encoding="ascii").strip().lower()
    except OSError as exc:
        raise InstallerError(f"Cannot read /etc/machine-id: {exc}") from exc
    if len(value) != 32 or any(char not in "0123456789abcdef" for char in value):
        raise InstallerError("/etc/machine-id is not a valid 32-character hexadecimal ID.")
    return value


def step_fingerprint(step: Step) -> str:
    digest = hashlib.sha256()
    by_name = {registered.filename: registered for registered in STEP_REGISTRY}
    dependencies: set[str] = set()

    def collect_dependencies(current: Step) -> None:
        for dependency in current.dependencies:
            if dependency not in dependencies:
                dependencies.add(dependency)
                collect_dependencies(by_name[dependency])

    collect_dependencies(step)
    paths = [Path(__file__).resolve(), step.path, *[by_name[name].path for name in sorted(dependencies)]]
    paths.extend(sorted((ROOT / "setup_core").glob("*.py")))
    data_dir = ROOT.parent / "data"
    if data_dir.exists():
        paths.extend(sorted(path for path in data_dir.rglob("*") if path.is_file()))
    # Include registered data dependencies here when steps begin using TOML or
    # other project data. Hashing the shared core prevents stale completion stamps.
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise InstallerError(f"Cannot fingerprint missing/unsafe setup dependency: {path}")
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def atomic_json(path: Path, data: dict[str, object]) -> None:
    ensure_no_symlink_parents(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), 0o600)
        os.replace(temporary, path)
        dir_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise


def stamp_path(step: Step) -> Path:
    return STAMPS_DIR / f"{step.filename}.json"


def read_stamp(step: Step) -> dict[str, object] | None:
    path = stamp_path(step)
    ensure_no_symlink_parents(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, json.JSONDecodeError) as exc:
        raise InstallerError(f"Cannot read completion stamp {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("step") != step.filename:
        raise InstallerError(f"Invalid completion stamp: {path}")
    return data


def child_mode(mode: Mode) -> str:
    return {
        Mode.DRY_RUN: "--dry-run",
        Mode.STATUS: "--status",
        Mode.INSTALL: "--install",
        Mode.AUTO_INSTALL: "--auto-install",
    }[mode]


def run_child(step: Step, mode: Mode, logger) -> None:
    command = [sys.executable, str(step.path), child_mode(mode)]
    logger.info("Running %s: %s", step.filename, child_mode(mode))
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            text=True,
            stdin=(
                subprocess.DEVNULL
                if mode in {Mode.AUTO_INSTALL, Mode.DRY_RUN, Mode.STATUS}
                else None
            ),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env={**os.environ, "SYSTEMD_PAGER": "cat", "SYSTEMD_COLORS": "0", "LC_ALL": "C"},
            check=False,
            shell=False,
        )
    except OSError as exc:
        raise InstallerError(f"Could not execute {step.filename}: {exc}") from exc
    output = result.stdout or ""
    if output:
        for line in output.rstrip().splitlines():
            logger.info("[%s] %s", step.filename, line)
    if result.returncode != 0:
        raise InstallerError(f"{step.filename} failed with exit code {result.returncode}.")


def execute(mode: Mode, logger) -> int:
    validate_registry()
    machine_id = read_machine_id()
    for directory in (STATE_DIR, RUNNER_STATE, STAMPS_DIR):
        if directory.is_symlink():
            raise InstallerError(f"Refusing a symlinked runner state directory: {directory}")
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(directory, 0o700)
    logger.info("Registered steps: %d", len(STEP_REGISTRY))
    if mode in {Mode.DRY_RUN, Mode.STATUS}:
        failures = 0
        selected = list(STEP_REGISTRY)
        for step in selected:
            logger.info("[%s] %s%s", "MANUAL" if not step.automatic else "AUTO", step.filename,
                        f" — {step.reason}" if step.reason else "")
            try:
                run_child(step, mode, logger)
                stamp = read_stamp(step)
                if mode is Mode.STATUS:
                    if stamp is None:
                        stamp_state = "absent"
                    elif (
                        stamp.get("machine_id") == machine_id
                        and stamp.get("fingerprint") == step_fingerprint(step)
                    ):
                        stamp_state = "current"
                    else:
                        stamp_state = "stale"
                    logger.info("Completion stamp: %s", stamp_state)
            except InstallerError as exc:
                failures += 1
                logger.error("%s", exc)
        if failures:
            raise InstallerError(f"{failures} setup step(s) reported a failure.")
        return 0

    # Install modes run only explicitly registered automatic steps. Manual steps
    # remain discoverable for --status/--dry-run but are never silently applied.
    failures: set[str] = set()
    executed = 0
    automatic_steps = [step for step in STEP_REGISTRY if step.automatic]
    if not automatic_steps:
        logger.info("No automatic steps are registered yet; manual steps remain available individually.")
    for step in STEP_REGISTRY:
        if not step.automatic:
            logger.info("Skipping manual step %s: %s", step.filename, step.reason)
            continue
        blocked = set(step.dependencies) & failures
        if blocked:
            logger.error("Blocking %s because dependencies failed: %s", step.filename, sorted(blocked))
            failures.add(step.filename)
            continue
        fingerprint = step_fingerprint(step)
        stamp = read_stamp(step)
        if stamp and stamp.get("machine_id") == machine_id and stamp.get("fingerprint") == fingerprint:
            logger.info("Already completed and unchanged: %s", step.filename)
            continue
        try:
            run_child(step, mode, logger)
            if step_fingerprint(step) != fingerprint:
                raise InstallerError(f"{step.filename} or one of its dependencies changed while it was running.")
            atomic_json(stamp_path(step), {
                "step": step.filename,
                "fingerprint": fingerprint,
                "machine_id": machine_id,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            })
            executed += 1
        except InstallerError as exc:
            failures.add(step.filename)
            logger.error("%s", exc)
    if failures:
        raise InstallerError(f"{len(failures)} setup step(s) failed; no success stamps were written for them.")
    logger.info("Runner completed. Automatic steps executed: %d.", executed)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Orchestrate registered CachyOS/Hyprland setup steps.")
    add_mode_arguments(parser, allow_rollback=False)
    _args, mode = parse_mode(parser, argv)
    try:
        logger = configure_logging("setup_runner", mode, STATE_DIR)
    except (InstallerError, OSError) as exc:
        if mode is not Mode.AUTO_INSTALL:
            print(f"ERROR: logging initialization failed: {exc}", file=sys.stderr)
        return 1
    logger.info("Starting setup runner (mode=%s)", mode.value)
    try:
        with FileLock(RUNNER_STATE / "setup.lock"):
            return execute(mode, logger)
    except InstallerError as exc:
        logger.error("%s", exc)
        return 1
    except KeyboardInterrupt:
        logger.warning("Interrupted by user.")
        return 130
    except Exception:
        logger.exception("Unexpected runner failure.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
