from __future__ import annotations

import importlib.util
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

COLLECTOR_PATH = Path(__file__).resolve().parents[1] / "tools/info/022_auditar_firefox_proc_cgroups_readonly.py"
SPEC = importlib.util.spec_from_file_location("firefox_proc_cgroup_audit", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load Firefox process collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def proc_stat_text(pid: int, comm: str, starttime: int = 100) -> str:
    fields = ["S", "1"] + ["0"] * 17 + [str(starttime)] + ["0"] * 4
    return f"{pid} ({comm}) " + " ".join(fields) + "\n"


def make_process(root: Path, pid: int, comm: str, cgroup: str, *, starttime: int = 100) -> Path:
    directory = root / str(pid)
    directory.mkdir()
    (directory / "comm").write_text(comm + "\n", encoding="ascii")
    (directory / "stat").write_text(proc_stat_text(pid, comm, starttime), encoding="ascii")
    (directory / "cgroup").write_text("0::" + cgroup + "\n", encoding="ascii")
    return directory


class FirefoxProcCgroupCollectorTests(unittest.TestCase):
    def test_process_allowlist_is_exact(self):
        self.assertEqual(MODULE.process_variant("firefox"), "FIREFOX")
        self.assertEqual(MODULE.process_variant("firefox-bin"), "FIREFOX_BIN")
        for name in ("firefox-esr", "firefox (deleted)", "Web Content", "not-firefox", " firefox", "firefox ", "FIREFOX"):
            self.assertIsNone(MODULE.process_variant(name))

    def test_proc_stat_parser_uses_final_parenthesis_and_checks_pid(self):
        parsed = MODULE.parse_proc_stat(proc_stat_text(321, "firefox) helper", 987), 321)
        self.assertEqual(parsed, {"pid": 321, "state": "S", "ppid": 1, "starttime": 987})
        self.assertIsNone(MODULE.parse_proc_stat(proc_stat_text(321, "firefox"), 322))
        self.assertIsNone(MODULE.parse_proc_stat("321 (firefox) S 1"))

    def test_proc_cgroup_requires_one_safe_unified_path(self):
        uid = os.getuid()
        valid = f"0::/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-graphical.slice/app-firefox-123.scope\n"
        parts = MODULE.parse_proc_cgroup(valid)
        self.assertEqual(parts[-1], "app-firefox-123.scope")
        self.assertIsNone(MODULE.parse_proc_cgroup("1:cpu:/user.slice\n"))
        self.assertIsNone(MODULE.parse_proc_cgroup("0::/user.slice/../private.scope\n"))
        self.assertIsNone(MODULE.parse_proc_cgroup("0::/user.slice/a\n0::/user.slice/b\n"))

    def test_cgroup_classifier_distinguishes_firefox_units_and_unknowns(self):
        uid = 1000
        root = MODULE.user_cgroup_root(uid)
        cases = (
            ("app.slice", "app-graphical.slice", "app-Hyprland-firefox@abc.service", "APP_GRAPHICAL", "FIREFOX_SERVICE"),
            ("app.slice", "app-firefox-123.scope", "", "APP", "FIREFOX_SCOPE"),
            ("app.slice", "app-some-other.scope", "", "APP", "OTHER_SCOPE"),
            ("app.slice", "other.service", "", "APP", "OTHER_SERVICE"),
        )
        for first, second, third, slice_code, unit_code in cases:
            tail = tuple(x for x in (first, second, third) if x)
            result = MODULE.classify_cgroup(root + tail, uid)
            self.assertEqual((result[0], result[1]), (slice_code, unit_code))

    def test_scan_matches_only_current_uid_firefox_processes_and_correlates_cgroup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            cg = f"/user.slice/user-{uid}.slice/user@{uid}.service/app.slice/app-graphical.slice/app-Hyprland-firefox@private-token.service"
            make_process(root, 501, "firefox", cg)
            make_process(root, 502, "firefox-bin", cg, starttime=200)
            make_process(root, 503, "Web Content", cg)
            stats, observations, state = MODULE.scan_proc_once(root, uid)
        self.assertEqual(state, "PASS")
        self.assertEqual(len(observations), 2)
        self.assertEqual({x.process_variant for x in observations}, {"FIREFOX", "FIREFOX_BIN"})
        self.assertEqual({x.unit_bucket for x in observations}, {"FIREFOX_SERVICE"})
        self.assertEqual({x.slice_bucket for x in observations}, {"APP_GRAPHICAL"})
        self.assertEqual(stats["proc_firefox_processes_identified_total"], 2)

    def test_report_contains_only_fixed_aggregates_and_no_dynamic_identity(self):
        obs = MODULE.ProcessObservation(
            987654, 123456, "FIREFOX", "APP_GRAPHICAL", "FIREFOX_SERVICE",
            "app-Hyprland-firefox@private-token.service",
        )
        report = MODULE.render_report(
            collected_at="2026-12-29T00:00:00+00:00",
            scan_state="PASS",
            stats=MODULE.empty_scan_stats(),
            observations=[obs],
        )
        self.assertIn("firefox_unique_processes_total: 1", report)
        self.assertIn("FIREFOX_SERVICE=1", report)
        self.assertIn("APP_GRAPHICAL=1", report)
        self.assertIn("RESULTADO_GLOBAL: PASS", report)
        for private in ("987654", "123456", "private-token", "app-Hyprland-firefox", "user.slice", "/user-1000", "Firefox-bin"):
            self.assertNotIn(private, report)

    def test_local_terminal_view_is_separate_from_persisted_report(self):
        obs = MODULE.ProcessObservation(
            99, 100, "FIREFOX", "APP_GRAPHICAL", "OTHER_SERVICE",
            "app-private-browser@session-abc.service",
        )
        terminal = MODULE.render_terminal_candidates([obs])
        self.assertIn("app-private-browser@session-abc.service", terminal)
        self.assertNotIn("99", terminal)
        self.assertNotIn("/user.slice", terminal)

    def test_report_writer_is_private_unique_and_rejects_symlink_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            report_dir = base / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o700)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                first = MODULE.write_report("safe\n")
                second = MODULE.write_report("safe\n")
            self.assertNotEqual(first, second)
            self.assertEqual(stat.S_IMODE(first.stat().st_mode), 0o600)
            outside = base / "outside"
            outside.mkdir()
            link = base / "link"
            link.symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "REPORT_DIR", link / "reports"), self.assertRaisesRegex(OSError, "unsafe report path"):
                MODULE.write_report("must not be written\n")
            self.assertFalse((outside / "reports").exists())


if __name__ == "__main__":
    unittest.main()
