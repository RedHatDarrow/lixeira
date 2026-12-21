#!/usr/bin/env python3
"""Sanitized diagnostics for phase-05 host validation; no configuration writes."""
from __future__ import annotations

import json
import os
import pwd
import re
import stat
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).absolute().parents[2]
SRC = PROJECT_ROOT / "src"
TESTS = PROJECT_ROOT / "tests"
PHASE05 = SRC / "05_memory_sysctl.py"
REPORT_DIR = PROJECT_ROOT / "log" / "info"
REPORT_PREFIX = "006_fase05_diagnostico_somente_leitura"
ROOT_STATE_DIR = Path("/var/lib/cachyos-hypr-setup")
ROOT_MANIFEST = ROOT_STATE_DIR / "05-memory-sysctl.manifest"
ROOT_MANIFEST_MAX_BYTES = 64 * 1024
LEGACY_TARGET_VALUES = {
    "vm.swappiness": 1,
    "vm.page-cluster": 0,
    "vm.watermark_boost_factor": 0,
    "vm.watermark_scale_factor": 125,
    "vm.dirty_background_bytes": 67108864,
    "vm.dirty_bytes": 268435456,
    "vm.dirty_writeback_centisecs": 1500,
}
TEST_TIMEOUT = 300
PHASE_TIMEOUT = 240
MAX_TEST_IDENTIFIERS = 12


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    output: str = ""
    timed_out: bool = False
    spawn_error: bool = False


@dataclass(frozen=True)
class TestIssue:
    kind: str
    identifier: str
    exception_type: str


PHASE_REASON_PATTERNS = (
    ("PRIVATE_STATE_PREFLIGHT_FAILED", "phase-05 private state is unsafe"),
    ("LOG_INITIALIZATION_FAILED", "logging initialization failed"),
    ("ROOT_EXECUTION_REJECTED", "Run phase 05 as the regular desktop user"),
    ("LOCK_BUSY", "Another instance is already running"),
    ("SYSCTL_RUNTIME_VALUE_UNREADABLE", "Could not read numeric runtime sysctl:"),
    ("ZRAM_DEVICE_UNAVAILABLE", "/dev/zram0 block device is unavailable"),
    ("ZRAM_NOT_ACTIVE_AS_SWAP", "/dev/zram0 is not active as swap"),
    ("ZRAM_IDENTITY_UNREADABLE", "Cannot read active zram identity"),
    ("ZRAM_POLICY_MISMATCH", "Phase-04 zram-generator policy does not match"),
    ("VENDOR_UDEV_RULE_MISMATCH", "CachyOS vendor zram rule changed"),
    ("SYSCTL_SEARCH_DIRECTORY_SYMLINK", "A sysctl search directory is a symlink"),
    ("SYSCTL_DROPIN_SYMLINK", "A later sysctl drop-in is a symlink"),
    ("SYSCTL_DROPIN_SCAN_FAILED", "Could not inspect sysctl drop-in directory"),
    ("SYSCTL_LATER_OVERRIDE", "A later sysctl drop-in may override a managed key"),
    ("LEGACY_SYSCTL_OVERRIDE", "/etc/sysctl.conf contains a managed key"),
    ("LEGACY_SYSCTL_SYMLINK", "/etc/sysctl.conf is a symlink"),
    ("UDEV_SEARCH_DIRECTORY_SYMLINK", "A Udev search directory is a symlink"),
    ("UDEV_RULE_SYMLINK", "A later Udev rule is a symlink"),
    ("UDEV_LATER_OVERRIDE", "A later Udev rule may override the managed swappiness value"),
    ("SYSCTL_FILENAME_COLLISION", "A sysctl filename collision exists"),
    ("UDEV_FILENAME_COLLISION", "A Udev filename collision exists"),
    ("MANAGED_TARGET_TYPE_CONFLICT", "Managed target is not a regular file"),
    ("MANAGED_TARGET_CONTENT_CONFLICT", "Managed target differs from approved content"),
    ("MANAGED_TARGET_METADATA_CONFLICT", "Managed target metadata differs from policy"),
    ("ROOT_JOURNAL_METADATA_UNSAFE", "Root transaction journal metadata is unsafe"),
    ("ROOT_JOURNAL_INVALID", "Root transaction journal is invalid"),
    ("ROOT_JOURNAL_POLICY_MISMATCH", "Root transaction journal does not match phase 05"),
    ("ROOT_JOURNAL_OWNERSHIP_INVALID", "Root transaction journal contains invalid ownership data"),
    ("ROOT_TRANSACTION_UNFINISHED", "An unfinished phase-05 transaction exists"),
    ("ROOT_TRANSACTION_TARGET_REPLACED", "target changed or was replaced"),
    ("SYSCTL_MERGED_CONFIG_UNAVAILABLE", "systemd-analyze could not read merged sysctl.d configuration"),
    ("SYSCTL_MERGED_VALUE_MISMATCH", "Merged sysctl.d value differs from policy"),
    ("UDEV_RULE_VERIFY_FAILED", "udevadm verify rejected the managed Udev rule"),
    ("VFS_CACHE_PRESSURE_MISMATCH", "vm.vfs_cache_pressure is not 50"),
    ("PHASE05_TARGETS_NOT_INSTALLED", "The two approved phase-05 configuration files are not both installed"),
    ("RUNTIME_SYSCTL_CHANGED_DURING_CHECK", "Runtime sysctl values changed during"),
    ("ACTIVE_ZRAM_CHANGED_DURING_CHECK", "active /dev/zram0 identity changed during phase 05"),
    ("READ_ONLY_SUBPROCESS_FAILED", "Read-only command failed:"),
    ("UNFINISHED_TRANSACTION", "transaction is not committed"),
)

TEST_HEADER_RE = re.compile(r"(?m)^(FAIL|ERROR): (.+)$")
SAFE_TEST_HEADER_RE = re.compile(
    r"(FAIL|ERROR): (test_[A-Za-z0-9_]+) \(([A-Za-z0-9_.]+)\)"
)
SAFE_EXCEPTION_RE = re.compile(
    r"(?m)^([A-Z][A-Za-z0-9_]*(?:Error|Exception|Failure|Exit|Interrupt|Group|Iteration|Warning))(?::|$)"
)


def has_symlink_component(path: Path) -> bool:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        except OSError:
            return True
        if stat.S_ISLNK(info.st_mode):
            return True
    return False


def classify_legacy_manifest_text(text: str) -> str | None:
    if not (text == "FORMAT=2" or text.startswith("FORMAT=2\\n") or text.startswith("FORMAT=2\\r\\n")):
        return None
    values: dict[str, str] = {}
    for line in text.splitlines():
        if not line or "=" not in line:
            return "LEGACY_FORMAT_2_INVALID"
        key, value = line.split("=", 1)
        if not key or not value or key in values:
            return "LEGACY_FORMAT_2_INVALID"
        values[key] = value

    expected = {
        "FORMAT", "STATE", "SYSCTL_CREATED", "UDEV_CREATED",
        "SYSCTL_SHA256", "UDEV_SHA256",
    }
    expected.update(f"BEFORE_{key}" for key in LEGACY_TARGET_VALUES)
    expected.update(f"TARGET_{key}" for key in LEGACY_TARGET_VALUES)
    if set(values) != expected or values.get("FORMAT") != "2":
        return "LEGACY_FORMAT_2_INVALID"
    if values["STATE"] not in {"PREPARED", "COMMITTED"}:
        return "LEGACY_FORMAT_2_INVALID"
    if values["SYSCTL_CREATED"] not in {"0", "1"} or values["UDEV_CREATED"] not in {"0", "1"}:
        return "LEGACY_FORMAT_2_INVALID"
    if not re.fullmatch(r"[0-9a-f]{64}", values["SYSCTL_SHA256"]):
        return "LEGACY_FORMAT_2_INVALID"
    if not re.fullmatch(r"[0-9a-f]{64}", values["UDEV_SHA256"]):
        return "LEGACY_FORMAT_2_INVALID"
    for key, expected_value in LEGACY_TARGET_VALUES.items():
        if not values[f"BEFORE_{key}"].isdecimal():
            return "LEGACY_FORMAT_2_INVALID"
        if values[f"TARGET_{key}"] != str(expected_value):
            return "LEGACY_FORMAT_2_INVALID"
    return f"LEGACY_FORMAT_2_VALID_{values['STATE']}"


def classify_root_journal_bytes(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return "INVALID_UTF8"
    legacy = classify_legacy_manifest_text(text)
    if legacy is not None:
        return legacy
    try:
        json.loads(text)
    except json.JSONDecodeError:
        return "INVALID_JSON"
    return "VALID_JSON"


def inspect_root_journal_format() -> str:
    absolute = Path(os.path.abspath(ROOT_MANIFEST))
    if has_symlink_component(absolute):
        return "UNSAFE_PATH_COMPONENT"
    try:
        directory_info = ROOT_STATE_DIR.lstat()
    except FileNotFoundError:
        return "STATE_DIRECTORY_MISSING"
    except OSError:
        return "STATE_DIRECTORY_UNREADABLE"
    if (
        not stat.S_ISDIR(directory_info.st_mode)
        or stat.S_ISLNK(directory_info.st_mode)
        or directory_info.st_uid != 0
        or directory_info.st_gid != 0
        or stat.S_IMODE(directory_info.st_mode) & 0o022
    ):
        return "STATE_DIRECTORY_UNSAFE"

    try:
        path_info = ROOT_MANIFEST.lstat()
    except FileNotFoundError:
        return "JOURNAL_MISSING"
    except OSError:
        return "JOURNAL_METADATA_UNREADABLE"
    if (
        stat.S_ISLNK(path_info.st_mode)
        or not stat.S_ISREG(path_info.st_mode)
        or (path_info.st_uid, path_info.st_gid) != (0, 0)
        or stat.S_IMODE(path_info.st_mode) != 0o644
        or path_info.st_size > ROOT_MANIFEST_MAX_BYTES
    ):
        return "JOURNAL_METADATA_UNSAFE"
    try:
        fd = os.open(ROOT_MANIFEST, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            opened_info = os.fstat(stream.fileno())
            if (
                not stat.S_ISREG(opened_info.st_mode)
                or (opened_info.st_dev, opened_info.st_ino) != (path_info.st_dev, path_info.st_ino)
            ):
                return "JOURNAL_CHANGED_DURING_READ"
            data = stream.read(ROOT_MANIFEST_MAX_BYTES + 1)
    except OSError:
        return "JOURNAL_READ_FAILED"
    if len(data) > ROOT_MANIFEST_MAX_BYTES:
        return "JOURNAL_OVERSIZED"
    return classify_root_journal_bytes(data)


def run_command(argv: list[str], *, env: dict[str, str], timeout: int) -> CommandResult:
    try:
        result = subprocess.run(
            argv,
            cwd=PROJECT_ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(None, timed_out=True)
    except OSError:
        return CommandResult(None, spawn_error=True)
    return CommandResult(result.returncode, result.stdout or "")


def classify_command(result: CommandResult) -> tuple[str, str]:
    if result.timed_out:
        return "TIMEOUT", "TIME_LIMIT"
    if result.spawn_error:
        return "ERROR", "PROCESS_START_FAILED"
    if result.returncode == 0:
        return "PASS", "NONE"
    return "FAIL", "NONZERO_EXIT"


def test_count(output: str) -> int | None:
    matches = re.findall(r"Ran\s+(\d+)\s+tests?", output)
    return int(matches[-1]) if matches else None


def parse_test_issues(output: str) -> list[TestIssue]:
    headers = list(TEST_HEADER_RE.finditer(output))
    issues: list[TestIssue] = []
    for index, header in enumerate(headers):
        raw_header = header.group(0)
        safe_header = SAFE_TEST_HEADER_RE.fullmatch(raw_header)
        if safe_header is None:
            continue
        end = headers[index + 1].start() if index + 1 < len(headers) else len(output)
        block = output[header.start():end]
        exceptions = SAFE_EXCEPTION_RE.findall(block)
        issues.append(
            TestIssue(
                kind=safe_header.group(1),
                identifier=safe_header.group(3),
                exception_type=exceptions[-1] if exceptions else "UNKNOWN",
            )
        )
    return issues


def classify_phase_result(result: CommandResult) -> tuple[str, str]:
    state, reason = classify_command(result)
    if state == "PASS" or state in {"TIMEOUT", "ERROR"}:
        return state, reason
    for reason_code, known_message in PHASE_REASON_PATTERNS:
        if known_message in result.output:
            return "FAIL", reason_code
    if "PermissionError:" in result.output:
        return "FAIL", "ACCESS_DENIED"
    if "FileNotFoundError:" in result.output or "No such file or directory" in result.output:
        return "FAIL", "REQUIRED_RESOURCE_NOT_FOUND"
    if "IsADirectoryError:" in result.output or "NotADirectoryError:" in result.output:
        return "FAIL", "INVALID_PATH_COMPONENT"
    if "Unexpected failure." in result.output:
        return "FAIL", "UNEXPECTED_EXCEPTION"
    return "FAIL", "UNCLASSIFIED_FAILURE"


def render_report(
    *,
    tests: CommandResult,
    status: CommandResult,
    dry_run: CommandResult,
    collected_at: str | None = None,
    root_journal_format: str = "NOT_CHECKED",
) -> str:
    count = test_count(tests.output)
    issues = parse_test_issues(tests.output)
    header_count = len(TEST_HEADER_RE.findall(tests.output))
    tests_state, tests_reason = classify_command(tests)
    if tests_state == "PASS" and (count is None or count < 1):
        tests_state, tests_reason = "FAIL", "TEST_COUNT_UNAVAILABLE"
    elif tests_state == "FAIL":
        tests_reason = "TEST_FAILURES_PRESENT" if header_count else "NONZERO_EXIT_WITHOUT_TEST_IDENTIFIERS"

    status_state, status_reason = classify_phase_result(status)
    dry_state, dry_reason = classify_phase_result(dry_run)
    overall_pass = (
        tests_state == "PASS"
        and status_state == "PASS"
        and dry_state == "PASS"
    )

    lines = [
        "DIAGNÓSTICO SANITIZADO — FASE 05 / SYSCTL + UDEV",
        f"Coletado em UTC: {collected_at or datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        "Comandos: suíte unittest, 05_memory_sysctl.py --status e --dry-run.",
        "",
        "PRIVACIDADE",
        "- stdout/stderr, mensagens de exceção, tracebacks, valores e caminhos do host não são preservados.",
        "- Identificadores de testes são nomes estáticos do código do projeto; classes de exceção são apenas tipos.",
        "- Códigos de causa vêm de uma lista explícita de mensagens conhecidas; texto desconhecido vira UNCLASSIFIED.",
        "- Não registra nome, UID/GID, hostname, HOME, ambiente, processos, argumentos pessoais ou credenciais.",
        "",
        "SUÍTE DE TESTES",
        f"unittest_result: {tests_state}",
        f"unittest_count: {count if count is not None else 'UNAVAILABLE'}",
        f"unittest_exit_code: {tests.returncode if tests.returncode is not None else 'UNAVAILABLE'}",
        f"unittest_reason: {tests_reason}",
        f"unittest_failure_or_error_headers: {header_count}",
        f"unittest_identifiers_parsed: {len(issues)}",
    ]
    for index, issue in enumerate(issues[:MAX_TEST_IDENTIFIERS], start=1):
        lines.append(
            f"unittest_issue_{index:02d}: {issue.kind}|{issue.identifier}|{issue.exception_type}"
        )
    if len(issues) > MAX_TEST_IDENTIFIERS:
        lines.append("unittest_issue_identifiers_truncated: YES")
    lines.extend([
        "",
        "JOURNAL ROOT — CLASSIFICAÇÃO ESTRUTURAL",
        f"root_journal_format: {root_journal_format}",
        "- Nenhum valor, hash, caminho interno, conteúdo ou metadado bruto do journal é registrado.",
        "",
        "FASE 05 — STATUS",
        f"phase05_status: {status_state}",
        f"phase05_status_exit_code: {status.returncode if status.returncode is not None else 'UNAVAILABLE'}",
        f"phase05_status_reason_code: {status_reason}",
        "",
        "FASE 05 — DRY-RUN",
        f"phase05_dry_run: {dry_state}",
        f"phase05_dry_run_exit_code: {dry_run.returncode if dry_run.returncode is not None else 'UNAVAILABLE'}",
        f"phase05_dry_run_reason_code: {dry_reason}",
        "",
        "GARANTIAS DE ESCOPO",
        "persistent_system_configuration_write_attempted: NO",
        "runtime_sysctl_write_attempted: NO",
        "udev_event_trigger_attempted: NO",
        "udev_reload_attempted: NO",
        "active_zram_control_attempted: NO",
        "pkexec_invoked: NO",
        "install_or_rollback_attempted: NO",
        "systemd_reload_restart_or_reboot_attempted: NO",
        "",
        "RESULTADO_GLOBAL: " + ("PASS" if overall_pass else "FAIL"),
        "",
        "INTERPRETAÇÃO",
        "- Nenhuma causa foi corrigida automaticamente.",
        "- Test IDs e códigos de causa servem para selecionar o trecho de código a revisar.",
        "- UNCLASSIFIED exige revisar localmente a causa sem publicar stdout/stderr bruto.",
        "- A fase 07 continua bloqueada até a revisão de um diagnóstico aprovado.",
        "",
    ])
    return "\n".join(lines)


def minimal_environment(home: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin",
        "HOME": str(home),
        "LC_ALL": "C",
        "LANG": "C",
        "PYTHONPATH": str(SRC),
        "PYTHONDONTWRITEBYTECODE": "1",
        "SYSTEMD_PAGER": "cat",
        "SYSTEMD_COLORS": "0",
    }


def collect() -> str:
    if os.getuid() == 0 or os.geteuid() == 0:
        raise RuntimeError("regular user required")
    for directory in (SRC, TESTS):
        if directory.is_symlink() or not directory.is_dir():
            raise RuntimeError("project directory is missing or unsafe")
    if PHASE05.is_symlink() or not PHASE05.is_file():
        raise RuntimeError("phase 05 source is unavailable")
    try:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError as exc:
        raise RuntimeError("local account is unavailable") from exc
    if not home.is_absolute() or not home.is_dir():
        raise RuntimeError("home directory is unavailable")

    env = minimal_environment(home)
    tests = run_command(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        env=env,
        timeout=TEST_TIMEOUT,
    )
    status = run_command(
        [sys.executable, str(PHASE05), "--status"],
        env=env,
        timeout=PHASE_TIMEOUT,
    )
    dry_run = run_command(
        [sys.executable, str(PHASE05), "--dry-run"],
        env=env,
        timeout=PHASE_TIMEOUT,
    )
    root_journal_format = inspect_root_journal_format()
    return render_report(
        tests=tests,
        status=status,
        dry_run=dry_run,
        root_journal_format=root_journal_format,
    )


def write_report(content: str) -> Path:
    absolute = Path(os.path.abspath(REPORT_DIR))
    if has_symlink_component(absolute):
        raise OSError("unsafe report path")
    REPORT_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    info = REPORT_DIR.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise OSError("unsafe report directory")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path = REPORT_DIR / f"{REPORT_PREFIX}_{stamp}.txt"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        directory_fd = os.open(REPORT_DIR, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except Exception:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def main() -> int:
    try:
        report = collect()
        path = write_report(report)
    except Exception as exc:
        print(f"ERRO: diagnóstico não concluído ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print(f"Diagnóstico sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
    print("Nenhuma configuração persistente ou estado ativo do zram foi alterado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
