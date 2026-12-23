from __future__ import annotations

import importlib.util
import io
import subprocess
import sys
import unittest
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

RUNNER_SPEC = importlib.util.spec_from_file_location("hypr_setup_runner", SRC / "setup.py")
if RUNNER_SPEC is None or RUNNER_SPEC.loader is None:
    raise RuntimeError("Could not load setup.py for tests.")
RUNNER = importlib.util.module_from_spec(RUNNER_SPEC)
sys.modules[RUNNER_SPEC.name] = RUNNER
RUNNER_SPEC.loader.exec_module(RUNNER)


class RunnerCliTests(unittest.TestCase):
    def run_runner(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SRC / "setup.py"), *arguments],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_runner_does_not_expose_global_rollback_cli(self) -> None:
        result = self.run_runner("--rollback")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --rollback", result.stderr)

    def test_runner_does_not_expose_unattended_install(self) -> None:
        result = self.run_runner("--auto-install")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments: --auto-install", result.stderr)

    def test_default_invocation_requires_interactive_terminal(self) -> None:
        result = self.run_runner()
        self.assertEqual(result.returncode, 2)
        self.assertIn("manual setup installation requires an interactive terminal", result.stderr)

    def test_manual_install_requires_interactive_terminal(self) -> None:
        result = self.run_runner("--install")
        self.assertEqual(result.returncode, 2)
        self.assertIn("manual setup installation requires an interactive terminal", result.stderr)

    def test_legacy_shell_runner_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(SRC / "setup.sh")],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("no longer executes setup steps", result.stdout)

    def test_legacy_phase06_shell_installer_fails_closed_without_or_with_install(self) -> None:
        for arguments in ((), ("--install",)):
            with self.subTest(arguments=arguments):
                result = subprocess.run(
                    ["bash", str(SRC / "06_oomd_tuning.sh"), *arguments],
                    cwd=PROJECT,
                    text=True,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    check=False,
                )
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("aposentado", result.stderr)
                self.assertIn("nenhuma ação foi executada", result.stderr)
                self.assertIn("src/06_oomd_tuning.py", result.stderr)

    def test_legacy_phase01_shell_installer_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(SRC / "01_session_slice.sh"), "--install"],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("legacy installer is retired", result.stdout)

    def test_legacy_phase04_shell_installer_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(SRC / "04_zram_memory_tuning.sh"), "--install"],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("legacy installer is retired", result.stdout)

    def test_legacy_phase07_shell_installer_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(SRC / "07_app_memory_slices.sh"), "--install"],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("Legacy installer is retired", result.stdout)

    def test_registry_contains_only_approved_installation_phases(self) -> None:
        expected = [
            "01_session_slice.py",
            "02_session_memory_low.py",
            "04_zram_memory_tuning.py",
            "05_memory_sysctl.py",
            "06_oomd_tuning.py",
            "07_app_memory_slices.py",
            "08_app_policy.py",
        ]
        self.assertEqual([step.filename for step in RUNNER.STEP_REGISTRY], expected)
        self.assertTrue(all(Path(step.filename).suffix == ".py" for step in RUNNER.STEP_REGISTRY))
        self.assertTrue(all(step.path.is_file() for step in RUNNER.STEP_REGISTRY))
        self.assertFalse(any("dangerous" in step.filename for step in RUNNER.STEP_REGISTRY))
        self.assertNotIn("06_oomd_tuning.sh", [step.filename for step in RUNNER.STEP_REGISTRY])

    def test_registry_rejects_legacy_shell_steps(self) -> None:
        from unittest.mock import patch

        invalid_step = RUNNER.Step(filename="legacy.sh")
        with patch.object(RUNNER, "STEP_REGISTRY", (invalid_step,)):
            with self.assertRaisesRegex(RUNNER.InstallerError, "direct-child Python files"):
                RUNNER.validate_registry()

    def test_registry_uses_fixed_install_arguments_for_each_phase(self) -> None:
        steps = {step.filename: step for step in RUNNER.STEP_REGISTRY}
        self.assertEqual(steps["01_session_slice.py"].install_args, ("--install",))
        self.assertEqual(steps["01_session_slice.py"].dry_run_args, ("--dry-run",))
        self.assertEqual(steps["01_session_slice.py"].status_args, ("--status",))
        self.assertEqual(steps["02_session_memory_low.py"].install_args, ("--install",))
        self.assertEqual(steps["02_session_memory_low.py"].dry_run_args, ("--dry-run",))
        self.assertEqual(steps["02_session_memory_low.py"].status_args, ("--status",))
        self.assertEqual(steps["02_session_memory_low.py"].support_files, ("02_session_memory_low_helper.py",))
        self.assertEqual(steps["04_zram_memory_tuning.py"].install_args, ("--install",))
        self.assertEqual(steps["04_zram_memory_tuning.py"].dry_run_args, ("--dry-run",))
        self.assertEqual(steps["04_zram_memory_tuning.py"].status_args, ("--status",))
        self.assertEqual(steps["04_zram_memory_tuning.py"].support_files, ("04_zram_memory_tuning_helper.py",))
        self.assertEqual(steps["05_memory_sysctl.py"].dependencies, ("04_zram_memory_tuning.py",))
        self.assertEqual(steps["05_memory_sysctl.py"].install_args, ("--install",))
        self.assertEqual(steps["05_memory_sysctl.py"].dry_run_args, ("--dry-run",))
        self.assertEqual(steps["05_memory_sysctl.py"].status_args, ("--status",))
        self.assertEqual(steps["05_memory_sysctl.py"].support_files, ("05_memory_sysctl_helper.py",))
        self.assertEqual(steps["06_oomd_tuning.py"].install_args, ("--install",))
        self.assertEqual(steps["07_app_memory_slices.py"].install_args, ("--install",))
        self.assertEqual(steps["07_app_memory_slices.py"].dry_run_args, ("--dry-run",))
        self.assertEqual(steps["07_app_memory_slices.py"].status_args, ("--status",))
        self.assertEqual(
            steps["07_app_memory_slices.py"].dependencies,
            ("02_session_memory_low.py", "06_oomd_tuning.py"),
        )
        self.assertEqual(steps["08_app_policy.py"].dependencies, ("07_app_memory_slices.py",))
        self.assertEqual(steps["08_app_policy.py"].install_args, ("sync", "--install"))

    def test_fingerprint_includes_project_data_outside_src(self) -> None:
        fingerprint = RUNNER.step_fingerprint(RUNNER.STEP_REGISTRY[-1])
        self.assertRegex(fingerprint, r"^[0-9a-f]{64}$")

    def test_phase02_helper_is_included_in_its_fingerprint(self) -> None:
        step = next(step for step in RUNNER.STEP_REGISTRY if step.filename == "02_session_memory_low.py")
        read_bytes = Path.read_bytes
        paths: list[Path] = []

        def capture(path: Path) -> bytes:
            paths.append(path)
            return read_bytes(path)

        from unittest.mock import patch

        with patch.object(Path, "read_bytes", autospec=True, side_effect=capture):
            fingerprint = RUNNER.step_fingerprint(step)
        self.assertRegex(fingerprint, r"^[0-9a-f]{64}$")
        self.assertIn(SRC / "02_session_memory_low_helper.py", paths)

    def test_phase05_helper_is_included_in_its_fingerprint(self) -> None:
        step = next(step for step in RUNNER.STEP_REGISTRY if step.filename == "05_memory_sysctl.py")
        read_bytes = Path.read_bytes
        paths: list[Path] = []

        def capture(path: Path) -> bytes:
            paths.append(path)
            return read_bytes(path)

        from unittest.mock import patch

        with patch.object(Path, "read_bytes", autospec=True, side_effect=capture):
            fingerprint = RUNNER.step_fingerprint(step)
        self.assertRegex(fingerprint, r"^[0-9a-f]{64}$")
        self.assertIn(SRC / "05_memory_sysctl_helper.py", paths)

    def test_legacy_phase05_shell_installer_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(SRC / "05_memory_sysctl.sh"), "install"],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("legacy installer is retired", result.stdout)

    def test_phase04_helper_is_included_in_its_fingerprint(self) -> None:
        step = next(step for step in RUNNER.STEP_REGISTRY if step.filename == "04_zram_memory_tuning.py")
        read_bytes = Path.read_bytes
        paths: list[Path] = []

        def capture(path: Path) -> bytes:
            paths.append(path)
            return read_bytes(path)

        from unittest.mock import patch

        with patch.object(Path, "read_bytes", autospec=True, side_effect=capture):
            fingerprint = RUNNER.step_fingerprint(step)
        self.assertRegex(fingerprint, r"^[0-9a-f]{64}$")
        self.assertIn(SRC / "04_zram_memory_tuning_helper.py", paths)

    def test_legacy_phase02_shell_installer_is_non_executing_stub(self) -> None:
        result = subprocess.run(
            ["bash", str(SRC / "02_session_memory_low.sh"), "--install"],
            cwd=SRC,
            text=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("legacy installer is retired", result.stdout)

    def test_confirmation_requires_an_explicit_yes(self) -> None:
        step = RUNNER.STEP_REGISTRY[0]
        output = io.StringIO()
        self.assertTrue(
            RUNNER.confirm_step(step, 1, 7, input_fn=lambda _prompt: "s", output=output)
        )
        self.assertFalse(
            RUNNER.confirm_step(step, 1, 7, input_fn=lambda _prompt: "", output=io.StringIO())
        )
        self.assertIsNone(
            RUNNER.confirm_step(step, 1, 7, input_fn=lambda _prompt: "q", output=io.StringIO())
        )


if __name__ == "__main__":
    unittest.main()
