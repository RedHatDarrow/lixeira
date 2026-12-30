from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools" / "info" / "014_preflight_catalogo_scopes_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase09_scope_catalogue_preflight", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-09 scope catalogue preflight collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase09ScopeCataloguePreflightTests(unittest.TestCase):
    def test_command_builder_allows_only_status_and_dry_run(self) -> None:
        for mode, flag in (("status", "--status"), ("dry-run", "--dry-run")):
            argv = MODULE.phase_command_argv(mode)
            self.assertIn(flag, argv)
            self.assertIn("sync", argv)
            self.assertNotIn("--install", argv)
            self.assertNotIn("--rollback", argv)
            self.assertNotIn("--migrate-legacy", argv)
        for mode in ("install", "rollback", "migrate-legacy", "recover"):
            with self.subTest(mode=mode):
                with self.assertRaises(ValueError):
                    MODULE.phase_command_argv(mode)

    def test_minimal_environment_does_not_inherit_graphical_or_bus_values(self) -> None:
        env = MODULE.minimal_environment(Path("/home/synthetic"))
        self.assertEqual(
            set(env),
            {
                "PATH", "HOME", "LANG", "LC_ALL", "PYTHONPATH",
                "PYTHONDONTWRITEBYTECODE", "SYSTEMD_PAGER", "SYSTEMD_COLORS",
            },
        )
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR"):
            self.assertNotIn(key, env)

    def test_command_classification_uses_static_states(self) -> None:
        self.assertEqual(MODULE.command_state(MODULE.CommandResult(0)), "PASS")
        self.assertEqual(MODULE.command_state(MODULE.CommandResult(1, "private")), "FAIL")
        self.assertEqual(
            MODULE.command_state(MODULE.CommandResult(None, timed_out=True)),
            "TIMEOUT",
        )
        self.assertEqual(
            MODULE.command_state(MODULE.CommandResult(None, spawn_error=True)),
            "ERROR",
        )
        self.assertEqual(
            MODULE.command_state(MODULE.CommandResult(0, output_limit=True)),
            "OUTPUT_LIMIT",
        )

    def test_action_parser_discards_paths_and_counts_only_fixed_labels(self) -> None:
        output = (
            "[CREATE] /home/private/new.conf\n"
            " [KEEP] /home/private/current.conf\n"
            "[UPDATE] /home/private/manifest.json\n"
            "[REMOVE] /home/private/legacy.conf\n"
            "private content must not be retained\n"
        )
        counts = MODULE.parse_action_counts(output)
        self.assertEqual(counts, {"CREATE": 1, "KEEP": 1, "UPDATE": 1, "REMOVE": 1})
        self.assertNotIn("/home/private", str(counts))
        self.assertNotIn("private content", str(counts))

    def test_plan_contract_requires_exact_identity_v3_action_counts(self) -> None:
        self.assertEqual(
            MODULE.plan_contract_state({"CREATE": 1, "KEEP": 12, "UPDATE": 1, "REMOVE": 2}),
            "PASS",
        )
        self.assertEqual(
            MODULE.plan_contract_state({"CREATE": 1, "KEEP": 13, "UPDATE": 1, "REMOVE": 0}),
            "REVIEW_REQUIRED",
        )

    def test_identity_state_is_reduced_to_a_fixed_classification(self) -> None:
        self.assertEqual(
            MODULE.identity_journal_state("Transação identity-v3: generation=private state=committed."),
            "COMMITTED",
        )
        self.assertEqual(
            MODULE.identity_journal_state("Transação identity-v3: generation=private state=prepared."),
            "NOT_COMMITTED",
        )
        self.assertEqual(MODULE.identity_journal_state("no journal"), "NOT_CONFIRMED")

    def test_repository_catalogue_has_four_explicit_scope_exceptions_and_generic_default(self) -> None:
        state, module, catalogue = MODULE.load_catalogue()
        self.assertEqual(state, "PASS")
        mapping, desired = MODULE.validate_scope_mapping(module, catalogue)
        self.assertEqual(mapping, "PASS")
        self.assertEqual(len(desired), 13)
        self.assertEqual(len(catalogue["applications"]), 12)
        self.assertEqual(sum(len(app.get("scope_units", [])) for app in catalogue["applications"]), 4)

    def test_snapshot_detects_regular_file_changes(self) -> None:
        with TemporaryDirectory() as temporary:
            target = Path(temporary) / "policy.conf"
            target.write_text("before\n", encoding="utf-8")
            before_state, before = MODULE.capture_snapshot({target})
            target.write_text("after\n", encoding="utf-8")
            after_state, after = MODULE.capture_snapshot({target})
            self.assertEqual(before_state, "PASS")
            self.assertEqual(after_state, "PASS")
            self.assertNotEqual(before, after)

    def test_snapshot_rejects_symlink_targets(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.write_text("private", encoding="utf-8")
            link = root / "link"
            link.symlink_to(outside)
            state, snapshot = MODULE.capture_snapshot({link})
            self.assertEqual(state, "UNSAFE")
            self.assertEqual(snapshot, {})

    def test_report_contains_only_aggregates_and_fixed_classifications(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-22T00:00:00+00:00",
            catalogue_state="PASS",
            mapping_state="PASS",
            identity_state="COMMITTED",
            status_state="PASS",
            dry_run_state="PASS",
            action_counts={"CREATE": 1, "KEEP": 12, "UPDATE": 1, "REMOVE": 2},
            plan_state="PASS",
            snapshot_state="PASS",
            app_count=12,
            scope_rule_count=4,
        )
        report_lines = report.splitlines()
        self.assertIn("dry_run_action_counts: CREATE=1,KEEP=12,UPDATE=1,REMOVE=2", report_lines)
        self.assertIn(
            "- O plano esperado é CREATE=1 (regra genérica app-.scope), KEEP=12, UPDATE=1 (manifesto) e REMOVE=2 (regras gráficas antigas de Chromium/Vivaldi). AppManager não estava no manifesto instalado e não conta como remoção.",
            report_lines,
        )
        self.assertIn(
            "- Qualquer contagem diferente exige revisão; este coletor nunca aplica o plano.",
            report_lines,
        )
        self.assertIn(
            "- A fotografia não confirma workers KIO nem autoriza um padrão Firefox; o prefixo Ghostty foi comprovado na auditoria host e está cadastrado no grupo interactive.",
            report_lines,
        )
        self.assertIn("- Nenhuma unidade é iniciada, parada, recarregada ou modificada.", report_lines)
        self.assertIn("RESULTADO_GLOBAL: PASS", report_lines)
        self.assertNotIn("/home/", report)
        self.assertNotIn("generation=", report)
        self.assertNotIn("app-org.chromium", report)
        self.assertNotIn("private", report)

    def test_write_report_keeps_file_private(self) -> None:
        with TemporaryDirectory() as temporary:
            report_dir = Path(temporary) / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o755)
            report_dir.chmod(0o755)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                path = MODULE.write_report("sanitized\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "sanitized\n")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_write_report_rejects_symlinked_parent(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            link = root / "link"
            link.symlink_to(outside, target_is_directory=True)
            report_dir = link / "reports"
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                with self.assertRaisesRegex(OSError, "unsafe report path"):
                    MODULE.write_report("must not be written\n")
            self.assertFalse((outside / "reports").exists())


if __name__ == "__main__":
    unittest.main()
