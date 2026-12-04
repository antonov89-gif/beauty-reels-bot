#!/usr/bin/env python3
"""Bounded private PTY evidence and isolated reproduction; no production maintenance."""
import os,sys,json,stat,re,hashlib,importlib.util,sqlite3,time,subprocess,tempfile,signal,shutil
from pathlib import Path
def main():
 if sys.argv[1]=="reproduce":
  spec=importlib.util.spec_from_file_location("realtest",Path(__file__).parent.parent/"tests/opencode_real_binary_activity.py")
  t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)
  with tempfile.TemporaryDirectory(prefix="pty-repro-") as folder:
   root=Path(folder);home=root/"home";home.mkdir();missing=home/"never-existed"
   env={"HOME":str(home),"PATH":os.environ["PATH"],"CI":"1","OPENCODE_SERVER_PASSWORD":t.PASSWORD,"OPENCODE_DISABLE_AUTOUPDATE":"1"}
   for k,v in (("CONFIG",".config"),("DATA",".local/share"),("STATE",".local/state"),("CACHE",".cache")):env["XDG_"+k+"_HOME"]=str(home/v)
   port=t.free_port()
   with (root/"server.log").open("wb") as log:
    p=subprocess.Popen([sys.argv[2],"serve","--hostname","127.0.0.1","--port",str(port)],cwd=home,env=env,stdout=log,stderr=log,start_new_session=True)
    try:
     assert t.wait_health(port)
     for route in ("/session/status","/pty","/command"):
      code,body=t.request(port,route,str(missing));print("Isolated absent directory",route,"HTTP",code,"exists",missing.exists(),flush=True)
     assert not missing.exists()
     live=home/"real-project";live.mkdir();pty=t.create_terminal(port,str(live))
     code,body=t.request(port,"/pty",str(live));assert code==200 and any(x["id"]==pty["id"] for x in body)
     shutil.rmtree(live)
     code,body=t.request(port,"/pty",str(live));print("Isolated deleted live-PTY directory HTTP",code,"terminal_visible",isinstance(body,list) and any(x["id"]==pty["id"] for x in body),flush=True)
    finally:
     os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=30)
   for line in (root/"server.log").read_text(errors="replace").splitlines():
    if re.search("ENOENT|no such file|realpath|PtyHttpApi|Error:",line,re.I):print("Isolated error:",line[:1800])
  return
 spec=importlib.util.spec_from_file_location("rollout",Path(__file__).with_name("opencode-codespace-rollout.py"))
 m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
 run=sys.argv[1];assert re.fullmatch("[0-9]{1,20}",run)
 server=m.Server.discover();home=Path(server.env["HOME"])
 result={"source_report":46986999248,"logs":[],"inventory":[],"limits":[]}
 paths=[home/".opencode-serve.log",*sorted((server.base("DATA")/"log").glob("*.log"),reverse=True)[:3]]
 for path in paths:
  try:
   fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
   with os.fdopen(fd,"rb") as f:
    info=os.fstat(f.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid():continue
    f.seek(max(0,info.st_size-1048576));data=f.read(1048576)
   lines=data.decode(errors="replace").splitlines();selected=set()
   for i,line in enumerate(lines):
    if re.search(r"/pty\b|PtyHttpApi|ENOENT",line,re.I):
     selected.update(range(max(0,i-2),min(len(lines),i+12)))
   result["logs"].append({"path":str(path),"tail_sha256":hashlib.sha256(data).hexdigest(),"excerpt":[lines[i] for i in sorted(selected)][-350:]})
  except OSError:pass
 roots=[home/".config/opencode",home/".opencode",home/"youtube-factory/state",Path("/workspaces/codespaces-blank/state"),Path("/workspaces/.arena-shared-memory"),home/".local/state/opencode-rollout"]
 for root in roots:
  if not root.is_dir():continue
  count=0
  for base,dirs,files in os.walk(root,followlinks=False):
   dirs[:]=[d for d in dirs if d not in (".git","node_modules")]
   if len(Path(base).relative_to(root).parts)>5:dirs[:]=[];continue
   for name in files:
    if count>=1500:break
    path=Path(base)/name
    try:
     info=path.lstat()
     if not stat.S_ISREG(info.st_mode):continue
     result["inventory"].append({"path":str(path),"size":info.st_size,"sha256":m.digest(path) if info.st_size<8*1024*1024 else None});count+=1
    except OSError:pass
   if count>=1500:result["limits"].append(str(root));break
 for root in (home/"youtube-factory",Path("/workspaces/codespaces-blank")):
  for sub in ("patches","docs","scripts"):
   p=root/sub
   if not p.is_dir():continue
   for base,dirs,files in os.walk(p,followlinks=False):
    dirs[:]=[d for d in dirs if d not in ("node_modules",".git")]
    if len(Path(base).relative_to(p).parts)>4:dirs[:]=[];continue
    for name in files:
     if name.endswith(".patch") or re.search("skill|mcp|agent|memory|registry|rtk|graphify",name,re.I):
      path=Path(base)/name
      if path.is_file() and not path.is_symlink():result["inventory"].append({"path":str(path),"size":path.stat().st_size,"sha256":m.digest(path)})
 folder=home/".local/state/opencode-archive-diagnostics"/run
 folder.mkdir(mode=0o700)
 with os.fdopen(os.open(folder/"report.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:json.dump(result,f)
 print("Private PTY evidence collected; inventory files",len(result["inventory"]),"limited roots",len(result["limits"]))
if __name__=="__main__":
 os.umask(0o077);main()
