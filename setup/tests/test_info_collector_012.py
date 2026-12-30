from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/012_auditar_scopes_transitorios_readonly.py"
SPEC = importlib.util.spec_from_file_location("transient_scope_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load transient-scope collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class TransientScopeCollectorTests(unittest.TestCase):
    def test_matches_only_allowlisted_dynamic_scope_names(self) -> None:
        examples = {
            "app-org.kde.dolphin-25454.scope": "dolphin",
            "app-ghostty-surface-transient-329161.scope": "ghostty",
            "kitty-328100-0.scope": "kitty",
            "app-com.vivaldi.Vivaldi-9812.scope": "vivaldi",
            "app-org.chromium.Chromium-1234.scope": "chromium",
            "app-com.google.Chrome-1234.scope": "chromium",
            "app-org.mozilla.firefox-1234.scope": "firefox",
            "app-menu.kando.Kando-3827.scope": "kando",
            "app-com.github.AppManager-12345.scope": "appmanager",
            "app-com.github.AppManager-a1b2c3.scope": "appmanager",
        }
        for unit, family in examples.items():
            with self.subTest(unit_class=family):
                self.assertEqual(MODULE.identify_family(unit, "scope"), family)

    def test_recognizes_generic_app_scope_family_without_persisting_identifiers(self) -> None:
        examples = (
            "app-unlisted-launcher-123.scope",
            "app-desktop\\x2dplus-281129.scope",
            "app-org.kde.dolphin-x.scope",
            "app-com.github.AppManagerX-12345.scope",
        )
        for unit in examples:
            with self.subTest(unit_class="generic_scope"):
                self.assertEqual(MODULE.identify_family(unit, "scope"), "generic_scope")

    def test_rejects_invalid_or_near_match_scope_names(self) -> None:
        for unit in (
            "init.scope",
            "tmux-spawn-26cf04ff-55a2-4553-aa7b-4a8e315a8ce9.scope",
            "app-org.kde.dolphin-123.scope.extra",
            "app-com.github.AppManager-.scope",
        ):
            with self.subTest(unit=unit):
                self.assertIsNone(MODULE.identify_family(unit, "scope"))


    def test_matches_known_launcher_service_templates_only(self) -> None:
        self.assertEqual(MODULE.identify_family("app-Hyprland-kitty@abc.service", "service"), "kitty")
        self.assertEqual(MODULE.identify_family("app-Hyprland-vivaldi-stable@abc.service", "service"), "vivaldi")
        self.assertEqual(MODULE.identify_family("app-Hyprland-firefox@abc.service", "service"), "firefox")
        self.assertEqual(MODULE.identify_family("app-Hyprland-firefox-stable@abc.service", "service"), "firefox")
        self.assertIsNone(MODULE.identify_family("random-background.service", "service"))

    def test_chromium_and_firefox_scope_variants_receive_fixed_codes(self) -> None:
        examples = {
            "app-org.chromium.Chromium-1234.scope": "ORG_CHROMIUM_CAPITALIZED",
            "app-org.chromium.chromium-1234.scope": "ORG_CHROMIUM_LOWERCASE",
            "app-com.google.Chrome-1234.scope": "GOOGLE_CHROME_APP_ID",
            "app-chromium-1234.scope": "SHORT_CHROMIUM_NAME",
            "app-org.mozilla.firefox-1234.scope": "ORG_MOZILLA_FIREFOX",
            "app-firefox-1234.scope": "SHORT_FIREFOX_NAME",
        }
        for unit, code in examples.items():
            with self.subTest(code=code):
                family = "firefox" if "firefox" in unit else "chromium"
                self.assertEqual(MODULE.identify_family(unit, "scope"), family)
                self.assertEqual(MODULE.variant_code(unit, "scope", family), code)

    def test_firefox_service_variants_are_distinguished(self) -> None:
        examples = {
            "app-Hyprland-firefox@session.service": "FIREFOX_SERVICE",
            "app-Hyprland-firefox-stable@session.service": "FIREFOX_STABLE_SERVICE",
        }
        for unit, code in examples.items():
            self.assertEqual(MODULE.identify_family(unit, "service"), "firefox")
            self.assertEqual(MODULE.variant_code(unit, "service", "firefox"), code)

    def test_variant_classifier_uses_fixed_fallback_codes(self) -> None:
        self.assertEqual(
            MODULE.variant_code("app-chromium-1234.scope.extra", "scope", "chromium"),
            "UNCLASSIFIED",
        )
        self.assertEqual(
            MODULE.variant_code("kitty-1234-0.scope", "scope", "kitty"),
            "SINGLE_PATTERN",
        )

    def test_unit_listing_discards_descriptions_and_keeps_only_first_column(self) -> None:
        output = (
            "app-org.kde.dolphin-123.scope loaded active running private description /home/private\n"
            "kitty-111-0.scope loaded active running private child process: 222 launched by: 111\n"
            "not-a-scope.service loaded active running private\n"
        )
        units = MODULE.parse_unit_listing(output, ".scope")
        self.assertEqual(
            units,
            ["app-org.kde.dolphin-123.scope", "kitty-111-0.scope"],
        )
        self.assertNotIn("private", str(units))
        self.assertNotIn("/home", str(units))

    def test_slice_and_oom_values_are_mapped_to_fixed_buckets(self) -> None:
        self.assertEqual(MODULE.slice_code("app.slice"), "APP")
        self.assertEqual(MODULE.slice_code("app-interactive.slice"), "APP_INTERACTIVE")
        self.assertEqual(MODULE.slice_code("/user.slice/user-1000.slice/app.slice"), "OTHER")
        self.assertEqual(MODULE.oom_code("avoid"), "AVOID")
        self.assertEqual(MODULE.oom_code("none"), "NONE")
        self.assertEqual(MODULE.oom_code("private-value"), "OTHER")

    def test_systemctl_commands_are_read_only_and_unit_arguments_are_separated(self) -> None:
        listing = MODULE.list_command("scope")
        self.assertEqual(listing[:4], ["systemctl", "--user", "--no-pager", "list-units"])
        self.assertIn("--all", listing)
        self.assertIn("--type=scope", listing)
        showing = MODULE.show_command("kitty-111-0.scope")
        self.assertIn("show", showing)
        self.assertIn("--", showing)
        self.assertEqual(showing[-1], "kitty-111-0.scope")
        for forbidden in ("start", "stop", "restart", "daemon-reload", "set-property"):
            self.assertNotIn(forbidden, listing + showing)
        with self.assertRaises(ValueError):
            MODULE.show_command("bad\nunit.scope")

    def test_parse_properties_rejects_missing_and_duplicate_allowlisted_fields(self) -> None:
        valid = (
            "Id=kitty-111-0.scope\n"
            "LoadState=loaded\n"
            "ActiveState=active\n"
            "Slice=app-interactive.slice\n"
            "ManagedOOMPreference=none\n"
        )
        self.assertIsNotNone(MODULE.parse_properties(valid))
        self.assertIsNone(MODULE.parse_properties(valid + "ActiveState=inactive\n"))
        self.assertIsNone(MODULE.parse_properties("Id=kitty-111-0.scope\n"))

    def test_catalogue_expectation_uses_production_pattern_matcher(self) -> None:
        state, module, catalogue, patterns = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        cases = {
            "app-menu.kando.Kando-validation.scope": ("EXPLICIT", "APP_INTERACTIVE", "AVOID"),
            "app-org.kde.dolphin-validation.scope": ("EXPLICIT", "APP_INTERACTIVE", "AVOID"),
            "app-ghostty-surface-transient-1234.scope": ("EXPLICIT", "APP_INTERACTIVE", "AVOID"),
            "kitty-validation-0.scope": ("EXPLICIT", "APP_INTERACTIVE", "AVOID"),
            "app-com.vivaldi.Vivaldi-validation.scope": ("DEFAULT_SCOPE", "APP_GRAPHICAL", "NONE"),
            "app-org.chromium.Chromium-validation.scope": ("DEFAULT_SCOPE", "APP_GRAPHICAL", "NONE"),
            "app-com.github.AppManager-validation.scope": ("DEFAULT_SCOPE", "APP_GRAPHICAL", "NONE"),
            "app-unlisted-launcher-123.scope": ("DEFAULT_SCOPE", "APP_GRAPHICAL", "NONE"),
        }
        for unit, expected in cases.items():
            with self.subTest(unit=unit):
                self.assertEqual(MODULE.catalogue_expectation(unit, "scope", module, catalogue, patterns), expected)


    def test_default_app_service_uses_catalogue_default_group(self) -> None:
        state, module, catalogue, patterns = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        self.assertEqual(
            MODULE.catalogue_expectation(
                "app-Hyprland-firefox@session.service",
                "service",
                module,
                catalogue,
                patterns,
            ),
            ("DEFAULT_SERVICE", "APP_GRAPHICAL", "NONE"),
        )
        self.assertEqual(
            MODULE.catalogue_expectation("app-unlisted-launcher-123.scope", "scope", module, catalogue, patterns),
            ("DEFAULT_SCOPE", "APP_GRAPHICAL", "NONE"),
        )

    def test_registered_kando_scope_can_be_verified_aligned(self) -> None:
        output = (
            "Id=app-menu.kando.Kando-3827.scope\n"
            "LoadState=loaded\n"
            "ActiveState=active\n"
            "Slice=app-interactive.slice\n"
            "ManagedOOMPreference=avoid\n"
        )
        state, module, catalogue, patterns = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        with patch.object(MODULE, "run_command", return_value=MODULE.CommandResult(0, output)):
            observed = MODULE.observe_unit(
                "app-menu.kando.Kando-3827.scope",
                "scope",
                "kando",
                env={},
                module=module,
                catalogue=catalogue,
                patterns=patterns,
            )
        self.assertEqual(observed.query_state, "PASS")
        self.assertEqual(observed.slice_code, "APP_INTERACTIVE")
        self.assertEqual(observed.oom_code, "AVOID")
        self.assertEqual(observed.catalogue_code, "EXPLICIT")
        self.assertEqual(observed.alignment_code, "ALIGNED")

    def test_registered_appmanager_daemon_scope_can_be_verified_aligned(self) -> None:
        unit = "app-com.github.AppManager-12345.scope"
        output = (
            f"Id={unit}\n"
            "LoadState=loaded\n"
            "ActiveState=active\n"
            "Slice=app-graphical.slice\n"
            "ManagedOOMPreference=none\n"
        )
        state, module, catalogue, patterns = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        self.assertEqual(MODULE.identify_family(unit, "scope"), "appmanager")
        with patch.object(MODULE, "run_command", return_value=MODULE.CommandResult(0, output)):
            observed = MODULE.observe_unit(
                unit,
                "scope",
                "appmanager",
                env={},
                module=module,
                catalogue=catalogue,
                patterns=patterns,
            )
        self.assertEqual(observed.query_state, "PASS")
        self.assertEqual(observed.catalogue_code, "DEFAULT_SCOPE")
        self.assertEqual(observed.slice_code, "APP_GRAPHICAL")
        self.assertEqual(observed.oom_code, "NONE")
        self.assertEqual(observed.alignment_code, "ALIGNED")
        self.assertNotIn("12345", str(observed))

    def test_observation_redacts_dynamic_unit_id_and_compares_policy(self) -> None:
        output = (
            "Id=kitty-123456-0.scope\n"
            "LoadState=loaded\n"
            "ActiveState=active\n"
            "Slice=app.slice\n"
            "ManagedOOMPreference=none\n"
        )
        result = MODULE.CommandResult(0, output)
        state, module, catalogue, patterns = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        with patch.object(MODULE, "run_command", return_value=result):
            observed = MODULE.observe_unit(
                "app-menu.kando.Kando-987654.scope",
                "scope",
                "kando",
                env={},
                module=module,
                catalogue=catalogue,
                patterns=patterns,
            )
        self.assertEqual(observed.query_state, "IDENTITY_MISMATCH")
        self.assertNotIn("987654", str(observed))

    def test_render_report_contains_only_aggregates_and_fixed_values(self) -> None:
        records = [
            MODULE.UnitObservation(
                family="dolphin",
                query_state="PASS",
                load_state="LOADED",
                active_state="ACTIVE",
                slice_code="APP",
                oom_code="NONE",
                catalogue_code="UNDECLARED",
                alignment_code="UNDECLARED",
            )
        ]
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            environment="READY",
            catalogue_state="PASS",
            scope_state="PASS",
            scope_observations=records,
            unclassified_scopes=3,
            service_state="PASS",
            service_observations=[],
        )
        self.assertIn("scope_dolphin_count: 1", report)
        self.assertIn("scope_dolphin_slice_distribution: APP=1", report)
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        for private_value in ("25454", "kitty-123456", "app-org.kde.dolphin-", "/home/", "ControlGroup"):
            self.assertNotIn(private_value, report)

    def test_report_contains_only_fixed_variant_distributions(self) -> None:
        scope_observations = [
            MODULE.UnitObservation(
                family="chromium", query_state="PASS", variant_code=code
            )
            for code in (
                "ORG_CHROMIUM_CAPITALIZED",
                "ORG_CHROMIUM_LOWERCASE",
                "GOOGLE_CHROME_APP_ID",
                "SHORT_CHROMIUM_NAME",
            )
        ] + [
            MODULE.UnitObservation(
                family="firefox", query_state="PASS", variant_code=code
            )
            for code in ("ORG_MOZILLA_FIREFOX", "SHORT_FIREFOX_NAME")
        ]
        service_observations = [
            MODULE.UnitObservation(
                family="firefox", query_state="PASS", variant_code=code
            )
            for code in ("FIREFOX_SERVICE", "FIREFOX_STABLE_SERVICE")
        ]
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            environment="READY",
            catalogue_state="PASS",
            scope_state="PASS",
            scope_observations=scope_observations,
            unclassified_scopes=0,
            service_state="PASS",
            service_observations=service_observations,
        )
        self.assertIn(
            "scope_chromium_variant_distribution: "
            "ORG_CHROMIUM_CAPITALIZED=1,ORG_CHROMIUM_LOWERCASE=1,"
            "GOOGLE_CHROME_APP_ID=1,SHORT_CHROMIUM_NAME=1,UNCLASSIFIED=0",
            report,
        )
        self.assertIn(
            "scope_firefox_variant_distribution: "
            "ORG_MOZILLA_FIREFOX=1,SHORT_FIREFOX_NAME=1,UNCLASSIFIED=0",
            report,
        )
        self.assertIn(
            "service_firefox_variant_distribution: "
            "FIREFOX_SERVICE=1,FIREFOX_STABLE_SERVICE=1,UNCLASSIFIED=0",
            report,
        )
        self.assertIn("unit_variant_codes_written: FIXED_ALLOWLIST_ENUMS_ONLY", report)
        for private_value in (
            "1234", "app-org.chromium", "app-com.google.Chrome",
            "app-org.mozilla.firefox", "app-Hyprland-firefox", "ControlGroup",
        ):
            self.assertNotIn(private_value, report)

    def test_global_result_fails_when_collection_could_not_query_the_manager(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            environment="INCOMPLETE",
            catalogue_state="PASS",
            scope_state="NOT_RUN",
            scope_observations=[],
            unclassified_scopes=0,
            service_state="NOT_RUN",
            service_observations=[],
        )
        self.assertIn("RESULTADO_GLOBAL: FAIL", report)
        self.assertNotIn("DBUS_SESSION_BUS_ADDRESS", report)

    def test_report_file_is_private_and_unique(self) -> None:
        with TemporaryDirectory() as temporary:
            report_dir = Path(temporary) / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o755)
            report_dir.chmod(0o755)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                path = MODULE.write_report("sanitized\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "sanitized\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_user_manager_can_use_default_bus_when_environment_variable_is_absent(self) -> None:
        with patch.dict(os.environ, {"XDG_RUNTIME_DIR": "/run/user/1234"}, clear=True):
            env = MODULE.minimal_environment(Path("/home/private"))
        self.assertNotIn("DBUS_SESSION_BUS_ADDRESS", env)
        self.assertEqual(MODULE.environment_state(env), "READY")

    def test_environment_requires_user_session_bus_but_never_reports_values(self) -> None:
        with patch.dict(
            os.environ,
            {
                "XDG_RUNTIME_DIR": "/run/user/1234",
                "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1234/bus",
            },
            clear=True,
        ):
            env = MODULE.minimal_environment(Path("/home/private"))
        self.assertEqual(MODULE.environment_state(env), "READY")
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            environment="READY",
            catalogue_state="PASS",
            scope_state="PASS",
            scope_observations=[],
            unclassified_scopes=0,
            service_state="PASS",
            service_observations=[],
        )
        self.assertNotIn("1234", report)
        self.assertNotIn("/home/private", report)


if __name__ == "__main__":
    unittest.main()
