#!/usr/bin/env python3
"""Read-only startup capability and OpenCode process metadata; never output secrets."""
import os,shutil,subprocess
from pathlib import Path
H=Path.home()
def out(k,v): print(k+'='+str(v),flush=True)
for label,path in {'server_env':H/'.config/opencode-server.env','guardian':H/'.local/bin/opencode-guardian.sh','bashrc':H/'.bashrc','user_service':H/'.config/systemd/user/opencode-guardian.service','devcontainer':Path('/workspaces/codespaces-blank/.devcontainer/devcontainer.json'),'workspace':Path('/workspaces/codespaces-blank'),'runtime_dir':Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))}.items():out(label+'_exists',path.exists())
try:
 data=(H/'.bashrc').read_text(errors='replace');out('bashrc_guardian_mentioned','opencode-guardian' in data)
except OSError:out('bashrc_readable',False)
for name in ('systemctl','crontab','opencode','flock','setsid'):out(name+'_available',bool(shutil.which(name)))
try:out('systemd_user_available',subprocess.run(['systemctl','--user','show-environment'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5).returncode==0)
except Exception:out('systemd_user_available',False)
try:
 for p in Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   args=(p/'cmdline').read_bytes().split(b'\0');a=[x.decode(errors='replace') for x in args if x]
   if not a or not any(os.path.basename(x)=='opencode' for x in a[:2]) or 'serve' not in a:continue
   cwd=os.readlink(p/'cwd');out('server_process_found',True);out('server_cwd_home',cwd==str(H));out('server_cwd_workspace',cwd==str(Path('/workspaces/codespaces-blank')));out('server_executable_present',os.path.exists('/proc/'+p.name+'/exe'))
  except OSError:pass
except OSError:out('proc_unreadable',True)
