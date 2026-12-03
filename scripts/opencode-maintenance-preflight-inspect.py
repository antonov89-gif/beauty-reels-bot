#!/usr/bin/env python3
import os,json,sys,stat,hashlib,importlib.util,subprocess
from pathlib import Path
os.umask(0o077)
def mod(name):
 sp=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+".py"));m=importlib.util.module_from_spec(sp);sys.modules[name]=m;sp.loader.exec_module(m);return m
r=mod("opencode-codespace-rollout");b=mod("opencode-binary-maintenance");a=mod("opencode-state-audit");m=mod("opencode-bootstrap-maintenance")
out={"phases":[]}
def stage(name,fn):
 try:
  v=fn();out["phases"].append({"name":name,"ok":True});return v
 except Exception as e:out["phases"].append({"name":name,"ok":False,"type":type(e).__name__,"message":str(e)});return None
s=stage("discover",r.Server.discover)
if s:
 out["server"]={"pid":s.pid,"executable":str(s.executable),"cwd":str(s.cwd),"argv":s.argv}
 st=s.executable.stat();out["target_metadata"]={"uid":st.st_uid,"gid":st.st_gid,"mode":oct(stat.S_IMODE(st.st_mode)),"nlink":st.st_nlink,"sha256":r.digest(s.executable),"parent_writable":os.access(s.executable.parent,os.W_OK)}
 stage("health",s.health);stage("check_target",lambda:b.check_target(s.executable))
 candidate=Path.home()/".local/state/opencode-bootstrap-inputs/47018002274/opencode"
 stage("inspect_candidate",lambda:b.inspect_candidate(s.executable,candidate,m.CANDIDATE))
 contexts=stage("contexts",lambda:r.inventory(s))
 if contexts:
  missing=stage("archive_scope",lambda:m.archive_scope(s,contexts))
  if missing is not None:stage("idle",lambda:m.idle(s,contexts,missing,True))
  values=stage("project_state",lambda:m.project_state(s,contexts))
  if values:
   projects,skills=values;out["skills_paths"]=sorted(map(str,skills))
   paths=stage("file_roots",lambda:r.file_roots(s,contexts,skills,{"memory_paths":[str(m.SHARED)]}))
   if paths:
    paths["complete-config"]=[s.base("CONFIG")]+[Path(d)/".opencode" for d,w in contexts if (Path(d)/".opencode").is_dir()]
    for section,roots in paths.items():
     for path in roots:stage("fingerprint:"+section+":"+str(path),lambda path=path:a.inspect_paths([path]))
folder=Path.home()/".local/state/opencode-rollout/47018002274"
out["transaction_files"]={p.name:p.stat().st_size for p in folder.iterdir()} if folder.exists() else {}
root=Path.home()/".local/state/opencode-archive-diagnostics"/sys.argv[1];root.mkdir(mode=0o700)
with (root/"report.json").open("x") as f:json.dump(out,f)
print("Private blocked-installation preflight evidence collected")
