from __future__ import annotations

import importlib.util
import io
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SRC = PROJECT / "src"

SPEC = importlib.util.spec_from_file_location("phase08_under_test", SRC / "08_app_policy.py")
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Could not load phase-08 implementation.")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def sample_catalog() -> dict[str, object]:
    return {
        "version": 1,
        "default_group": "graphical",
        "groups": {
            "graphical": {
                "slice": "app-graphical.slice",
                "oom_preference": "none",
            },
            "interactive": {
                "slice": "app-interactive.slice",
                "oom_preference": "avoid",
            },
            "session_graphical": {
                "slice": "session-graphical.slice",
                "oom_preference": "none",
            },
        },
        "applications": [
            {
                "id": "kitty",
                "name": "Kitty",
                "group": "interactive",
                "service_units": ["app-Hyprland-kitty@.service"],
                "scope_units": [],
            },
            {
                "id": "firefox",
                "name": "Firefox",
                "group": "graphical",
                "service_units": ["app-firefox@.service"],
                "scope_units": [],
            },
            {
                "id": "noctalia",
                "name": "Noctalia",
                "group": "session_graphical",
                "service_units": ["app-Hyprland-noctalia@.service"],
                "scope_units": [],
            },
            {
                "id": "kando",
                "name": "Kando",
                "group": "interactive",
                "service_units": ["app-Hyprland-kando@.service"],
                "scope_units": ["app-menu.kando.Kando-.scope"],
            },
        ],
    }


class Phase08CatalogueTests(unittest.TestCase):
    def test_repository_catalogue_loads_and_contains_expected_kando_units(self) -> None:
        catalogue = MODULE.load_catalog(PROJECT / "data" / "app-policy.toml")
        self.assertEqual(catalogue["version"], 1)
        self.assertEqual(len(catalogue["applications"]), 12)
        appmanager = next(item for item in catalogue["applications"] if item["id"] == "appmanager")
        self.assertEqual(appmanager["group"], "graphical")
        self.assertEqual(appmanager["scope_units"], [])
        kando = next(item for item in catalogue["applications"] if item["id"] == "kando")
        self.assertIn("app-Hyprland-kando@.service", kando["service_units"])
        self.assertIn("app-menu.kando.Kando-.scope", kando["scope_units"])

    def test_audited_scope_patterns_resolve_to_the_approved_application_groups(self) -> None:
        catalogue = MODULE.load_catalog(PROJECT / "data" / "app-policy.toml")
        applications = {item["id"]: item for item in catalogue["applications"]}
        expected = {
            "dolphin": ("app-org.kde.dolphin-.scope", "interactive", "app-org.kde.dolphin-validation.scope"),
            "ghostty": ("app-ghostty-surface-transient-.scope", "interactive", "app-ghostty-surface-transient-1234.scope"),
            "kando": ("app-menu.kando.Kando-.scope", "interactive", "app-menu.kando.Kando-validation.scope"),
            "kitty": ("kitty-.scope", "interactive", "kitty-validation-0.scope"),
        }
        patterns = [
            ("scope", pattern, app["group"])
            for app in catalogue["applications"]
            for pattern in app.get("scope_units", [])
        ]
        desired, unit_groups = MODULE.build_desired(catalogue)
        actual = {
            (app["id"], pattern, app["group"])
            for app in catalogue["applications"]
            for pattern in app.get("scope_units", [])
        }
        expected_rules = {(app_id, pattern, group_id) for app_id, (pattern, group_id, _sample) in expected.items()}
        self.assertEqual(actual, expected_rules)
        for app_id, (pattern, group_id, sample_unit) in expected.items():
            with self.subTest(app=app_id):
                app = applications[app_id]
                self.assertEqual(app["group"], group_id)
                self.assertIn(pattern, app["scope_units"])
                self.assertEqual(MODULE.select_matching_pattern(sample_unit, "scope", patterns), (pattern, group_id))
                self.assertEqual(unit_groups[("scope", pattern)], group_id)
                rel = f"{pattern}.d/{MODULE.DROPIN_BASENAME}"
                self.assertIn(rel, desired)
                group = catalogue["groups"][group_id]
                self.assertIn(f"Slice={group['slice']}", desired[rel])
                self.assertIn(f"ManagedOOMPreference={group['oom_preference']}", desired[rel])
        generic = f"app-.scope.d/{MODULE.DEFAULT_DROPIN_BASENAME}"
        self.assertIn(generic, desired)
        self.assertIn("Slice=app-graphical.slice", desired[generic])
        self.assertIn("ManagedOOMPreference=none", desired[generic])


    def test_valid_unit_patterns_accept_exact_template_and_prefix(self) -> None:
        self.assertTrue(MODULE.valid_unit_pattern("app-example.service", "service"))
        self.assertTrue(MODULE.valid_unit_pattern("app-example@.service", "service"))
        self.assertTrue(MODULE.valid_unit_pattern("app-menu.example-.scope", "scope"))
        self.assertTrue(MODULE.valid_unit_pattern("app-ghostty-surface-transient-.scope", "scope"))
        self.assertTrue(MODULE.valid_unit_pattern("app-com.github.AppManager-.scope", "scope"))

    def test_valid_unit_patterns_reject_wildcards_and_wrong_suffixes(self) -> None:
        self.assertFalse(MODULE.valid_unit_pattern("app-*.service", "service"))
        self.assertFalse(MODULE.valid_unit_pattern("app-example.scope", "service"))
        self.assertFalse(MODULE.valid_unit_pattern("app-.service", "service"))
        self.assertFalse(MODULE.valid_unit_pattern("app-example.service", "unknown"))

    def test_catalogue_accepts_hierarchical_dash_prefix_rules(self) -> None:
        catalogue = sample_catalog()
        catalogue["applications"] = [
            {
                "id": "desktop",
                "name": "Desktop",
                "group": "interactive",
                "service_units": ["app-kde-.service"],
                "scope_units": [],
            },
            {
                "id": "dolphin",
                "name": "Dolphin",
                "group": "graphical",
                "service_units": ["app-kde-dolphin-.service"],
                "scope_units": [],
            },
        ]
        self.assertEqual(MODULE.validate_catalog(catalogue), [])

    def test_catalogue_rejects_ambiguous_template_and_prefix_overlap(self) -> None:
        catalogue = sample_catalog()
        catalogue["applications"] = [
            {
                "id": "desktop",
                "name": "Desktop",
                "group": "interactive",
                "service_units": ["app-hypr-.service"],
                "scope_units": [],
            },
            {
                "id": "kitty",
                "name": "Kitty",
                "group": "graphical",
                "service_units": ["app-hypr-kitty@.service"],
                "scope_units": [],
            },
        ]
        errors = MODULE.validate_catalog(catalogue)
        self.assertTrue(any("Ambiguous overlapping service rules" in error for error in errors))

    def test_catalogue_rejects_duplicate_application_ids(self) -> None:
        catalogue = sample_catalog()
        catalogue["applications"].append(dict(catalogue["applications"][0]))
        errors = MODULE.validate_catalog(catalogue)
        self.assertTrue(any("Duplicate application id" in error for error in errors))

    def test_specificity_prefers_exact_then_template_then_prefix(self) -> None:
        unit = "app-hypr-kitty@work.service"
        patterns = [
            ("service", "app-hypr-.service", "graphical"),
            ("service", "app-hypr-kitty@.service", "interactive"),
            ("service", unit, "session_graphical"),
        ]
        self.assertEqual(
            MODULE.select_matching_pattern(unit, "service", patterns),
            (unit, "session_graphical"),
        )
        self.assertIsNone(MODULE.select_matching_pattern(unit, "scope", patterns))

    def test_equal_best_patterns_in_different_groups_fail_closed(self) -> None:
        unit = "app-example.service"
        patterns = [
            ("service", unit, "graphical"),
            ("service", unit, "interactive"),
        ]
        with self.assertRaises(MODULE.PolicyError):
            MODULE.select_matching_pattern(unit, "service", patterns)

    def test_build_desired_keeps_generic_rule_and_explicit_overrides(self) -> None:
        desired, unit_groups = MODULE.build_desired(sample_catalog())
        generic_service = f"app-.service.d/{MODULE.DEFAULT_DROPIN_BASENAME}"
        generic_scope = f"app-.scope.d/{MODULE.DEFAULT_DROPIN_BASENAME}"
        kitty = f"app-Hyprland-kitty@.service.d/{MODULE.DROPIN_BASENAME}"
        kando_scope = f"app-menu.kando.Kando-.scope.d/{MODULE.DROPIN_BASENAME}"
        firefox = f"app-firefox@.service.d/{MODULE.DROPIN_BASENAME}"
        self.assertIn(generic_service, desired)
        self.assertIn(generic_scope, desired)
        self.assertIn(kitty, desired)
        self.assertIn(kando_scope, desired)
        self.assertNotIn(firefox, desired)
        self.assertIn("Slice=app-graphical.slice", desired[generic_service])
        self.assertIn("Slice=app-graphical.slice", desired[generic_scope])
        self.assertIn("ManagedOOMPreference=none", desired[generic_scope])
        self.assertIn("ManagedOOMPreference=avoid", desired[kitty])
        self.assertIn("Slice=app-interactive.slice", desired[kando_scope])
        self.assertEqual(unit_groups[("scope", "app-menu.kando.Kando-.scope")], "interactive")

    def test_dropin_paths_parser_handles_shell_quoted_escaped_names_and_fails_closed(self) -> None:
        output = r'"/tmp/user/systemd/app-escaped\\x2dunit.scope.d/90-policy.conf" /tmp/user/other.conf'
        self.assertEqual(
            MODULE.parse_dropin_paths(output),
            [r"/tmp/user/systemd/app-escaped\x2dunit.scope.d/90-policy.conf", "/tmp/user/other.conf"],
        )
        with self.assertRaises(MODULE.PolicyError):
            MODULE.parse_dropin_paths('"unterminated')


    def test_identify_pending_only_flags_non_default_apps_without_units(self) -> None:
        catalogue = sample_catalog()
        catalogue["applications"].append(
            {
                "id": "pending",
                "name": "Pending",
                "group": "interactive",
                "service_units": [],
                "scope_units": [],
            }
        )
        pending = MODULE.identify_pending(catalogue)
        self.assertEqual([item["id"] for item in pending], ["pending"])

    def test_render_catalog_round_trips_through_toml(self) -> None:
        rendered = MODULE.render_catalog(sample_catalog())
        parsed = MODULE.tomllib.loads(rendered)
        expected = sample_catalog()
        expected["applications"] = sorted(expected["applications"], key=lambda item: item["id"])
        self.assertEqual(parsed, expected)

    def test_load_catalog_rejects_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "catalog.toml"
            target.write_text(MODULE.render_catalog(sample_catalog()), encoding="utf-8")
            link = root / "catalog-link.toml"
            link.symlink_to(target)
            with self.assertRaises(MODULE.PolicyError):
                MODULE.load_catalog(link)

    def test_load_catalog_rejects_invalid_toml(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.toml"
            path.write_text("version = [", encoding="utf-8")
            with self.assertRaises(MODULE.PolicyError):
                MODULE.load_catalog(path)

    def test_target_path_rejects_parent_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(MODULE.PolicyError):
                MODULE.target_path(Path(temporary), "../outside.conf")

    def test_validate_existing_state_refuses_unmanaged_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative = "app-example.service.d/90-policy.conf"
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_text("manual content\n", encoding="utf-8")
            with self.assertRaises(MODULE.PolicyError):
                MODULE.validate_existing_state(root, None, {relative: "managed content\n"}, {})

    def test_validate_existing_state_marks_removed_managed_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative = "app-example.service.d/90-policy.conf"
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_text("managed content\n", encoding="utf-8")
            manifest = {"files": {relative: {"content": "managed content\n"}}}
            before, after = MODULE.validate_existing_state(root, manifest, {}, {})
            self.assertEqual(before[relative], "managed content\n")
            self.assertIsNone(after[relative])

    def test_validate_existing_state_refuses_modified_managed_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            relative = "app-example.service.d/90-policy.conf"
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_text("external replacement\n", encoding="utf-8")
            manifest = {"files": {relative: {"content": "managed content\n"}}}
            with self.assertRaises(MODULE.PolicyError):
                MODULE.validate_existing_state(root, manifest, {}, {})

    def test_kando_legacy_cleanup_requires_exact_content(self) -> None:
        relative = MODULE.LEGACY_KANDO_SCOPE_REL
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_text(MODULE.LEGACY_KANDO_SCOPE_CONTENT, encoding="utf-8")
            before, after = MODULE.validate_existing_state(
                root, None, {}, {relative: MODULE.LEGACY_KANDO_SCOPE_CONTENT}
            )
            self.assertEqual(before[relative], MODULE.LEGACY_KANDO_SCOPE_CONTENT)
            self.assertIsNone(after[relative])

    def test_kando_legacy_cleanup_preserves_unrecognized_content(self) -> None:
        relative = MODULE.LEGACY_KANDO_SCOPE_REL
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / relative
            target.parent.mkdir(parents=True)
            target.write_text("[Scope]\nSlice=other.slice\n", encoding="utf-8")
            with self.assertRaises(MODULE.PolicyError):
                MODULE.validate_existing_state(
                    root, None, {}, {relative: MODULE.LEGACY_KANDO_SCOPE_CONTENT}
                )





class Phase08ReadOnlyLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.state = self.root / "state"
        self.systemd_dir = self.root / "systemd" / "user"
        self.systemd_dir.mkdir(parents=True)
        self.catalog = PROJECT / "data" / "app-policy.toml"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def run_command(self, arguments: list[str]) -> int:
        argv = [
            "08_app_policy.py",
            "--catalog", str(self.catalog),
            "--state-dir", str(self.state),
            *arguments,
        ]
        with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
            return MODULE.main()

    def test_sync_dry_run_does_not_create_state_or_lock_files(self) -> None:
        result = self.run_command([
            "sync", "--dry-run", "--systemd-dir", str(self.systemd_dir)
        ])
        self.assertEqual(result, 0)
        self.assertFalse(self.state.exists())
        self.assertFalse((self.state / "app-policy.lock").exists())

    def test_sync_status_does_not_create_state_or_lock_files(self) -> None:
        result = self.run_command([
            "sync", "--status", "--systemd-dir", str(self.systemd_dir)
        ])
        self.assertEqual(result, 0)
        self.assertFalse(self.state.exists())
        self.assertFalse((self.state / "app-policy.lock").exists())

    def test_catalogue_validation_does_not_create_state_or_lock_files(self) -> None:
        result = self.run_command(["validate"])
        self.assertEqual(result, 0)
        self.assertFalse(self.state.exists())
        self.assertFalse((self.state / "app-policy.lock").exists())

    def test_directory_lock_serializes_reader_and_writer_without_lock_file(self) -> None:
        fd = MODULE.acquire_catalogue_lock(self.catalog, exclusive=False)
        try:
            with self.assertRaises(MODULE.PolicyError):
                MODULE.acquire_catalogue_lock(self.catalog, exclusive=True)
        finally:
            MODULE.release_catalogue_lock(fd)
        self.assertFalse(self.state.exists())



class Phase08IdentityTransactionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        project = Path(__file__).resolve().parents[1]
        src = project / "src"
        if str(src) not in sys.path:
            sys.path.insert(0, str(src))
        spec = importlib.util.spec_from_file_location(
            "phase08_identity_integration", src / "08_app_policy.py"
        )
        cls.phase = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        sys.modules[spec.name] = cls.phase
        spec.loader.exec_module(cls.phase)

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.systemd = self.root / "systemd"
        self.systemd.mkdir()
        self.state = self.root / "state"
        self.catalog = self.root / "app-policy.toml"
        self.catalog.write_text("catalog-test\n", encoding="utf-8")
        self.data = {
            "version": 1,
            "default_group": "graphical",
            "groups": {
                "graphical": {
                    "slice": "app-graphical.slice",
                    "oom_preference": "none",
                },
                "interactive": {
                    "slice": "app-interactive.slice",
                    "oom_preference": "avoid",
                },
            },
            "applications": [
                {
                    "id": "demo",
                    "name": "Demo",
                    "group": "interactive",
                    "service_units": ["app-demo.service"],
                    "scope_units": [],
                }
            ],
        }

    def tearDown(self) -> None:
        self.temp.cleanup()

    def desired(self):
        return self.phase.build_desired(self.data)[0]

    def install(self) -> None:
        self.phase.sync_catalogue(
            self.data, self.catalog, self.systemd, self.state, "install", no_reload=True
        )

    def make_exact_legacy_state(self):
        desired = self.desired()
        for rel, content in desired.items():
            target = self.systemd / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            target.chmod(0o644)
        self.state.mkdir(mode=0o700)
        os.chmod(self.state, 0o700)
        legacy_manifest = {
            "format": 1,
            "catalog_sha256": self.phase.sha256_bytes(self.catalog.read_bytes()),
            "dropin_basename": self.phase.DROPIN_BASENAME,
            "default_group": self.data["default_group"],
            "files": {
                rel: {"sha256": self.phase.sha256_text(content), "content": content}
                for rel, content in desired.items()
            },
            "legacy_removed": {},
        }
        manifest_path = self.state / "manifest.json"
        manifest_path.write_text(self.phase.manifest_text(legacy_manifest), encoding="utf-8")
        manifest_path.chmod(0o600)
        after_files = dict(desired)
        after_files[self.phase.LEGACY_KANDO_SCOPE_REL] = None
        legacy_transaction = {
            "format": 1,
            "committed": True,
            "before_files": {key: None for key in after_files},
            "after_files": after_files,
            "previous_manifest_raw": None,
        }
        transaction_path = self.state / self.phase.TRANSACTION_NAME
        transaction_path.write_text(self.phase.transaction_text(legacy_transaction), encoding="utf-8")
        transaction_path.chmod(0o600)
        inodes = {
            rel: (self.systemd / rel).stat().st_ino
            for rel in desired
        }
        return desired, inodes

    def test_sync_parser_exposes_explicit_legacy_migration_mode(self) -> None:
        args = self.phase.build_parser().parse_args(["sync", "--migrate-legacy"])
        self.assertTrue(args.migrate_legacy)
        self.assertFalse(args.install)
        self.assertFalse(args.rollback)
        self.assertFalse(args.dry_run)
        self.assertFalse(args.status)

    def test_new_install_and_manifest_are_managed_by_identity_v3(self) -> None:
        self.install()
        manifest = self.phase.load_manifest(self.state / "manifest.json")
        self.assertEqual(manifest["transaction_kind"], "identity-mutation-v3")
        transaction = self.phase._identity_transaction(self.systemd, self.state)
        journal = transaction.status()
        self.assertEqual(journal["kind"], "identity-mutation-v3")
        self.assertEqual(journal["state"], "committed")
        self.assertIn(str((self.state / "manifest.json").absolute()), {
            item["path"] for item in journal["operations"]
        })
        for rel in self.desired():
            self.assertTrue((self.systemd / rel).is_file())

    def test_status_detects_replaced_manifest_inode_even_with_same_bytes(self) -> None:
        self.install()
        manifest_path = self.state / "manifest.json"
        replacement = self.state / "manifest-replacement"
        replacement.write_bytes(manifest_path.read_bytes())
        replacement.chmod(0o600)
        os.replace(replacement, manifest_path)
        with self.assertRaises(self.phase.PolicyError):
            self.phase.sync_catalogue(
                self.data,
                self.catalog,
                self.systemd,
                self.state,
                "status",
                no_reload=True,
            )

    def test_second_sync_updates_and_rollback_restores_previous_policy(self) -> None:
        self.install()
        rel = "app-demo.service.d/90-cachyos-app-policy.conf"
        target = self.systemd / rel
        before = target.read_text(encoding="utf-8")
        self.data["groups"]["interactive"]["slice"] = "app-interactive-next.slice"
        self.install()
        after = target.read_text(encoding="utf-8")
        self.assertIn("app-interactive-next.slice", after)
        self.assertNotEqual(after, before)
        self.phase.run_rollback(self.systemd, self.state, no_reload=True)
        self.assertEqual(target.read_text(encoding="utf-8"), before)
        manifest = self.phase.load_manifest(self.state / "manifest.json")
        self.assertEqual(manifest["files"][rel]["content"], before)
        journal = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertEqual(journal["state"], "committed")
        self.assertTrue(journal["operations"])
        self.assertTrue(all(item["operation"] == "KEEP" for item in journal["operations"]))
        # A subsequent sync must still recognize the restored files as managed.
        self.install()
        refreshed = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertEqual(refreshed["state"], "committed")

    def test_interrupted_rollback_recovers_the_persisted_keep_anchor(self) -> None:
        self.install()
        rel = "app-demo.service.d/90-cachyos-app-policy.conf"
        target = self.systemd / rel
        original_content = target.read_text(encoding="utf-8")
        self.data["groups"]["interactive"]["slice"] = "app-interactive-next.slice"
        self.install()

        transaction_class = self.phase.IdentityMutationTransaction
        original_write = transaction_class._write_journal

        def interrupt_before_anchor_promotion(transaction, journal):
            operations = journal.get("operations", [])
            if (
                journal.get("state") == "committed"
                and journal.get("previous_generation") is None
                and operations
                and all(item.get("operation") == "KEEP" for item in operations)
            ):
                raise KeyboardInterrupt("simulated interruption before KEEP journal promotion")
            return original_write(transaction, journal)

        with patch.object(
            transaction_class, "_write_journal", new=interrupt_before_anchor_promotion
        ):
            with self.assertRaises(KeyboardInterrupt):
                self.phase.run_rollback(self.systemd, self.state, no_reload=True)

        pending = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertEqual(pending["state"], "rollback_failed")
        self.assertIsNotNone(pending["previous_generation"])
        self.assertEqual(target.read_text(encoding="utf-8"), original_content)

        self.assertEqual(
            self.phase.run_rollback(self.systemd, self.state, no_reload=True),
            0,
        )
        recovered = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertEqual(recovered["state"], "committed")
        self.assertIsNone(recovered["previous_generation"])
        self.assertTrue(recovered["operations"])
        self.assertTrue(all(item["operation"] == "KEEP" for item in recovered["operations"]))
        self.assertEqual(target.read_text(encoding="utf-8"), original_content)

    def test_explicit_legacy_migration_creates_identity_v3_and_is_reversible(self) -> None:
        desired, inode_snapshot = self.make_exact_legacy_state()
        with patch.object(self.phase, "_confirm_legacy_migration"):
            result = self.phase.sync_catalogue(
                self.data,
                self.catalog,
                self.systemd,
                self.state,
                "migrate-legacy",
                no_reload=True,
            )
        self.assertEqual(result, 0)
        manifest = self.phase.load_manifest(self.state / "manifest.json")
        self.assertEqual(manifest["transaction_kind"], self.phase.IDENTITY_TRANSACTION_KIND)
        self.assertFalse((self.state / self.phase.TRANSACTION_NAME).exists())
        journal = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertEqual(journal["state"], "committed")
        self.assertEqual(
            {rel: (self.systemd / rel).stat().st_ino for rel in desired},
            inode_snapshot,
        )
        self.phase.sync_catalogue(
            self.data, self.catalog, self.systemd, self.state, "status", no_reload=True
        )
        self.phase.sync_catalogue(
            self.data, self.catalog, self.systemd, self.state, "dry-run", no_reload=True
        )

        self.assertEqual(
            self.phase.run_rollback(self.systemd, self.state, no_reload=True),
            0,
        )
        restored_manifest = self.phase.load_manifest(self.state / "manifest.json")
        self.assertNotIn("transaction_kind", restored_manifest)
        self.assertTrue((self.state / self.phase.TRANSACTION_NAME).is_file())
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())
        self.assertEqual(
            {rel: (self.systemd / rel).stat().st_ino for rel in desired},
            inode_snapshot,
        )

    def test_legacy_migration_failure_reports_only_a_sanitized_reason_code(self) -> None:
        desired, inodes = self.make_exact_legacy_state()
        private_marker = "/private-host/path-that-must-not-be-printed"
        failure = self.phase.ConflictError(
            f"Target identity differs from expected_before: {private_marker}"
        )
        with patch.object(self.phase, "_confirm_legacy_migration"), patch.object(
            self.phase.IdentityMutationTransaction, "apply", side_effect=failure
        ):
            with self.assertRaises(self.phase.PolicyError) as caught:
                self.phase.sync_catalogue(
                    self.data, self.catalog, self.systemd, self.state,
                    "migrate-legacy", no_reload=True,
                )
        self.assertIn("IDENTITY_TARGET_CHANGED", str(caught.exception))
        self.assertNotIn(private_marker, str(caught.exception))
        self.assertTrue((self.state / self.phase.TRANSACTION_NAME).is_file())
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())
        self.assertEqual(
            {rel: (self.systemd / rel).stat().st_ino for rel in desired}, inodes
        )

    def test_legacy_migration_refuses_catalogue_or_dropin_drift_before_confirmation(self) -> None:
        desired, _ = self.make_exact_legacy_state()
        target = self.systemd / next(iter(desired))
        target.write_text("external drift\n", encoding="utf-8")
        target.chmod(0o644)
        with patch.object(self.phase, "_confirm_legacy_migration") as confirm:
            with self.assertRaises(self.phase.PolicyError):
                self.phase.sync_catalogue(
                    self.data,
                    self.catalog,
                    self.systemd,
                    self.state,
                    "migrate-legacy",
                    no_reload=True,
                )
            confirm.assert_not_called()
        self.assertTrue((self.state / self.phase.TRANSACTION_NAME).is_file())
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())
        self.assertEqual(target.read_text(encoding="utf-8"), "external drift\n")

    def test_legacy_migration_refuses_catalogue_drift_before_confirmation(self) -> None:
        self.make_exact_legacy_state()
        self.catalog.write_text("catalog changed outside the legacy transaction\n", encoding="utf-8")
        with patch.object(self.phase, "_confirm_legacy_migration") as confirm:
            with self.assertRaises(self.phase.PolicyError):
                self.phase.sync_catalogue(
                    self.data,
                    self.catalog,
                    self.systemd,
                    self.state,
                    "migrate-legacy",
                    no_reload=True,
                )
            confirm.assert_not_called()
        self.assertTrue((self.state / self.phase.TRANSACTION_NAME).is_file())
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())
        self.assertEqual(
            (self.state / self.phase.TRANSACTION_NAME).read_text(encoding="utf-8").count("committed"),
            1,
        )

    def test_legacy_migration_refuses_private_files_without_exact_metadata(self) -> None:
        self.make_exact_legacy_state()
        (self.state / self.phase.TRANSACTION_NAME).chmod(0o644)
        with patch.object(self.phase, "_confirm_legacy_migration") as confirm:
            with self.assertRaises(self.phase.PolicyError):
                self.phase.sync_catalogue(
                    self.data,
                    self.catalog,
                    self.systemd,
                    self.state,
                    "migrate-legacy",
                    no_reload=True,
                )
            confirm.assert_not_called()
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())
        self.assertTrue((self.state / self.phase.TRANSACTION_NAME).exists())

    def test_migration_confirmation_requires_tty_and_exact_phrase(self) -> None:
        class TerminalInput(io.StringIO):
            def isatty(self):
                return True

        class TerminalOutput(io.StringIO):
            def isatty(self):
                return True

        with (
            patch.object(sys, "stdin", io.StringIO(self.phase.LEGACY_MIGRATION_CONFIRMATION + "\n")),
            patch.object(sys, "stdout", io.StringIO()),
        ):
            with self.assertRaises(self.phase.PolicyError):
                self.phase._confirm_legacy_migration()
        with (
            patch.object(sys, "stdin", TerminalInput("no\n")),
            patch.object(sys, "stdout", TerminalOutput()),
        ):
            with self.assertRaises(self.phase.PolicyError):
                self.phase._confirm_legacy_migration()
        with (
            patch.object(sys, "stdin", TerminalInput(self.phase.LEGACY_MIGRATION_CONFIRMATION + "\n")),
            patch.object(sys, "stdout", TerminalOutput()),
        ):
            self.phase._confirm_legacy_migration()

    def test_identity_status_rejects_replaced_legacy_journal_backup(self) -> None:
        self.make_exact_legacy_state()
        with patch.object(self.phase, "_confirm_legacy_migration"):
            self.phase.sync_catalogue(
                self.data,
                self.catalog,
                self.systemd,
                self.state,
                "migrate-legacy",
                no_reload=True,
            )
        journal = self.phase._identity_transaction(self.systemd, self.state).status()
        operation = next(
            item for item in journal["operations"]
            if item["path"] == str((self.state / self.phase.TRANSACTION_NAME).absolute())
        )
        backup = self.state / operation["backup_name"]
        replacement = self.state / "backup-replacement"
        replacement.write_bytes(backup.read_bytes())
        replacement.chmod(0o600)
        os.replace(replacement, backup)
        with self.assertRaises(self.phase.PolicyError):
            self.phase.sync_catalogue(
                self.data,
                self.catalog,
                self.systemd,
                self.state,
                "status",
                no_reload=True,
            )

    def test_legacy_exact_state_is_noop_and_is_not_converted(self) -> None:
        desired = self.desired()
        for rel, content in desired.items():
            target = self.systemd / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            target.chmod(0o644)
        self.state.mkdir(mode=0o700)
        os.chmod(self.state, 0o700)
        legacy_manifest = {
            "format": 1,
            "catalog_sha256": self.phase.sha256_bytes(self.catalog.read_bytes()),
            "dropin_basename": self.phase.DROPIN_BASENAME,
            "default_group": self.data["default_group"],
            "files": {
                rel: {"sha256": self.phase.sha256_text(content), "content": content}
                for rel, content in desired.items()
            },
            "legacy_removed": {},
        }
        (self.state / "manifest.json").write_text(
            self.phase.manifest_text(legacy_manifest), encoding="utf-8"
        )
        after_files = dict(desired)
        after_files[self.phase.LEGACY_KANDO_SCOPE_REL] = None
        legacy_transaction = {
            "format": 1,
            "committed": True,
            "before_files": {key: None for key in after_files},
            "after_files": after_files,
            "previous_manifest_raw": None,
        }
        (self.state / self.phase.TRANSACTION_NAME).write_text(
            self.phase.transaction_text(legacy_transaction), encoding="utf-8"
        )
        inode_snapshot = {
            rel: (self.systemd / rel).stat().st_ino for rel in desired
        }
        self.install()
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())
        self.assertNotIn(
            "transaction_kind",
            self.phase.load_manifest(self.state / "manifest.json"),
        )
        self.assertEqual(
            {rel: (self.systemd / rel).stat().st_ino for rel in desired},
            inode_snapshot,
        )
        with self.assertRaises(self.phase.PolicyError):
            self.phase.run_rollback(self.systemd, self.state, no_reload=True)

    def test_legacy_drift_is_refused_without_rewrite(self) -> None:
        desired = self.desired()
        for rel, content in desired.items():
            target = self.systemd / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            target.chmod(0o644)
        self.state.mkdir(mode=0o700)
        os.chmod(self.state, 0o700)
        legacy_manifest = {
            "format": 1,
            "catalog_sha256": self.phase.sha256_bytes(self.catalog.read_bytes()),
            "dropin_basename": self.phase.DROPIN_BASENAME,
            "default_group": self.data["default_group"],
            "files": {
                rel: {"sha256": self.phase.sha256_text(content), "content": content}
                for rel, content in desired.items()
            },
            "legacy_removed": {},
        }
        (self.state / "manifest.json").write_text(
            self.phase.manifest_text(legacy_manifest), encoding="utf-8"
        )
        after_files = dict(desired)
        after_files[self.phase.LEGACY_KANDO_SCOPE_REL] = None
        legacy_transaction = {
            "format": 1, "committed": True,
            "before_files": {key: None for key in after_files},
            "after_files": after_files, "previous_manifest_raw": None,
        }
        (self.state / self.phase.TRANSACTION_NAME).write_text(
            self.phase.transaction_text(legacy_transaction), encoding="utf-8"
        )
        target = self.systemd / next(iter(desired))
        target.write_text("external change\n", encoding="utf-8")
        with self.assertRaises(self.phase.PolicyError):
            self.install()
        self.assertEqual(target.read_text(encoding="utf-8"), "external change\n")
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())

    def test_unmanaged_existing_dropin_is_never_adopted(self) -> None:
        desired = self.desired()
        rel = next(iter(desired))
        target = self.systemd / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(desired[rel], encoding="utf-8")
        target.chmod(0o644)
        with self.assertRaises(self.phase.PolicyError):
            self.install()
        self.assertEqual(target.read_text(encoding="utf-8"), desired[rel])
        self.assertFalse((self.state / self.phase.IDENTITY_TRANSACTION_NAME).exists())

    def test_exact_kando_legacy_override_is_removed_in_same_transaction(self) -> None:
        self.data["applications"].append({
            "id": "kando",
            "name": "Kando",
            "group": "interactive",
            "service_units": [],
            "scope_units": ["app-menu.kando.Kando-.scope"],
        })
        legacy = self.systemd / self.phase.LEGACY_KANDO_SCOPE_REL
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_text(self.phase.LEGACY_KANDO_SCOPE_CONTENT, encoding="utf-8")
        legacy.chmod(0o644)
        self.install()
        self.assertFalse(legacy.exists())
        manifest = self.phase.load_manifest(self.state / "manifest.json")
        record = manifest["legacy_removed"][self.phase.LEGACY_KANDO_SCOPE_REL]
        self.assertEqual(record["content"], self.phase.LEGACY_KANDO_SCOPE_CONTENT)
        new_kando = self.systemd / "app-menu.kando.Kando-.scope.d" / "90-cachyos-app-policy.conf"
        self.assertTrue(new_kando.is_file())

    def test_dry_run_without_state_does_not_create_private_state(self) -> None:
        self.phase.sync_catalogue(
            self.data, self.catalog, self.systemd, self.state, "dry-run", no_reload=True
        )
        self.assertFalse(self.state.exists())



    def test_rollback_of_keep_only_generation_preserves_identity_journal(self) -> None:
        self.install()
        before = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertTrue(before["operations"])
        self.assertTrue(all(item["operation"] == "CREATE" for item in before["operations"]))
        self.install()
        keep_journal = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertTrue(all(item["operation"] == "KEEP" for item in keep_journal["operations"]))
        self.phase.run_rollback(self.systemd, self.state, no_reload=True)
        after = self.phase._identity_transaction(self.systemd, self.state).status()
        self.assertIsNotNone(after)
        self.assertTrue(all(item["operation"] == "KEEP" for item in after["operations"]))
        self.assertTrue((self.state / "manifest.json").exists())

if __name__ == "__main__":
    unittest.main()
