"""Single-file archival transaction, using Arena's stream verifier.
Only explicit diagnostic/public binary candidates are eligible. Root required.
"""
import os,sys,stat,json,fcntl,signal,hashlib,tempfile,time,gzip,tarfile,decimal,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'diagnostic-archive/scripts'))
import archive_diagnostics as arena
from stream_verify import verify
class Blocked(RuntimeError):pass
def save(path,data):
 fd,name=tempfile.mkstemp(dir=path.parent,prefix='.journal-')
 try:
  with os.fdopen(fd,'w') as f:json.dump(data,f);f.flush();os.fsync(f.fileno())
  os.replace(name,path);sync(path.parent)
 finally:Path(name).unlink(missing_ok=True)
def sync(path):
 fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)
def record(p,fd=None):
 s=p.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1:raise Blocked('single regular file required')
 attrs=os.listxattr(p,follow_symlinks=False)
 # Rich metadata remains supported by Arena's whole-tree archiver. This narrower
 # optimization accepts only attribute-free diagnostic/public package copies.
 if attrs or s.st_mode&0o7000:raise Blocked('special attributes require whole-tree procedure')
 h=hashlib.sha256();offset=0
 if fd is not None:
  while True:
   block=os.pread(fd,1024*1024,offset)
   if not block:break
   h.update(block);offset+=len(block)
 digest=h.hexdigest() if fd is not None else arena.sha(p)
 return {'kind':'f','mode':stat.S_IMODE(s.st_mode),'uid':s.st_uid,'gid':s.st_gid,'mtime_ns':s.st_mtime_ns,'xattrs':{},'size':s.st_size,'sha256':digest}
def parent_attrs(p):return {k:os.getxattr(p,k,follow_symlinks=False).hex() for k in sorted(os.listxattr(p,follow_symlinks=False))}
def metadata_restore(p,r):
 os.chown(p,r['uid'],r['gid']);os.chmod(p,r['mode']);os.utime(p,ns=(p.stat().st_atime_ns,r['mtime_ns']))
def recover(journal):
 d=json.loads(journal.read_text());source=Path(d['source']);parent=source.parent;archive=journal.parent/'archive.tar.gz';r=d['record']
 if source.exists():
  s=source.lstat()
  if (s.st_dev,s.st_ino)!=tuple(d['identity']) or arena.sha(source)!=r['sha256']:raise Blocked('recovery source conflict; no overwrite')
  # No file data is ever restored over newer content.
  if d['state']!='prepared':
   current=record(source)
   if current not in (r,{**r,'uid':0,'gid':0},{**r,'uid':0,'gid':0,'mode':0}):raise Blocked('recovery metadata conflict; no overwrite')
   metadata_restore(source,r)
  d['state']='recovered_source_retained'
 else:
  if d.get('state') not in ('verified','archived') or arena.sha(archive)!=d.get('archive_sha256'):raise Blocked('missing source without committed archive')
  verify(archive,source.name,({'':r},[]));d['state']='archived'
 old=d['parent'];s=parent.lstat()
 if (s.st_dev,s.st_ino)!=tuple(old['identity']):raise Blocked('recovery parent conflict')
 os.chown(parent,old['uid'],old['gid']);os.chmod(parent,old['mode'])
 after=parent.stat()
 if (after.st_uid,after.st_gid,stat.S_IMODE(after.st_mode))!=(old['uid'],old['gid'],old['mode']) or parent_attrs(parent)!=old.get('xattrs',{}):raise Blocked('parent metadata restore mismatch')
 save(journal,d)
def pack(source,folder,hook=lambda _:None):
 if os.geteuid()!=0:raise Blocked('root required')
 def lease_break(*_):raise Blocked('kernel lease break; source retained')
 signal.signal(signal.SIGIO,lease_break)
 source=Path(source);folder=Path(folder);parent=source.parent
 if source.resolve()!=source or parent.is_symlink():raise Blocked('ambiguous source')
 folder.mkdir(mode=0o700);journal=folder/'journal.json';s=source.lstat();ps=parent.lstat();r=record(source)
 if set(parent_attrs(parent))-{'system.posix_acl_default'} or ps.st_mode&stat.S_ISUID:raise Blocked('parent metadata requires whole-tree procedure: mode='+oct(stat.S_IMODE(ps.st_mode))+' attrs='+str(os.listxattr(parent,follow_symlinks=False)))
 d={'kind':'single-file-diagnostic-archive','schema':1,'state':'prepared','source':str(source),'identity':[s.st_dev,s.st_ino],'record':r,'parent':{'identity':[ps.st_dev,ps.st_ino],'uid':ps.st_uid,'gid':ps.st_gid,'mode':stat.S_IMODE(ps.st_mode),'xattrs':parent_attrs(parent)}}
 save(journal,d);hook('prepared');fd=None
 try:
  # Persisted ownership boundary covers future path-based writers. Exclusive
  # kernel lease must also prove no previous open file descriptions or mappings.
  os.chown(parent,0,0);os.chmod(parent,0o700)
  if parent_attrs(parent)!=d['parent']['xattrs']:raise Blocked('parent ACL changed under fence')
  hook('parent_fenced')
  fd=os.open(source,os.O_RDONLY|os.O_NOFOLLOW)
  fcntl.fcntl(fd,fcntl.F_SETLEASE,fcntl.F_WRLCK)
  if record(source,fd)!=r or (os.fstat(fd).st_dev,os.fstat(fd).st_ino)!=tuple(d['identity']):raise Blocked('source changed before fence')
  arena.check_processes(parent);arena.check_mounts(parent)
  d['state']='fencing';save(journal,d);hook('fencing_intent')
  os.chown(source,0,0);hook('owner_set');os.chmod(source,0)
  # Permission boundary survives controller/keeper death. A root-owned file
  # cannot be reopened for writes through an earlier path/bind alias by its UID.
  fcntl.fcntl(fd,fcntl.F_SETLEASE,fcntl.F_RDLCK)
  d['state']='fenced';save(journal,d);hook('fenced')
  class Output:
   def __init__(self,file):self.file=file
   def write(self,b):
    if __import__('shutil').disk_usage(folder).free<len(b)+arena.RESERVE:raise Blocked('64 MiB reserve')
    return self.file.write(b)
   def flush(self):self.file.flush()
  archive=folder/'archive.tar.gz'
  with archive.open('xb') as output:
   os.fchmod(output.fileno(),0o600)
   with gzip.GzipFile(fileobj=Output(output),mode='wb',mtime=0) as gz:
    with tarfile.open(fileobj=gz,mode='w|',format=tarfile.PAX_FORMAT) as tf:
     info=tarfile.TarInfo(source.name);info.size=r['size'];info.uid=r['uid'];info.gid=r['gid'];info.mode=r['mode'];info.mtime=r['mtime_ns']//1000000000;info.pax_headers={'mtime':str(decimal.Decimal(r['mtime_ns'])/decimal.Decimal(1000000000))}
     with os.fdopen(os.dup(fd),'rb') as input:tf.addfile(info,input)
   output.flush();os.fsync(output.fileno())
  hook('archive_written')
  verify(archive,source.name,({'':r},[]))
  if record(source)!={**r,'uid':0,'gid':0,'mode':0} or fcntl.fcntl(fd,fcntl.F_GETLEASE)!=fcntl.F_RDLCK:raise Blocked('fence/data changed')
  d.update(state='verified',archive_sha256=arena.sha(archive));save(journal,d);hook('verified')
  # Atomic unlink of a single fenced inode, never recursive deletion.
  if (source.lstat().st_dev,source.lstat().st_ino)!=tuple(d['identity']):raise Blocked('source identity changed')
  source.unlink();sync(parent);hook('unlinked');d['state']='archived';save(journal,d)
 finally:
  if fd is not None:os.close(fd)
  recover(journal)
 return d

def supervise(source,folder,timeout=180,lock_fds=()):
 """Independent supervisor recovers the durable record if the worker dies."""
 folder=Path(folder)
 with (folder.parent/(folder.name+'.worker.log')).open('xb') as log:
  os.chmod(log.name,0o600)
  child=subprocess.Popen([sys.executable,'-B',__file__,'worker',str(source),str(folder)],stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,pass_fds=tuple(lock_fds))
  try:code=child.wait(timeout=timeout)
  except subprocess.TimeoutExpired:child.kill();child.wait();code=-9
  journal=folder/'journal.json'
  if journal.exists():recover(journal)
  if code:raise Blocked('worker failed; durable recovery inspected; no next source')
  result=json.loads(journal.read_text())
  if result['state']!='archived':raise Blocked('archive was not committed')
  return result
if __name__=='__main__':
 if len(sys.argv)==4 and sys.argv[1]=='worker':pack(Path(sys.argv[2]),Path(sys.argv[3]))
 else:raise SystemExit('Library worker requires explicit arguments')
