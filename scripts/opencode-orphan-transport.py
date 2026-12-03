"""Bounded local transport and acceptance checks; never retries a write."""
import hashlib,http.client,json,os,signal,socket,subprocess
from pathlib import Path
class UncertainWrite(RuntimeError):pass
def private_save(path,value):
 path=Path(path);temporary=path.with_name('.'+path.name+'.private-tmp')
 if path.is_symlink():raise ValueError('Refusing private-file symlink')
 fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  with os.fdopen(fd,'w') as f:
   # Explicit mode is necessary on filesystems with inherited default ACLs;
   # umask alone does not guarantee a private service file.
   os.fchmod(f.fileno(),0o600);json.dump(value,f);f.flush();os.fsync(f.fileno())
  os.replace(temporary,path)
  fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
  try:os.fsync(fd)
  finally:os.close(fd)
 finally:temporary.unlink(missing_ok=True)
def deadline_handler(*_):raise TimeoutError('Local HTTP wall-clock deadline exceeded')
def request(port,method,route,body,headers,mark=None,deadline=15,socket_timeout=5):
 if method not in ('GET','PATCH') or not route.startswith('/') or '\r' in route or '\n' in route:raise ValueError('Unsupported local request')
 old_handler=signal.signal(signal.SIGALRM,deadline_handler);old_timer=signal.setitimer(signal.ITIMER_REAL,deadline)
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=min(socket_timeout,deadline))
 try:
  if mark is not None:
   s=socket.socket();s.settimeout(min(socket_timeout,deadline));s.setsockopt(socket.SOL_SOCKET,socket.SO_MARK,mark);s.connect(('127.0.0.1',port));c.sock=s
  c.request(method,route,json.dumps(body) if body is not None else None,headers)
  response=c.getresponse();raw=response.read(4*1024*1024+1)
  if len(raw)>4*1024*1024:raise ValueError('Local response exceeds bound')
  return response.status,json.loads(raw) if raw else None
 finally:
  c.close();signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old_handler)
  if old_timer[0]:signal.setitimer(signal.ITIMER_REAL,*old_timer)
def run_once(command,read_back,expected_after,deadline=45):
 """One subprocess attempt, then factual read-back even after timeout/failure.

 The callback must itself be bounded (a read-only local SQLite query is used by
 the controller). An unchanged/unknown value after timeout is NOT authority to
 submit the PATCH again: the server could still be completing that request.
 """
 timed_out=False
 try:result=subprocess.run(command,capture_output=True,text=True,timeout=deadline)
 except subprocess.TimeoutExpired:result=None;timed_out=True
 observed=read_back()
 if observed!=expected_after:raise UncertainWrite('Write outcome unconfirmed; preserve ledger and stop without replay')
 return {'accepted':True,'transport_timed_out':timed_out,'transport_returncode':result.returncode if result else None}
