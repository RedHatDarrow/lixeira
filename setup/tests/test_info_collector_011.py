from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools/info/011_inspecionar_metadados_fase08_readonly.py"
SPEC = importlib.util.spec_from_file_location("phase08_metadata_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load phase-08 metadata collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class Phase08PrivateMetadataCollectorTests(unittest.TestCase):
    def test_files_are_classified_even_when_directory_mode_is_wrong(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "app-policy"
            state.mkdir(mode=0o700)
            state.chmod(0o750)

            manifest = state / "manifest.json"
            manifest.write_text("private", encoding="utf-8")
            manifest.chmod(0o600)

            journal = state / "identity-transaction.json"
            journal.write_text("private", encoding="utf-8")
            journal.chmod(0o644)

            outside = root / "outside"
            outside.write_text("private", encoding="utf-8")
            (state / "last-transaction.json").symlink_to(outside)

            self.assertEqual(
                MODULE.inspect_private_files(state, uid=os.getuid()),
                {
                    "manifest": "PASS",
                    "identity_journal": "UNSAFE_MODE",
                    "legacy_journal": "UNSAFE_SYMLINK",
                },
            )

    def test_private_file_hardlink_is_rejected(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "app-policy"
            state.mkdir(mode=0o700)
            state.chmod(0o700)
            journal = state / "identity-transaction.json"
            journal.write_text("private", encoding="utf-8")
            journal.chmod(0o600)
            os.link(journal, root / "external-link")
            self.assertEqual(
                MODULE.inspect_private_files(state, uid=os.getuid())["identity_journal"],
                "UNSAFE_LINK_COUNT",
            )


    @unittest.skipIf(os.getuid() == 0, "collector requires a regular user")
    def test_collection_snapshot_brackets_all_readonly_checks(self) -> None:
        with TemporaryDirectory() as temporary:
            home = Path(temporary)
            events: list[str] = []
            snapshots = iter((("snapshot",), ("snapshot",)))

            def snapshot(_state_dir: Path) -> tuple:
                events.append("snapshot")
                return next(snapshots)

            def compile_sources() -> tuple[str, int, int]:
                events.append("compile")
                return ("PASS", 1, 0)

            def run_tests(*_args, **_kwargs):
                events.append("tests")
                return MODULE.BASE.CommandResult(0, "Ran 1 test in 0.1s\\nOK\\n")

            def inspect_ancestry(*_args, **_kwargs) -> str:
                events.append("ancestry")
                return "PASS"

            def inspect_directory(*_args, **_kwargs) -> tuple[str, str, str]:
                events.append("directory")
                return ("UNSAFE_MODE", "EXPECTED", "OTHER")

            def inspect_files(*_args, **_kwargs) -> dict[str, str]:
                events.append("files")
                return {
                    "manifest": "PASS",
                    "identity_journal": "PASS",
                    "legacy_journal": "ABSENT",
                }

            with (
                patch.dict(os.environ, {"HOME": str(home)}),
                patch.object(MODULE.BASE, "compile_python_sources", side_effect=compile_sources),
                patch.object(MODULE.BASE, "run_command", side_effect=run_tests),
                patch.object(MODULE.BASE, "inspect_state_ancestry", side_effect=inspect_ancestry),
                patch.object(MODULE.BASE, "inspect_private_state_details", side_effect=inspect_directory),
                patch.object(MODULE, "inspect_private_files", side_effect=inspect_files),
                patch.object(MODULE, "snapshot_state_paths", side_effect=snapshot),
            ):
                MODULE.collect()

            self.assertEqual(
                events,
                ["snapshot", "compile", "tests", "ancestry", "directory", "files", "snapshot"],
            )

    def test_absent_private_directory_reports_absent_files(self) -> None:
        with TemporaryDirectory() as temporary:
            state = Path(temporary) / "missing"
            self.assertEqual(
                MODULE.inspect_private_files(state, uid=os.getuid()),
                {
                    "manifest": "ABSENT",
                    "identity_journal": "ABSENT",
                    "legacy_journal": "ABSENT",
                },
            )


if __name__ == "__main__":
    unittest.main()
