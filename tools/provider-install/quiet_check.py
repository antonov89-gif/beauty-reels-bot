"""One bounded read-only check after its launching SSH exits; no relaxed guard."""
import hashlib,json,os,stat,subprocess,sys,time
from pathlib import Path

def private(directory):
 directory=Path(directory);s=directory.lstat()
 if directory.resolve()!=directory or not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700:raise ValueError('Unsafe quiet-check directory')
 return directory

def save_once(path,value):
 temporary=path.with_name('.'+path.name+'.tmp')
 fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  with os.fdopen(fd,'w') as out:json.dump(value,out);out.flush();os.fsync(out.fileno())
  os.link(temporary,path,follow_symlinks=False);temporary.unlink()
  fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
  try:os.fsync(fd)
  finally:os.close(fd)
 finally:temporary.unlink(missing_ok=True)

def worker(directory):
 directory=private(directory);time.sleep(3)
 result={'status':'blocked','read_only':True,'guard_unchanged':True,'attempts':1}
 try:
  with (directory/'check.log').open('xb') as log:
   cp=subprocess.run([sys.executable,'-B',str(directory/'opencode-bootstrap-maintenance.py'),'check'],stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=150)
  result.update(returncode=cp.returncode,status='passed' if cp.returncode==0 else 'blocked')
 except Exception as error:result['error_class']=type(error).__name__
 if (directory/'check.log').exists():
  with (directory/'check.log').open('rb') as source:result['log_sha256']=hashlib.file_digest(source,'sha256').hexdigest()
 save_once(directory/'result.json',result);return result

def launch(directory):
 directory=private(directory);save_once(directory/'launch.json',{'started_ns':time.time_ns(),'read_only':True,'attempts':1})
 with (directory/'worker.log').open('xb') as log:
  subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'worker',str(directory)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,close_fds=True)
 print('One unchanged read-only check launched; close SSH before its strict OS audit')

def read(directory):
 directory=private(directory);path=directory/'result.json'
 if not path.exists():print(json.dumps({'status':'pending-no-replay','evidence':str(directory)}));return 1
 info=path.lstat()
 if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o600:raise ValueError('Unsafe quiet-check result')
 result=json.loads(path.read_text());print(json.dumps(result));return 0 if result.get('status')=='passed' and result.get('returncode')==0 else 1

if __name__=='__main__':
 os.umask(0o077);mode=sys.argv[1];directory=Path(sys.argv[2])
 if mode=='launch':launch(directory)
 elif mode=='worker':worker(directory)
 elif mode=='read':sys.exit(read(directory))
 else:raise SystemExit('Only bounded read-only launch/worker/read are supported')
