#!/usr/bin/env python3
"""Sanitized phase-01 host validation. Report: setup/log/info/.

No install, rollback, daemon-reload, restart or set-property is performed.
Status/dry-run modes can write only private component logs and locks.
"""
from __future__ import annotations
import os,re,shutil,stat,subprocess,sys
from datetime import datetime,timezone
from pathlib import Path,PurePosixPath

ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/"src"; TESTS=ROOT/"tests"; TOOLS=ROOT/"tools"
OUT=ROOT/"log"/"info"; CGROOT=Path("/sys/fs/cgroup")
DROPIN=Path.home()/".config/systemd/user/session.slice.d/10-desktop-responsiveness.conf"
CONTENT="""[Slice]
# Keep the desktop session out of swap.
MemorySwapMax=0

# Prioritize desktop responsiveness under CPU contention.
CPUWeight=500
"""
TIMEOUT=240

def env_min():
    uid=os.getuid(); runtime=os.environ.get("XDG_RUNTIME_DIR",f"/run/user/{uid}")
    if not runtime.startswith("/"): runtime=f"/run/user/{uid}"
    return {"PATH":"/usr/bin:/bin","HOME":str(Path.home()),"LC_ALL":"C","LANG":"C",
      "PYTHONDONTWRITEBYTECODE":"1","PYTHONUNBUFFERED":"1","PYTHONPATH":str(SRC),
      "SYSTEMD_PAGER":"cat","SYSTEMD_COLORS":"0","PAGER":"cat",
      "XDG_RUNTIME_DIR":runtime,"DBUS_SESSION_BUS_ADDRESS":f"unix:path={runtime}/bus"}

def run(argv,timeout=TIMEOUT):
    if not argv or shutil.which(str(argv[0]),path="/usr/bin:/bin") is None: return 127,"executable unavailable"
    try:
        p=subprocess.run(list(argv),cwd=ROOT,env=env_min(),stdin=subprocess.DEVNULL,
          stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",
          errors="replace",timeout=timeout,check=False,shell=False)
        return p.returncode,p.stdout or ""
    except subprocess.TimeoutExpired: return 124,"timeout"
    except OSError as exc: return 126,type(exc).__name__

def properties(text):
    result={}
    for line in text.splitlines():
        if "=" in line:
            k,v=line.split("=",1); result[k]=v.strip()
    return result

def sanitise(text):
    text=text.replace(str(Path.home()),"$HOME").replace(str(ROOT),"$PROJECT")
    text=re.sub(r"/user-\d+\.slice","/user-<UID>.slice",text)
    text=re.sub(r"/user@\d+\.service","/user@<UID>.service",text)
    text=re.sub(r"(?i)\b(?:uid|gid)\s*[:=]\s*\d+","uid/gid=<redacted>",text)
    text=re.sub(r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*[:=]\s*\S+",r"\1=<redacted>",text)
    return text[:400]

def has_symlink(path):
    cur=Path(path.anchor)
    for name in Path(os.path.abspath(path)).parts[1:]:
        cur=cur/name
        try: mode=cur.lstat().st_mode
        except FileNotFoundError: continue
        except OSError: return True
        if stat.S_ISLNK(mode): return True
    return False

def directory_state(path,optional=False):
    if has_symlink(path): return "UNSAFE_SYMLINK"
    try: st=path.lstat()
    except FileNotFoundError: return "MISSING_OPTIONAL" if optional else "MISSING"
    except OSError: return "UNAVAILABLE"
    if not stat.S_ISDIR(st.st_mode): return "WRONG_TYPE"
    if st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o022: return "OWNER_OR_MODE_MISMATCH"
    return "SAFE"

def inspect_dropin():
    if has_symlink(DROPIN): return ("UNSAFE_SYMLINK","UNKNOWN","UNKNOWN")
    try: st=DROPIN.lstat()
    except FileNotFoundError: return ("MISSING","UNKNOWN","UNKNOWN")
    except OSError: return ("UNAVAILABLE","UNKNOWN","UNKNOWN")
    if not stat.S_ISREG(st.st_mode): return ("WRONG_TYPE","UNKNOWN","UNKNOWN")
    try: exact=DROPIN.read_bytes()==CONTENT.encode()
    except OSError: return ("UNREADABLE","UNKNOWN","UNKNOWN")
    return ("EXACT" if exact else "DIFFERENT",
      "EXPECTED" if (st.st_uid,st.st_gid)==(os.getuid(),os.getgid()) else "UNEXPECTED",
      "0644" if stat.S_IMODE(st.st_mode)==0o644 else "UNEXPECTED")

def cgroup_values(group,root):
    if not group.startswith("/") or not root.startswith("/"): return {},"INVALID"
    if group!=root.rstrip("/")+"/session.slice": return {},"NOT_EXPECTED_CHILD"
    parts=PurePosixPath(group).parts
    if not parts or parts[0]!="/" or any(x in {"",".",".."} for x in parts[1:]): return {},"INVALID"
    if has_symlink(CGROOT): return {},"ROOT_UNSAFE"
    target=CGROOT.joinpath(*parts[1:])
    if has_symlink(target): return {},"PATH_UNSAFE"
    try:
        resolved=target.resolve(strict=True); resolved.relative_to(CGROOT.resolve(strict=True))
    except (OSError,ValueError): return {},"UNAVAILABLE"
    values={}
    for name in ("memory.swap.max","cpu.weight"):
        try: values[name]=(resolved/name).read_text(encoding="ascii").strip()
        except (OSError,UnicodeError): values[name]="UNAVAILABLE"
    return values,"VALID"

def runtime_report(lines):
    lines.extend(["","=== SYSTEMD / SESSION.SLICE ==="])
    vc,ver=run(["systemctl","--no-pager","--version"],10)
    version=next((x.strip() for x in ver.splitlines() if x.strip()),"UNAVAILABLE")
    lines.extend([f"systemd_version={sanitise(version)}",f"systemd_version_exit={vc}"])
    sc,state_text=run(["systemctl","--user","--no-pager","is-system-running"],12)
    state=next((x.strip() for x in state_text.splitlines() if x.strip()),"UNAVAILABLE")
    lines.extend([f"user_manager_state={sanitise(state)}",f"user_manager_exit={sc}"])
    rc,root_text=run(["systemctl","--user","--no-pager","show","-p","ControlGroup","--","-.slice"],12)
    root_group=properties(root_text).get("ControlGroup","")
    lines.extend([f"user_root_query_exit={rc}",f"user_root_control_group_valid={'YES' if root_group.startswith('/user.slice/') else 'NO'}"])
    keys=("LoadState","ActiveState","SubState","NeedDaemonReload","MemorySwapMax","CPUWeight","ControlGroup","DropInPaths")
    argv=["systemctl","--user","--no-pager","show"]
    for key in keys: argv.extend(["-p",key])
    argv.extend(["--","session.slice"])
    uc,unit_text=run(argv,12); p=properties(unit_text)
    lines.append(f"session_slice_query_exit={uc}")
    for key in keys[:6]: lines.append(f"session_slice.{key}={sanitise(p.get(key,'UNAVAILABLE'))}")
    loaded=any(Path(x).name==DROPIN.name for x in p.get("DropInPaths","").split())
    lines.append(f"expected_dropin_listed={'YES' if loaded else 'NO_OR_UNAVAILABLE'}")
    file_state=inspect_dropin()
    for key,value in zip(("dropin_content","dropin_owner","dropin_mode"),file_state): lines.append(f"{key}={value}")
    dirs=(("home",Path.home(),False),("config",Path.home()/".config",False),
      ("systemd_config",Path.home()/".config/systemd",False),
      ("systemd_user",Path.home()/".config/systemd/user",False),
      ("session_dropin_dir",Path.home()/".config/systemd/user/session.slice.d",True))
    safe=True
    for name,path,optional in dirs:
        result=directory_state(path,optional); lines.append(f"directory.{name}={result}")
        safe=safe and result in {"SAFE","MISSING_OPTIONAL"}
    cg,cg_state=cgroup_values(p.get("ControlGroup",""),root_group)
    lines.append(f"session_cgroup_mapping={cg_state}")
    for key in ("memory.swap.max","cpu.weight"): lines.append(f"cgroup.{key}={cg.get(key,'UNAVAILABLE')}")
    checks={
      "systemd_queries":vc==0 and rc==0 and uc==0,
      "user_manager":state in {"running","degraded"},
      "unit_loaded":p.get("LoadState")=="loaded",
      "dropin_exact":file_state[0]=="EXACT","dropin_owner":file_state[1]=="EXPECTED",
      "dropin_mode":file_state[2]=="0644","dropin_loaded":loaded,
      "memory_swap_max_configured":p.get("MemorySwapMax")=="0",
      "cpu_weight_configured":p.get("CPUWeight")=="500",
      "cgroup_mapping":cg_state=="VALID",
      "memory_swap_max_effective":cg.get("memory.swap.max")=="0",
      "cpu_weight_effective":cg.get("cpu.weight")=="500","directories_safe":safe}
    for name,ok in checks.items(): lines.append(f"check.{name}={'PASS' if ok else 'FAIL'}")
    passed=all(checks.values()); lines.append(f"runtime_precheck={'PASS' if passed else 'REVIEW_REQUIRED'}")
    return passed

def syntax_check():
    paths=[]
    for base in (SRC,TESTS,TOOLS):
        if base.exists(): paths.extend(sorted(p for p in base.rglob("*.py") if "__pycache__" not in p.parts))
    errors=[]
    for p in paths:
        try: compile(p.read_text(encoding="utf-8"),str(p),"exec")
        except Exception as exc: errors.append(f"{p.relative_to(ROOT).as_posix()}: {type(exc).__name__}")
    return not errors,[f"syntax_files={len(paths)}",f"syntax_result={'PASS' if not errors else 'FAIL'}",*errors[:20]]

def test_summary(output,code):
    lines=[f"unittest_exit={code}"]
    match=re.search(r"Ran\s+(\d+)\s+tests?\s+in\s+([\d.]+)s",output)
    lines.extend([f"unittest_count={match.group(1)}",f"unittest_duration={match.group(2)}"] if match else ["unittest_summary=NOT_FOUND"])
    result=next((x.strip() for x in reversed(output.splitlines()) if x.strip()=="OK" or x.strip().startswith("FAILED")),"NO_FINAL_SUMMARY")
    lines.append(f"unittest_result={result}")
    lines.extend(f"unittest_failure={sanitise(x.strip())}" for x in output.splitlines() if x.startswith(("FAIL:","ERROR:")))
    return lines

def run_mode(label,script,mode):
    code,output=run([sys.executable,str(script),mode])
    lines=[f"{label}_exit={code}"]
    markers=("SUCCESS:","ERROR:","DRY-RUN:","mismatch","[CREATE]","[KEEP]","[SYSTEM KEEP]","[USER   KEEP]","Transaction manifest:")
    selected=[sanitise(x.strip()) for x in output.splitlines() if any(m.lower() in x.lower() for m in markers)]
    lines.extend(f"{label}_detail={x}" for x in selected[:30])
    if code and not selected:
        tail=next((x.strip() for x in reversed(output.splitlines()) if x.strip()),"no diagnostic output")
        lines.append(f"{label}_diagnostic={sanitise(tail)}")
    return code==0,lines

def write_report(content):
    if has_symlink(OUT): raise OSError("unsafe report path")
    OUT.mkdir(parents=True,exist_ok=True,mode=0o700)
    st=OUT.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o022:
        raise OSError("report directory owner or permissions are unexpected")
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    path=OUT/f"001_fase01_session_slice_{stamp}.txt"
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as stream:
            stream.write(content); stream.flush(); os.fsync(stream.fileno())
        dfd=os.open(OUT,os.O_RDONLY|getattr(os,"O_DIRECTORY",0))
        try: os.fsync(dfd)
        finally: os.close(dfd)
    except Exception:
        try: path.unlink(missing_ok=True)
        except OSError: pass
        raise
    return path

def main():
    if os.geteuid()==0:
        print("ERRO: execute como usuário normal, sem sudo.",file=sys.stderr); return 1
    lines=["RELATÓRIO SANITIZADO — VALIDAÇÃO FASE 01 / SESSION.SLICE",
      f"collected_at_utc={datetime.now(timezone.utc).isoformat(timespec='seconds')}",
      "privacy=sem nome/UID/GID/hostname/caminhos pessoais/ambiente/processos/argumentos/conteúdo arbitrário",
      "scope=systemd+cgroup+drop-in, syntax, tests, status/dry-run fases 01/02",
      "side_effects=relatório; status/dry-run podem atualizar logs/locks privados dos componentes",
      "never=install, auto-install, rollback, daemon-reload, restart, set-property"]
    ok=runtime_report(lines)
    lines.extend(["","=== PYTHON SYNTAX CHECK (IN-MEMORY) ==="])
    passed,details=syntax_check(); lines.extend(details); ok=passed and ok
    lines.extend(["","=== AUTOMATED TEST SUITE ==="])
    code,output=run([sys.executable,"-m","unittest","discover","-s","tests","-v"])
    summary=test_summary(output,code); lines.extend(summary)
    ok=(code==0 and "unittest_result=OK" in summary) and ok
    lines.extend(["","=== PHASE 01 READ-ONLY MODES ==="])
    for mode in ("--status","--dry-run"):
        passed,details=run_mode(f"phase01_{mode[2:].replace('-','_')}",SRC/"01_session_slice.py",mode)
        lines.extend(details); ok=passed and ok
    lines.extend(["","=== PHASE 02 REGRESSION GUARD ==="])
    for mode in ("--status","--dry-run"):
        passed,details=run_mode(f"phase02_{mode[2:].replace('-','_')}",SRC/"02_session_memory_low.py",mode)
        lines.extend(details); ok=passed and ok
    lines.extend(["",f"FINAL_RESULT={'PASS' if ok else 'FAIL_OR_REVIEW_REQUIRED'}",""])
    try: path=write_report("\n".join(lines))
    except (OSError,ValueError) as exc:
        print(f"ERRO: relatório não salvo ({type(exc).__name__}).",file=sys.stderr); return 1
    print(f"Relatório sanitizado criado: {path.relative_to(ROOT).as_posix()}")
    print(f"Resultado: {'PASS' if ok else 'FAIL / REVIEW REQUIRED'}")
    print("Nenhuma política, unidade ou propriedade runtime foi alterada.")
    print("Envie o relatório gerado ao repositório antes da próxima revisão.")
    return 0 if ok else 2

if __name__=="__main__": raise SystemExit(main())
