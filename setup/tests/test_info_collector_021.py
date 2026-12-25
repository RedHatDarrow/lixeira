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
COLLECTOR_PATH=PROJECT/"tools"/"info"/"021_diagnosticar_psi_io_unidades_readonly.py"
SPEC=importlib.util.spec_from_file_location("io_psi_unit_diagnostic",COLLECTOR_PATH)
if SPEC is None or SPEC.loader is None: raise RuntimeError("Unable to load I/O PSI diagnostic")
MODULE=importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name]=MODULE
SPEC.loader.exec_module(MODULE)

class FakeClock:
 def __init__(self): self.value=0.0
 def __call__(self): return self.value
 def advance(self,value): self.value+=value

def psi(some10,full10,some300,full300,some_total,full_total):
 return {
  "some":{"avg10":some10,"avg60":some300,"avg300":some300,"total":some_total},
  "full":{"avg10":full10,"avg60":full300,"avg300":full300,"total":full_total},
 }

class IoPsiUnitDiagnosticTests(unittest.TestCase):
 def test_duration_and_interval_ranges_are_checked_before_host_access(self):
  parser=MODULE.build_argument_parser()
  self.assertEqual(parser.parse_args([]).duration_seconds,600)
  self.assertEqual(parser.parse_args([]).interval_seconds,10)
  for value in (299,901,-1,True,False,"600"):
   with self.subTest(value=value),self.assertRaises(ValueError):
    MODULE.validate_duration_seconds(value)
  for value in (4,31,-1,True,False,"10"):
   with self.subTest(value=value),self.assertRaises(ValueError):
    MODULE.validate_interval_seconds(value)
  with patch.object(MODULE.os,"getuid") as getuid,self.assertRaises(ValueError):
   MODULE.collect_observation(duration_seconds=901)
  getuid.assert_not_called()

 def test_proc_pressure_read_is_allowlisted_and_parsed(self):
  class FakeBase:
   DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY
   FILE_FLAGS=os.O_RDONLY
   parse_psi=staticmethod(lambda raw: {"some":{"avg10":1.0,"avg60":2.0,"avg300":3.0,"total":4}} if raw else None)
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); (root/"io").write_text("psi")
   with patch.object(MODULE,"PROC_PRESSURE_ROOT",root):
    state,value=MODULE.read_proc_pressure(FakeBase(),"io")
  self.assertEqual(state,"PASS")
  self.assertEqual(value["some"]["total"],4)
  with self.assertRaises(ValueError):
   MODULE.read_proc_pressure(FakeBase(),"other")

 def test_marker_parser_accepts_only_fixed_codes(self):
  for value in ("0\n","1\n","2\n","3\n"):
   self.assertIn(MODULE.parse_marker_line(value),{0,1,2,3})
  self.assertEqual(MODULE.parse_marker_line("q\n"),"QUIT")
  self.assertEqual(MODULE.parse_marker_line("Q\n"),"QUIT")
  for value in ("4\n","10\n","lag\n","1 note\n",""):
   self.assertIsNone(MODULE.parse_marker_line(value))

 def test_state_bucket_keeps_missing_unavailable_invalid_and_unsafe_distinct(self):
  self.assertEqual(MODULE.state_bucket("PASS"),"pass")
  self.assertEqual(MODULE.state_bucket("MISSING"),"missing")
  self.assertEqual(MODULE.state_bucket("UNAVAILABLE"),"unavailable")
  self.assertEqual(MODULE.state_bucket("INVALID"),"invalid")
  self.assertEqual(MODULE.state_bucket("UNSAFE_PATH"),"unsafe")
  self.assertEqual(MODULE.state_bucket("OUTPUT_LIMIT"),"other")

 def test_percentile_and_unit_aggregation_do_not_sum_overlapping_cgroups(self):
  base=type("Base",(),{
   "safe_control_group":staticmethod(lambda cg,root: ("safe",) if cg.startswith("/") else None),
   "read_cgroup_file":staticmethod(lambda cg,name,expected_root=None:(
    "PASS","some avg10=95 avg60=90 avg300=80 total=9000000\nfull avg10=94 avg60=89 avg300=79 total=8900000\n"
   )),
   "parse_psi":staticmethod(lambda raw:psi(95,94,80,79,9000000,8900000)),
  })()
  targets=[
   {"unit_type":"SERVICE","group":"INTERACTIVE","control_group":"/cg/a","safe":True,"unit_key":("service","private-a")},
   {"unit_type":"SERVICE","group":"INTERACTIVE","control_group":"/cg/b","safe":True,"unit_key":("service","private-b")},
  ]
  rows=MODULE.aggregate_unit_sample(targets,base,"/cg",{})
  row=next(x for x in rows if x["unit_type"]=="SERVICE" and x["group"]=="INTERACTIVE")
  self.assertEqual(row["baseline_unique_cgroups"],"2")
  self.assertEqual(row["duplicate_cgroup_aliases"],"0")
  self.assertEqual(row["io_pressure_pass"],"2")
  self.assertEqual(row["full_avg10_ge90_units"],"2")
  self.assertEqual(row["max_full_delta_usec"],"UNAVAILABLE")
  self.assertNotIn("private-a",str(rows))
  self.assertNotIn("private-b",str(rows))

 def test_cpu_psi_full_is_not_applicable(self):
  parsed={"some":{"avg10":1.0,"avg60":2.0,"avg300":3.0,"total":100}}
  row=MODULE.build_global_row(1,0,"CPU","PASS",parsed,None)
  self.assertEqual(row["full_avg10"],"NOT_APPLICABLE")
  self.assertEqual(row["full_avg300"],"NOT_APPLICABLE")
  self.assertEqual(row["full_delta_usec"],"NOT_APPLICABLE")

 def test_duplicate_cgroups_are_sampled_once_and_group_conflicts_are_not_misattributed(self):
  base=type("Base",(),{
   "safe_control_group":staticmethod(lambda cg,root: ("safe",) if cg.startswith("/") else None)
  })()
  samples={"service":{
   "private-one":{"group":"INTERACTIVE","control_group":"/cg/shared"},
   "private-two":{"group":"INTERACTIVE","control_group":"/cg/shared"},
   "private-three":{"group":"GRAPHICAL","control_group":"/cg/shared"},
  },"scope":{}}
  targets=MODULE.make_unit_targets(samples,"/cg",base)
  self.assertEqual(len(targets),1)
  self.assertEqual(targets[0]["group"],"OTHER")
  self.assertTrue(targets[0]["ambiguous"])
  self.assertEqual(targets[0]["alias_count"],2)
  rows=MODULE.aggregate_unit_sample(targets,base,"/cg",{})
  row=next(x for x in rows if x["unit_type"]=="SERVICE" and x["group"]=="OTHER")
  self.assertEqual(row["baseline_unique_cgroups"],"1")
  self.assertEqual(row["duplicate_cgroup_aliases"],"2")
  self.assertEqual(row["ambiguous_cgroup_group"],"1")
  self.assertEqual(row["other"],"1")
  self.assertEqual(row["io_pressure_pass"],"0")
  self.assertNotIn("private-one",str(targets))
  self.assertNotIn("/cg/shared",str(rows))

 def test_identity_summary_reports_only_bucket_counts(self):
  before={"service":{"private-one":{"group":"INTERACTIVE","control_group":"/cg/a","invocation_id":"a"*32}},"scope":{}}
  after={"service":{"private-one":{"group":"INTERACTIVE","control_group":"/cg/a","invocation_id":"a"*32},
                    "private-two":{"group":"GRAPHICAL","control_group":"/cg/b","invocation_id":"b"*32}},"scope":{}}
  states={"service":"PASS","scope":"PASS"}
  result=MODULE.unit_identity_summary(before,after,states,states)
  self.assertEqual(result["service_INTERACTIVE"]["paired"],1)
  self.assertEqual(result["service_GRAPHICAL"]["new"],1)
  self.assertNotIn("private-one",str(result))

 def test_window_collects_multiple_series_and_sanitized_markers(self):
  clock=FakeClock()
  pending=["2\n"]
  def sample_once(index,elapsed):
   return {
    "global":[{"sample_index":str(index),"elapsed_ms":str(elapsed),"resource":"IO"}],
    "slices":[{"sample_index":str(index),"elapsed_ms":str(elapsed),"group":"APP_INTERACTIVE"}],
    "units":[{"sample_index":str(index),"elapsed_ms":str(elapsed),"unit_type":"SERVICE","group":"INTERACTIVE"}],
   }
  def waiter(_stream,timeout):
   if pending:
    clock.advance(.25)
    return pending.pop(0)
   clock.advance(timeout)
   return None
  result=MODULE.collect_window(sample_once=sample_once,duration_seconds=300,interval_seconds=30,
   input_stream=object(),clock=clock,waiter=waiter)
  self.assertEqual(result["sample_cycles"],11)
  self.assertEqual(len(result["series"]["global"]),11)
  self.assertEqual(len(result["series"]["slices"]),11)
  self.assertEqual(len(result["series"]["units"]),11)
  self.assertEqual(result["markers"][0]["severity"],2)
  self.assertEqual(result["markers"][0]["elapsed_ms"],250)
  self.assertEqual(result["stop_reason"],"DURATION_REACHED")

 def test_user_stop_and_invalid_text_are_not_preserved(self):
  clock=FakeClock()
  pending=["secret note\n","q\n"]
  def waiter(_stream,timeout):
   if pending:
    clock.advance(.5)
    return pending.pop(0)
   clock.advance(timeout)
   return None
  result=MODULE.collect_window(sample_once=lambda i,e:{"global":[],"slices":[],"units":[]},
   duration_seconds=300,interval_seconds=10,input_stream=object(),clock=clock,waiter=waiter)
  self.assertEqual(result["stop_reason"],"USER_STOP")
  self.assertEqual(result["invalid_marker_total"],1)
  self.assertEqual(result["markers"],[])
  self.assertNotIn("secret note",str(result))

 def test_report_never_emits_unit_names_or_paths(self):
  marker={"elapsed_ms":500,"after_sample_index":2,"severity":1}
  policy={"slices":{},"system_ancestors":{},"oomd":{}}
  series={
   "global":[{"sample_index":"1","elapsed_ms":"0","resource":"IO","read_state":"PASS","some_avg10":"90"}],
   "slices":[{"sample_index":"1","elapsed_ms":"0","group":"APP_INTERACTIVE","read_state":"PASS"}],
   "units":[{"sample_index":"1","elapsed_ms":"0","unit_type":"SERVICE","group":"INTERACTIVE",
     "baseline_unique_cgroups":"1","duplicate_cgroup_aliases":"0",
     "ambiguous_cgroup_group":"0","io_pressure_pass":"1"}],
  }
  window={"markers":[marker],"series":series,"sample_target_seconds":600,"sample_interval_seconds":10,
   "sample_window_ms":600000,"sample_cycles":61,"sample_skipped_intervals":0,
   "stop_reason":"DURATION_REACHED","input_state":"OPEN","invalid_marker_total":0}
  identity={"service_INTERACTIVE":{"baseline":1,"final":1,"paired":1,"new":0,"ended":0,
    "recreated":0,"group_changed":0,"identity_unverified":0}}
  summary={"unclassified_scopes":0,"service_query_failed":0,"scope_query_failed":0,
    "matched_units_total":1,"active_units_total":1}
  report=MODULE.render_report(collected_at="2026-12-25T00:00:00+00:00",environment="READY",
   catalogue_state="PASS",cgroup_state="READY",preflight_state="ALIGNED",postflight_state="ALIGNED",
   root_stable="YES",preflight=policy,postflight=policy,baseline_scan_states={"service":"PASS","scope":"PASS"},
   final_scan_states={"service":"PASS","scope":"PASS"},baseline_summary=summary,final_summary=summary,
   identities=identity,window=window,result_state="COMPLETE")
  self.assertIn("RESULTADO_COLETA: COMPLETE",report)
  self.assertIn("unit_names_or_dynamic_identifiers_written: NO",report)
  self.assertIn("global_keyboard_events_captured: NO",report)
  self.assertNotIn("private-one",report)
  self.assertNotIn("/cg/a",report)
  self.assertNotIn("secret note",report)

 def test_report_writer_is_private_and_rejects_symlink_path(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); report_dir=root/"log"/"info"
   report_dir.mkdir(parents=True,mode=0o700); report_dir.chmod(0o700)
   with patch.object(MODULE,"REPORT_DIR",report_dir):
    path=MODULE.write_report("safe\n")
   self.assertEqual(stat.S_IMODE(path.stat().st_mode),0o600)
   outside=root/"outside"; outside.mkdir(); link=root/"link"; link.symlink_to(outside,target_is_directory=True)
   with patch.object(MODULE,"REPORT_DIR",link/"reports"),self.assertRaisesRegex(OSError,"unsafe report path"):
    MODULE.write_report("not safe\n")
   self.assertFalse((outside/"reports").exists())

if __name__=="__main__": unittest.main()
