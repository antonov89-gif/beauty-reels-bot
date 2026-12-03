#!/usr/bin/env python3
"""Restore existing OpenCode launch chain; no replacement of OpenCode or user data."""
import os,sys,stat,json,hashlib,subprocess,sqlite3,shutil,re,tempfile,time,http.client,base64,tarfile,importlib.util,pwd
from pathlib import Path
OLD_GUARDIAN="0c355f21f0d1e36e152743d36cfe315907704ba52463feb8934cabbb0719dc80"
OLD_RECOVERY="62990091a7655356b072c31b1d0b126811edb075937560519c8e74ae79b5d06a"
OLD_BASHRC="0ba8453f64486ac09001a3be274fd8d77477611e95f794bd42b3d5f58a2181b2"
OLD_INIT="42dc08dabc5cc65e236bbc1c65d314568182babbf55cb9ec25eb6c55062b7f16"
def digest(p):
 with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def native_hook(home,entry,user):
 return '''# >>> existing-opencode-startup >>>
# One bounded invocation of the existing user recovery entrypoint per container start.
if [ -x "ENTRY" ]; then
  sudoIf /usr/sbin/runuser -u USER -- /usr/bin/env HOME="HOME" /usr/bin/setsid -f /bin/bash -c 'umask 077; mkdir -p "HOME/.local/state/opencode-startup"; exec /bin/bash "ENTRY" >>"HOME/.local/state/opencode-startup/container.log" 2>&1 </dev/null' || true
fi
# <<< existing-opencode-startup <<<
'''.replace("HOME/",str(home)+"/").replace('"HOME"','"'+str(home)+'"').replace("ENTRY",str(entry)).replace("USER",user)
def init_content(original,hook):
 anchor='set +e\nexec "$@"'
 if original.count(anchor)!=1 or "existing-opencode-startup" in original:raise ValueError("Unexpected native entrypoint")
 return original.replace(anchor,hook+"\n"+anchor)
def bashrc_content(s):
 for name in ("opencode-guardian","freellmapi-guardian","omniroute-guardian"):
  pattern=r"(?ms)^# >>> "+re.escape(name)+r" >>>\n.*?^# <<< "+re.escape(name)+r" <<<\n"
  s,count=re.subn(pattern,"",s)
  if count!=1:raise ValueError("Unexpected interactive startup markers")
 return s
def atomic(path,data,expected):
 path=Path(path)
 if path.is_symlink() or not path.is_file() or digest(path)!=expected:raise ValueError("Source changed before replacement")
 info=path.stat();fd,tmp=tempfile.mkstemp(prefix="."+path.name+".",dir=path.parent)
 try:
  with os.fdopen(fd,"wb") as f:
   f.write(data);f.flush();os.fchown(f.fileno(),info.st_uid,info.st_gid);os.fchmod(f.fileno(),stat.S_IMODE(info.st_mode));os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:Path(tmp).unlink(missing_ok=True)
def load_env(p):
 code='set -a; . "$1"; python3 -c \'import json,os;print(json.dumps({k:v for k,v in os.environ.items() if k.startswith("OPENCODE_")}))\''
 out=subprocess.run(["/bin/bash","-c",code,"load",str(p)],capture_output=True,text=True,check=True)
 return json.loads(out.stdout)
def probe(port,path,auth=None):
 c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
 try:
  c.request("GET",path,headers={"Authorization":auth} if auth else {});r=c.getresponse();return r.status,r.read(8192)
 finally:c.close()
def root_write(data,expected):
 request=json.dumps({"data":data.decode(),"expected":expected})
 subprocess.run(["sudo","-n",sys.executable,str(Path(__file__).resolve()),"root-write"],input=request,text=True,check=True,capture_output=True)
def main(run):
 if not re.fullmatch("[0-9]{1,20}",run):raise ValueError("Invalid run")
 home=Path.home()
 metadata=json.loads(Path("/workspaces/.codespaces/shared/merged_devcontainer.json").read_text())
 if str(home)!="/home/codespace" or metadata.get("remoteEnv",{}).get("CODESPACE_NAME")!="special-halibut-777qqxv64w662xqgv":raise ValueError("Wrong existing Codespace")
 guardian=home/".local/bin/opencode-guardian.sh";entry=Path("/workspaces/.opencode-recovery/start-opencode.sh");bashrc=home/".bashrc";init=Path("/usr/local/share/ssh-init.sh")
 for p,expected in ((guardian,OLD_GUARDIAN),(entry,OLD_RECOVERY),(bashrc,OLD_BASHRC),(init,OLD_INIT)):
  if p.is_symlink() or digest(p)!=expected:raise ValueError("Reviewed startup source changed: "+p.name)
 envfile=home/".config/opencode-server.env"
 if envfile.is_symlink() or envfile.stat().st_uid!=os.getuid() or stat.S_IMODE(envfile.stat().st_mode)!=0o600:raise ValueError("Unsafe existing authorization file")
 saved_env=digest(envfile);env=load_env(envfile)
 if not env.get("OPENCODE_SERVER_PASSWORD"):raise ValueError("Existing password missing; no generation allowed")
 # Refuse mutation if another startup already restored an OpenCode process.
 p=subprocess.run(["ss","-Hltnp","sport = :4096"],capture_output=True,text=True,check=True)
 if p.stdout.strip():raise ValueError("Listener appeared; inspect it before changing startup")
 for proc in Path("/proc").glob("[0-9]*"):
  try:
   if proc.stat().st_uid!=os.getuid():continue
   args=(proc/"cmdline").read_bytes().split(b"\0")
   if b"serve" in args and any(Path(os.fsdecode(a)).name in ("opencode","opencode.exe") for a in args):raise ValueError("Existing OpenCode server; no restart attempted")
  except (FileNotFoundError,ProcessLookupError):pass
 for exe in ("sudo","runuser","flock","setsid","python3"):
  if not shutil.which(exe):raise ValueError("Existing dependency missing: "+exe)
 # The repair is narrow and backs up all state before modifying startup sources.
 root=home/".local/state/opencode-startup-backups";root.mkdir(mode=0o700,exist_ok=True)
 if root.is_symlink() or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:raise ValueError("Unsafe backup root")
 folder=root/run;folder.mkdir(mode=0o700)
 dbpath=home/".local/share/opencode/opencode.db"
 with sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True) as src,sqlite3.connect(folder/"opencode.db") as dst:
  if src.execute("pragma quick_check").fetchone()[0]!="ok":raise ValueError("Database integrity check failed")
  ids=sorted(x[0] for x in src.execute("select id from session"));src.backup(dst)
 if len(ids)<135:raise ValueError("Session inventory unexpectedly smaller")
 spec=importlib.util.spec_from_file_location("startup_audit",Path(__file__).with_name("opencode-state-audit.py"));audit=importlib.util.module_from_spec(spec);spec.loader.exec_module(audit)
 paths=[guardian,entry,bashrc,init,envfile,home/".config/opencode",home/".config/antigravity",home/".gemini",home/".local/share/opencode/auth.json",home/".local/share/opencode/patches",Path("/workspaces/.arena-shared-memory")]
 for project in (home/"youtube-factory",Path("/workspaces/codespaces-blank")):
  paths.extend(project/n for n in ("state","memory","AGENTS.md",".opencode","patches"))
 paths=[p for p in paths if p.exists()]
 shared=Path("/workspaces/.arena-shared-memory")
 snapshots=list((shared/"snapshots").iterdir())
 if len(snapshots)<7:raise ValueError("Shared memory snapshot set incomplete")
 before=audit.inspect_paths(paths)
 def size(path,node):
  return path.stat().st_size if "sha256" in node else sum(size(path/n,c) for n,c in node["files"].items())
 estimate=sum(size(Path(p),node) for p,node in before.items())
 if shutil.disk_usage(folder).free < estimate*2+200*1024**2:raise ValueError("Insufficient space; nothing deleted")
 with tarfile.open(folder/"state.tar","w",dereference=True) as archive:
  for n,path in enumerate(paths):archive.add(path,arcname=str(n),recursive=True)
 if audit.inspect_paths(paths)!=before:raise ValueError("State changed during backup")
 # Verify every archived content hash against the captured tree.
 def check(archive,name,node):
  if "sha256" in node:
   with archive.extractfile(name) as f:
    if hashlib.file_digest(f,"sha256").hexdigest()!=node["sha256"]:raise ValueError("Backup hash mismatch")
  else:
   if not archive.getmember(name).isdir():raise ValueError("Backup shape mismatch")
   for part,child in node["files"].items():check(archive,name+"/"+part,child)
 with tarfile.open(folder/"state.tar") as archive:
  for n,p in enumerate(paths):check(archive,str(n),before[str(p)])
 original_dir=folder/"original-startup";original_dir.mkdir(mode=0o700)
 for p in (guardian,entry,bashrc,init):shutil.copyfile(p,original_dir/p.name)
 manifest={"session_ids":ids,"snapshot_names":sorted(p.name for p in snapshots),"sources":before,
  "archive_sha256":digest(folder/"state.tar"),"database_sha256":digest(folder/"opencode.db")}
 (folder/"manifest.json").write_text(json.dumps(manifest))
 payload=Path(__file__).parent
 changes=[(guardian,(payload/"opencode-guardian.fixed.sh").read_bytes()),
          (entry,(payload/"start-opencode.fixed.sh").read_bytes()),(bashrc,bashrc_content(bashrc.read_text()).encode()),
          (init,init_content(init.read_text(),native_hook(home,entry,pwd.getpwuid(os.getuid()).pw_name)).encode())]
 # Syntax-check generated scripts before any replacement.
 for p,data in changes:
  if p==bashrc:continue
  subprocess.run(["/bin/bash","-n"],input=data,check=True,capture_output=True)
 applied=[]
 try:
  for path,data in changes:
   expected=digest(path)
   if path==init:root_write(data,expected)
   else:atomic(path,data,expected)
   applied.append((path,hashlib.sha256(data).hexdigest()))
  with (folder/"startup.log").open("ab") as log:
   result=subprocess.run(["/bin/bash",str(entry)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=300)
  auth="Basic "+base64.b64encode(("opencode:"+env["OPENCODE_SERVER_PASSWORD"]).encode()).decode()
  code,body=probe(4096,"/global/health",auth)
  if code!=200 or json.loads(body).get("healthy") is not True or probe(4096,"/global/health")[0]!=401:raise ValueError("Protected OpenCode health not recovered")
  if digest(envfile)!=saved_env:raise ValueError("Authorization configuration changed")
  with sqlite3.connect(dbpath.as_uri()+"?mode=ro",uri=True) as db:
   now={x[0] for x in db.execute("select id from session")}
  if not set(ids)<=now:raise ValueError("Session identifiers missing")
  status={"status":"passed","session_count":len(now),"snapshots":len(snapshots),"guardian_sha256":digest(guardian),"native_hook_sha256":digest(init),"auth_unchanged":True,"services":{}}
  for port,path in ((3001,"/v1/models"),(20128,"/api/health")):
   try:status["services"][port]=probe(port,path)[0]
   except OSError:status["services"][port]="unavailable"
  (folder/"result.json").write_text(json.dumps(status))
  print(json.dumps(status));print("Verified private startup backup manifest SHA-256="+digest(folder/"manifest.json"))
 except Exception:
  for path,current in reversed(applied):
   old=(original_dir/path.name).read_bytes()
   if path==init:root_write(old,current)
   else:atomic(path,old,current)
  raise
if __name__=="__main__":
 os.umask(0o077)
 if sys.argv[1]=="root-write":
  if os.geteuid()!=0:raise SystemExit("Root entrypoint update requires existing sudo")
  value=json.load(sys.stdin);atomic(Path("/usr/local/share/ssh-init.sh"),value["data"].encode(),value["expected"])
 else:main(sys.argv[1])
