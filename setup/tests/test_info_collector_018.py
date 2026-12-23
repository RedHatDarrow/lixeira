from __future__ import annotations

import importlib.util
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
COLLECTOR_PATH = PROJECT_ROOT / "tools" / "info" / "018_diagnosticar_capacidade_io_readonly.py"
SPEC = importlib.util.spec_from_file_location("io_capacity_readonly_collector", COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Unable to load I/O capacity collector")
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class IoCapacityCollectorTests(unittest.TestCase):
    def test_kernel_config_parser_distinguishes_enabled_module_and_disabled(self) -> None:
        parsed = MODULE.parse_kernel_config(
            "CONFIG_IOSCHED_BFQ=m\nCONFIG_BFQ_GROUP_IOSCHED=y\n"
            "# CONFIG_BLK_CGROUP_IOCOST is not set\n"
        )
        self.assertEqual(parsed, {
            "IOSCHED_BFQ": "m",
            "BFQ_GROUP_IOSCHED": "y",
            "BLK_CGROUP_IOCOST": "n",
        })

    def test_scheduler_parser_requires_one_active_scheduler(self) -> None:
        parsed = MODULE.parse_scheduler("none mq-deadline [bfq] kyber\n")
        self.assertEqual(parsed, (frozenset({"none", "mq-deadline", "bfq", "kyber"}), "bfq"))
        self.assertIsNone(MODULE.parse_scheduler("none [bfq] [kyber]\n"))
        self.assertIsNone(MODULE.parse_scheduler("none [bfq] bfq\n"))
        self.assertIsNone(MODULE.parse_scheduler("none [bad token]\n"))

    def test_bfq_requires_group_scheduling_and_active_device_scheduler(self) -> None:
        config = {"IOSCHED_BFQ": "y", "BFQ_GROUP_IOSCHED": "y", "BLK_CGROUP_IOCOST": "n"}
        self.assertEqual(
            MODULE.classify_bfq(config, "PASS", MODULE.parse_scheduler("none [bfq]\n")),
            "SUPPORTED",
        )
        self.assertEqual(
            MODULE.classify_bfq(config, "PASS", MODULE.parse_scheduler("[none] bfq\n")),
            "AVAILABLE_INACTIVE",
        )
        config["BFQ_GROUP_IOSCHED"] = "n"
        self.assertEqual(
            MODULE.classify_bfq(config, "PASS", MODULE.parse_scheduler("none [bfq]\n")),
            "UNSUPPORTED",
        )

    def test_bfq_module_build_can_be_available_without_being_active(self) -> None:
        config = {"IOSCHED_BFQ": "m", "BFQ_GROUP_IOSCHED": "y", "BLK_CGROUP_IOCOST": "n"}
        self.assertEqual(MODULE.classify_bfq(config, "PASS", MODULE.parse_scheduler("[none]\n")), "AVAILABLE_INACTIVE")

    def test_iocost_parser_and_device_state(self) -> None:
        qos = MODULE.parse_iocost_qos("259:0 enable=1 ctrl=auto rpct=95\n259:1 enable=0 ctrl=auto\n")
        self.assertEqual(qos, {(259, 0): True, (259, 1): False})
        config = {"IOSCHED_BFQ": "n", "BFQ_GROUP_IOSCHED": "n", "BLK_CGROUP_IOCOST": "y"}
        self.assertEqual(MODULE.classify_iocost(config, "PASS", qos, (259, 0)), "SUPPORTED")
        self.assertEqual(MODULE.classify_iocost(config, "PASS", qos, (259, 1)), "AVAILABLE_INACTIVE")
        self.assertEqual(MODULE.classify_iocost(config, "PASS", qos, (259, 2)), "AVAILABLE_INACTIVE")
        self.assertEqual(MODULE.classify_iocost(config, "UNAVAILABLE", None, (259, 0)), "UNKNOWN")
        config["BLK_CGROUP_IOCOST"] = None
        self.assertEqual(MODULE.classify_iocost(config, "PASS", qos, (259, 2)), "UNKNOWN")

    def test_iocost_parser_rejects_duplicate_or_invalid_records(self) -> None:
        self.assertIsNone(MODULE.parse_iocost_qos("8:0 enable=1\n8:0 enable=0\n"))
        self.assertIsNone(MODULE.parse_iocost_qos("8:0 enable=2\n"))
        self.assertIsNone(MODULE.parse_iocost_qos("8:0 enable=1 stray\n"))

    def test_method_combination_prefers_proven_active_support(self) -> None:
        self.assertEqual(MODULE.combine_methods("SUPPORTED", "UNKNOWN"), "SUPPORTED")
        self.assertEqual(MODULE.combine_methods("UNSUPPORTED", "AVAILABLE_INACTIVE"), "AVAILABLE_INACTIVE")
        self.assertEqual(MODULE.combine_methods("UNSUPPORTED", "UNKNOWN"), "UNKNOWN")
        self.assertEqual(MODULE.combine_methods("UNSUPPORTED", "UNSUPPORTED"), "UNSUPPORTED")

    def test_effective_state_requires_root_io_controller(self) -> None:
        self.assertEqual(MODULE.effective_device_state("SUPPORTED", "YES"), "SUPPORTED")
        self.assertEqual(MODULE.effective_device_state("SUPPORTED", "NO"), "AVAILABLE_INACTIVE")
        self.assertEqual(MODULE.effective_device_state("AVAILABLE_INACTIVE", "YES"), "AVAILABLE_INACTIVE")
        self.assertEqual(MODULE.effective_device_state("SUPPORTED", "UNAVAILABLE"), "UNKNOWN")

    def test_multi_device_aggregate_is_conservative(self) -> None:
        self.assertEqual(MODULE.aggregate_states(["SUPPORTED", "SUPPORTED"], True), "SUPPORTED")
        self.assertEqual(MODULE.aggregate_states(["SUPPORTED", "UNSUPPORTED"], True), "PARTIAL")
        self.assertEqual(MODULE.aggregate_states(["AVAILABLE_INACTIVE", "UNSUPPORTED"], True), "PARTIAL")
        self.assertEqual(MODULE.aggregate_states(["SUPPORTED", "UNKNOWN"], True), "UNKNOWN")
        self.assertEqual(MODULE.aggregate_states(["SUPPORTED"], False), "UNKNOWN")
        self.assertEqual(MODULE.aggregate_states([], True), "UNKNOWN")

    def test_mountinfo_parser_ignores_pseudo_remote_and_known_logical_filesystems(self) -> None:
        sample = (
            "30 20 0:31 / /proc rw,nosuid - proc proc rw\n"
            "31 20 0:32 / /remote rw - nfs4 server:/share rw\n"
            "32 20 0:55 / /container rw - overlay overlay rw\n"
            "33 20 0:56 / /portal rw - fuse.portal portal rw\n"
            "34 20 8:1 / /mnt/data rw - ext4 /dev/sda1 rw\n"
        )
        with patch.object(MODULE, "resolve_device_node_detailed", side_effect=lambda device: ("PASS", Path("/sys/devices/fake")) if device == (8, 1) else ("DEVICE_ENTRY_MISSING", None)):
            devices, has_btrfs, complete, stats = MODULE.parse_mountinfo_detailed(sample)
        self.assertEqual(devices, {(8, 1)})
        self.assertFalse(has_btrfs)
        self.assertTrue(complete)
        self.assertEqual(stats["mountinfo_pseudo_remote_skipped_total"], 2)
        self.assertEqual(stats["mountinfo_logical_skipped_total"], 2)
        self.assertEqual(stats["mountinfo_unresolved_local_total"], 0)

    def test_nodev_filesystem_catalog_parser_is_strict_and_does_not_classify_fuseblk(self) -> None:
        catalog = (
            "nodev sysfs\n"
            " ext4\n"
            "nodev efivarfs\n"
            "nodev fuse\n"
            " fuseblk\n"
        )
        self.assertEqual(len(catalog.splitlines()), 5)
        parsed = MODULE.parse_nodev_filesystems(catalog)
        self.assertEqual(parsed, frozenset({"sysfs", "efivarfs", "fuse"}))
        self.assertNotIn("fuseblk", parsed)
        self.assertIsNone(MODULE.parse_nodev_filesystems("nodev efivarfs\nnodev efivarfs\n"))
        self.assertIsNone(MODULE.parse_nodev_filesystems("nodev /private\n"))
        self.assertIsNone(MODULE.parse_nodev_filesystems(""))

    def test_nodev_filesystem_catalog_read_failure_is_preserved(self) -> None:
        with patch.object(MODULE, "read_text", return_value=("PERMISSION_DENIED", "")):
            state, filesystems = MODULE.read_nodev_filesystems()
        self.assertEqual(state, "PERMISSION_DENIED")
        self.assertEqual(filesystems, frozenset())

    def test_mountinfo_skips_kernel_nodev_filesystems_without_logging_names_or_paths(self) -> None:
        sample = "30 20 0:36 / /private/firmware rw - private-fs private-source rw"
        with patch.object(MODULE, "resolve_device_node_detailed") as resolver:
            devices, has_btrfs, complete, stats = MODULE.parse_mountinfo_detailed(
                sample, nodev_filesystems=frozenset({"private-fs"})
            )
        resolver.assert_not_called()
        self.assertEqual(devices, set())
        self.assertFalse(has_btrfs)
        self.assertTrue(complete)
        self.assertEqual(stats["mountinfo_nodev_skipped_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_local_total"], 0)

        report = MODULE.render_report(
            collected_at="2026-12-23T19:00:00+00:00",
            mount_state="PASS", btrfs_state="NOT_REQUIRED", config_state="PASS",
            controller_read="PASS", io_controller="YES", qos_state="PASS",
            result={
                "topology_complete": True, "device_count": 0,
                "effective_state": "UNKNOWN", "bfq_supported_count": 0,
                "bfq_inactive_count": 0, "iocost_supported_count": 0,
                "iocost_inactive_count": 0, "scheduler_unknown_device_count": 0,
                "nodev_filesystem_catalog_read": "PASS",
                "nodev_filesystem_catalog_entries_total": 1,
                "mount_stats": stats, "btrfs_stats": MODULE.empty_btrfs_stats(),
                "btrfs_inventory_complete": True, "mapping_failures": {},
            },
            complete=True,
        )
        self.assertIn("nodev_filesystem_catalog_read: PASS", report)
        self.assertIn("nodev_filesystem_catalog_entries_total: 1", report)
        self.assertIn("mountinfo_nodev_skipped_total: 1", report)
        for private_value in ("private-fs", "private-source", "/private/firmware"):
            self.assertNotIn(private_value, report)

    def test_mountinfo_parser_keeps_unmapped_unknown_local_filesystem_incomplete(self) -> None:
        sample = "32 20 8:1 / /mnt/data rw - ext4 /dev/sda1 rw\n"
        with patch.object(MODULE, "resolve_device_node_detailed", return_value=("DEVICE_ENTRY_MISSING", None)):
            devices, _, complete, stats = MODULE.parse_mountinfo_detailed(sample)
        self.assertEqual(devices, set())
        self.assertFalse(complete)
        self.assertEqual(stats["mountinfo_unresolved_local_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_fs_ext4_total"], 1)

    def test_btrfs_parser_requires_every_device_path(self) -> None:
        output = (
            "Label: none  uuid: hidden\n"
            "Total devices 2 FS bytes used 100\n"
            "devid 1 size 1000 used 50 path /dev/fake1\n"
            "devid 2 size 1000 used 50 path /dev/fake2\n"
        )
        def fake(path: str) -> SimpleNamespace:
            minor = 0 if path.endswith("fake1") else 1
            return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(259, minor))
        devices, complete = MODULE.parse_btrfs_show(output, stat_fn=fake)
        self.assertEqual(devices, {(259, 0), (259, 1)})
        self.assertTrue(complete)
        devices, complete = MODULE.parse_btrfs_show(output.replace("devid 2 size 1000 used 50 path /dev/fake2\n", ""), stat_fn=fake)
        self.assertEqual(devices, set())
        self.assertFalse(complete)

    def test_partition_maps_to_whole_device_and_sysfs_paths_are_confined(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            devices = root / "devices"
            block = root / "dev" / "block"
            disk = devices / "pci" / "block" / "sda"
            part = disk / "sda1"
            (disk / "queue").mkdir(parents=True)
            part.mkdir()
            (disk / "dev").write_text("8:0\n", encoding="ascii")
            (disk / "queue" / "scheduler").write_text("[none] bfq\n", encoding="ascii")
            (part / "dev").write_text("8:1\n", encoding="ascii")
            (part / "partition").write_text("1\n", encoding="ascii")
            block.mkdir(parents=True)
            (block / "8:1").symlink_to(part)
            (block / "8:0").symlink_to(disk)
            with patch.object(MODULE, "SYS_DEVICES", devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                leaves, complete = MODULE.map_backing_devices((8, 1))
                node = MODULE.resolve_device_node((8, 0))
            self.assertEqual(leaves, {(8, 0)})
            self.assertTrue(complete)
            self.assertEqual(node, disk)

    def test_stacked_device_walks_all_slaves(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            devices = root / "devices"
            block = root / "dev" / "block"
            dm = devices / "virtual" / "block" / "dm-0"
            sda = devices / "pci" / "block" / "sda"
            sdb = devices / "pci" / "block" / "sdb"
            (dm / "slaves").mkdir(parents=True)
            for node, number in ((dm, "253:0"), (sda, "8:0"), (sdb, "8:16")):
                node.mkdir(parents=True, exist_ok=True)
                (node / "dev").write_text(number + "\n", encoding="ascii")
                (node / "queue").mkdir(exist_ok=True)
                (node / "queue" / "scheduler").write_text("[none] bfq\n", encoding="ascii")
            (dm / "slaves" / "sda").symlink_to(sda)
            (dm / "slaves" / "sdb").symlink_to(sdb)
            block.mkdir(parents=True)
            (block / "253:0").symlink_to(dm)
            (block / "8:0").symlink_to(sda)
            (block / "8:16").symlink_to(sdb)
            with patch.object(MODULE, "SYS_DEVICES", devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                leaves, complete = MODULE.map_backing_devices((253, 0))
            self.assertEqual(leaves, {(8, 0), (8, 16)})
            self.assertTrue(complete)

    def test_loop_device_is_unknown_not_misreported_as_physical(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            devices = root / "devices"
            block = root / "dev" / "block"
            loop = devices / "virtual" / "block" / "loop0"
            (loop / "loop").mkdir(parents=True)
            (loop / "dev").write_text("7:0\n", encoding="ascii")
            (loop / "loop" / "backing_file").write_text("/private/backing.img\n", encoding="ascii")
            block.mkdir(parents=True)
            (block / "7:0").symlink_to(loop)
            failures = {}
            with patch.object(MODULE, "SYS_DEVICES", devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                leaves, complete = MODULE.map_backing_devices((7, 0), failures=failures)
            self.assertEqual(leaves, set())
            self.assertFalse(complete)
            self.assertEqual(failures["mapping_loop_backing_unknown_total"], 1)

    def test_btrfs_mountinfo_defers_member_devices_to_btrfs_inventory(self) -> None:
        sample = "32 20 0:55 / /mnt/data rw - btrfs /dev/btrfs rw\\n"
        with patch.object(MODULE, "resolve_device_node_detailed", return_value=("DEVICE_ENTRY_MISSING", None)):
            devices, has_btrfs, complete = MODULE.parse_mountinfo(sample)
        self.assertEqual(devices, set())
        self.assertTrue(has_btrfs)
        self.assertTrue(complete)


    def test_empty_stats_factories_seed_every_reason_counter(self) -> None:
        mount_stats = MODULE.empty_mountinfo_stats()
        btrfs_stats = MODULE.empty_btrfs_stats()
        self.assertTrue(mount_stats)
        self.assertTrue(btrfs_stats)
        self.assertTrue(all(value == 0 for value in mount_stats.values()))
        self.assertTrue(all(value == 0 for value in btrfs_stats.values()))
        self.assertIn("mountinfo_unresolved_device_entry_missing_total", mount_stats)
        self.assertIn("mountinfo_nodev_skipped_total", mount_stats)
        self.assertIn("mountinfo_unresolved_fs_fuseblk_total", mount_stats)
        self.assertIn("btrfs_inventory_path_missing_total", btrfs_stats)

    def test_read_bytes_preserves_permission_denied_state(self) -> None:
        with patch.object(MODULE.os, "open", side_effect=PermissionError):
            state, content = MODULE.read_bytes(Path("/not/read"), 32)
        self.assertEqual(state, "PERMISSION_DENIED")
        self.assertEqual(content, b"")

    def test_device_resolver_classifies_missing_mismatched_and_unsafe_sysfs_entries(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            devices = root / "devices"
            block = root / "dev" / "block"
            target = devices / "pci" / "block" / "fake"
            outside = root / "outside"
            target.mkdir(parents=True)
            outside.mkdir()
            (target / "dev").write_text("8:2\n", encoding="ascii")
            (outside / "dev").write_text("8:3\n", encoding="ascii")
            block.mkdir(parents=True)
            (block / "8:1").symlink_to(target)
            (block / "8:3").symlink_to(outside)
            with patch.object(MODULE, "SYS_DEVICES", devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                state, node = MODULE.resolve_device_node_detailed((8, 1))
                self.assertEqual((state, node), ("DEVICE_METADATA_MISMATCH", None))
                state, node = MODULE.resolve_device_node_detailed((8, 2))
                self.assertEqual((state, node), ("DEVICE_ENTRY_MISSING", None))
                state, node = MODULE.resolve_device_node_detailed((8, 3))
                self.assertEqual((state, node), ("DEVICE_PATH_OUTSIDE_SYSFS", None))
                (target / "dev").write_text("8:1\n", encoding="ascii")
                state, node = MODULE.resolve_device_node_detailed((8, 1))
                self.assertEqual(state, "PASS")
                self.assertEqual(node, target)

    def test_mountinfo_reason_counters_are_static_and_separate(self) -> None:
        sample = (
            "30 20 8:1 / /mnt/a rw - ext4 source-a rw\n"
            "31 20 8:2 / /mnt/b rw - ext4 source-b rw\n"
        )
        states = {
            (8, 1): ("DEVICE_ENTRY_MISSING", None),
            (8, 2): ("DEVICE_METADATA_MISMATCH", None),
        }
        with patch.object(MODULE, "resolve_device_node_detailed", side_effect=lambda device: states[device]):
            devices, _, complete, stats = MODULE.parse_mountinfo_detailed(sample)
        self.assertEqual(devices, set())
        self.assertFalse(complete)
        self.assertEqual(stats["mountinfo_unresolved_local_total"], 2)
        self.assertEqual(stats["mountinfo_unresolved_device_entry_missing_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_device_metadata_mismatch_total"], 1)
        self.assertTrue(all(key.startswith("mountinfo_") and key.endswith("_total") for key in stats))

    def test_mountinfo_fuseblk_is_allowlisted_but_still_requires_device_resolution(self) -> None:
        sample = "30 20 8:1 / /private/mount rw - fuseblk /dev/private-device rw"
        with patch.object(MODULE, "resolve_device_node_detailed", return_value=("DEVICE_ENTRY_MISSING", None)):
            devices, has_btrfs, complete, stats = MODULE.parse_mountinfo_detailed(
                sample, nodev_filesystems=frozenset({"fuse", "efivarfs"})
            )

        self.assertEqual(devices, set())
        self.assertFalse(has_btrfs)
        self.assertFalse(complete)
        self.assertEqual(stats["mountinfo_unresolved_local_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_device_entry_missing_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_fs_fuseblk_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_fs_other_total"], 0)
        self.assertEqual(stats["mountinfo_nodev_skipped_total"], 0)

        report = MODULE.render_report(
            collected_at="2026-12-23T19:00:00+00:00",
            mount_state="PASS", btrfs_state="NOT_REQUIRED", config_state="PASS",
            controller_read="PASS", io_controller="YES", qos_state="PASS",
            result={
                "topology_complete": False, "device_count": 0,
                "effective_state": "UNKNOWN", "bfq_supported_count": 0,
                "bfq_inactive_count": 0, "iocost_supported_count": 0,
                "iocost_inactive_count": 0, "scheduler_unknown_device_count": 0,
                "mount_stats": stats, "btrfs_stats": MODULE.empty_btrfs_stats(),
                "btrfs_inventory_complete": True, "mapping_failures": {},
            },
            complete=False,
        )
        self.assertIn("mountinfo_unresolved_fs_fuseblk_total: 1", report)
        for private_value in ("/private/mount", "/dev/private-device", "private-device"):
            self.assertNotIn(private_value, report)

    def test_btrfs_path_failures_have_allowlisted_reasons_and_never_echo_paths(self) -> None:
        paths = (
            "/dev/probe/missing",
            "/dev/probe/denied",
            "/dev/probe/plain",
            "/dev/probe/stat-error",
            "/dev/probe/block",
        )
        output = "Label: none uuid: private\nTotal devices 5 FS bytes used 100\n" + "".join(
            f"devid {index} size 1000 used 50 path {path}\n"
            for index, path in enumerate(paths, start=1)
        )

        def fake_stat(path: str) -> SimpleNamespace:
            if path.endswith("/missing"):
                raise FileNotFoundError
            if path.endswith("/denied"):
                raise PermissionError
            if path.endswith("/stat-error"):
                raise OSError
            if path.endswith("/plain"):
                return SimpleNamespace(st_mode=stat.S_IFREG)
            return SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(259, 0))

        devices, complete, stats = MODULE.parse_btrfs_show_detailed(output, stat_fn=fake_stat)
        self.assertEqual(devices, set())
        self.assertFalse(complete)
        self.assertEqual(stats["btrfs_device_paths_valid_total"], 1)
        self.assertEqual(stats["btrfs_inventory_path_missing_total"], 1)
        self.assertEqual(stats["btrfs_inventory_path_permission_denied_total"], 1)
        self.assertEqual(stats["btrfs_inventory_path_not_block_device_total"], 1)
        self.assertEqual(stats["btrfs_inventory_path_stat_error_total"], 1)
        self.assertEqual(stats["btrfs_inventory_errors_total"], 4)

        report = MODULE.render_report(
            collected_at="2026-12-23T17:00:00+00:00",
            mount_state="PASS", btrfs_state="PASS", config_state="PASS",
            controller_read="PASS", io_controller="YES", qos_state="PASS",
            result={
                "topology_complete": False, "device_count": 0,
                "effective_state": "UNKNOWN", "bfq_supported_count": 0,
                "bfq_inactive_count": 0, "iocost_supported_count": 0,
                "iocost_inactive_count": 0, "scheduler_unknown_device_count": 0,
                "mount_stats": MODULE.empty_mountinfo_stats(),
                "btrfs_stats": stats, "btrfs_inventory_complete": False,
                "mapping_failures": {},
            },
            complete=False,
        )
        for private_path in paths:
            self.assertNotIn(private_path, report)
        self.assertNotIn("private", report)
        self.assertIn("btrfs_inventory_path_missing_total: 1", report)
        self.assertIn("btrfs_inventory_path_permission_denied_total: 1", report)
        self.assertIn("btrfs_inventory_path_not_block_device_total: 1", report)


    def test_mountinfo_unresolved_filesystem_class_uses_allowlist(self) -> None:
        sample = (
            "30 20 8:1 / /mnt/a rw - ext4 source-a rw\n"
            "31 20 8:2 / /mnt/b rw - custom-secret source-b rw\n"
        )
        with patch.object(MODULE, "resolve_device_node_detailed", return_value=("DEVICE_ENTRY_MISSING", None)):
            devices, _, complete, stats = MODULE.parse_mountinfo_detailed(sample)
        self.assertEqual(devices, set())
        self.assertFalse(complete)
        self.assertEqual(stats["mountinfo_unresolved_fs_ext4_total"], 1)
        self.assertEqual(stats["mountinfo_unresolved_fs_other_total"], 1)
        self.assertNotIn("custom-secret", str(stats))

    def test_btrfs_sysfs_recovers_a_missing_userspace_device_path(self) -> None:
        fsid = "11111111-2222-3333-4444-555555555555"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sys_devices = root / "devices"
            sysfs_btrfs = root / "fs" / "btrfs"
            block = root / "dev" / "block"
            node = sys_devices / "pci" / "block" / "sda"
            node.mkdir(parents=True)
            (node / "dev").write_text("8:0\n", encoding="ascii")
            block.mkdir(parents=True)
            (block / "8:0").symlink_to(node)
            fs_dir = sysfs_btrfs / fsid
            devices_dir = fs_dir / "devices"
            devinfo_dir = fs_dir / "devinfo"
            devices_dir.mkdir(parents=True)
            info_dir = devinfo_dir / "1"
            info_dir.mkdir(parents=True)
            (info_dir / "missing").write_text("0\n", encoding="ascii")
            (info_dir / "in_fs_metadata").write_text("1\n", encoding="ascii")
            (devices_dir / "sda").symlink_to(node)
            output = (
                f"Label: none  uuid: {fsid}\n"
                "Total devices 1 FS bytes used 100\n"
                "devid 1 size 1000 used 50 path /dev/stale-alias\n"
            )
            def missing_path(_path: str) -> SimpleNamespace:
                raise FileNotFoundError
            with patch.object(MODULE, "SYS_DEVICES", sys_devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                found, complete, stats = MODULE.parse_btrfs_show_detailed(
                    output, stat_fn=missing_path, sysfs_root=sysfs_btrfs, devices_root=sys_devices
                )
            self.assertEqual(found, {(8, 0)})
            self.assertTrue(complete)
            self.assertEqual(stats["btrfs_inventory_path_missing_total"], 1)
            self.assertEqual(stats["btrfs_sysfs_filesystems_checked_total"], 1)
            self.assertEqual(stats["btrfs_sysfs_device_links_valid_total"], 1)
            self.assertEqual(stats["btrfs_sysfs_devinfo_entries_total"], 1)
            self.assertEqual(stats["btrfs_sysfs_recovered_filesystems_total"], 1)

    def test_btrfs_sysfs_marked_missing_device_blocks_recovery(self) -> None:
        fsid = "11111111-2222-3333-4444-555555555555"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sys_devices = root / "devices"
            sys_devices.mkdir(parents=True)
            sysfs_btrfs = root / "fs" / "btrfs"
            block = root / "dev" / "block"
            block.mkdir(parents=True)
            fs_dir = sysfs_btrfs / fsid
            (fs_dir / "devices").mkdir(parents=True)
            info_dir = fs_dir / "devinfo" / "1"
            info_dir.mkdir(parents=True)
            (info_dir / "missing").write_text("1\n", encoding="ascii")
            (info_dir / "in_fs_metadata").write_text("1\n", encoding="ascii")
            output = (
                f"Label: none uuid: {fsid}\n"
                "Total devices 1 FS bytes used 100\n"
                "devid 1 size 1000 used 50 path /dev/missing\n"
            )
            def missing_path(_path: str) -> SimpleNamespace:
                raise FileNotFoundError
            with patch.object(MODULE, "SYS_DEVICES", sys_devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                found, complete, stats = MODULE.parse_btrfs_show_detailed(
                    output, stat_fn=missing_path, sysfs_root=sysfs_btrfs, devices_root=sys_devices
                )
            self.assertEqual(found, set())
            self.assertFalse(complete)
            self.assertEqual(stats["btrfs_sysfs_device_missing_total"], 1)
            self.assertEqual(stats["btrfs_sysfs_device_marked_missing_total"], 1)
            self.assertEqual(stats["btrfs_sysfs_recovered_filesystems_total"], 0)

    def test_btrfs_sysfs_rejects_device_links_outside_sysfs(self) -> None:
        fsid = "11111111-2222-3333-4444-555555555555"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sys_devices = root / "devices"
            sys_devices.mkdir(parents=True)
            sysfs_btrfs = root / "fs" / "btrfs"
            outside = root / "outside"
            outside.mkdir()
            block = root / "dev" / "block"
            block.mkdir(parents=True)
            fs_dir = sysfs_btrfs / fsid
            devices_dir = fs_dir / "devices"
            devices_dir.mkdir(parents=True)
            info_dir = fs_dir / "devinfo" / "1"
            info_dir.mkdir(parents=True)
            (info_dir / "missing").write_text("0\n", encoding="ascii")
            (info_dir / "in_fs_metadata").write_text("1\n", encoding="ascii")
            (devices_dir / "outside").symlink_to(outside)
            output = (
                f"Label: none uuid: {fsid}\n"
                "Total devices 1 FS bytes used 100\n"
                "devid 1 size 1000 used 50 path /dev/missing\n"
            )
            def missing_path(_path: str) -> SimpleNamespace:
                raise FileNotFoundError
            with patch.object(MODULE, "SYS_DEVICES", sys_devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                found, complete, stats = MODULE.parse_btrfs_show_detailed(
                    output, stat_fn=missing_path, sysfs_root=sysfs_btrfs, devices_root=sys_devices
                )
            self.assertEqual(found, set())
            self.assertFalse(complete)
            self.assertEqual(stats["btrfs_sysfs_device_link_outside_sysfs_total"], 1)

    def test_btrfs_sysfs_identity_must_match_userspace_path_inventory(self) -> None:
        fsid = "11111111-2222-3333-4444-555555555555"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            sys_devices = root / "devices"
            sys_devices.mkdir(parents=True)
            sysfs_btrfs = root / "fs" / "btrfs"
            block = root / "dev" / "block"
            block.mkdir(parents=True)
            target = sys_devices / "pci" / "block" / "sda"
            target.mkdir(parents=True)
            (target / "dev").write_text("8:0\n", encoding="ascii")
            (block / "8:0").symlink_to(target)
            fs_dir = sysfs_btrfs / fsid
            devices_dir = fs_dir / "devices"
            devices_dir.mkdir(parents=True)
            info_dir = fs_dir / "devinfo" / "1"
            info_dir.mkdir(parents=True)
            (info_dir / "missing").write_text("0\n", encoding="ascii")
            (info_dir / "in_fs_metadata").write_text("1\n", encoding="ascii")
            (devices_dir / "sda").symlink_to(target)
            output = (
                f"Label: none uuid: {fsid}\n"
                "Total devices 1 FS bytes used 100\n"
                "devid 1 size 1000 used 50 path /dev/available-alias\n"
            )
            fake = lambda _path: SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(8, 1))
            with patch.object(MODULE, "SYS_DEVICES", sys_devices), patch.object(MODULE, "SYS_DEV_BLOCK", block):
                found, complete, stats = MODULE.parse_btrfs_show_detailed(
                    output, stat_fn=fake, sysfs_root=sysfs_btrfs, devices_root=sys_devices
                )
            self.assertEqual(found, set())
            self.assertFalse(complete)
            self.assertEqual(stats["btrfs_sysfs_device_identity_mismatch_total"], 1)

    def test_report_contains_only_sanitized_aggregates_and_real_line_breaks(self) -> None:
        report = MODULE.render_report(
            collected_at="2026-12-23T15:00:00+00:00",
            mount_state="PASS", btrfs_state="PASS", config_state="PASS",
            controller_read="PASS", io_controller="YES", qos_state="PASS",
            result={
                "topology_complete": True, "device_count": 2,
                "effective_state": "PARTIAL", "bfq_supported_count": 1,
                "bfq_inactive_count": 1, "iocost_supported_count": 0,
                "iocost_inactive_count": 2, "scheduler_unknown_device_count": 0,
                "nodev_filesystem_catalog_read": "PASS",
                "nodev_filesystem_catalog_entries_total": 2,
                "mount_stats": {
                    "mountinfo_entries_total": 10,
                    "mountinfo_logical_skipped_total": 3,
                    "mountinfo_nodev_skipped_total": 0,
                },
                "btrfs_stats": {
                    "btrfs_filesystems_total": 1,
                    "btrfs_devices_declared_total": 2,
                },
                "btrfs_inventory_complete": True,
                "mapping_failures": {"mapping_loop_backing_unknown_total": 0},
                "private_device_path": "/dev/sda",
            },
            complete=True,
        )
        for forbidden in ("/dev/sda", "259:0", "UUID=", "/home/user", "nvme0n1"):
            self.assertNotIn(forbidden, report)
        self.assertIn("backing_device_count: 2", report)
        self.assertIn("proportional_io_capacity: PARTIAL", report)
        self.assertIn("mountinfo_logical_skipped_total: 3", report)
        self.assertIn("nodev_filesystem_catalog_read: PASS", report)
        self.assertIn("nodev_filesystem_catalog_entries_total: 2", report)
        self.assertIn("mountinfo_nodev_skipped_total: 0", report)
        self.assertIn("mountinfo_unresolved_device_entry_missing_total: 0", report)
        self.assertIn("btrfs_inventory_path_missing_total: 0", report)
        self.assertIn("btrfs_sysfs_recovered_filesystems_total: 0", report)
        self.assertIn("mountinfo_unresolved_fs_ext4_total: 0", report)
        self.assertIn("btrfs_devices_declared_total: 2", report)
        self.assertIn("device_numbers_or_major_minor_written: NO", report)
        self.assertIn("filesystem_names_or_types_written: NO", report)
        self.assertIn("filesystem_catalog_content_written: NO", report)
        self.assertEqual(report.splitlines()[0], "DIAGNOSTICO SANITIZADO — CAPACIDADE DE CONTROLE PROPORCIONAL DE IO")
        self.assertGreater(len(report.splitlines()), 20)
        self.assertNotIn("\\n", report)


if __name__ == "__main__":
    unittest.main()
