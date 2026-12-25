#!/usr/bin/env python3
"""Continuous, sanitized observation of desktop responsiveness signals."""
from __future__ import annotations
import argparse
import csv
import importlib.util
import io
import os
import pwd
import select
import stat
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT=Path(__file__).absolute().parents[2]
BASE_COLLECTOR_PATH=PROJECT_ROOT/"tools"/"info"/"016_auditar_runtime_politica_apps_readonly.py"
REPORT_DIR=PROJECT_ROOT/"log"/"info"
REPORT_PREFIX="024_observar_responsividade"
CGROUP_ROOT=Path("/sys/fs/cgroup")
GROUP_CODES=("ROOT","SESSION","APP","APP_GRAPHICAL","APP_INTERACTIVE","SESSION_GRAPHICAL")
SAMPLE_FILES=(
 ("memory_current","memory.current","parse_uint"),
 ("memory_swap_current","memory.swap.current","parse_uint"),
 ("memory_events","memory.events","parse_event_counters"),
 ("memory_events_local","memory.events.local","parse_event_counters"),
 ("memory_stat","memory.stat","parse_memory_stat"),
 ("memory_pressure","memory.pressure","parse_psi"),
 ("cpu_stat","cpu.stat","parse_cpu_stat"),
 ("cpu_pressure","cpu.pressure","parse_psi"),
 ("io_pressure","io.pressure","parse_psi"),
 ("io_stat","io.stat","parse_io_stat"),
)
SEVERITY_LABELS={0:"NORMAL",1:"MINOR_DELAY",2:"NOTICEABLE_LAG",3:"SEVERE_STALL"}
DEFAULT_DURATION_SECONDS=900
MIN_DURATION_SECONDS=300
MAX_DURATION_SECONDS=1800
DEFAULT_INTERVAL_SECONDS=10
MIN_INTERVAL_SECONDS=5
MAX_INTERVAL_SECONDS=30
SAMPLE_COLUMNS=(
 "sample_index","elapsed_ms","group",
 "memory_current_state","memory_current_bytes",
 "memory_swap_current_state","memory_swap_current_bytes",
 "memory_pressure_state",
 "memory_pressure_some_avg10","memory_pressure_some_avg300",
 "memory_pressure_full_avg10","memory_pressure_full_avg300",
 "memory_pressure_some_delta_usec","memory_pressure_full_delta_usec",
 "cpu_pressure_state",
 "cpu_pressure_some_avg10","cpu_pressure_some_avg300",
 "cpu_pressure_full_avg10","cpu_pressure_full_avg300",
 "cpu_pressure_some_delta_usec","cpu_pressure_full_delta_usec",
 "io_pressure_state",
 "io_pressure_some_avg10","io_pressure_some_avg300",
 "io_pressure_full_avg10","io_pressure_full_avg300",
 "io_pressure_some_delta_usec","io_pressure_full_delta_usec",
 "cpu_stat_state","cpu_usage_delta_usec","cpu_nr_throttled_delta","cpu_throttled_usec_delta",
 "memory_events_state","memory_events_low_delta","memory_events_high_delta",
 "memory_events_max_delta","memory_events_oom_delta","memory_events_oom_kill_delta",
 "memory_events_local_state","memory_events_local_low_delta","memory_events_local_high_delta",
 "memory_events_local_max_delta","memory_events_local_oom_delta","memory_events_local_oom_kill_delta",
 "memory_stat_state","memory_stat_pgscan_delta_pages","memory_stat_pgsteal_delta_pages",
 "memory_stat_workingset_refault_file_delta_pages",
 "io_stat_state","io_read_bytes_delta","io_write_bytes_delta","io_read_ops_delta","io_write_ops_delta",
)

def validate_duration_seconds(seconds:int)->int:
 if isinstance(seconds,bool) or not isinstance(seconds,int) or not MIN_DURATION_SECONDS<=seconds<=MAX_DURATION_SECONDS:
  raise ValueError("duration outside allowed integer range")
 return seconds

def validate_interval_seconds(seconds:int)->int:
 if isinstance(seconds,bool) or not isinstance(seconds,int) or not MIN_INTERVAL_SECONDS<=seconds<=MAX_INTERVAL_SECONDS:
  raise ValueError("interval outside allowed integer range")
 return seconds

def parse_bounded_integer(value:str,*,label:str,minimum:int,maximum:int)->int:
 try: number=int(value,10)
 except (TypeError,ValueError) as exc: raise argparse.ArgumentTypeError(f"{label} must be an integer") from exc
 if not minimum<=number<=maximum: raise argparse.ArgumentTypeError(f"{label} must be between {minimum} and {maximum}")
 return number

def parse_marker_line(line:str)->int|str|None:
 if not isinstance(line,str): return None
 value=line.strip()
 if value in {"0","1","2","3"}: return int(value)
 if value.casefold()=="q": return "QUIT"
 return None

def load_base_collector()->Any:
 if BASE_COLLECTOR_PATH.is_symlink() or not BASE_COLLECTOR_PATH.is_file(): raise RuntimeError("base collector unavailable")
 spec=importlib.util.spec_from_file_location("responsiveness_runtime_base_016",BASE_COLLECTOR_PATH)
 if spec is None or spec.loader is None: raise RuntimeError("base collector unavailable")
 module=importlib.util.module_from_spec(spec)
 sys.modules[spec.name]=module
 spec.loader.exec_module(module)
 module.CGROUP_FILES=frozenset((*module.CGROUP_FILES,"io.pressure"))
 return module

def query_policy_snapshot(base:Any,uid:int,env:dict[str,str])->dict[str,Any]:
 ancestors=base.query_system_ancestors(uid,env=env)
 slices={code:base.query_slice(code,env=env) for code in GROUP_CODES}
 root_cgroup=slices.get("ROOT",{}).get("control_group","")
 if base.safe_control_group(root_cgroup) is not None:
  base.validate_slice_paths(slices,root_cgroup)
  oomd=base.query_oomd(env,root_cgroup,slices.get("APP",{}).get("control_group",""))
  root_state="READY"
 else:
  oomd={"state":"NOT_RUN","topology":"UNVERIFIED","memory_count":None,"swap_count":None}
  root_state="UNAVAILABLE"
 return {"system_ancestors":ancestors,"slices":slices,"root_cgroup":root_cgroup,"root_state":root_state,"oomd":oomd}

def policy_snapshot_state(base:Any,snapshot:dict[str,Any])->str:
 if snapshot.get("root_state")!="READY": return "REVIEW_REQUIRED"
 for code in GROUP_CODES:
  item=snapshot.get("slices",{}).get(code,{})
  if item.get("query_state")!="PASS" or item.get("policy_state")!="ALIGNED" or item.get("path_state")!="ALIGNED":
   return "REVIEW_REQUIRED"
 for code in base.SYSTEM_ANCESTOR_CODES:
  item=snapshot.get("system_ancestors",{}).get(code,{})
  if item.get("query_state")!="PASS" or item.get("policy_state")!="ALIGNED": return "REVIEW_REQUIRED"
 return "ALIGNED" if snapshot.get("oomd",{}).get("topology")=="EXPECTED" else "REVIEW_REQUIRED"

def empty_sample(state:str="UNAVAILABLE")->dict[str,dict[str,Any]]:
 return {name:{"state":state,"value":None} for name,_file,_parser in SAMPLE_FILES}

def read_cgroup_sample(base:Any,control_group:str,*,expected_root:str)->dict[str,dict[str,Any]]:
 result={}
 for name,filename,parser_name in SAMPLE_FILES:
  state,raw=base.read_cgroup_file(control_group,filename,expected_root=expected_root)
  value=None
  if state=="PASS":
   value=getattr(base,parser_name)(raw)
   if value is None: state="INVALID"
  result[name]={"state":state,"value":value}
 return result

def metric_state(snapshot:dict[str,Any],metric:str)->str:
 item=snapshot.get(metric,{})
 state=item.get("state","UNAVAILABLE") if isinstance(item,dict) else "UNAVAILABLE"
 return state if isinstance(state,str) else "UNAVAILABLE"

def metric_value_text(snapshot:dict[str,Any],metric:str)->str:
 item=snapshot.get(metric,{})
 if not isinstance(item,dict) or item.get("state")!="PASS": return "UNAVAILABLE"
 value=item.get("value")
 return str(value) if isinstance(value,int) and not isinstance(value,bool) else "UNAVAILABLE"

def nested_value(value:Any,path:tuple[str,...])->Any:
 current=value
 for key in path:
  if not isinstance(current,dict): return None
  current=current.get(key)
 return current

def counter_interval_delta(previous:dict[str,Any]|None,current:dict[str,Any],metric:str,*path:str)->str:
 if previous is None: return "BASELINE"
 before=previous.get(metric,{})
 after=current.get(metric,{})
 if not isinstance(before,dict) or not isinstance(after,dict) or before.get("state")!="PASS" or after.get("state")!="PASS":
  return "UNAVAILABLE"
 start=nested_value(before.get("value"),path)
 end=nested_value(after.get("value"),path)
 if not isinstance(start,int) or isinstance(start,bool) or not isinstance(end,int) or isinstance(end,bool): return "UNAVAILABLE"
 if end<start: return "RESET"
 return str(end-start)

def pressure_average_text(snapshot:dict[str,Any],metric:str,kind:str,average:str)->str:
 item=snapshot.get(metric,{})
 if not isinstance(item,dict) or item.get("state")!="PASS": return "UNAVAILABLE"
 value=nested_value(item.get("value"),(kind,average))
 return f"{value:.3f}" if isinstance(value,(int,float)) and not isinstance(value,bool) else "UNAVAILABLE"

def build_sample_row(index:int,elapsed_ms:int,group:str,previous:dict[str,Any]|None,current:dict[str,Any])->dict[str,str]:
 row={"sample_index":str(index),"elapsed_ms":str(max(0,elapsed_ms)),"group":group}
 metrics=("memory_current","memory_swap_current","memory_events","memory_events_local","memory_stat","memory_pressure","cpu_stat","cpu_pressure","io_pressure","io_stat")
 for metric in metrics: row[f"{metric}_state"]=metric_state(current,metric)
 row["memory_current_bytes"]=metric_value_text(current,"memory_current")
 row["memory_swap_current_bytes"]=metric_value_text(current,"memory_swap_current")
 for metric in ("memory_pressure","cpu_pressure","io_pressure"):
  for kind in ("some","full"):
   for avg in ("avg10","avg300"): row[f"{metric}_{kind}_{avg}"]=pressure_average_text(current,metric,kind,avg)
   row[f"{metric}_{kind}_delta_usec"]=counter_interval_delta(previous,current,metric,kind,"total")
 for output,source in (("cpu_usage_delta_usec","usage_usec"),("cpu_nr_throttled_delta","nr_throttled"),("cpu_throttled_usec_delta","throttled_usec")):
  row[output]=counter_interval_delta(previous,current,"cpu_stat",source)
 for event in ("low","high","max","oom","oom_kill"):
  row[f"memory_events_{event}_delta"]=counter_interval_delta(previous,current,"memory_events",event)
  row[f"memory_events_local_{event}_delta"]=counter_interval_delta(previous,current,"memory_events_local",event)
 for counter in ("pgscan","pgsteal","workingset_refault_file"):
  row[f"memory_stat_{counter}_delta_pages"]=counter_interval_delta(previous,current,"memory_stat",counter)
 for output,source in (("io_read_bytes_delta","rbytes"),("io_write_bytes_delta","wbytes"),("io_read_ops_delta","rios"),("io_write_ops_delta","wios")):
  row[output]=counter_interval_delta(previous,current,"io_stat",source)
 return {field:row.get(field,"UNAVAILABLE") for field in SAMPLE_COLUMNS}

def wait_for_input(stream:Any,timeout:float)->str|None:
 if stream is None:
  time.sleep(max(0.0,timeout))
  return None
 try: ready,_writable,_errors=select.select([stream],[],[],max(0.0,timeout))
 except (OSError,ValueError): return ""
 if not ready: return None
 return stream.readline(4097)

def collect_window(*,control_groups:dict[str,str],expected_root:str,duration_seconds:int,interval_seconds:int,
 sample_reader:Callable[[str,str],dict[str,Any]],input_stream:Any=None,clock:Callable[[],float]=time.monotonic,
 waiter:Callable[[Any,float],str|None]=wait_for_input,progress:Callable[[int,int],None]|None=None)->dict[str,Any]:
 duration=validate_duration_seconds(duration_seconds)
 interval=validate_interval_seconds(interval_seconds)
 started=clock()
 deadline=started+duration
 previous_by_group={}
 rows=[]
 markers=[]
 sample_cycles=0
 skipped=0
 invalid_markers=0
 input_open=input_stream is not None
 input_state="OPEN" if input_open else "NOT_USED"
 stop_reason="DURATION_REACHED"
 def capture_cycle():
  nonlocal sample_cycles
  next_previous={}
  index=sample_cycles+1
  for group in GROUP_CODES:
   cg=control_groups.get(group,"")
   snapshot=sample_reader(cg,expected_root) if cg else empty_sample()
   elapsed=round((clock()-started)*1000)
   rows.append(build_sample_row(index,elapsed,group,previous_by_group.get(group),snapshot))
   next_previous[group]=snapshot
  previous_by_group.update(next_previous)
  sample_cycles+=1
  if progress is not None: progress(sample_cycles,max(0,round((clock()-started)*1000)))
 try:
  capture_cycle()
  next_due=min(started+interval,deadline)
  while True:
   now=clock()
   if now<next_due:
    try: line=waiter(input_stream if input_open else None,next_due-now)
    except KeyboardInterrupt:
     stop_reason="INTERRUPTED"
     break
    if line=="":
     input_open=False
     input_state="CLOSED"
     continue
    if line is None: continue
    marker=parse_marker_line(line)
    if marker=="QUIT":
     stop_reason="USER_STOP"
     break
    if marker is None: invalid_markers+=1
    else: markers.append({"elapsed_ms":max(0,round((clock()-started)*1000)),"after_sample_index":sample_cycles,"severity":marker})
    continue
   capture_cycle()
   now=clock()
   if now>=deadline: break
   next_due+=interval
   while next_due<now and next_due<deadline:
    next_due+=interval
    skipped+=1
   if next_due>deadline: next_due=deadline
 except KeyboardInterrupt:
  stop_reason="INTERRUPTED"
 ended=clock()
 return {
  "sample_cycles":sample_cycles,"sample_rows":rows,"sample_window_ms":max(0,round((ended-started)*1000)),
  "sample_skipped_intervals":skipped,"markers":markers,"invalid_marker_total":invalid_markers,
  "input_state":input_state,"stop_reason":stop_reason,"sample_target_seconds":duration,"sample_interval_seconds":interval,
 }

def policy_state_lines(lines:list[str],prefix:str,snapshot:dict[str,Any])->None:
 slices=snapshot.get("slices",{})
 for code in GROUP_CODES:
  item=slices.get(code,{})
  lines.extend([f"{prefix}_slice_{code.lower()}_query: {item.get('query_state','NOT_RUN')}",
   f"{prefix}_slice_{code.lower()}_policy: {item.get('policy_state','UNVERIFIED')}",
   f"{prefix}_slice_{code.lower()}_path: {item.get('path_state','UNVERIFIED')}"])
 ancestors=snapshot.get("system_ancestors",{})
 for code in ("USER_SLICE","USER_UID_SLICE","USER_MANAGER_SERVICE"):
  item=ancestors.get(code,{})
  lines.extend([f"{prefix}_system_{code.lower()}_query: {item.get('query_state','NOT_RUN')}",
   f"{prefix}_system_{code.lower()}_policy: {item.get('policy_state','UNVERIFIED')}"])
 oomd=snapshot.get("oomd",{})
 lines.extend([f"{prefix}_oomd_state: {oomd.get('state','NOT_RUN')}",
  f"{prefix}_oomd_topology: {oomd.get('topology','UNVERIFIED')}",
  f"{prefix}_oomd_memory_monitor_count: {oomd.get('memory_count','UNAVAILABLE')}",
  f"{prefix}_oomd_swap_monitor_count: {oomd.get('swap_count','UNAVAILABLE')}"])

def render_sample_table(rows:list[dict[str,str]])->str:
 buffer=io.StringIO()
 writer=csv.writer(buffer,delimiter="\t",lineterminator="\n")
 writer.writerow(SAMPLE_COLUMNS)
 for row in rows: writer.writerow([row.get(field,"UNAVAILABLE") for field in SAMPLE_COLUMNS])
 return buffer.getvalue().rstrip("\n")

def render_report(*,collected_at:str,environment:str,catalogue_state:str,cgroup_state:str,preflight_state:str,
 postflight_state:str,root_path_stable:str,preflight:dict[str,Any],postflight:dict[str,Any],
 window:dict[str,Any],result_state:str)->str:
 markers=window.get("markers",[])
 counts={severity:sum(1 for marker in markers if marker.get("severity")==severity) for severity in SEVERITY_LABELS}
 lines=["AVALIAÇÃO OBSERVACIONAL SANITIZADA — RESPONSIVIDADE DO DESKTOP",f"Coletado em UTC: {collected_at}",
  "Escopo: cgroup v2 e PSI nas seis categorias fixas de slice do user manager.","",
  "PRÉ-CONDIÇÕES E VALIDAÇÃO DE POLÍTICA",f"user_manager_environment: {environment}",
  f"catalogue_validation: {catalogue_state}",f"cgroup_v2: {cgroup_state}",
  f"policy_preflight: {preflight_state}",f"policy_postflight: {postflight_state}",
  f"root_cgroup_path_stable: {root_path_stable}"]
 policy_state_lines(lines,"preflight",preflight)
 policy_state_lines(lines,"postflight",postflight)
 rows=window.get("sample_rows",[])
 lines.extend(["","JANELA E MARCADORES",f"sample_target_seconds: {window.get('sample_target_seconds',0)}",
  f"sample_interval_seconds: {window.get('sample_interval_seconds',0)}",
  f"sample_window_ms: {window.get('sample_window_ms',0)}",f"sample_cycles: {window.get('sample_cycles',0)}",
  f"sample_rows: {len(rows)}",f"sample_skipped_intervals: {window.get('sample_skipped_intervals',0)}",
  f"sampling_stop_reason: {window.get('stop_reason','NOT_RUN')}",f"marker_input_state: {window.get('input_state','NOT_RUN')}",
  f"invalid_marker_total: {window.get('invalid_marker_total',0)}",f"user_markers_total: {len(markers)}"])
 for severity,label in SEVERITY_LABELS.items(): lines.append(f"user_marker_{severity}_{label.lower()}_total: {counts[severity]}")
 lines.extend(["","MARCADORES VOLUNTÁRIOS","0 = normal/responsivo; 1 = pequeno atraso; 2 = lentidão perceptível; 3 = travamento severo; q = encerrar.",
  "Cada marcador registra apenas categoria numérica, tempo transcorrido e índice da última amostra."])
 for index,marker in enumerate(markers,1):
  severity=marker.get("severity")
  lines.append(f"marker_{index:04d}: elapsed_ms={marker.get('elapsed_ms','UNAVAILABLE')} after_sample_index={marker.get('after_sample_index','UNAVAILABLE')} severity={severity}:{SEVERITY_LABELS.get(severity,'UNAVAILABLE')}")
 lines.extend(["","RESUMO DE DISPONIBILIDADE POR GRUPO"])
 for group in GROUP_CODES:
  group_rows=[row for row in rows if row.get("group")==group]
  lines.append(f"{group.lower()}_sample_rows: {len(group_rows)}")
  for metric in ("memory_current","memory_swap_current","memory_pressure","cpu_pressure","io_pressure","cpu_stat","memory_events","memory_events_local","memory_stat","io_stat"):
   for state in ("PASS","MISSING","UNAVAILABLE","INVALID","UNSAFE_PATH","OTHER"):
    count=sum(1 for row in group_rows if row.get(f"{metric}_state")==state)
    if count: lines.append(f"{group.lower()}_{metric}_{state.lower()}_samples: {count}")
 lines.extend(["","SÉRIE TEMPORAL — UMA LINHA POR AMOSTRA E GRUPO",
  "Campos indisponíveis, leituras MISSING e resets permanecem identificados como texto; não são convertidos em zero.",
  render_sample_table(rows),"","GARANTIAS DE PRIVACIDADE E ESCOPO",
  "processes_enumerated: NO","pids_or_process_names_read_or_written: NO",
  "command_lines_or_environment_read_or_written: NO","unit_names_or_dynamic_identifiers_written: NO",
  "cgroup_paths_or_user_ids_written: NO","device_numbers_or_device_names_written: NO",
  "raw_cgroup_contents_or_systemd_output_written: NO","user_free_text_written: NO",
  "global_keyboard_events_captured: NO","only_fixed_numeric_user_markers_recorded: YES",
  "install_rollback_recovery_or_daemon_reload_attempted: NO",
  "unit_start_stop_restart_or_property_set_attempted: NO",
  "persistent_configuration_changed: NO","runtime_configuration_changed: NO","",
  f"RESULTADO_COLETA: {result_state}","","INTERPRETAÇÃO E LIMITES",
  "- memory.current e memory.swap.current são fotografias; não representam isoladamente memória privada de processos.",
  "- PSI avg10/avg300 são médias móveis; PSI total_delta_usec, eventos, cpu.stat, io.stat e memory.stat são deltas entre amostras consecutivas válidas.",
  "- memory.stat pgscan/pgsteal/refault é expresso em páginas, não bytes; eventos hierárquicos de pais incluem descendentes e não devem ser somados aos filhos.",
  "- Métricas de slices/ancestrais podem incluir descendentes; não somar linhas de grupos diferentes.",
  "- io.pressure e io.stat podem retornar MISSING/UNAVAILABLE; ausência não significa zero nem ausência de I/O.",
  "- Marcadores descrevem percepção subjetiva, não medida objetiva de latência, FPS ou tempo de frame.",
  "- Coincidência temporal entre marcador e PSI/reclaim/refault não prova causalidade; ausência de marcador não prova responsividade perfeita.",
  "- A janela deve ocorrer durante uso habitual, sem carga artificial ou operações iniciadas apenas para produzir métricas.",
  "- A coleta não altera unidades, propriedades, cgroups, catálogo, controladores, pesos, drop-ins ou políticas.",""])
 return "\n".join(lines)

def write_report(content:str)->Path:
 absolute=Path(os.path.abspath(REPORT_DIR))
 current=Path(absolute.anchor)
 for part in absolute.parts[1:]:
  current=current/part
  try: info=current.lstat()
  except FileNotFoundError: continue
  if stat.S_ISLNK(info.st_mode): raise OSError("unsafe report path")
 REPORT_DIR.mkdir(parents=True,exist_ok=True,mode=0o700)
 info=REPORT_DIR.lstat()
 if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o022:
  raise OSError("unsafe report directory")
 stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
 path=REPORT_DIR/f"{REPORT_PREFIX}_{stamp}.txt"
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
 try:
  with os.fdopen(fd,"w",encoding="utf-8") as stream:
   stream.write(content)
   stream.flush()
   os.fsync(stream.fileno())
 except BaseException:
  try: path.unlink()
  except OSError: pass
  raise
 return path

def build_argument_parser()->argparse.ArgumentParser:
 parser=argparse.ArgumentParser(description="Observe desktop responsiveness through sanitized cgroup and PSI samples.",allow_abbrev=False)
 parser.add_argument("--duration-seconds",type=lambda value:parse_bounded_integer(value,label="duration",minimum=MIN_DURATION_SECONDS,maximum=MAX_DURATION_SECONDS),default=DEFAULT_DURATION_SECONDS,metavar="SECONDS")
 parser.add_argument("--interval-seconds",type=lambda value:parse_bounded_integer(value,label="interval",minimum=MIN_INTERVAL_SECONDS,maximum=MAX_INTERVAL_SECONDS),default=DEFAULT_INTERVAL_SECONDS,metavar="SECONDS")
 return parser

def collect_observation(*,duration_seconds:int=DEFAULT_DURATION_SECONDS,interval_seconds:int=DEFAULT_INTERVAL_SECONDS,
 input_stream:Any=None,output_stream:Any=None)->tuple[str,str]:
 duration=validate_duration_seconds(duration_seconds)
 interval=validate_interval_seconds(interval_seconds)
 if os.getuid()==0 or os.geteuid()==0: raise RuntimeError("regular user required")
 stream=sys.stdin if input_stream is None else input_stream
 output=sys.stdout if output_stream is None else output_stream
 if not callable(getattr(stream,"isatty",None)) or not stream.isatty() or not callable(getattr(output,"isatty",None)) or not output.isatty():
  raise RuntimeError("interactive terminal required")
 account=pwd.getpwuid(os.getuid())
 home=Path(os.environ.get("HOME") or account.pw_dir).expanduser()
 if not home.is_absolute() or "\n" in str(home) or "\r" in str(home): raise RuntimeError("unsafe home context")
 base=load_base_collector()
 env=base.minimal_environment(home)
 environment=base.environment_state(env)
 catalogue_state,_module,_catalogue,_patterns=base.load_catalogue()
 cgroup_state="READY" if (CGROUP_ROOT/"cgroup.controllers").is_file() else "UNAVAILABLE"
 preflight={}
 postflight={}
 preflight_state="NOT_RUN"
 postflight_state="NOT_RUN"
 root_path_stable="UNAVAILABLE"
 window={"sample_cycles":0,"sample_rows":[],"sample_window_ms":0,"sample_skipped_intervals":0,
  "markers":[],"invalid_marker_total":0,"input_state":"NOT_OPENED","stop_reason":"NOT_STARTED",
  "sample_target_seconds":duration,"sample_interval_seconds":interval}
 prerequisites=environment=="READY" and catalogue_state=="PASS" and cgroup_state=="READY"
 if prerequisites:
  preflight=query_policy_snapshot(base,os.getuid(),env)
  preflight_state=policy_snapshot_state(base,preflight)
 if prerequisites and preflight_state=="ALIGNED":
  root_cgroup=preflight["root_cgroup"]
  control_groups={code:preflight["slices"][code]["control_group"] for code in GROUP_CODES}
  print("Amostragem padrão de 15 minutos, em intervalos de 10 segundos. Use o desktop normalmente; não gere carga artificial.",file=output,flush=True)
  print("Marcadores no terminal: 0 normal, 1 pequeno atraso, 2 lentidão perceptível, 3 travamento severo; q encerra. Texto livre é descartado.",file=output,flush=True)
  def reader(cg:str,root:str)->dict[str,Any]:
   return read_cgroup_sample(base,cg,expected_root=root)
  def progress(cycles:int,elapsed:int)->None:
   if cycles%6==0: print(f"Amostras concluídas: {cycles}; tempo transcorrido: {elapsed//1000}s.",file=output,flush=True)
  window=collect_window(control_groups=control_groups,expected_root=root_cgroup,duration_seconds=duration,
   interval_seconds=interval,sample_reader=reader,input_stream=stream,progress=progress)
  postflight=query_policy_snapshot(base,os.getuid(),env)
  postflight_state=policy_snapshot_state(base,postflight)
  root_path_stable="YES" if postflight.get("root_cgroup")==root_cgroup else "NO"
  if postflight_state!="ALIGNED" or root_path_stable!="YES": result_state="REVIEW_REQUIRED"
  elif window["stop_reason"] in {"USER_STOP","INTERRUPTED"}: result_state="STOPPED_EARLY"
  elif window["sample_cycles"]>=2 and window["stop_reason"]=="DURATION_REACHED": result_state="COMPLETE"
  else: result_state="REVIEW_REQUIRED"
 else:
  result_state="NOT_STARTED" if not prerequisites else "REVIEW_REQUIRED"
 report=render_report(collected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
  environment=environment,catalogue_state=catalogue_state,cgroup_state=cgroup_state,
  preflight_state=preflight_state,postflight_state=postflight_state,root_path_stable=root_path_stable,
  preflight=preflight,postflight=postflight,window=window,result_state=result_state)
 return report,result_state

def main(argv:list[str]|None=None)->int:
 arguments=build_argument_parser().parse_args(argv)
 try:
  report,result=collect_observation(duration_seconds=arguments.duration_seconds,interval_seconds=arguments.interval_seconds)
  path=write_report(report)
 except Exception as exc:
  print("ERRO: observação de responsividade não concluída ("+type(exc).__name__+").",file=sys.stderr)
  return 1
 print(f"Relatório sanitizado criado: {path.relative_to(PROJECT_ROOT).as_posix()}")
 print(f"Resultado da coleta: {result}")
 print("Nenhuma unidade, propriedade, configuração ou cgroup foi alterado.")
 return 0 if result in {"COMPLETE","STOPPED_EARLY"} else 1

if __name__=="__main__":
 raise SystemExit(main())
