from __future__ import annotations

import io
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "tools" / "maintenance" / "002_validar_dropin_app_scope.py"
SPEC = importlib.util.spec_from_file_location("app_scope_dropin_probe", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load the temporary app-scope drop-in probe.")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class AppScopeDropinProbeTests(unittest.TestCase):
    def test_tty_requirements_use_controlling_terminal_not_stdin(self) -> None:
        from unittest.mock import patch

        with (
            patch.object(MODULE.sys, "stdin", io.StringIO("")),
            patch.object(MODULE, "open_controlling_tty", return_value=io.StringIO()) as opener,
        ):
            MODULE.require_interactive_tty(stdout_is_tty=True)
        opener.assert_called_once_with()

    def test_tty_requirements_still_require_terminal_output(self) -> None:
        from unittest.mock import patch

        with patch.object(MODULE, "open_controlling_tty") as opener:
            with self.assertRaises(MODULE.ProbeFailure) as caught:
                MODULE.require_interactive_tty(stdout_is_tty=False)
        self.assertEqual(caught.exception.code, "INTERACTIVE_STDOUT_REQUIRED")
        opener.assert_not_called()

    def test_open_controlling_tty_rejects_missing_or_non_tty_device(self) -> None:
        from unittest.mock import patch

        with patch.object(MODULE.os, "open", side_effect=OSError):
            with self.assertRaises(MODULE.ProbeFailure) as missing:
                MODULE.open_controlling_tty()
        self.assertEqual(missing.exception.code, "CONTROLLING_TTY_REQUIRED")

        with (
            patch.object(MODULE.os, "open", return_value=17),
            patch.object(MODULE.os, "isatty", return_value=False),
            patch.object(MODULE.os, "close") as close,
        ):
            with self.assertRaises(MODULE.ProbeFailure) as non_tty:
                MODULE.open_controlling_tty()
        self.assertEqual(non_tty.exception.code, "CONTROLLING_TTY_REQUIRED")
        close.assert_called_once_with(17)

    def test_confirmation_is_read_from_controlling_terminal(self) -> None:
        from unittest.mock import MagicMock, patch

        terminal = MagicMock()
        terminal.__enter__.return_value = terminal
        terminal.readline.return_value = "TESTAR SCOPES APP\n"
        with patch.object(MODULE, "open_controlling_tty", return_value=terminal):
            answer = MODULE.read_confirmation("Confirmar: ")
        self.assertEqual(answer, MODULE.CONFIRMATION)
        terminal.write.assert_called_once_with("Confirmar: ")
        terminal.flush.assert_called_once_with()

    def test_confirmation_eof_is_a_blocked_operation(self) -> None:
        from unittest.mock import MagicMock, patch

        terminal = MagicMock()
        terminal.__enter__.return_value = terminal
        terminal.readline.return_value = ""
        with patch.object(MODULE, "open_controlling_tty", return_value=terminal):
            with self.assertRaises(MODULE.ProbeFailure) as caught:
                MODULE.read_confirmation("Confirmar: ")
        self.assertEqual(caught.exception.code, "CONFIRMATION_INPUT_UNAVAILABLE")

    def test_systemd_version_is_read_from_systemctl_output(self) -> None:
        self.assertEqual(
            MODULE.systemd_major_version("systemd 262 (262.26-1-arch)\n+PAM"),
            262,
        )
        self.assertEqual(MODULE.systemd_major_version("systemd 261 (test)"), 261)
        self.assertIsNone(MODULE.systemd_major_version("systemd unknown"))

    def test_systemd_cli_minimum_accepts_248_and_newer(self) -> None:
        self.assertFalse(MODULE.systemd_cli_version_supported(None))
        self.assertFalse(MODULE.systemd_cli_version_supported(247))
        for major in (248, 249, 261, 262, 263):
            with self.subTest(major=major):
                self.assertTrue(MODULE.systemd_cli_version_supported(major))

    def test_required_commands_do_not_require_daemon_binary_in_path(self) -> None:
        available = {
            "systemctl": "/usr/bin/systemctl",
            "systemd-run": "/usr/bin/systemd-run",
            "systemd-analyze": "/usr/bin/systemd-analyze",
            "sleep": "/usr/bin/sleep",
        }
        from unittest.mock import patch
        with patch.object(MODULE.shutil, "which", side_effect=lambda name: available.get(name)):
            resolved = MODULE.resolve_required_commands()
        self.assertEqual(resolved, available)
        self.assertNotIn("systemd", resolved)

    def test_missing_required_command_has_specific_sanitized_error(self) -> None:
        from unittest.mock import patch
        available = {
            "systemctl": "/usr/bin/systemctl",
            "systemd-run": None,
            "systemd-analyze": "/usr/bin/systemd-analyze",
            "sleep": "/usr/bin/sleep",
        }
        with patch.object(MODULE.shutil, "which", side_effect=lambda name: available.get(name)):
            with self.assertRaises(MODULE.ProbeFailure) as caught:
                MODULE.resolve_required_commands()
        self.assertEqual(caught.exception.code, "SYSTEMD_RUN_NOT_FOUND")

    def test_systemctl_properties_preserve_dropin_paths(self) -> None:
        parsed = MODULE.parse_properties(
            "Id=app-test.scope\n"
            "ActiveState=active\n"
            "DropInPaths=/home/test/.config/systemd/user/app-.scope.d/10-test.conf /usr/lib/systemd/user/scope.d/20-vendor.conf\n"
        )
        self.assertEqual(parsed["Id"], "app-test.scope")
        self.assertIn("app-.scope.d/10-test.conf", parsed["DropInPaths"])

    def test_generic_scope_requires_dropin_slice_and_oom_preference(self) -> None:
        generic = "/home/test/.config/systemd/user/app-.scope.d/10-cachyos-app-defaults.conf"
        props = {
            "ActiveState": "active",
            "Slice": "app-graphical.slice",
            "ManagedOOMPreference": "none",
            "DropInPaths": generic,
        }
        self.assertTrue(all(value == "PASS" for value in MODULE.evaluate_generic_scope(props, generic).values()))
        props["Slice"] = "app.slice"
        self.assertEqual(MODULE.evaluate_generic_scope(props, generic)["generic_slice_graphical"], "FAIL")

    def test_interactive_override_requires_both_dropins_and_effective_values(self) -> None:
        generic = "/home/test/.config/systemd/user/app-.scope.d/10-cachyos-app-defaults.conf"
        specific = "/home/test/.config/systemd/user/app-scopeprobe-interactive-.scope.d/90-cachyos-app-policy.conf"
        props = {
            "ActiveState": "active",
            "Slice": "app-interactive.slice",
            "ManagedOOMPreference": "avoid",
            "DropInPaths": f"{generic} {specific}",
        }
        self.assertTrue(all(value == "PASS" for value in MODULE.evaluate_override_scope(props, generic, specific).values()))
        props["ManagedOOMPreference"] = "none"
        self.assertEqual(MODULE.evaluate_override_scope(props, generic, specific)["override_oom_avoid"], "FAIL")

    def test_non_app_control_must_not_load_app_prefix_dropins(self) -> None:
        generic = "/home/test/.config/systemd/user/app-.scope.d/10-cachyos-app-defaults.conf"
        specific = "/home/test/.config/systemd/user/app-scopeprobe-interactive-.scope.d/90-cachyos-app-policy.conf"
        props = {
            "ActiveState": "active",
            "DropInPaths": "/usr/lib/systemd/user/scope.d/20-vendor.conf",
        }
        self.assertTrue(all(value == "PASS" for value in MODULE.evaluate_negative_control(props, generic, specific).values()))
        props["DropInPaths"] = generic
        self.assertEqual(MODULE.evaluate_negative_control(props, generic, specific)["non_app_excludes_generic_dropin"], "FAIL")

    def test_directory_state_distinguishes_missing_and_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            empty = root / "empty"
            empty.mkdir()
            self.assertEqual(MODULE.directory_state(root / "missing"), "ABSENT")
            self.assertEqual(MODULE.directory_state(empty), "EMPTY")

    def test_directory_state_refuses_nonempty_and_symlinked_directories(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            occupied = root / "occupied"
            occupied.mkdir()
            (occupied / "keep.conf").write_text("[Scope]\nSlice=keep.slice\n", encoding="utf-8")
            with self.assertRaises(MODULE.ProbeFailure):
                MODULE.directory_state(occupied)
            target = root / "target"
            target.mkdir()
            link = root / "link"
            link.symlink_to(target, target_is_directory=True)
            with self.assertRaises(MODULE.ProbeFailure):
                MODULE.directory_state(link)

    def test_exclusive_dropin_creation_refuses_to_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "probe.conf"
            identity = MODULE.create_exclusive_file(target, "[Scope]\nSlice=app-graphical.slice\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "[Scope]\nSlice=app-graphical.slice\n")
            with self.assertRaises(MODULE.ProbeFailure):
                MODULE.create_exclusive_file(target, "[Scope]\nSlice=wrong.slice\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "[Scope]\nSlice=app-graphical.slice\n")
            self.assertTrue(MODULE.remove_file_if_identity(target, *identity))

    def test_cleanup_refuses_to_remove_replaced_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "probe.conf"
            device, inode = MODULE.create_exclusive_file(target, "original")
            replacement = Path(temporary) / "replacement"
            replacement.write_text("external", encoding="utf-8")
            replacement.replace(target)
            self.assertFalse(MODULE.remove_file_if_identity(target, device, inode))
            self.assertEqual(target.read_text(encoding="utf-8"), "external")

    def test_directory_cleanup_requires_original_identity_and_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "probe.d"
            directory.mkdir()
            identity = directory.lstat()
            (directory / "external.conf").write_text("keep", encoding="utf-8")
            self.assertFalse(
                MODULE.remove_directory_if_identity(
                    directory, identity.st_dev, identity.st_ino
                )
            )
            self.assertTrue((directory / "external.conf").exists())


if __name__ == "__main__":
    unittest.main()
