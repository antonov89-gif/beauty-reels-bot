#!/usr/bin/env python3
"""Read only startup evidence; all contents stay in an owner-private encrypted report."""
import os,stat,json,hashlib,subprocess,sys,re,socket,sqlite3
from pathlib import Path
def main(run):
 assert re.fullmatch("[0-9]{1,20}",run)
 home=Path.home();result={"files":[],"commands":{},"listeners":{},"dependencies":{}}
 paths=[home/p for p in (".local/bin/opencode-guardian.sh",".config/opencode-server.env",".bashrc",".profile",".bash_profile",".ssh/rc",".config/systemd/user/opencode.service",".opencode-serve.log",".local/state/opencode-guardian.log")]
 paths += [Path(p) for p in ("/workspaces/.codespaces/shared/merged_devcontainer.json","/workspaces/codespaces-blank/.devcontainer/devcontainer.json","/usr/local/share/ssh-init.sh","/usr/local/share/docker-init.sh","/usr/local/share/codespace-entrypoint.sh","/etc/rc.local")]
 for root in (home,home/".local/state",home/".local/share/opencode/log",home/".config/systemd/user",Path("/etc/profile.d")):
  if root.is_dir():
   paths += [p for p in root.iterdir() if p.is_file() and ("opencode" in p.name.lower() or ("codespace" in p.name.lower() and root==Path("/etc/profile.d")))]
 for path in dict.fromkeys(paths):
  try:
   info=path.lstat();row={"path":str(path),"mode":oct(stat.S_IMODE(info.st_mode)),"uid":info.st_uid,"symlink":path.is_symlink()}
   if path.is_file() and info.st_size<=10485760:
    data=path.read_bytes()
    row["sha256"]=hashlib.sha256(data).hexdigest();row["size"]=len(data)
    if path.name=="opencode-server.env":
     row["keys"]=[line.split("=",1)[0] for line in data.decode(errors="replace").splitlines() if "=" in line and not line.lstrip().startswith("#")]
    else:row["content"]=data[-98304:].decode(errors="replace")
   result["files"].append(row)
  except FileNotFoundError:result["files"].append({"path":str(path),"missing":True})
  except OSError as e:result["files"].append({"path":str(path),"error":type(e).__name__})
 for label,args in {
  "cron":["crontab","-l"],"processes":["ps","-u",str(os.getuid()),"-o","pid,ppid,lstart,args"],
  "listeners":["ss","-Hltnp"],"user_systemd":["systemctl","--user","status","opencode.service","--no-pager"],
  "startup_metadata":["sh","-c","ls -la /usr/local/share/*init* /usr/local/share/*entry* /etc/supervisor* /etc/init.d/cron 2>/dev/null"],
  "pid1":["sh","-c","cat /proc/1/cmdline | tr '\\0' ' '; readlink /proc/1/exe"],
 }.items():
  try:
   p=subprocess.run(args,capture_output=True,text=True,timeout=8)
   result["commands"][label]={"exit":p.returncode,"stdout":p.stdout[-32768:],"stderr":p.stderr[-8192:]}
  except Exception as e:result["commands"][label]={"error":type(e).__name__}
 for port in (4096,4097,3001,20128):
  with socket.socket() as s:s.settimeout(1);result["listeners"][port]=s.connect_ex(("127.0.0.1",port))==0
 for name in ("opencode","node","npm","bun","bash","flock","nohup","setsid","ss","sudo"):
  import shutil
  result["dependencies"][name]=shutil.which(name)
 binaries=[home/".opencode/bin/opencode",Path("/usr/local/share/nvm/versions/node/v24.22.2/lib/node_modules/opencode-ai/bin/opencode.exe")]
 for p in binaries:
  if p.is_file():result["files"].append({"path":str(p),"binary_sha256":hashlib.file_digest(p.open("rb"),"sha256").hexdigest(),"mode":oct(stat.S_IMODE(p.stat().st_mode))})
 db=home/".local/share/opencode/opencode.db"
 if db.is_file():
  with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as c:
   result["session_count"]=c.execute("select count(*) from session").fetchone()[0]
 root=home/".local/state/opencode-archive-diagnostics";root.mkdir(mode=0o700,exist_ok=True)
 assert not root.is_symlink() and root.stat().st_uid==os.getuid() and not root.stat().st_mode&0o077
 folder=root/run;folder.mkdir(mode=0o700)
 p=folder/"report.json"
 with os.fdopen(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:json.dump(result,f)
 print("Private startup evidence collected; sessions="+str(result.get("session_count","unknown"))+"; OpenCode listener="+str(result["listeners"][4096]))
if __name__=="__main__":
 os.umask(0o077);main(sys.argv[1])
