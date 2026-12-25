from __future__ import annotations
import importlib.util
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT=Path(__file__).resolve().parents[1]
COLLECTOR_PATH=PROJECT/"tools"/"info"/"020_observar_responsividade_readonly.py"
SPEC=importlib.util.spec_from_file_location("desktop_responsiveness_observer",COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None: raise RuntimeError("Unable to load responsiveness observer")
MODULE=importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name]=MODULE
SPEC.loader.exec_module(MODULE)

class FakeClock:
 def __init__(self): self.value=0.0
 def __call__(self): return self.value
 def advance(self,seconds): self.value+=seconds

def base_module(): return MODULE.load_base_collector()

def sample_snapshot(step=0):
 return {
  "memory_current":{"state":"PASS","value":1000+step},
  "memory_swap_current":{"state":"PASS","value":200+step},
  "memory_events":{"state":"PASS","value":{"low":step,"high":0,"max":0,"oom":0,"oom_kill":0}},
  "memory_events_local":{"state":"PASS","value":{"low":step,"high":0,"max":0,"oom":0,"oom_kill":0}},
  "memory_stat":{"state":"PASS","value":{"pgscan":step*10,"pgsteal":step*8,"workingset_refault_file":step*3}},
  "memory_pressure":{"state":"PASS","value":{
   "some":{"avg10":0.1,"avg60":0.2,"avg300":0.3,"total":step*100},
   "full":{"avg10":0.0,"avg60":0.0,"avg300":0.0,"total":step*10}}},
  "cpu_stat":{"state":"PASS","value":{"usage_usec":step*1000,"nr_throttled":step,"throttled_usec":step*5}},
  "cpu_pressure":{"state":"PASS","value":{
   "some":{"avg10":0.4,"avg60":0.3,"avg300":0.2,"total":step*200},
   "full":{"avg10":0.0,"avg60":0.0,"avg300":0.0,"total":0}}},
  "io_pressure":{"state":"MISSING","value":None},
  "io_stat":{"state":"MISSING","value":None},
 }

class DesktopResponsivenessObserverTests(unittest.TestCase):
 def test_duration_and_interval_are_bounded_before_host_access(self):
  parser=MODULE.build_argument_parser()
  self.assertEqual(parser.parse_args([]).duration_seconds,900)
  self.assertEqual(parser.parse_args([]).interval_seconds,10)
  self.assertEqual(parser.parse_args(["--duration-seconds","600","--interval-seconds","5"]).duration_seconds,600)
  for value in (299,1801,-1,True,False,"900"):
   with self.subTest(value=value),self.assertRaises(ValueError): MODULE.validate_duration_seconds(value)
  for value in (4,31,-1,True,False,"10"):
   with self.subTest(value=value),self.assertRaises(ValueError): MODULE.validate_interval_seconds(value)
  with patch.object(MODULE.os,"getuid") as getuid,self.assertRaises(ValueError):
   MODULE.collect_observation(duration_seconds=1801)
  getuid.assert_not_called()

 def test_marker_parser_accepts_only_fixed_codes(self):
  for value in ("0\n","1\n","2\n","3\n"): self.assertIn(MODULE.parse_marker_line(value),{0,1,2,3})
  self.assertEqual(MODULE.parse_marker_line("q\n"),"QUIT")
  self.assertEqual(MODULE.parse_marker_line("Q\n"),"QUIT")
  for value in ("4\n","12\n","1 free text\n","lag\n","","  "):
   with self.subTest(value=value): self.assertIsNone(MODULE.parse_marker_line(value))

 def test_io_pressure_extension_is_explicit_and_fixed(self):
  base=base_module()
  self.assertIn("io.pressure",base.CGROUP_FILES)
  self.assertNotIn("cmdline",base.CGROUP_FILES)

 def test_cgroup_sample_preserves_missing_without_zero_filling(self):
  base=base_module()
  class FakeBase:
   read_cgroup_file=staticmethod(lambda _cg,filename,expected_root=None:{
    "memory.current":("PASS","4096"),"memory.swap.current":("MISSING",""),
    "memory.events":("PASS","low 1\nhigh 0\nmax 0\noom 0\noom_kill 0\n"),
    "memory.events.local":("MISSING",""),
    "memory.stat":("PASS","pgscan 12\npgsteal 8\nworkingset_refault_file 4\n"),
    "memory.pressure":("PASS","some avg10=0.1 avg60=0.2 avg300=0.3 total=10\nfull avg10=0.0 avg60=0.0 avg300=0.0 total=0\n"),
    "cpu.stat":("PASS","usage_usec 100\nnr_throttled 2\nthrottled_usec 10\n"),
    "cpu.pressure":("PASS","some avg10=0.2 avg60=0.1 avg300=0.0 total=20\n"),
    "io.pressure":("MISSING",""),"io.stat":("MISSING",""),
   }[filename])
   parse_uint=staticmethod(base.parse_uint)
   parse_event_counters=staticmethod(base.parse_event_counters)
   parse_memory_stat=staticmethod(base.parse_memory_stat)
   parse_psi=staticmethod(base.parse_psi)
   parse_cpu_stat=staticmethod(base.parse_cpu_stat)
   parse_io_stat=staticmethod(base.parse_io_stat)
  snapshot=MODULE.read_cgroup_sample(FakeBase(),"/safe/user/group",expected_root="/safe/user/group")
  self.assertEqual(snapshot["memory_current"],{"state":"PASS","value":4096})
  self.assertEqual(snapshot["memory_swap_current"]["state"],"MISSING")
  self.assertEqual(snapshot["io_pressure"]["state"],"MISSING")
  self.assertIsNone(snapshot["io_pressure"]["value"])

 def test_counter_delta_distinguishes_baseline_missing_reset_and_delta(self):
  first=sample_snapshot(2); second=sample_snapshot(5)
  self.assertEqual(MODULE.counter_interval_delta(None,first,"cpu_stat","usage_usec"),"BASELINE")
  self.assertEqual(MODULE.counter_interval_delta(first,second,"cpu_stat","usage_usec"),"3000")
  self.assertEqual(MODULE.counter_interval_delta(first,second,"memory_events","low"),"3")
  self.assertEqual(MODULE.counter_interval_delta(first,second,"io_stat","rbytes"),"UNAVAILABLE")
  self.assertEqual(MODULE.counter_interval_delta(second,sample_snapshot(1),"cpu_stat","usage_usec"),"RESET")

 def test_sample_row_contains_only_fixed_group_and_numeric_metrics(self):
  row=MODULE.build_sample_row(2,10000,"APP_INTERACTIVE",sample_snapshot(2),sample_snapshot(5))
  self.assertEqual(row["group"],"APP_INTERACTIVE")
  self.assertEqual(row["memory_current_bytes"],"1005")
  self.assertEqual(row["cpu_usage_delta_usec"],"3000")
  self.assertEqual(row["memory_stat_pgscan_delta_pages"],"30")
  self.assertEqual(row["io_pressure_state"],"MISSING")
  self.assertEqual(row["io_pressure_some_avg10"],"UNAVAILABLE")
  self.assertNotIn("/user.slice",str(row))

 def test_periodic_window_collects_samples_and_user_markers(self):
  clock=FakeClock(); input_lines=["2\n"]; reads={code:0 for code in MODULE.GROUP_CODES}
  def reader(cg,root):
   self.assertTrue(cg.startswith("cg-")); self.assertEqual(root,"cg-root")
   group=cg[3:]; reads[group]+=1
   return sample_snapshot(reads[group])
  def waiter(_stream,timeout):
   if input_lines: clock.advance(0.25); return input_lines.pop(0)
   clock.advance(timeout); return None
  result=MODULE.collect_window(control_groups={code:f"cg-{code}" for code in MODULE.GROUP_CODES},
   expected_root="cg-root",duration_seconds=300,interval_seconds=30,sample_reader=reader,
   input_stream=object(),clock=clock,waiter=waiter)
  self.assertEqual(result["sample_cycles"],11)
  self.assertEqual(len(result["sample_rows"]),66)
  self.assertEqual(result["sample_window_ms"],300000)
  self.assertEqual(result["stop_reason"],"DURATION_REACHED")
  self.assertEqual(result["markers"][0]["severity"],2)
  self.assertEqual(result["markers"][0]["elapsed_ms"],250)
  self.assertNotIn("free text",str(result))

 def test_user_can_stop_early_and_invalid_input_is_not_preserved(self):
  clock=FakeClock(); lines=["private note\n","q\n"]
  def waiter(_stream,timeout):
   if lines: clock.advance(0.5); return lines.pop(0)
   clock.advance(timeout); return None
  result=MODULE.collect_window(control_groups={code:f"cg-{code}" for code in MODULE.GROUP_CODES},
   expected_root="cg-root",duration_seconds=300,interval_seconds=10,
   sample_reader=lambda _cg,_root:sample_snapshot(1),input_stream=object(),clock=clock,waiter=waiter)
  self.assertEqual(result["sample_cycles"],1)
  self.assertEqual(result["stop_reason"],"USER_STOP")
  self.assertEqual(result["invalid_marker_total"],1)
  self.assertEqual(result["markers"],[])
  self.assertNotIn("private note",str(result))

 def test_policy_snapshot_requires_slices_ancestors_and_oomd(self):
  class FakeBase: SYSTEM_ANCESTOR_CODES=("USER_SLICE","USER_UID_SLICE","USER_MANAGER_SERVICE")
  snapshot={"root_state":"READY",
   "slices":{code:{"query_state":"PASS","policy_state":"ALIGNED","path_state":"ALIGNED"} for code in MODULE.GROUP_CODES},
   "system_ancestors":{code:{"query_state":"PASS","policy_state":"ALIGNED"} for code in FakeBase.SYSTEM_ANCESTOR_CODES},
   "oomd":{"topology":"EXPECTED"}}
  self.assertEqual(MODULE.policy_snapshot_state(FakeBase,snapshot),"ALIGNED")
  snapshot["slices"]["APP_INTERACTIVE"]["policy_state"]="DIVERGENT"
  self.assertEqual(MODULE.policy_snapshot_state(FakeBase,snapshot),"REVIEW_REQUIRED")

 def test_report_does_not_emit_paths_or_free_text(self):
  policy={"slices":{code:{"query_state":"PASS","policy_state":"ALIGNED","path_state":"ALIGNED"} for code in MODULE.GROUP_CODES},
   "system_ancestors":{code:{"query_state":"PASS","policy_state":"ALIGNED"} for code in ("USER_SLICE","USER_UID_SLICE","USER_MANAGER_SERVICE")},
   "oomd":{"state":"PASS","topology":"EXPECTED","memory_count":1,"swap_count":0}}
  window={"sample_target_seconds":300,"sample_interval_seconds":10,"sample_window_ms":300000,
   "sample_cycles":1,"sample_rows":[MODULE.build_sample_row(1,0,"APP_INTERACTIVE",None,sample_snapshot(1))],
   "sample_skipped_intervals":0,"markers":[{"elapsed_ms":5000,"after_sample_index":1,"severity":2}],
   "invalid_marker_total":0,"input_state":"OPEN","stop_reason":"DURATION_REACHED"}
  report=MODULE.render_report(collected_at="2026-12-24T00:00:00+00:00",environment="READY",
   catalogue_state="PASS",cgroup_state="READY",preflight_state="ALIGNED",postflight_state="ALIGNED",
   root_path_stable="YES",preflight=policy,postflight=policy,window=window,result_state="COMPLETE")
  self.assertIn("RESULTADO_COLETA: COMPLETE",report)
  self.assertIn("user_marker_2_noticeable_lag_total: 1",report)
  self.assertIn("io_pressure_state",report)
  self.assertIn("memory_stat_pgscan_delta_pages",report)
  self.assertIn("user_free_text_written: NO",report)
  self.assertNotIn("/user.slice",report)
  self.assertNotIn("1000",report)
  self.assertNotIn("private note",report)

 def test_report_writer_is_private_unique_and_rejects_symlink_path(self):
  with tempfile.TemporaryDirectory() as temporary:
   root=Path(temporary); report_dir=root/"log"/"info"
   report_dir.mkdir(parents=True,mode=0o700); report_dir.chmod(0o700)
   with patch.object(MODULE,"REPORT_DIR",report_dir):
    first=MODULE.write_report("sanitized\n"); second=MODULE.write_report("sanitized\n")
   self.assertNotEqual(first,second)
   self.assertEqual(stat.S_IMODE(first.stat().st_mode),0o600)
   outside=root/"outside"; outside.mkdir(); link=root/"link"
   link.symlink_to(outside,target_is_directory=True)
   with patch.object(MODULE,"REPORT_DIR",link/"reports"),self.assertRaisesRegex(OSError,"unsafe report path"):
    MODULE.write_report("must not be written\n")
   self.assertFalse((outside/"reports").exists())

if __name__=="__main__": unittest.main()
