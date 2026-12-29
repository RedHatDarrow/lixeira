#!/usr/bin/env python3
"""Read-only sanitized inspection of app-scope probe directories."""
from __future__ import annotations
import os,re,stat
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).absolute().parents[2]
REPORT_DIR=ROOT/"log"/"info"
PREFIX="029_inspecionar_diretorios_probe_app_scope"
HOME=Path(os.environ.get("HOME",str(Path.home()))).expanduser()
SYSTEMD_DIR=HOME/".config"/"systemd"/"user"
FIXED=(
 ("generic_scope_dropin","app-.scope.d","10-cachyos-app-defaults.conf"),
 ("reserved_app_scopeprobe_prefix","app-scopeprobe-.scope.d",None),
 ("reserved_app_scopeprobe_generic_prefix","app-scopeprobe-generic-.scope.d",None),
 ("interactive_override","app-scopeprobe-interactive-.scope.d","90-cachyos-app-policy.conf"),
)
DYNAMIC=(
 ("generic_unit",re.compile(r"app-scopeprobe-generic-[0-9a-f]{12}\.scope\.d\\Z")),
 ("interactive_unit",re.compile(r"app-scopeprobe-interactive-[0-9a-f]{12}\.scope\.d\\Z")),
 ("control_unit",re.compile(r"scopeprobe-control-[0-9a-f]{12}\.scope\.d\\Z")),
)

def state(path,target=None):
 try: info=path.lstat()
 except FileNotFoundError: return "ABSENT",0,"NOT_CHECKED"
 except OSError: return "ERROR",0,"NOT_CHECKED"
 if stat.S_ISLNK(info.st_mode): return "SYMLINK",0,"NOT_CHECKED"
 if not stat.S_ISDIR(info.st_mode): return "NOT_DIRECTORY",0,"NOT_CHECKED"
 flags=os.O_RDONLY|getattr(os,"O_DIRECTORY",0)|getattr(os,"O_CLOEXEC",0)|getattr(os,"O_NOFOLLOW",0)
 try: fd=os.open(path,flags)
 except OSError: return "ERROR",0,"NOT_CHECKED"
 try:
  current=os.fstat(fd)
  if (info.st_dev,info.st_ino)!=(current.st_dev,current.st_ino): return "RACE",0,"NOT_CHECKED"
  try: count=len(os.listdir(fd))
  except OSError: return "ERROR",0,"NOT_CHECKED"
  target_state="NOT_APPLICABLE"
  if target:
   try: item=os.stat(target,dir_fd=fd,follow_symlinks=False)
   except FileNotFoundError: target_state="ABSENT"
   except OSError: target_state="ERROR"
   else: target_state="SYMLINK" if stat.S_ISLNK(item.st_mode) else "REGULAR" if stat.S_ISREG(item.st_mode) else "NON_REGULAR"
  return ("EMPTY" if count==0 else "NONEMPTY"),count,target_state
 finally: os.close(fd)

def collect():
 out={"systemd_user_directory_state":"READY","dynamic_listing_state":"NOT_RUN"}
 for p in (HOME,HOME/".config",HOME/".config"/"systemd",SYSTEMD_DIR):
  try: i=p.lstat()
  except OSError: out["systemd_user_directory_state"]="UNAVAILABLE"; return out
  if stat.S_ISLNK(i.st_mode) or not stat.S_ISDIR(i.st_mode) or i.st_uid!=os.geteuid():
   out["systemd_user_directory_state"]="UNSAFE"; return out
 for key,name,target in FIXED:
  s,n,t=state(SYSTEMD_DIR/name,target)
  out[f"{key}_state"]=s; out[f"{key}_entries_total"]=n
  if target: out[f"{key}_expected_file_state"]=t
 try:
  with os.scandir(SYSTEMD_DIR) as items: names=[x.name for x in items]
 except OSError:
  out["dynamic_listing_state"]="ERROR"; return out
 out["dynamic_listing_state"]="PASS"
 for cat,pattern in DYNAMIC:
  totals={"total":0,"empty":0,"nonempty":0,"unsafe":0,"error":0}
  for name in names:
   if not pattern.fullmatch(name): continue
   s,_,_=state(SYSTEMD_DIR/name); totals["total"]+=1
   bucket="empty" if s=="EMPTY" else "nonempty" if s=="NONEMPTY" else "unsafe" if s in {"SYMLINK","NOT_DIRECTORY"} else "error" if s=="ERROR" else None
   if bucket: totals[bucket]+=1
  for suffix,value in totals.items(): out[f"dynamic_{cat}_{suffix}"]=value
 return out

def render(data,stamp):
 lines=["INSPECAO SOMENTE LEITURA — DIRETORIOS DA PROVA APP-SCOPE",f"collected_utc: {stamp}",""]
 for key,_,target in FIXED:
  lines += [f"{key}_state: {data.get(f'{key}_state','NOT_INSPECTED')}",f"{key}_entries_total: {data.get(f'{key}_entries_total',0)}"]
  if target: lines.append(f"{key}_expected_file_state: {data.get(f'{key}_expected_file_state','NOT_INSPECTED')}")
 lines += ["",f"systemd_user_directory_state: {data.get('systemd_user_directory_state')} ",f"dynamic_listing_state: {data.get('dynamic_listing_state')}"]
 for cat,_ in DYNAMIC:
  for suffix in ("total","empty","nonempty","unsafe","error"): lines.append(f"dynamic_{cat}_{suffix}: {data.get(f'dynamic_{cat}_{suffix}',0)}")
 complete=data.get("systemd_user_directory_state")=="READY" and data.get("dynamic_listing_state")=="PASS" and all(data.get(f"{k}_state") not in {"ERROR", "RACE"} for k,_,_ in FIXED)
 lines += ["","directory_and_file_names_written: NO","contents_or_hashes_written: NO","paths_or_user_ids_written: NO","processes_or_environment_written: NO","configuration_changed: NO","systemd_reloaded: NO",f"RESULTADO_GLOBAL: {'PASS' if complete else 'REVIEW_REQUIRED'}",""]
 return "\n".join(lines)

def write_report(content):
 absolute=Path(os.path.abspath(REPORT_DIR)); current=Path(absolute.anchor)
 for part in absolute.parts[1:]:
  current=current/part
  try: info=current.lstat()
  except FileNotFoundError: continue
  if stat.S_ISLNK(info.st_mode): raise OSError("unsafe report path")
 REPORT_DIR.mkdir(parents=True,exist_ok=True,mode=0o700)
 info=REPORT_DIR.lstat()
 if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o022: raise OSError("unsafe report directory")
 path=REPORT_DIR/f"{PREFIX}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')}.txt"
 fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
 with os.fdopen(fd,"w",encoding="utf-8") as stream: stream.write(content); stream.flush(); os.fsync(stream.fileno())
 return path

def main():
 if os.geteuid()==0: print("ERRO: execute como usuario normal, sem sudo."); return 2
 data=collect(); report=render(data,datetime.now(timezone.utc).isoformat(timespec="seconds"))
 try: path=write_report(report)
 except OSError: print("ERRO: falha ao gravar relatorio sanitizado."); return 1
 for key,_,_ in FIXED: print(f"{key}: {data.get(f'{key}_state','NOT_INSPECTED')}")
 print(f"RESULTADO_GLOBAL: {'PASS' if 'RESULTADO_GLOBAL: PASS' in report else 'REVIEW_REQUIRED'}")
 print(f"Relatorio sanitizado: {path.name}")
 return 0 if "RESULTADO_GLOBAL: PASS" in report else 1

if __name__=="__main__": raise SystemExit(main())
