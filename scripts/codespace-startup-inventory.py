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
try:
 r=subprocess.run(['systemctl','--user','show','opencode-guardian.service','--property=LoadState,ActiveState,SubState,UnitFileState,FragmentPath'],capture_output=True,text=True,timeout=5)
 for line in r.stdout.splitlines():
  k,_,v=line.partition('=')
  if k in {'LoadState','ActiveState','SubState','UnitFileState'} and v.isalnum():out('unit_'+k.lower(),v)
  if k=='FragmentPath':out('unit_fragment_expected',v==str(H/'.config/systemd/user/opencode-guardian.service'))
except Exception:out('unit_query_failed',True)
try:
 r=subprocess.run(['loginctl','show-user',str(os.getuid()),'--property=Linger','--value'],capture_output=True,text=True,timeout=5);out('user_linger_enabled',r.stdout.strip()=='yes')
except Exception:out('user_linger_query_failed',True)
for label,path in {'env':H/'.config/opencode-server.env','service':H/'.config/systemd/user/opencode-guardian.service','guardian':H/'.local/bin/opencode-guardian.sh'}.items():
 try:
  out(label+'_owner_is_user',path.stat().st_uid==os.getuid());out(label+'_symlink',path.is_symlink());out(label+'_mode_private',(path.stat().st_mode & 0o077)==0)
 except OSError:pass
try:
 r=subprocess.run(['systemctl','--user','show','opencode-guardian.service','--property=LoadState','--property=ActiveState','--property=SubState','--property=UnitFileState','--property=FragmentPath'],capture_output=True,text=True,timeout=5)
 out('unit_show_exit',r.returncode)
 for line in r.stdout.splitlines():
  k,_,v=line.partition('=')
  if k in {'LoadState','ActiveState','SubState','UnitFileState'} and len(v)<32 and all(c.isalnum() or c in '_-' for c in v):out('service_'+k.lower(),v)
  if k=='FragmentPath':out('service_fragment_expected',v==str(H/'.config/systemd/user/opencode-guardian.service'))
except Exception:pass
try:
 unit=(H/'.config/systemd/user/opencode-guardian.service').read_text(errors='replace')
 for name,match in {'oneshot':'Type=oneshot','guardian':'opencode-guardian.sh','restart_always':'Restart=always','default_target':'WantedBy=default.target'}.items():out('unit_contains_'+name,match in unit)
except OSError:pass
try:
 env=(H/'.config/opencode-server.env').read_text(errors='replace')
 out('env_contains_project', 'OPENCODE_PROJECT_DIR=' in env);out('env_contains_password','OPENCODE_SERVER_PASSWORD=' in env)
 out('env_mentions_missing_project','/workspaces/youtube-content-factory' in env)
except OSError:pass
try:
 p=Path(shutil.which('systemctl'));out('systemctl_is_symlink',p.is_symlink());out('systemctl_is_elf',p.resolve().read_bytes()[:4]==b'\x7fELF')
 for cmd in (['systemctl','--user','is-active','opencode-guardian.service'],['systemctl','--user','is-enabled','opencode-guardian.service']):
  r=subprocess.run(cmd,capture_output=True,text=True,timeout=5);out('service_'+cmd[2].replace('-','_')+'_exit',r.returncode);v=r.stdout.strip();out('service_'+cmd[2].replace('-','_')+'_known',v in {'active','inactive','enabled','disabled','failed','static','unknown'})
except Exception:pass

try:
 import hashlib
 g=H/'.local/bin/opencode-guardian.sh'
 out('guardian_matches_safe_revision',hashlib.sha256(g.read_bytes()).hexdigest()=='bdb30d8e8b9510c489437e2bde8c779724d7a77e9bb62784f345105482e1cc9e')
 out('startup_backup_count',len(list(Path('/workspaces').glob('.opencode-startup-backup-*'))))
except OSError:pass
try:
 count=0
 for p in Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   args=(p/'cmdline').read_bytes().split(b'\0')
   if b'--watch' in args and any(a.endswith(b'/opencode-safe-watchdog.py') for a in args):count+=1
  except OSError:pass
 out('watchdog_process_count',count)
 out('watchdog_hook_present','# >>> opencode-safe-watchdog >>>' in (H/'.bashrc').read_text(errors='replace'))
 out('watchdog_log_exists',(H/'.opencode-safe-watchdog.log').is_file())
except OSError:pass
try:
 out('network_namespace_isolation_available',subprocess.run(['unshare','--net','true'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5).returncode==0)
except Exception:out('network_namespace_isolation_available',False)
