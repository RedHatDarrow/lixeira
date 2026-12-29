from __future__ import annotations
import importlib.util,os,stat,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]
S=importlib.util.spec_from_file_location("probe_dir_readonly",P/"tools/info/024_inspecionar_diretorios_probe_app_scope.py")
if S is None or S.loader is None: raise RuntimeError("collector unavailable")
M=importlib.util.module_from_spec(S); sys.modules[S.name]=M; S.loader.exec_module(M)

class ProbeDirectoryTests(unittest.TestCase):
 def test_directory_states_and_target_metadata(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t); (p/"empty").mkdir(); (p/"occupied").mkdir(); (p/"occupied/private-name").write_text("secret")
   (p/"target").mkdir(); (p/"link").symlink_to(p/"target",target_is_directory=True); (p/"file").write_text("x")
   self.assertEqual(M.state(p/"empty")[0],"EMPTY")
   self.assertEqual(M.state(p/"occupied","private-name")[2],"REGULAR")
   self.assertEqual(M.state(p/"occupied","missing")[2],"ABSENT")
   self.assertEqual(M.state(p/"link")[0],"SYMLINK")
   self.assertEqual(M.state(p/"file")[0],"NOT_DIRECTORY")
 def test_dynamic_pattern_classifies_only_expected_tokens(self):
  self.assertTrue(any(cat=="generic_unit" and pat.fullmatch("app-scopeprobe-generic-0123456789ab.scope.d") for cat,pat in M.DYNAMIC))
  self.assertIsNone(next((cat for cat,pat in M.DYNAMIC if pat.fullmatch("app-scopeprobe-generic-private.scope.d")),None))
 def test_report_aggregates_without_names_or_contents(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t); (p/"app-.scope.d").mkdir(); (p/"app-.scope.d/private.conf").write_text("secret-content")
   (p/"app-scopeprobe-interactive-.scope.d").mkdir(); (p/"app-scopeprobe-interactive-.scope.d/90-cachyos-app-policy.conf").touch()
   d=p/"app-scopeprobe-generic-0123456789ab.scope.d"; d.mkdir(); (d/"leftover").touch()
   old=M.SYSTEMD_DIR
   try:
    M.SYSTEMD_DIR=p
    data=M.collect(); report=M.render(data,"2026-12-29T00:00:00Z")
   finally: M.SYSTEMD_DIR=old
   self.assertEqual(data["generic_scope_dropin_state"],"NONEMPTY")
   self.assertEqual(data["generic_scope_dropin_expected_file_state"],"ABSENT")
   self.assertEqual(data["dynamic_generic_unit_nonempty"],1)
   for x in ("private.conf","secret-content","leftover","0123456789ab",str(p)): self.assertNotIn(x,report)
 def test_report_writer_private_and_symlink_safe(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t); dest=root/"log/info"; dest.mkdir(parents=True,mode=0o700)
   with patch.object(M,"REPORT_DIR",dest):
    one=M.write_report("safe"); two=M.write_report("safe")
   self.assertNotEqual(one,two); self.assertEqual(stat.S_IMODE(one.stat().st_mode),0o600)
   outside=root/"outside"; outside.mkdir(); link=root/"link"; link.symlink_to(outside,target_is_directory=True)
   with patch.object(M,"REPORT_DIR",link/"reports"):
    with self.assertRaisesRegex(OSError,"unsafe report path"): M.write_report("no")

if __name__=="__main__": unittest.main()
