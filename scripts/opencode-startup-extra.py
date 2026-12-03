#!/usr/bin/env python3
import os,json,hashlib,sys,stat,re,shutil
from pathlib import Path
os.umask(0o077);run=sys.argv[1];assert re.fullmatch("[0-9]{1,20}",run)
home=Path.home();result={"files":[],"dependencies":{k:shutil.which(k) for k in ("runuser","timeout","sudo","python3")}}
for p in (Path("/workspaces/.opencode-recovery/start-opencode.sh"),home/".local/bin/freellmapi-guardian.sh",home/".local/bin/omniroute-guardian.sh"):
 try:
  info=p.lstat();data=p.read_bytes()
  result["files"].append({"path":str(p),"uid":info.st_uid,"mode":oct(stat.S_IMODE(info.st_mode)),"symlink":p.is_symlink(),"sha256":hashlib.sha256(data).hexdigest(),"content":data.decode()})
 except OSError as e:result["files"].append({"path":str(p),"error":type(e).__name__})
root=home/".local/state/opencode-archive-diagnostics";folder=root/run;folder.mkdir(mode=0o700)
with os.fdopen(os.open(folder/"report.json",os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:json.dump(result,f)
print("Private recovery-entrypoint evidence collected")
