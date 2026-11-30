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

def competing_work():
 # Fail closed if a renderer or another OpenCode process is active. The API
 # cannot prove the absence of work when the server is unreachable.
 for p in Path('/proc').iterdir():
  if not p.name.isdigit() or int(p.name)==os.getpid():continue
  try:
   args=(p/'cmdline').read_bytes().split(b'\0');exe=os.path.basename(args[0]).lower()
   if b'blender' in exe or b'ffmpeg' in exe or exe in (b'opencode',b'opencode-linux-x64',b'opencode-linux-x64-baseline'):return True
  except (OSError,IndexError):continue
 return False

def record_start_attempt():
 # Called only under the shared guardian lock. Persist a small rolling limit;
 # never erase user state or kill a process after an unsuccessful start.
 directory=H/'.local/state/opencode-guardian';directory.mkdir(mode=0o700,parents=True,exist_ok=True)
 if directory.is_symlink() or directory.stat().st_uid!=os.getuid():raise RuntimeError('unsafe_attempt_directory')
 path=directory/'start-attempts.json'
 if path.is_symlink():raise RuntimeError('unsafe_attempt_file')
 now=time.time();history=[]
 if path.exists():
  obj=json.loads(path.read_text())
  if not isinstance(obj,list) or any(not isinstance(x,(int,float)) or x>now+60 for x in obj):raise RuntimeError('invalid_attempt_history')
  history=[x for x in obj if now-x<900]
 if len(history)>=3:raise RuntimeError('restart_rate_limited')
 tmp=directory/('attempts-'+os.urandom(12).hex()+'.tmp')
 fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 try:
  with os.fdopen(fd,'w') as f:json.dump(history+[now],f);f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
 finally:
  if tmp.exists():tmp.unlink()

def tick(check_only=False):
 v=read_env();pw=v['OPENCODE_SERVER_PASSWORD']
 if health(pw):
  if not health(pw,False):raise RuntimeError('existing_auth_not_enforced')
  if check_only:emit('healthy_existing_server_preserved')
  return
 if check_only:raise RuntimeError('healthy_server_not_confirmed')
 if not port_free():raise RuntimeError('port_busy_refusing_restart')
 time.sleep(1)
 if health(pw):
  if not health(pw,False):raise RuntimeError('existing_auth_not_enforced')
  emit('healthy_existing_server_preserved');return
 if not port_free():raise RuntimeError('port_busy_refusing_restart')
 if competing_work():raise RuntimeError('active_work_refusing_start')
 path=v.get('OPENCODE_PROJECT_DIR','')
 # Preserve the exact current server's verified HOME cwd when the legacy factory path is absent.
 if path=='/workspaces/youtube-content-factory' and not os.path.isdir(path):path=str(H)
 if not path or not os.path.isdir(path):raise RuntimeError('project_missing')
 binary=shutil.which('opencode')
 if not binary:
  for p in (H/'.opencode/bin/opencode',H/'.local/bin/opencode',H/'.npm-global/bin/opencode',H/'node_modules/.bin/opencode'):
   if p.is_file() and os.access(p,os.X_OK):binary=str(p);break
 if not binary:raise RuntimeError('binary_missing')
 record_start_attempt()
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
