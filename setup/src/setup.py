#!/usr/bin/env python3
"""Interactive, dependency-aware runner for the CachyOS/Hyprland setup."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence, TextIO

from setup_core.cli import Mode, add_mode_arguments, parse_mode
from setup_core.errors import InstallerError
from setup_core.filesystem import ensure_no_symlink_parents
from setup_core.locking import FileLock
from setup_core.logging_config import configure_logging

ROOT = Path(__file__).resolve().parent
STATE_DIR = Path.home() / ".local/state/hypr-setup"
RUNNER_STATE = STATE_DIR / "runner"
STAMPS_DIR = RUNNER_STATE / "steps"


@dataclass(frozen=True)
class Step:
    filename: str
    install_args: tuple[str, ...] = ()
    dry_run_args: tuple[str, ...] | None = None
    status_args: tuple[str, ...] | None = None
    dependencies: tuple[str, ...] = ()
    support_files: tuple[str, ...] = ()
    description: str = ""

    @property
    def path(self) -> Path:
        return ROOT / self.filename


# This allowlist contains installation phases only. Tools, the dangerous
# Btrfs swapfile operation, the retired Bash runner, and the duplicate legacy
# Bash implementation of phase 06 are deliberately excluded.
#
# Calling setup.py manually starts this sequence. Each phase has its own
# confirmation prompt; declining one phase does not prevent unrelated phases
# from being offered. Failed prerequisites block their dependent phases.
STEP_REGISTRY: tuple[Step, ...] = (
    Step(
        filename="01_session_slice.py",
        install_args=("--install",),
        dry_run_args=("--dry-run",),
        status_args=("--status",),
        description="Proteção transacional de responsividade da session.slice (MemorySwapMax e CPUWeight).",
    ),
    Step(
        filename="02_session_memory_low.py",
        install_args=("--install",),
        dry_run_args=("--dry-run",),
        status_args=("--status",),
        support_files=("02_session_memory_low_helper.py",),
        description="Hierarquia MemoryLow de 4 GiB/1 GiB.",
    ),
    Step(
        filename="04_zram_memory_tuning.py",
        install_args=("--install",),
        dry_run_args=("--dry-run",),
        status_args=("--status",),
        support_files=("04_zram_memory_tuning_helper.py",),
        description="Configuração transacional do zram para o próximo boot; não reinicia o zram atual.",
    ),
    Step(
        filename="05_memory_sysctl.py",
        install_args=("--install",),
        dry_run_args=("--dry-run",),
        status_args=("--status",),
        support_files=("05_memory_sysctl_helper.py",),
        dependencies=("04_zram_memory_tuning.py",),
        description="Sysctl de memória e regra Udev de swappiness; valores persistentes, sem alterar o runtime.",
    ),
    Step(
        filename="06_oomd_tuning.py",
        install_args=("--install",),
        dry_run_args=("--dry-run",),
        status_args=("--status",),
        description="Política systemd-oomd para app.slice.",
    ),
    Step(
        filename="07_app_memory_slices.py",
        install_args=("--install",),
        dry_run_args=("--dry-run",),
        status_args=("--status",),
        dependencies=("02_session_memory_low.py", "06_oomd_tuning.py"),
        description="Hierarquia app.slice e pesos de CPU/I/O com journal por identidade.",
    ),
    Step(
        filename="08_app_policy.py",
        install_args=("sync", "--install"),
        dry_run_args=("sync", "--dry-run"),
        status_args=("sync", "--status"),
        dependencies=("07_app_memory_slices.py",),
        description="Sincronização do catálogo de aplicativos para drop-ins systemd.",
    ),
)


def validate_registry() -> None:
    names = {step.filename for step in STEP_REGISTRY}
    if len(names) != len(STEP_REGISTRY):
        raise InstallerError("Duplicate setup-step entry in the registry.")
    earlier_steps: set[str] = set()
    for step in STEP_REGISTRY:
        if Path(step.filename).name != step.filename or Path(step.filename).suffix not in {".py", ".sh"}:
            raise InstallerError(f"Setup steps must be direct-child Python or Bash files: {step.filename!r}")
        if not step.path.is_file() or step.path.is_symlink():
            raise InstallerError(f"Registered setup step is missing or unsafe: {step.path}")
        if len(set(step.support_files)) != len(step.support_files):
            raise InstallerError(f"Duplicate support-file entry for {step.filename}.")
        for support_file in step.support_files:
            support_path = ROOT / support_file
            if (
                Path(support_file).name != support_file
                or Path(support_file).suffix != ".py"
                or not support_path.is_file()
                or support_path.is_symlink()
            ):
                raise InstallerError(f"Setup support file is missing or unsafe: {support_path}")
        unknown = set(step.dependencies) - names
        if unknown:
            raise InstallerError(f"Step {step.filename} has unknown dependencies: {sorted(unknown)}")
        later_dependencies = set(step.dependencies) - earlier_steps
        if later_dependencies:
            raise InstallerError(
                f"Dependencies must appear before {step.filename} in the registry: {sorted(later_dependencies)}"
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
    related_steps = [step, *[by_name[name] for name in sorted(dependencies)]]
    paths = [Path(__file__).resolve(), step.path, *[by_name[name].path for name in sorted(dependencies)]]
    for related in related_steps:
        paths.extend(ROOT / support_file for support_file in related.support_files)
    paths.extend(sorted((ROOT / "setup_core").glob("*.py")))
    data_dir = ROOT.parent / "data"
    if data_dir.exists():
        paths.extend(sorted(path for path in data_dir.rglob("*") if path.is_file()))
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise InstallerError(f"Cannot fingerprint missing/unsafe setup dependency: {path}")
        digest.update(path.relative_to(ROOT.parent).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    digest.update(json.dumps({
        "install_args": step.install_args,
        "dry_run_args": step.dry_run_args,
        "status_args": step.status_args,
        "dependencies": step.dependencies,
        "support_files": step.support_files,
    }, sort_keys=True).encode("utf-8"))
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


def arguments_for_mode(step: Step, mode: Mode) -> tuple[str, ...] | None:
    if mode is Mode.INSTALL:
        return step.install_args
    if mode is Mode.DRY_RUN:
        return step.dry_run_args
    if mode is Mode.STATUS:
        return step.status_args
    return None


def run_child(step: Step, mode: Mode, logger) -> None:
    arguments = arguments_for_mode(step, mode)
    if arguments is None:
        logger.info("Skipping %s: this phase has no safe %s mode.", step.filename, mode.value)
        return

    if step.path.suffix == ".sh":
        bash = shutil.which("bash")
        if bash is None:
            raise InstallerError("Bash is required to run registered legacy shell phases.")
        command = [bash, str(step.path), *arguments]
    else:
        command = [sys.executable, str(step.path), *arguments]

    logger.info("Running %s: %s", step.filename, " ".join(arguments) if arguments else "(no arguments)")
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            stdin=None if mode is Mode.INSTALL else subprocess.DEVNULL,
            stdout=None,
            stderr=None,
            env={
                **os.environ,
                "SYSTEMD_PAGER": "cat",
                "SYSTEMD_COLORS": "0",
                "LC_ALL": "C",
            },
            check=False,
            shell=False,
        )
    except OSError as exc:
        raise InstallerError(f"Could not execute {step.filename}: {exc}") from exc
    if result.returncode != 0:
        raise InstallerError(f"{step.filename} failed with exit code {result.returncode}.")


def confirm_step(
    step: Step,
    index: int,
    total: int,
    *,
    input_fn: Callable[[str], str] | None = None,
    output: TextIO | None = None,
) -> bool | None:
    """Ask before each install phase. True=run, False=skip, None=quit."""
    ask = input if input_fn is None else input_fn
    stream = sys.stdout if output is None else output
    print(f"\n[{index}/{total}] {step.filename}", file=stream)
    if step.description:
        print(f"  {step.description}", file=stream)
    print("  Esta etapa pode solicitar autorização Polkit e alterar configurações.", file=stream)
    while True:
        try:
            answer = ask("  Executar esta etapa? [s]im / [n]ão / [q]sair (padrão: não): ")
        except EOFError:
            return None
        normalized = answer.strip().casefold()
        if normalized in {"s", "sim", "y", "yes"}:
            return True
        if normalized in {"q", "quit", "sair", "cancelar"}:
            return None
        if normalized in {"", "n", "não", "nao", "no"}:
            return False
        print("  Responda s, n ou q.", file=stream)


def execute(mode: Mode, logger) -> int:
    if mode not in {Mode.DRY_RUN, Mode.STATUS, Mode.INSTALL}:
        raise InstallerError(f"Unsupported mode for the setup runner: {mode.value}")
    validate_registry()
    machine_id = read_machine_id()
    for directory in (STATE_DIR, RUNNER_STATE, STAMPS_DIR):
        if directory.is_symlink():
            raise InstallerError(f"Refusing a symlinked runner state directory: {directory}")
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(directory, 0o700)

    logger.info("Registered installation phases: %d", len(STEP_REGISTRY))
    if mode in {Mode.DRY_RUN, Mode.STATUS}:
        failures = 0
        for step in STEP_REGISTRY:
            logger.info("[REGISTERED] %s%s", step.filename,
                        f" — {step.description}" if step.description else "")
            try:
                if arguments_for_mode(step, mode) is None:
                    logger.info("No safe %s mode; phase not executed.", mode.value)
                    continue
                run_child(step, mode, logger)
                if mode is Mode.STATUS:
                    stamp = read_stamp(step)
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
            raise InstallerError(f"{failures} setup phase(s) reported a failure.")
        return 0

    print("\nSetup CachyOS + Hyprland — execução manual")
    print("Cada fase será apresentada separadamente. Enter/n pula; q encerra.")
    print("Nenhuma etapa será executada sem uma confirmação explícita.\n")

    failures: set[str] = set()
    skipped: set[str] = set()
    executed = 0
    for index, step in enumerate(STEP_REGISTRY, start=1):
        blocked = set(step.dependencies) & failures
        if blocked:
            logger.error("Skipping %s because prerequisite phase(s) failed: %s", step.filename, sorted(blocked))
            skipped.add(step.filename)
            continue

        fingerprint = step_fingerprint(step)
        stamp = read_stamp(step)
        if stamp is not None:
            if stamp.get("machine_id") == machine_id and stamp.get("fingerprint") == fingerprint:
                print("  Registro anterior: concluída nesta máquina e sem alterações no código.")
            else:
                print("  Registro anterior: ausente, desatualizado ou de outra instalação.")

        decision = confirm_step(step, index, len(STEP_REGISTRY))
        if decision is None:
            logger.info("Setup interrupted by user before %s.", step.filename)
            print("\nExecução interrompida pelo usuário. As etapas seguintes não foram iniciadas.")
            break
        if decision is False:
            logger.info("User skipped %s.", step.filename)
            skipped.add(step.filename)
            continue

        try:
            run_child(step, Mode.INSTALL, logger)
            if step_fingerprint(step) != fingerprint:
                raise InstallerError(f"{step.filename} or one of its dependencies changed while it was running.")
            atomic_json(stamp_path(step), {
                "step": step.filename,
                "fingerprint": fingerprint,
                "machine_id": machine_id,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            })
            executed += 1
            logger.info("Completed %s.", step.filename)
        except InstallerError as exc:
            failures.add(step.filename)
            logger.error("%s", exc)
            print(f"\nA etapa {step.filename} falhou. As próximas etapas dependentes serão bloqueadas.")
            print("Revise o erro e execute novamente o setup depois de corrigir a causa.")
            break

    print("\nResumo da execução")
    print(f"  Etapas concluídas nesta chamada: {executed}")
    print(f"  Etapas ignoradas/bloqueadas: {len(skipped)}")
    if failures:
        print(f"  Etapas com falha: {len(failures)}")
        raise InstallerError(f"{len(failures)} setup phase(s) failed; inspect the output before retrying.")
    logger.info(
        "Manual setup run finished. Executed=%d skipped_or_blocked=%d.",
        executed,
        len(skipped),
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the CachyOS/Hyprland setup phases interactively, with confirmation for each phase."
    )
    add_mode_arguments(parser, allow_rollback=False, allow_auto_install=False)
    parser.set_defaults(mode=Mode.INSTALL.value)
    _args, mode = parse_mode(parser, argv)
    if mode is Mode.INSTALL and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        print(
            "ERROR: manual setup installation requires an interactive terminal.",
            file=sys.stderr,
        )
        return 2
    try:
        logger = configure_logging("setup_runner", mode, STATE_DIR)
    except (InstallerError, OSError) as exc:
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
        print("\nExecução interrompida pelo usuário.", file=sys.stderr)
        return 130
    except Exception:
        logger.exception("Unexpected runner failure.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
