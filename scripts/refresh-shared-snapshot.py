#!/usr/bin/env python3
"""Atomic CAS refresh for the public reference mirror; never reads or modifies live state."""
import fcntl,hashlib,io,json,os,re,shutil,sys,tarfile,tempfile
from pathlib import Path
os.umask(0o077)
REV=re.compile(r'^[a-f0-9]{40}$');SHA=re.compile(r'^[a-f0-9]{64}$')
def fail(reason):raise RuntimeError(reason)
def digest(b):return hashlib.sha256(b).hexdigest()
def safe_path(n):
 p=Path(n)
 return isinstance(n,str) and n and not p.is_absolute() and all(x not in ('..','.') for x in n.split('/')) and '\\' not in n and '\x00' not in n
def parse_archive(raw):
 if len(raw)>10_000_000:fail('oversize')
 with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as tar:
  members=tar.getmembers();names=[m.name for m in members]
  if len(members)>200 or len(names)!=len(set(names)) or any(not m.isfile() or m.size>1000000 or not safe_path(m.name) for m in members):fail('unsafe_archive')
  if 'SNAPSHOT.json' not in names:fail('metadata_missing')
  m=json.load(tar.extractfile('SNAPSHOT.json'));files=m.get('files');rev=m.get('revision','')
  if m.get('schema')!='arena-reference-snapshot/v1' or not REV.fullmatch(rev) or not isinstance(files,dict) or set(names)!=(set(files)|{'SNAPSHOT.json'}):fail('invalid_metadata')
  content={}
  for name,h in files.items():
   if not safe_path(name) or not isinstance(h,str) or not SHA.fullmatch(h):fail('invalid_digest')
   content[name]=tar.extractfile(name).read()
   if digest(content[name])!=h:fail('hash_mismatch')
  manifest=(json.dumps(m,sort_keys=True,indent=2)+'\n').encode()
  return rev,manifest,content

def verify_existing(root,ptr):
 rev=ptr.get('revision',''); h=ptr.get('snapshot_manifest_sha256','')
 if ptr.get('schema')!='arena-reference-active/v1' or not REV.fullmatch(rev) or not SHA.fullmatch(h):fail('invalid_pointer')
 base=root/'snapshots'/rev
 if base.is_symlink() or not base.is_dir():fail('snapshot_missing')
 manifest=base/'SNAPSHOT.json'
 if manifest.is_symlink() or not manifest.is_file() or digest(manifest.read_bytes())!=h:fail('manifest_changed')
 m=json.loads(manifest.read_bytes());files=m.get('files')
 if m.get('revision')!=rev or not isinstance(files,dict):fail('invalid_manifest')
 for rel,sha in files.items():
  if not safe_path(rel) or not isinstance(sha,str) or not SHA.fullmatch(sha):fail('invalid_manifest')
  p=base/rel
  if any((base.joinpath(*Path(rel).parts[:i])).is_symlink() for i in range(1,len(Path(rel).parts)+1)) or not p.is_file() or digest(p.read_bytes())!=sha:fail('snapshot_changed')
 return rev

def refresh(root,expected,raw):
 if not REV.fullmatch(expected):fail('invalid_expected')
 if root.is_symlink() or not root.is_dir() or root.stat().st_uid!=os.getuid():fail('unsafe_root')
 snapshots=root/'snapshots'
 if snapshots.is_symlink() or not snapshots.is_dir() or snapshots.stat().st_uid!=os.getuid():fail('unsafe_snapshots')
 rev,manifest,content=parse_archive(raw)
 lock=root/'.refresh.lock'
 fd=os.open(lock,os.O_CREAT|os.O_RDWR|getattr(os,'O_NOFOLLOW',0),0o600)
 with os.fdopen(fd,'r+') as f:
  fcntl.flock(f,fcntl.LOCK_EX)
  pointer=root/'ACTIVE.json'
  if pointer.is_symlink() or not pointer.is_file():fail('invalid_pointer')
  old=json.loads(pointer.read_bytes());oldrev=verify_existing(root,old)
  if oldrev!=expected:fail('conflict_active_revision')
  target=snapshots/rev
  if target.exists() or target.is_symlink():
   candidate={'schema':'arena-reference-active/v1','revision':rev,'snapshot_manifest_sha256':digest(manifest)}
   verify_existing(root,candidate)
  else:
   stage=Path(tempfile.mkdtemp(prefix='.stage-',dir=snapshots))
   try:
    for name,data in content.items():
     dest=stage/name;dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700);dest.write_bytes(data);os.chmod(dest,0o600)
    (stage/'SNAPSHOT.json').write_bytes(manifest);os.chmod(stage/'SNAPSHOT.json',0o600)
    os.rename(stage,target)
   finally:
    if stage.exists():shutil.rmtree(stage)
  new={'schema':'arena-reference-active/v1','revision':rev,'snapshot_manifest_sha256':digest(manifest)}
  fd,tmp=tempfile.mkstemp(prefix='.active-',dir=root)
  try:
   with os.fdopen(fd,'w') as out:json.dump(new,out,indent=2);out.write('\n');out.flush();os.fsync(out.fileno())
   os.replace(tmp,pointer)
   d=os.open(root,os.O_RDONLY);os.fsync(d);os.close(d)
  finally:
   if os.path.exists(tmp):os.unlink(tmp)
 return rev,len(content)
if __name__=='__main__':
 try:
  if len(sys.argv)!=2:fail('invalid_expected')
  rev,count=refresh(Path('/workspaces/.arena-shared-memory'),sys.argv[1],sys.stdin.buffer.read(10000001))
  print('refresh_success=True');print('snapshot_revision='+rev);print('verified_files='+str(count));print('bidirectional_sync_verified=False')
 except Exception as e:
  reasons={'oversize','unsafe_archive','metadata_missing','invalid_metadata','invalid_digest','hash_mismatch','invalid_pointer','snapshot_missing','manifest_changed','invalid_manifest','snapshot_changed','invalid_expected','unsafe_root','unsafe_snapshots','conflict_active_revision'}
  print('refresh_error='+str(e) if str(e) in reasons else 'refresh_error=other');sys.exit(1)
