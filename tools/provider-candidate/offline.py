"""Run regression commands in a fresh loopback-only network namespace.
No Codespace credentials, external network, package install or paid model API.
"""
import os,subprocess,sys
from pathlib import Path
if sys.argv[1]=='--inside':
    if os.geteuid()!=0:raise SystemExit('Network isolation requires the runner sudo capability')
    uid,gid=map(int,sys.argv[2:4]);command=sys.argv[4:]
    subprocess.run(['/usr/sbin/ip','link','set','lo','up'],check=True)
    os.setgroups([]);os.setgid(gid);os.setuid(uid)
    os.execvpe(command[0],command,os.environ)
if not sys.argv[1:]:raise SystemExit('Command required')
allowed={'PATH','HOME','CI','TMPDIR','BUN_INSTALL_CACHE_DIR','NODE_PATH','PYTHONDONTWRITEBYTECODE',
         'OPENCODE_DISABLE_AUTOUPDATE','OPENCODE_DISABLE_MODELS_FETCH','OPENCODE_DISABLE_DEFAULT_PLUGINS',
         'OPENCODE_DISABLE_EXTERNAL_SKILLS','OPENCODE_DISABLE_LSP_DOWNLOAD','OPENCODE_TEST_HOME','OPENCODE_TEST_MANAGED_CONFIG_DIR',
         'NPM_CONFIG_AUDIT','OPENCODE_EXPERIMENTAL_EVENT_SYSTEM','OPENCODE_EXPERIMENTAL_WORKSPACES'}
env={k:v for k,v in os.environ.items() if k in allowed}
env.update(CI='1',PYTHONDONTWRITEBYTECODE='1',NPM_CONFIG_AUDIT='false')
cmd=['sudo','-n','/usr/bin/env','-i',*(f'{k}={v}' for k,v in env.items()),'unshare','--net','--',sys.executable,
     '-B',str(Path(__file__).resolve()),'--inside',str(os.getuid()),str(os.getgid()),*sys.argv[1:]]
sys.exit(subprocess.run(cmd).returncode)
