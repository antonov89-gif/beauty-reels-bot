#!/usr/bin/env python3
"""Non-destructive private diagnostic archives; NO source deletion or replacement."""
import fcntl, hashlib, json, os, re, shutil, signal, stat, subprocess, sys, tempfile
from pathlib import Path
from stream_verify import verify, VerificationError

PLAN_SHA = 'd35635aa72b8fdc201693e01da565d983e49e299b32115f784222b68f244d8da'
ITEMS = {
 'opencode-state-diff-47109371455':18615398, 'opencode-state-diff-47109733608':18615439,
 'catalog-preflight-gp3mrxyr':21740909, 'catalog-preflight-3rl036gx':21740076,
 'catalog-preflight-jy0lyp09':21740935, 'opencode-state-diff-47110161180':37299720,
 'opencode-state-diff-47112571036':72240508, 'opencode-state-diff-47114326192':72373087,
}
RESERVE=64*1024*1024
class Blocked(Exception): pass

def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
 return h.hexdigest()

def private_dir(p):
 p=Path(p)
 if not p.is_dir() or p.is_symlink(): raise Blocked('private directory missing or symlink')
 s=p.stat()
 if s.st_uid != os.getuid() or s.st_mode & 0o077: raise Blocked('private directory ownership/mode')

def manifest(root):
 root=Path(root); st=root.lstat(); device=st.st_dev
 if not stat.S_ISDIR(st.st_mode) or root.is_symlink(): raise Blocked('root is not a directory')
 records={}; inodes={}; link_counts={}
 def walk(p,rel):
  s=p.lstat()
  if s.st_dev!=device: raise Blocked('nested filesystem')
  kind = 'd' if stat.S_ISDIR(s.st_mode) else 'f' if stat.S_ISREG(s.st_mode) else 'l' if stat.S_ISLNK(s.st_mode) else None
  if kind is None: raise Blocked('unsupported special file')
  attrs={k:os.getxattr(p,k,follow_symlinks=False).hex() for k in sorted(os.listxattr(p,follow_symlinks=False))}
  r={'kind':kind,'mode':stat.S_IMODE(s.st_mode),'uid':s.st_uid,'gid':s.st_gid,'mtime_ns':s.st_mtime_ns,'xattrs':attrs}
  if kind=='f':
   r['size']=s.st_size; r['sha256']=sha(p)
   key=(s.st_dev,s.st_ino); inodes.setdefault(key,[]).append(rel);link_counts[key]=s.st_nlink
  if kind=='l': r['target']=os.readlink(p)
  records[rel]=r
  if kind=='d':
   with os.scandir(p) as entries:
    for e in sorted(entries,key=lambda x:x.name): walk(Path(e.path),rel+'/'+e.name if rel else e.name)
 walk(root,'')
 if any(len(paths)!=link_counts[key] for key,paths in inodes.items()): raise Blocked('external hardlink')
 links=sorted(sorted(v) for v in inodes.values() if len(v)>1)
 return records,links

def allocated(root):
 total=0; seen=set()
 for base,dirs,files in os.walk(root,followlinks=False):
  for name in ['.']+dirs+files:
   p=Path(base) if name=='.' else Path(base)/name
   s=p.lstat(); key=(s.st_dev,s.st_ino)
   if key not in seen: seen.add(key); total+=s.st_blocks*512
 return total

def space_check(dest, source, estimated):
 if shutil.disk_usage(dest).free < estimated+RESERVE:
  raise Blocked('insufficient space for archive estimate and reserve')

def create_archive(source, archive, destination):
 command=['tar','--sort=name','--numeric-owner','--acls','--xattrs','--xattrs-include=*','--format=posix','--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime','-C',str(source.parent),'-czf','-',source.name]
 proc=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
 try:
  with open(archive,'xb') as out:
   while True:
    block=proc.stdout.read(256*1024)
    if not block: break
    if shutil.disk_usage(destination).free < RESERVE+len(block):
     raise Blocked('reserve exhausted during streaming write')
    out.write(block)
   out.flush();os.fsync(out.fileno())
  if proc.wait()!=0: raise Blocked('archive creation failed')
 except BaseException:
  proc.kill();proc.wait();raise
 finally:
  proc.stdout.close()

def check_processes(root):
 root=str(root.resolve(strict=True))
 def within(p): return p==root or p.startswith(root+'/')
 # Failure to inspect is not proof of idleness. Recheck both before and after.
 with os.scandir('/proc') as entries:
  processes=list(entries)
 for entry in processes:
  if not entry.name.isdigit() or int(entry.name)==os.getpid(): continue
  try:
   for label in ('cwd','root','exe'):
    try: value=os.readlink(entry.path+'/'+label).removesuffix(' (deleted)')
    except FileNotFoundError:
     if not os.path.exists(entry.path): break
     # Kernel processes may have no exe; cwd/root remain essential.
     if label=='exe': continue
     raise
    if within(value): raise Blocked('active process references source')
   with os.scandir(entry.path+'/fd') as descriptors:
    for fd in descriptors:
     try: value=os.readlink(fd.path).removesuffix(' (deleted)')
     except FileNotFoundError: continue
     if within(value): raise Blocked('active fd references source')
  except FileNotFoundError:
   if os.path.exists(entry.path): raise Blocked('incomplete process inspection')
  except PermissionError: raise Blocked('uninspectable process')

def check_mounts(root):
 root=str(root.resolve(strict=True))
 with open('/proc/self/mountinfo',encoding='utf8') as f:
  for line in f:
   fields=line.split()
   if len(fields)<6: raise Blocked('mount table incomplete')
   mount=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m.group(1),8)),fields[4])
   if mount==root or mount.startswith(root+'/'): raise Blocked('mount within source')

def write_journal(path, state, source, stage_name):
 payload={'state':state,'source':str(source),'staging':stage_name,'source_retained':True}
 fd,tmp=tempfile.mkstemp(prefix='.journal-',dir=path.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf8') as f:
   json.dump(payload,f);f.write('\n');f.flush();os.fsync(f.fileno())
  os.replace(tmp,path)
  dfd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY);os.fsync(dfd);os.close(dfd)
 finally:
  if os.path.exists(tmp): os.unlink(tmp)

def archive_one(source, destination, estimated, process_check=check_processes):
 source=Path(source); destination=Path(destination); private_dir(destination)
 journal=destination/(source.name+'.journal.json')
 if journal.exists() or journal.is_symlink() or (destination/source.name).exists() or (destination/(source.name+'.tar.gz')).exists(): raise Blocked('destination already exists')
 check_mounts(source); process_check(source); space_check(destination,source,estimated)
 identity=(source.lstat().st_dev,source.lstat().st_ino)
 before=manifest(source)
 stage=Path(tempfile.mkdtemp(prefix='.archive-stage-',dir=destination)); os.chmod(stage,0o700)
 try:
  write_journal(journal,'staging',source,stage.name)
  archive=stage/'archive.tar.gz'
  create_archive(source,archive,destination)
  try: verify(archive,source.name,before)
  except VerificationError as exc: raise Blocked('stream verification failed') from exc
  if identity != (source.lstat().st_dev,source.lstat().st_ino) or before != manifest(source): raise Blocked('source changed during archive')
  check_mounts(source); process_check(source)
  digest=sha(archive)
  # Publish a single complete private directory; never overwrite previous archives.
  receipt={'source':str(source),'archive_sha256':digest,'status':'stream_verified_copy_source_retained','restoration':'extract archive.tar.gz under a new empty destination; review links first'}
  with open(stage/'receipt.json','x',encoding='utf8') as f: json.dump(receipt,f);f.write('\n');f.flush();os.fsync(f.fileno())
  with open(archive,'rb') as f: os.fsync(f.fileno())
  dfd=os.open(stage,os.O_RDONLY|os.O_DIRECTORY);os.fsync(dfd);os.close(dfd)
  write_journal(journal,'verified_before_publish',source,stage.name)
  final=destination/source.name
  os.rename(stage,final)
  dfd=os.open(destination,os.O_RDONLY|os.O_DIRECTORY);os.fsync(dfd);os.close(dfd)
  write_journal(journal,'published_source_retained',source,stage.name)
  return final
 finally:
  if stage.exists(): shutil.rmtree(stage)

def strings(obj):
 if isinstance(obj,dict):
  for k,v in obj.items(): yield k; yield from strings(v)
 elif isinstance(obj,list):
  for v in obj: yield from strings(v)
 elif isinstance(obj,str): yield obj

def main(run):
 if not run.isdecimal() or len(run)>20: raise Blocked('invalid run id')
 home=Path.home(); plan=home/'.local/state/opencode-archive-diagnostics/47172353143/report.json'
 if plan.is_symlink() or sha(plan)!=PLAN_SHA: raise Blocked('plan checksum mismatch')
 data=json.loads(plan.read_text()); values=set(strings(data))
 if any('/var/tmp/'+x not in values for x in ITEMS): raise Blocked('plan does not contain all exact roots')
 parent=home/'.local/state/opencode-archive-diagnostics'; private_dir(parent)
 # Avoid symlinked ancestors and escape from the expected private tree.
 if parent.resolve() != parent.absolute(): raise Blocked('symlinked private parent')
 lockfd=os.open(parent/'.safe-archive.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
 fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
 out=parent/('safe-archive-'+run); out.mkdir(mode=0o700); private_dir(out)
 for name,estimate in ITEMS.items():
  source=Path('/var/tmp')/name
  if source.is_symlink() or source.lstat().st_uid != os.getuid(): raise Blocked('source ownership or identity')
  archive_one(source,out,estimate)
  print('Verified private archive copy:',name,flush=True)
 print('COMPLETED: source directories retained; no space freed.')
if __name__=='__main__':
 os.umask(0o077)
 def stop(_sig,_frame): raise Blocked('operation interrupted')
 signal.signal(signal.SIGTERM,stop); signal.signal(signal.SIGHUP,stop)
 try: main(sys.argv[1])
 except (Blocked,OSError,ValueError,IndexError,subprocess.SubprocessError):
  print('BLOCKED: verification or safety precondition failed; sources retained.',file=sys.stderr);sys.exit(1)
