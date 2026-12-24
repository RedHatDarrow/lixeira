from __future__ import annotations

import importlib.util
import os
import sys
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT / "tools" / "info" / "019_auditar_kio_dolphin_readonly.py"
SPEC = importlib.util.spec_from_file_location("kio_dolphin_readonly", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load KIO/Dolphin collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


def proc_stat_text(pid: int, comm: str, ppid: int, starttime: int) -> str:
    fields = ["S", str(ppid)] + ["0"] * 17 + [str(starttime)] + ["0"] * 4
    return f"{pid} ({comm}) " + " ".join(fields) + "\n"


def proc_io_text(base: int) -> str:
    values = {
        "rchar": base,
        "wchar": base + 1,
        "syscr": base + 2,
        "syscw": base + 3,
        "read_bytes": base + 4,
        "write_bytes": base + 5,
        "cancelled_write_bytes": base + 6,
    }
    return "".join(f"{key}: {value}\n" for key, value in values.items())


def make_process(
    root: Path,
    pid: int,
    comm: str,
    *,
    ppid: int = 1,
    starttime: int = 100,
    cgroup: str | None = None,
    io_base: int = 100,
) -> Path:
    directory = root / str(pid)
    directory.mkdir()
    uid = os.getuid()
    group = cgroup or (
        f"/user.slice/user-{uid}.slice/user@{uid}.service/"
        "app.slice/app-interactive.slice/app-Hyprland-dolphin@main.service"
    )
    (directory / "comm").write_text(comm + "\n", encoding="ascii")
    (directory / "stat").write_text(proc_stat_text(pid, comm, ppid, starttime), encoding="ascii")
    (directory / "cgroup").write_text("0::" + group + "\n", encoding="ascii")
    (directory / "io").write_text(proc_io_text(io_base), encoding="ascii")
    return directory


class KioDolphinCollectorTests(unittest.TestCase):
    def test_parse_proc_stat_uses_last_parenthesis_and_starttime_field(self) -> None:
        parsed = MODULE.parse_proc_stat(proc_stat_text(321, "dolphin) helper", 12, 987654), 321)
        self.assertEqual(parsed, {"pid": 321, "state": "S", "ppid": 12, "starttime": 987654})

    def test_parse_proc_stat_rejects_short_or_wrong_pid(self) -> None:
        self.assertIsNone(MODULE.parse_proc_stat("321 (dolphin) S 1\n"))
        self.assertIsNone(MODULE.parse_proc_stat(proc_stat_text(321, "dolphin", 1, 22), 322))

    def test_parse_proc_io_accepts_required_fields_and_discards_future_keys(self) -> None:
        parsed = MODULE.parse_proc_io(proc_io_text(100) + "future_kernel_counter: 999\n")
        self.assertEqual(parsed["rchar"], 100)
        self.assertEqual(parsed["write_bytes"], 105)
        self.assertNotIn("future_kernel_counter", parsed)

    def test_parse_proc_io_requires_colon_delimited_fields(self) -> None:
        self.assertIsNotNone(MODULE.parse_proc_io(proc_io_text(1)))
        self.assertIsNone(MODULE.parse_proc_io("rchar 1\\n"))
        self.assertIsNone(MODULE.parse_proc_io("rchar:: 1\\n"))

    def test_parse_proc_io_rejects_duplicate_missing_and_invalid_values(self) -> None:
        self.assertIsNone(MODULE.parse_proc_io("rchar: 1\nrchar: 2\n"))
        self.assertIsNone(MODULE.parse_proc_io("rchar: nope\n"))
        self.assertIsNone(MODULE.parse_proc_io("rchar: 1\n"))

    def test_parse_proc_cgroup_requires_one_valid_unified_record(self) -> None:
        uid = 1000
        parsed = MODULE.parse_proc_cgroup(
            f"0::/user.slice/user-{uid}.slice/user@{uid}.service/app.slice\n"
        )
        self.assertEqual(parsed[:3], MODULE.user_cgroup_root(uid))
        self.assertIsNone(MODULE.parse_proc_cgroup("1:cpu:/legacy\n"))
        self.assertIsNone(MODULE.parse_proc_cgroup("0::/user.slice/a\n0::/user.slice/b\n"))
        self.assertIsNone(MODULE.parse_proc_cgroup("0::/user.slice/../outside\n"))

    def test_cgroup_buckets_use_uid_and_fixed_slice_categories(self) -> None:
        uid = 1000
        root = MODULE.user_cgroup_root(uid)
        self.assertEqual(MODULE.classify_cgroup(root + ("app.slice", "app-interactive.slice"), uid), "APP_INTERACTIVE")
        self.assertEqual(MODULE.classify_cgroup(root + ("session.slice", "session-graphical.slice"), uid), "SESSION_GRAPHICAL")
        self.assertEqual(MODULE.classify_cgroup(root + ("app.slice", "app-graphical.slice"), uid), "APP_GRAPHICAL")
        self.assertEqual(MODULE.classify_cgroup(("user.slice", "user-2000.slice", "user@2000.service"), uid), "OUTSIDE_USER_TREE")
        self.assertEqual(MODULE.classify_cgroup(None, uid), "UNAVAILABLE")

    def test_dolphin_unit_buckets_match_only_catalogue_patterns(self) -> None:
        uid = 1000
        root = MODULE.user_cgroup_root(uid)
        self.assertEqual(MODULE.classify_unit(root + ("app.slice", "app-Hyprland-dolphin@main.service"), uid), "DOLPHIN_SERVICE")
        self.assertEqual(MODULE.classify_unit(root + ("app.slice", "app-org.kde.dolphin-123.scope"), uid), "DOLPHIN_SCOPE")
        self.assertEqual(MODULE.classify_unit(root + ("app.slice", "app-unrelated.service"), uid), "OTHER_SERVICE")
        self.assertEqual(MODULE.classify_unit(root + ("app.slice",), uid), "DIRECT_NO_UNIT")
        self.assertEqual(MODULE.classify_unit(("system.slice", "example.service"), uid), "OUTSIDE_USER_TREE")

    def test_process_role_allowlist_is_exact(self) -> None:
        self.assertEqual(MODULE.process_role("dolphin"), "DOLPHIN")
        self.assertEqual(MODULE.process_role("kioworker"), "KIO_WORKER")
        self.assertIsNone(MODULE.process_role("dolphin-helper"))
        self.assertIsNone(MODULE.process_role("kioworker-helper"))
        self.assertIsNone(MODULE.process_role("unknown"))

    def test_proc_scan_returns_only_dolphin_and_kio_worker_roles(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            make_process(root, 321, "dolphin", io_base=100)
            make_process(root, 322, "kioworker", ppid=321, io_base=200)
            make_process(root, 323, "dolphin-helper", ppid=321, io_base=300)
            stats, observations, state = MODULE.scan_proc_once(root, uid)
        self.assertEqual(state, "PASS")
        self.assertEqual({item.role for item in observations}, {"DOLPHIN", "KIO_WORKER"})
        self.assertEqual(stats["proc_target_processes_identified_total"], 2)
        self.assertEqual(stats["proc_target_io_read_failed_total"], 0)

    def test_proc_scan_rejects_malformed_target_stat(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directory = make_process(root, 444, "dolphin")
            (directory / "stat").write_text("invalid", encoding="ascii")
            stats, observations, state = MODULE.scan_proc_once(root, os.getuid())
        self.assertEqual(state, "PASS")
        self.assertEqual(observations, [])
        self.assertEqual(stats["proc_target_stat_invalid_total"], 1)

    def test_accumulator_tracks_deltas_by_pid_and_starttime_without_combining_roles(self) -> None:
        root = MODULE.user_cgroup_root(1000)
        cgroup = MODULE.classify_cgroup(root + ("app.slice", "app-interactive.slice"), 1000)
        unit = MODULE.classify_unit(root + ("app.slice", "app-Hyprland-dolphin@main.service"), 1000)
        first = MODULE.ProcessObservation(
            111, 1, 1000, "DOLPHIN", cgroup, unit,
            {"rchar": 100, "wchar": 200, "syscr": 1, "syscw": 2,
             "read_bytes": 300, "write_bytes": 400, "cancelled_write_bytes": 0},
        )
        worker_first = MODULE.ProcessObservation(
            112, 111, 2000, "KIO_WORKER", cgroup, unit,
            {"rchar": 500, "wchar": 600, "syscr": 3, "syscw": 4,
             "read_bytes": 700, "write_bytes": 800, "cancelled_write_bytes": 0},
        )
        accumulator = MODULE.WindowAccumulator()
        accumulator.record({}, [first, worker_first], "PASS")
        second = MODULE.ProcessObservation(
            111, 1, 1000, "DOLPHIN", cgroup, unit,
            {"rchar": 150, "wchar": 260, "syscr": 5, "syscw": 7,
             "read_bytes": 330, "write_bytes": 460, "cancelled_write_bytes": 2},
        )
        reused_pid = MODULE.ProcessObservation(
            112, 111, 3000, "KIO_WORKER", cgroup, unit,
            {"rchar": 900, "wchar": 900, "syscr": 9, "syscw": 9,
             "read_bytes": 900, "write_bytes": 900, "cancelled_write_bytes": 0},
        )
        accumulator.record({}, [second, reused_pid], "PASS")
        result = accumulator.snapshot()
        self.assertEqual(result["io_delta"]["DOLPHIN"]["rchar"], 50)
        self.assertEqual(result["io_delta"]["DOLPHIN"]["write_bytes"], 60)
        self.assertEqual(result["io_delta"]["KIO_WORKER"]["rchar"], 0)
        self.assertEqual(result["seen"]["KIO_WORKER"], 2)
        self.assertEqual(result["worker_parent_dolphin"], 2)

    def test_zero_second_window_runs_one_scan(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            make_process(root, 501, "dolphin")
            snapshot = MODULE.collect_window(proc_root=root, uid=os.getuid(), target_seconds=0)
        self.assertEqual(snapshot["sample_count"], 1)
        self.assertEqual(snapshot["sample_target_seconds"], 0)
        self.assertEqual(snapshot["seen"]["DOLPHIN"], 1)

    def test_report_contains_fixed_buckets_and_never_emits_process_or_cgroup_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            uid = os.getuid()
            make_process(
                root, 987654, "dolphin",
                cgroup=f"/user.slice/user-{uid}.slice/user@{uid}.service/"
                       "app.slice/app-interactive.slice/app-Hyprland-dolphin@private-instance.service",
            )
            snapshot = MODULE.collect_window(proc_root=root, uid=uid, target_seconds=0)
        report = MODULE.render_report(snapshot)
        self.assertIn("dolphin_process_seen_during_window: YES", report)
        self.assertIn("external_kio_worker_seen_during_window: NO", report)
        self.assertIn("dolphin_cgroup_app_interactive_samples: 1", report)
        self.assertIn("local_file_protocol_worker_visibility: IN_PROCESS_NOT_SEPARATELY_ENUMERATED", report)
        self.assertIn("não somar", report.lower())
        for private in ("987654", "private-instance", "app-Hyprland-dolphin", "user.slice", "/user-", "dolphin-helper"):
            self.assertNotIn(private, report)

    def test_report_writer_creates_private_unique_file_and_rejects_symlink_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            report_dir = base / "log" / "info"
            report_dir.mkdir(parents=True, mode=0o700)
            report_dir.chmod(0o700)
            with patch.object(MODULE, "REPORT_DIR", report_dir):
                first = MODULE.write_report("sanitized\n")
                second = MODULE.write_report("sanitized\n")
            self.assertNotEqual(first, second)
            self.assertEqual(stat.S_IMODE(first.stat().st_mode), 0o600)
            outside = base / "outside"
            outside.mkdir()
            link = base / "link"
            link.symlink_to(outside, target_is_directory=True)
            with patch.object(MODULE, "REPORT_DIR", link / "reports"):
                with self.assertRaisesRegex(OSError, "unsafe report path"):
                    MODULE.write_report("must not be written\n")
            self.assertFalse((outside / "reports").exists())


if __name__ == "__main__":
    unittest.main()
