from __future__ import annotations

import ast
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
    def test_preflight_does_not_require_tty_or_confirmation(self) -> None:
        from unittest.mock import patch

        commands = {
            "systemctl": "/usr/bin/systemctl",
            "systemd-run": "/usr/bin/systemd-run",
            "systemd-analyze": "/usr/bin/systemd-analyze",
            "sleep": "/usr/bin/sleep",
        }

        def fake_query(_systemctl: str, unit: str) -> dict[str, str]:
            state = "loaded" if unit in {"app.slice", "app-graphical.slice", "app-interactive.slice"} else "not-found"
            return {"Id": unit, "LoadState": state}

        def fake_run(argv: list[str], **_kwargs: object) -> tuple[int, str]:
            if argv[-1] == "--version":
                return 0, "systemd 262 (test)\\n"
            return 0, ""

        with (
            patch.object(MODULE.os, "geteuid", return_value=1000),
            patch.object(MODULE, "require_real_directory"),
            patch.object(MODULE, "ensure_user_runtime_directory"),
            patch.object(MODULE, "resolve_required_commands", return_value=commands),
            patch.object(MODULE, "run_command", side_effect=fake_run),
            patch.object(MODULE, "user_unit_path_present", return_value=True),
            patch.object(MODULE, "query_unit", side_effect=fake_query),
            patch.object(MODULE, "capture_active_app_scope_state", return_value={}),
            patch.object(
                MODULE,
                "inspect_generic_scope_directory",
                return_value=MODULE.GenericScopeDirectorySnapshot("ABSENT", None, None, None, None),
            ),
        ):
            result = MODULE.preflight()

        self.assertEqual(result[0:3], (commands["systemctl"], commands["systemd-run"], commands["sleep"]))
        self.assertEqual(result[4], {})
        self.assertEqual(result[5], 262)
        self.assertEqual(result[6].directory_state, "ABSENT")
        self.assertFalse(hasattr(MODULE, "read_confirmation"))
        self.assertFalse(hasattr(MODULE, "open_controlling_tty"))

    def test_preflight_propagates_detected_cli_major_to_later_scope_guard(self) -> None:
        from unittest.mock import patch

        commands = {
            "systemctl": "/usr/bin/systemctl",
            "systemd-run": "/usr/bin/systemd-run",
            "systemd-analyze": "/usr/bin/systemd-analyze",
            "sleep": "/usr/bin/sleep",
        }

        def fake_query(_systemctl: str, unit: str) -> dict[str, str]:
            state = "loaded" if unit in {"app.slice", "app-graphical.slice", "app-interactive.slice"} else "not-found"
            return {"Id": unit, "LoadState": state}

        def fake_run(argv: list[str], **_kwargs: object) -> tuple[int, str]:
            if argv[-1] == "--version":
                return 0, "systemd 262 (test)\\n"
            return 0, ""

        with (
            patch.object(MODULE.os, "geteuid", return_value=1000),
            patch.object(MODULE, "require_real_directory"),
            patch.object(MODULE, "ensure_user_runtime_directory"),
            patch.object(MODULE, "resolve_required_commands", return_value=commands),
            patch.object(MODULE, "run_command", side_effect=fake_run),
            patch.object(MODULE, "user_unit_path_present", return_value=True),
            patch.object(MODULE, "query_unit", side_effect=fake_query),
            patch.object(
                MODULE,
                "inspect_generic_scope_directory",
                return_value=MODULE.GenericScopeDirectorySnapshot("ABSENT", None, None, None, None),
            ),
            patch.object(
                MODULE,
                "capture_active_app_scope_state",
                side_effect=MODULE.ProbeFailure("EXISTING_APP_SCOPE_QUERY_FAILED"),
            ),
        ):
            with self.assertRaises(MODULE.ProbeFailure) as caught:
                MODULE.preflight()

        self.assertEqual(caught.exception.code, "EXISTING_APP_SCOPE_QUERY_FAILED")
        self.assertEqual(caught.exception.systemd_cli_major, 262)

    def test_active_app_scope_listing_disables_systemd_pager(self) -> None:
        from unittest.mock import patch

        with patch.object(MODULE, "run_command", return_value=(0, "")) as run:
            snapshot = MODULE.capture_active_app_scope_state("/usr/bin/systemctl")

        self.assertEqual(snapshot, {})
        argv = run.call_args.args[0]
        self.assertIn("--no-pager", argv)
        self.assertIn("--full", argv)
        self.assertIn("--type=scope", argv)
        self.assertIn("--state=active", argv)

    def test_active_nondefault_app_scopes_are_snapshotted_without_blocking(self) -> None:
        from unittest.mock import patch

        unit = "app-desktop-plus-example.scope"
        properties = {
            "Id": unit,
            "ActiveState": "active",
            "Slice": "app.slice",
            "ManagedOOMPreference": "none",
            "DropInPaths": "",
        }
        with (
            patch.object(
                MODULE,
                "run_command",
                return_value=(0, f"{unit} loaded active running Example\n"),
            ),
            patch.object(MODULE, "query_unit", return_value=properties),
        ):
            snapshot = MODULE.capture_active_app_scope_state("/usr/bin/systemctl")

        self.assertEqual(snapshot, {unit: ("active", "app.slice", "none")})

        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(MODULE, "REPORT_DIR", Path(temporary)):
                report_name = MODULE.write_sanitized_report(
                    {"preflight": "PASS", "existing_app_scopes_protected": "PASS"},
                    "NONE",
                    "PASS",
                    263,
                    guard_count=1,
                )
            report = (Path(temporary) / report_name).read_text(encoding="utf-8")
            self.assertNotIn(unit, report)
            self.assertNotIn("app.slice", report)
            self.assertIn("systemd_cli_major_detected: 263", report)
            self.assertIn("existing_app_scope_guard_count: 1", report)
            self.assertIn("unit_names_written: NO", report)

    def test_scope_preservation_guard_registers_runtime_control_dropin_directory(self) -> None:
        from unittest.mock import patch

        unit = "app-desktop-plus-example.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        properties = {
            "Id": unit,
            "ActiveState": "active",
            "Slice": "other.slice",
            "ManagedOOMPreference": "none",
            "DropInPaths": "",
        }
        with tempfile.TemporaryDirectory() as temporary:
            runtime_dir = Path(temporary) / "runtime"
            runtime_dir.mkdir(mode=0o700)
            systemd_dir = Path(temporary) / "config" / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            runtime_control = runtime_dir / "systemd" / "user.control"
            unit_dir = runtime_control / f"{unit}.d"
            seed_path = unit_dir / MODULE.SYSTEMD_PROPERTY_SEED_FILE
            tracked_guards: list[Path] = []
            files: list[tuple[Path, int, int]] = []
            directories: list[tuple[Path, int, int]] = []

            def fake_run(argv: list[str], **_kwargs: object) -> tuple[int, str]:
                self.assertEqual(
                    argv,
                    [
                        "/usr/bin/systemctl",
                        "--user",
                        "set-property",
                        "--runtime",
                        unit,
                        "ManagedOOMPreference=none",
                    ],
                )
                unit_dir.mkdir(parents=True)
                seed_path.write_text(
                    "[Scope]\nManagedOOMPreference=none\n", encoding="utf-8"
                )
                return 0, ""

            def fake_query(_systemctl: str, _unit: str) -> dict[str, str]:
                result = dict(properties)
                paths = []
                if seed_path.is_file():
                    paths.append(str(seed_path))
                paths.extend(str(item) for item in tracked_guards if item.is_file())
                result["DropInPaths"] = " ".join(paths)
                return result

            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.dict(MODULE.os.environ, {"XDG_RUNTIME_DIR": str(runtime_dir)}),
                patch.object(MODULE, "run_command", side_effect=fake_run),
                patch.object(MODULE, "query_unit", side_effect=fake_query),
            ):
                count = MODULE.create_scope_preservation_guards(
                    "/usr/bin/systemctl", snapshot, "abcdef123456", files, directories
                )
                guard_path = next(
                    item[0] for item in files if item[0].name.startswith(MODULE.GUARD_FILE_PREFIX)
                )
                tracked_guards.append(guard_path)
                self.assertEqual(count, 1)
                self.assertEqual(len(files), 2)
                self.assertEqual([item[0] for item in files], [seed_path, guard_path])
                self.assertEqual(
                    [item[0] for item in directories],
                    [runtime_dir / "systemd", runtime_control, unit_dir],
                )
                self.assertEqual(
                    guard_path.read_text(encoding="utf-8"),
                    "[Scope]\nSlice=other.slice\nManagedOOMPreference=none\n",
                )
                matches, diagnostics, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl",
                    snapshot,
                    "abcdef123456",
                    should_be_loaded=True,
                    created_files=files,
                )

            self.assertTrue(matches)
            self.assertEqual(reason, "NONE")
            self.assertEqual(
                diagnostics[
                    "existing_app_scope_guard_user_runtime_control_dropin_location_total"
                ],
                1,
            )
            for file_path, device, inode in reversed(files):
                self.assertTrue(MODULE.remove_file_if_identity(file_path, device, inode))
            for directory, device, inode in reversed(directories):
                self.assertTrue(
                    MODULE.remove_directory_if_identity(directory, device, inode)
                )
            self.assertFalse((runtime_dir / "systemd").exists())
            self.assertTrue(systemd_dir.is_dir())

    def test_transient_scope_guard_uses_runtime_fragment_directory(self) -> None:
        from unittest.mock import patch

        unit = r"app-desktop\x2dplus-example.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime_dir = root / "runtime"
            runtime_dir.mkdir(mode=0o700)
            transient_root = runtime_dir / "systemd" / "transient"
            transient_root.mkdir(parents=True)
            persistent_dir = root / "config" / "systemd" / "user"
            persistent_dir.mkdir(parents=True)
            fragment = transient_root / unit
            fragment.write_text("# transient scope fragment\n", encoding="utf-8")
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": "",
                "FragmentPath": str(fragment),
                "UnitFileState": "transient",
                "NeedDaemonReload": "no",
                "Names": unit,
            }
            unit_dir = transient_root / f"{unit}.d"
            seed_path = unit_dir / MODULE.SYSTEMD_PROPERTY_SEED_FILE
            tracked_guards: list[Path] = []
            files: list[tuple[Path, int, int]] = []
            directories: list[tuple[Path, int, int]] = []

            def fake_run(argv: list[str], **_kwargs: object) -> tuple[int, str]:
                self.assertEqual(argv[-2:], [unit, "ManagedOOMPreference=none"])
                self.assertIn("--runtime", argv)
                unit_dir.mkdir()
                seed_path.write_text(
                    "[Scope]\nManagedOOMPreference=none\n", encoding="utf-8"
                )
                return 0, ""

            def fake_query(_systemctl: str, _unit: str) -> dict[str, str]:
                result = dict(properties)
                paths = []
                if seed_path.is_file():
                    paths.append(str(seed_path))
                paths.extend(str(item) for item in tracked_guards if item.is_file())
                result["DropInPaths"] = " ".join(
                    f'"{path.replace(chr(92), chr(92) * 2)}"' if "\\" in path else path
                    for path in paths
                )
                return result

            with (
                patch.object(MODULE, "SYSTEMD_DIR", persistent_dir),
                patch.dict(MODULE.os.environ, {"XDG_RUNTIME_DIR": str(runtime_dir)}),
                patch.object(MODULE, "run_command", side_effect=fake_run),
                patch.object(MODULE, "query_unit", side_effect=fake_query),
            ):
                count = MODULE.create_scope_preservation_guards(
                    "/usr/bin/systemctl", snapshot, "token", files, directories
                )
                guard_path = next(
                    item[0] for item in files if item[0].name.startswith(MODULE.GUARD_FILE_PREFIX)
                )
                tracked_guards.append(guard_path)
                self.assertEqual(count, 1)
                self.assertEqual(len(files), 2)
                self.assertEqual(guard_path.parent, unit_dir)
                self.assertEqual(
                    [item[0] for item in directories],
                    [unit_dir],
                )
                self.assertFalse((persistent_dir / f"{unit}.d").exists())
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl",
                    snapshot,
                    "token",
                    should_be_loaded=True,
                    created_files=files,
                )

            self.assertTrue(matches)
            self.assertEqual(reason, "NONE")
            self.assertEqual(counts["existing_app_scope_guard_file_identity_match_total"], 1)
            self.assertEqual(counts["existing_app_scope_guard_transient_dropin_location_total"], 1)
            self.assertEqual(counts["existing_app_scope_guard_dropinpaths_exact_path_present_total"], 1)
            for file_path, device, inode in reversed(files):
                self.assertTrue(MODULE.remove_file_if_identity(file_path, device, inode))
            for directory, device, inode in reversed(directories):
                self.assertTrue(
                    MODULE.remove_directory_if_identity(directory, device, inode)
                )
            self.assertTrue(fragment.is_file(), "cleanup must preserve the transient unit fragment")

    def test_guard_cache_registration_refuses_unknown_nonempty_directory(self) -> None:
        from unittest.mock import patch

        unit = "app-unknown-directory.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            runtime_dir = Path(temporary) / "runtime"
            runtime_dir.mkdir(mode=0o700)
            unit_dir = (
                runtime_dir / "systemd" / MODULE.SYSTEMD_RUNTIME_CONTROL_DIR / f"{unit}.d"
            )
            unit_dir.mkdir(parents=True)
            unknown = unit_dir / "unowned.conf"
            unknown.write_text("keep", encoding="utf-8")
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": "",
            }
            with (
                patch.dict(MODULE.os.environ, {"XDG_RUNTIME_DIR": str(runtime_dir)}),
                patch.object(MODULE, "query_unit", return_value=properties),
                patch.object(MODULE, "run_command") as run,
            ):
                with self.assertRaises(MODULE.ProbeFailure) as caught:
                    MODULE.create_scope_preservation_guards(
                        "/usr/bin/systemctl", snapshot, "token", [], []
                    )
            self.assertEqual(
                caught.exception.code,
                "SCOPE_GUARD_UNREGISTERED_DIRECTORY_NOT_EMPTY",
            )
            run.assert_not_called()
            self.assertEqual(unknown.read_text(encoding="utf-8"), "keep")

    def test_guard_cache_registration_skips_seed_when_directory_is_loaded(self) -> None:
        from unittest.mock import patch

        unit = "app-existing-directory.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            runtime_dir = Path(temporary) / "runtime"
            runtime_dir.mkdir(mode=0o700)
            unit_dir = (
                runtime_dir / "systemd" / MODULE.SYSTEMD_RUNTIME_CONTROL_DIR / f"{unit}.d"
            )
            unit_dir.mkdir(parents=True)
            existing = unit_dir / "existing.conf"
            existing.write_text("[Scope]\nManagedOOMPreference=none\n", encoding="utf-8")
            guard_path = unit_dir / f"{MODULE.GUARD_FILE_PREFIX}token.conf"
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": str(existing),
            }
            def fake_query(_systemctl: str, _unit: str) -> dict[str, str]:
                return dict(properties, DropInPaths=f"{existing} {guard_path}")

            files: list[tuple[Path, int, int]] = []
            directories: list[tuple[Path, int, int]] = []
            with (
                patch.dict(MODULE.os.environ, {"XDG_RUNTIME_DIR": str(runtime_dir)}),
                patch.object(MODULE, "query_unit", side_effect=fake_query),
                patch.object(MODULE, "run_command") as run,
            ):
                count = MODULE.create_scope_preservation_guards(
                    "/usr/bin/systemctl", snapshot, "token", files, directories
                )
            self.assertEqual(count, 1)
            self.assertEqual(len(files), 1)
            self.assertEqual(files[0][0], guard_path)
            self.assertEqual(directories, [])
            run.assert_not_called()
            self.assertTrue(MODULE.remove_file_if_identity(guard_path, *files[0][1:]))
            self.assertTrue(existing.is_file())

    def test_transient_scope_guard_rejects_unexpected_fragment_path(self) -> None:
        from unittest.mock import patch

        unit = "app-transient-invalid.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            runtime_dir = root / "runtime"
            (runtime_dir / "systemd" / "transient").mkdir(parents=True)
            persistent_dir = root / "config" / "systemd" / "user"
            persistent_dir.mkdir(parents=True)
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "FragmentPath": str(root / "unexpected" / unit),
                "UnitFileState": "transient",
            }
            with (
                patch.object(MODULE, "SYSTEMD_DIR", persistent_dir),
                patch.dict(MODULE.os.environ, {"XDG_RUNTIME_DIR": str(runtime_dir)}),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                with self.assertRaises(MODULE.ProbeFailure) as caught:
                    MODULE.create_scope_preservation_guards(
                        "/usr/bin/systemctl", snapshot, "token", [], []
                    )
            self.assertEqual(
                caught.exception.code,
                "SCOPE_GUARD_TRANSIENT_FRAGMENT_PATH_UNEXPECTED",
            )
            self.assertEqual(list(persistent_dir.iterdir()), [])

    def test_preservation_guard_verification_requires_loaded_and_removed_state(self) -> None:
        from unittest.mock import patch

        unit = "app-desktop-plus-example.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            expected_path = str(
                systemd_dir / f"{unit}.d" / f"{MODULE.GUARD_FILE_PREFIX}token.conf"
            )
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": expected_path,
            }
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                self.assertTrue(MODULE.preservation_guards_match(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=True
                ))
                self.assertFalse(MODULE.preservation_guards_match(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=False
                ))
                properties["DropInPaths"] = ""
                self.assertTrue(MODULE.preservation_guards_match(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=False
                ))

    def test_scope_start_arguments_preserve_escaped_unit_name_and_properties(self) -> None:
        unit = r"app-scopeprobe-escaped\x2dtoken.scope"
        arguments = MODULE.scope_start_arguments(
            "/usr/bin/systemd-run",
            "/usr/bin/sleep",
            unit,
            extra_args=(
                "--slice=app.slice",
                "--property=ManagedOOMPreference=avoid",
            ),
        )
        self.assertEqual(
            arguments,
            [
                "/usr/bin/systemd-run",
                "--user",
                "--scope",
                "--quiet",
                f"--unit={unit}",
                "--slice=app.slice",
                "--property=ManagedOOMPreference=avoid",
                "/usr/bin/sleep",
                MODULE.SCOPE_SECONDS,
            ],
        )

    def test_default_app_scope_does_not_need_a_preservation_guard(self) -> None:
        from unittest.mock import patch

        snapshot = {"app-default.scope": ("active", "app-graphical.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            with patch.object(MODULE, "SYSTEMD_DIR", systemd_dir):
                count = MODULE.create_scope_preservation_guards(
                    "/usr/bin/systemctl", snapshot, "token", [], []
                )
            self.assertEqual(count, 0)
            self.assertEqual(list(systemd_dir.iterdir()), [])

    def test_scope_guard_refuses_changed_or_unsafe_live_properties(self) -> None:
        from unittest.mock import patch

        unit = "app-desktop-plus-example.scope"
        snapshot = {unit: ("active", "app.slice", "none")}
        changed = {
            "Id": unit,
            "ActiveState": "active",
            "Slice": "other.slice",
            "ManagedOOMPreference": "none",
        }
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=changed),
            ):
                with self.assertRaises(MODULE.ProbeFailure) as caught:
                    MODULE.create_scope_preservation_guards(
                        "/usr/bin/systemctl", snapshot, "token", [], []
                    )
            self.assertEqual(caught.exception.code, "EXISTING_APP_SCOPE_CHANGED_BEFORE_GUARD")
            self.assertEqual(list(systemd_dir.iterdir()), [])

        unsafe = dict(changed, Slice="../../escape.slice")
        unsafe_snapshot = {unit: ("active", "../../escape.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=unsafe),
            ):
                with self.assertRaises(MODULE.ProbeFailure) as caught:
                    MODULE.create_scope_preservation_guards(
                        "/usr/bin/systemctl", unsafe_snapshot, "token", [], []
                    )
            self.assertEqual(caught.exception.code, "SCOPE_GUARD_SLICE_VALUE_UNSAFE")
            self.assertEqual(list(systemd_dir.iterdir()), [])

    def test_guard_diagnostics_distinguish_missing_paths_and_changed_properties(self) -> None:
        from unittest.mock import patch

        unit = "app-desktop-plus-example.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            expected_path = str(
                systemd_dir / f"{unit}.d" / f"{MODULE.GUARD_FILE_PREFIX}token.conf"
            )
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": "",
            }
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=True
                )
            self.assertFalse(matches)
            self.assertEqual(reason, "EXISTING_APP_SCOPE_GUARD_DROPIN_PATH_MISSING")
            self.assertEqual(counts["existing_app_scope_guard_queries_passed_total"], 1)
            self.assertEqual(counts["existing_app_scope_guard_dropinpaths_exact_path_absent_total"], 1)
            self.assertEqual(counts["existing_app_scope_guard_dropinpaths_filename_present_total"], 0)

            properties["Slice"] = "app.slice"
            properties["DropInPaths"] = expected_path
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=True
                )
            self.assertFalse(matches)
            self.assertEqual(reason, "EXISTING_APP_SCOPE_GUARD_PROPERTIES_MISMATCH")
            self.assertEqual(counts["existing_app_scope_guard_slice_mismatch_total"], 1)
            self.assertEqual(counts["existing_app_scope_guard_dropinpaths_exact_path_present_total"], 1)

    def test_guard_diagnostics_detect_path_representation_and_query_failures(self) -> None:
        from unittest.mock import patch

        unit = "app-desktop-plus-example.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            systemd_dir.mkdir(parents=True)
            expected = systemd_dir / f"{unit}.d" / f"{MODULE.GUARD_FILE_PREFIX}token.conf"
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": str(systemd_dir / "different" / expected.name),
            }
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=True
                )
            self.assertFalse(matches)
            self.assertEqual(reason, "EXISTING_APP_SCOPE_GUARD_PATH_REPRESENTATION_MISMATCH")
            self.assertEqual(counts["existing_app_scope_guard_dropinpaths_filename_present_total"], 1)
            self.assertEqual(counts["existing_app_scope_guard_dropinpaths_exact_path_present_total"], 0)

            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", side_effect=MODULE.ProbeFailure("redacted")),
            ):
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl", snapshot, "token", should_be_loaded=True
                )
            self.assertFalse(matches)
            self.assertEqual(reason, "EXISTING_APP_SCOPE_GUARD_QUERY_FAILED")
            self.assertEqual(counts["existing_app_scope_guard_queries_failed_total"], 1)

    def test_missing_guard_diagnostics_correlate_escaped_transient_unit_and_file_identity(self) -> None:
        from unittest.mock import patch

        unit = r"app-desktop\x2dplus-example.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            systemd_dir = root / "home" / ".config" / "systemd" / "user"
            runtime_dir = root / "run" / "user" / "1000"
            guard_dir = systemd_dir / f"{unit}.d"
            guard_dir.mkdir(parents=True)
            guard_path = guard_dir / f"{MODULE.GUARD_FILE_PREFIX}token.conf"
            guard_path.write_text(
                "[Scope]\nSlice=other.slice\nManagedOOMPreference=none\n",
                encoding="utf-8",
            )
            created = guard_path.lstat()
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": "",
                "FragmentPath": str(runtime_dir / "systemd" / "transient" / unit),
                "UnitFileState": "transient",
                "NeedDaemonReload": "no",
                "Names": unit,
            }
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.dict(MODULE.os.environ, {"XDG_RUNTIME_DIR": str(runtime_dir)}),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl",
                    snapshot,
                    "token",
                    should_be_loaded=True,
                    created_files=[(guard_path, created.st_dev, created.st_ino)],
                )

        self.assertFalse(matches)
        self.assertEqual(reason, "EXISTING_APP_SCOPE_GUARD_DROPIN_PATH_MISSING")
        self.assertEqual(counts["existing_app_scope_guard_file_identity_match_total"], 1)
        self.assertEqual(counts["existing_app_scope_guard_unit_name_escaped_total"], 1)
        self.assertEqual(counts["existing_app_scope_guard_missing_unit_name_escaped_total"], 1)
        self.assertEqual(counts["existing_app_scope_guard_missing_fragment_user_transient_total"], 1)
        self.assertEqual(counts["existing_app_scope_guard_missing_unit_file_state_transient_total"], 1)
        self.assertEqual(counts["existing_app_scope_guard_missing_need_daemon_reload_no_total"], 1)
        self.assertEqual(counts["existing_app_scope_guard_missing_unit_single_name_total"], 1)

    def test_guard_file_inode_replacement_is_a_distinct_fail_closed_error(self) -> None:
        from unittest.mock import patch

        unit = "app-replacement.scope"
        snapshot = {unit: ("active", "other.slice", "none")}
        with tempfile.TemporaryDirectory() as temporary:
            systemd_dir = Path(temporary) / "systemd" / "user"
            guard_dir = systemd_dir / f"{unit}.d"
            guard_dir.mkdir(parents=True)
            guard_path = guard_dir / f"{MODULE.GUARD_FILE_PREFIX}token.conf"
            guard_path.write_text("[Scope]\nSlice=other.slice\n", encoding="utf-8")
            created = guard_path.lstat()
            properties = {
                "Id": unit,
                "ActiveState": "active",
                "Slice": "other.slice",
                "ManagedOOMPreference": "none",
                "DropInPaths": str(guard_path),
                "FragmentPath": "",
                "UnitFileState": "transient",
                "NeedDaemonReload": "no",
                "Names": unit,
            }
            with (
                patch.object(MODULE, "SYSTEMD_DIR", systemd_dir),
                patch.object(MODULE, "query_unit", return_value=properties),
            ):
                matches, counts, reason = MODULE.preservation_guards_diagnostics(
                    "/usr/bin/systemctl",
                    snapshot,
                    "token",
                    should_be_loaded=True,
                    created_files=[(guard_path, created.st_dev, created.st_ino + 1)],
                )

        self.assertFalse(matches)
        self.assertEqual(reason, "EXISTING_APP_SCOPE_GUARD_FILE_IDENTITY_MISMATCH")
        self.assertEqual(counts["existing_app_scope_guard_file_identity_mismatch_total"], 1)

    def test_guard_diagnostics_report_is_aggregate_and_redacted(self) -> None:
        from unittest.mock import patch

        diagnostics = MODULE.empty_guard_diagnostics()
        diagnostics["existing_app_scope_guard_queries_passed_total"] = 3
        diagnostics["existing_app_scope_guard_dropinpaths_exact_path_absent_total"] = 2
        diagnostics["existing_app_scope_guard_missing_unit_name_escaped_total"] = 1
        diagnostics["existing_app_scope_guard_missing_fragment_user_transient_total"] = 1
        diagnostics["existing_app_scope_guard_transient_dropin_location_total"] = 1
        diagnostics["existing_app_scope_guard_user_runtime_control_dropin_location_total"] = 2
        with tempfile.TemporaryDirectory() as temporary:
            with patch.object(MODULE, "REPORT_DIR", Path(temporary)):
                report_name = MODULE.write_sanitized_report(
                    {"preflight": "PASS", "existing_app_scope_guards_loaded": "FAIL"},
                    "EXISTING_APP_SCOPE_GUARD_DROPIN_PATH_MISSING",
                    "FAIL",
                    263,
                    guard_count=3,
                    guard_diagnostics=diagnostics,
                )
            report = (Path(temporary) / report_name).read_text(encoding="utf-8")
        self.assertIn("existing_app_scope_guard_queries_passed_total: 3", report)
        self.assertIn("existing_app_scope_guard_dropinpaths_exact_path_absent_total: 2", report)
        self.assertIn("existing_app_scope_guard_missing_unit_name_escaped_total: 1", report)
        self.assertIn("existing_app_scope_guard_missing_fragment_user_transient_total: 1", report)
        self.assertIn("existing_app_scope_guard_transient_dropin_location_total: 1", report)
        self.assertIn(
            "existing_app_scope_guard_user_runtime_control_dropin_location_total: 2",
            report,
        )
        self.assertNotIn(unit if "unit" in locals() else "app-desktop-plus", report)
        self.assertNotIn(str(temporary), report)
        self.assertNotIn("fragment", report.lower().replace("existing_app_scope_guard_missing_fragment_", ""))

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

    def test_dropin_set_parses_shell_quoted_paths_and_fails_closed(self) -> None:
        escaped_path = (
            r"/run/user/1000/systemd/transient/"
            r"app-demo\x2descaped.scope.d/50-ManagedOOMPreference.conf"
        )
        systemctl_quoted = '"' + escaped_path.replace("\\", "\\\\") + '"'
        plain_path = "/usr/lib/systemd/user/example.conf"
        self.assertEqual(
            MODULE._dropin_set(
                {"DropInPaths": f"{systemctl_quoted} {plain_path}"}
            ),
            {escaped_path, plain_path},
        )

        with self.assertRaises(MODULE.ProbeFailure) as caught:
            MODULE._dropin_set({"DropInPaths": '"unterminated'})
        self.assertEqual(caught.exception.code, "DROPIN_PATHS_PARSE_FAILED")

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

    def test_probe_oomd_payload_matches_phase06_source(self) -> None:
        phase06 = PROJECT / "src" / "06_oomd_tuning.py"
        module = ast.parse(phase06.read_text(encoding="utf-8"))
        value = next(
            node.value
            for node in module.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "SCOPE_CONTENT" for target in node.targets)
        )
        self.assertEqual(MODULE.OOMD_SCOPE_CONTENT, ast.literal_eval(value))

    def test_generic_directory_accepts_only_exact_managed_oomd_dropin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "app-.scope.d"
            directory.mkdir()
            managed = directory / MODULE.OOMD_SCOPE_FILE
            managed.write_text(MODULE.OOMD_SCOPE_CONTENT, encoding="utf-8")
            managed.chmod(0o644)

            snapshot = MODULE.inspect_generic_scope_directory(directory)
            self.assertEqual(snapshot.directory_state, "OOMD_ONLY")
            self.assertIsNotNone(snapshot.oomd_identity)

            probe_file = directory / MODULE.GENERIC_FILE
            probe_file.write_text("[Scope]\\nSlice=app-graphical.slice\\n", encoding="utf-8")
            self.assertTrue(
                MODULE.generic_scope_snapshot_matches(
                    snapshot, path=directory, allow_probe_dropin=True
                )
            )
            self.assertFalse(
                MODULE.generic_scope_snapshot_matches(snapshot, path=directory)
            )
            probe_file.unlink()
            self.assertTrue(
                MODULE.generic_scope_snapshot_matches(snapshot, path=directory)
            )
            self.assertEqual(managed.read_text(encoding="utf-8"), MODULE.OOMD_SCOPE_CONTENT)

    def test_generic_directory_rejects_unknown_entries_and_changed_oomd_content(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "app-.scope.d"
            directory.mkdir()
            managed = directory / MODULE.OOMD_SCOPE_FILE
            managed.write_text(MODULE.OOMD_SCOPE_CONTENT, encoding="utf-8")
            managed.chmod(0o644)
            (directory / "unknown.conf").write_text("external", encoding="utf-8")
            with self.assertRaises(MODULE.ProbeFailure):
                MODULE.inspect_generic_scope_directory(directory)
            (directory / "unknown.conf").unlink()
            managed.write_text("[Scope]\\nManagedOOMPreference=kill\\n", encoding="utf-8")
            with self.assertRaises(MODULE.ProbeFailure):
                MODULE.inspect_generic_scope_directory(directory)

    def test_generic_directory_snapshot_detects_replaced_managed_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = root / "app-.scope.d"
            directory.mkdir()
            managed = directory / MODULE.OOMD_SCOPE_FILE
            managed.write_text(MODULE.OOMD_SCOPE_CONTENT, encoding="utf-8")
            managed.chmod(0o644)
            snapshot = MODULE.inspect_generic_scope_directory(directory)
            replacement = directory / "replacement.conf"
            replacement.write_text(MODULE.OOMD_SCOPE_CONTENT, encoding="utf-8")
            replacement.chmod(0o644)
            replacement.replace(managed)
            self.assertFalse(
                MODULE.generic_scope_snapshot_matches(snapshot, path=directory)
            )

    def test_absent_generic_directory_stays_absent_after_probe_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "app-.scope.d"
            snapshot = MODULE.inspect_generic_scope_directory(directory)
            directory.mkdir()
            (directory / MODULE.GENERIC_FILE).write_text(
                "[Scope]\\nSlice=app-graphical.slice\\n", encoding="utf-8"
            )
            self.assertTrue(
                MODULE.generic_scope_snapshot_matches(
                    snapshot, path=directory, allow_probe_dropin=True
                )
            )
            (directory / MODULE.GENERIC_FILE).unlink()
            directory.rmdir()
            self.assertTrue(MODULE.generic_scope_snapshot_matches(snapshot, path=directory))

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
