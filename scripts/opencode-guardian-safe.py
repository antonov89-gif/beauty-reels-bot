#!/usr/bin/env python3
"""Non-destructive OpenCode watchdog. Reads existing private env; never kills or rotates credentials."""
import base64,fcntl,http.client,json,os,shlex,shutil,socket,subprocess,sys,time
from pathlib import Path
H=Path.home(); ENV=H/'.config/opencode-server.env';PORT=4096

def emit(s):print(s,flush=True)
def read_env():
 if ENV.is_symlink() or not ENV.is_file() or ENV.stat().st_uid!=os.getuid() or ENV.stat().st_mode & 0o077:raise RuntimeError('unsafe_env')
 values={}
 for line in ENV.read_text().splitlines():
  line=line.strip()
  if not line or line.startswith('#'):continue
  key,sep,val=line.partition('=')
  if not sep or key not in {'OPENCODE_SERVER_PASSWORD','OPENCODE_PROJECT_DIR','OPENCODE_PORT'} or key in values:raise RuntimeError('unexpected_env')
  parts=shlex.split(val,posix=True)
  if len(parts)!=1:raise RuntimeError('invalid_env_value')
  values[key]=parts[0]
 if not values.get('OPENCODE_SERVER_PASSWORD') or values.get('OPENCODE_PORT','4096')!='4096':raise RuntimeError('invalid_env')
 return values

def health(password,auth=True):
 try:
  c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=3);headers={}
  if auth:headers['Authorization']='Basic '+base64.b64encode(('opencode:'+password).encode()).decode()
  c.request('GET','/global/health',headers=headers);r=c.getresponse();data=r.read(8192);status=r.status;c.close()
  if not auth:return status==401
  obj=json.loads(data);return status==200 and isinstance(obj,dict) and obj.get('healthy') is True
 except Exception:return False

def port_free():
 s=socket.socket();
 try:s.bind(('0.0.0.0',PORT));return True
 except OSError:return False
 finally:s.close()

def tick(check_only=False):
 v=read_env();pw=v['OPENCODE_SERVER_PASSWORD']
 if health(pw):
  if not health(pw,False):raise RuntimeError('existing_auth_not_enforced')
  if check_only:emit('healthy_existing_server_preserved')
  return
 if check_only:raise RuntimeError('healthy_server_not_confirmed')
 if not port_free():raise RuntimeError('port_busy_refusing_restart')
 path=v.get('OPENCODE_PROJECT_DIR','')
 # Preserve the exact current server's verified HOME cwd when the legacy factory path is absent.
 if path=='/workspaces/youtube-content-factory' and not os.path.isdir(path):path=str(H)
 if not path or not os.path.isdir(path):raise RuntimeError('project_missing')
 binary=shutil.which('opencode')
 if not binary:
  for p in (H/'.opencode/bin/opencode',H/'.local/bin/opencode',H/'.npm-global/bin/opencode',H/'node_modules/.bin/opencode'):
   if p.is_file() and os.access(p,os.X_OK):binary=str(p);break
 if not binary:raise RuntimeError('binary_missing')
 env=os.environ.copy();env['OPENCODE_SERVER_PASSWORD']=pw
 with (H/'.opencode-serve.log').open('ab') as log:
  subprocess.Popen([binary,'serve','--hostname','0.0.0.0','--port',str(PORT)],cwd=path,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,close_fds=True)
 for _ in range(45):
  if health(pw) and health(pw,False):emit('new_server_auth_verified');return
  time.sleep(1)
 raise RuntimeError('start_unverified_no_process_killed')

def main():
 mode=sys.argv[1:] or ['--once']
 if mode not in (['--once'],['--watch'],['--check']):raise RuntimeError('invalid_argument')
 if mode==['--check']:
  tick(check_only=True);return
 watch_lock=None
 if mode==['--watch']:
  watch_lock=(H/'.config/opencode-safe-watch.lock').open('a')
  os.chmod(watch_lock.name,0o600)
  try:fcntl.flock(watch_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:emit('watchdog_already_running');return
 lock=H/'.config/opencode-guardian.lock'
 with lock.open('a') as f:
  os.chmod(lock,0o600)
  if mode in (['--once'],['--check']):
   fcntl.flock(f,fcntl.LOCK_EX)
   try:tick(check_only=mode==['--check'])
   finally:fcntl.flock(f,fcntl.LOCK_UN)
  else:
   emit('watchdog_started')
   while True:
    try:
     fcntl.flock(f,fcntl.LOCK_EX);tick()
    except Exception as e:emit('watchdog_error_'+str(e))
    finally:fcntl.flock(f,fcntl.LOCK_UN)
    time.sleep(30)
if __name__=='__main__':
 try:main()
 except Exception as e:emit('guardian_error_'+str(e));sys.exit(1)
