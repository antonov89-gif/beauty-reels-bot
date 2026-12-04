"""Lossless storage for NEW transaction evidence and a shared fresh backup seed.
No existing evidence is rewritten; no comparison field or installer gate changes.
"""
import gzip,hashlib,json,os,shutil,stat
from pathlib import Path

LARGE={'catalog-preflight-diff.json','state-before-api.json','state-after-api.json','state-diff.json','catalog-approved-expected.json'}
def private_parent(path):
 path=Path(path);s=path.parent.lstat()
 if path.parent.is_symlink() or not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
  raise ValueError('Evidence directory is not owner-private')
 if path.is_symlink():raise ValueError('Evidence path is a symlink')
 return path
def packed(path,value,save):
 path=private_parent(path);target=path.with_name(path.name+'.gz');private_parent(target)
 if path.exists() or target.exists():raise ValueError('Refusing to overwrite existing evidence')
 tmp=target.with_name('.'+target.name+'.tmp');digest=hashlib.sha256();logical_size=0
 fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  with os.fdopen(fd,'wb') as out:
   with gzip.GzipFile(fileobj=out,mode='wb',mtime=0,compresslevel=3) as compressed:
    chunks=[];size=0
    for text in json.JSONEncoder(ensure_ascii=True,sort_keys=True,allow_nan=False).iterencode(value):
     chunks.append(text);size+=len(text)
     if size>=65536:
      data=''.join(chunks).encode();digest.update(data);logical_size+=len(data);compressed.write(data);chunks=[];size=0
    if chunks:
     data=''.join(chunks).encode();digest.update(data);logical_size+=len(data);compressed.write(data)
   out.flush();os.fsync(out.fileno())
  observed=hashlib.sha256()
  with gzip.open(tmp,'rb') as source:
   for block in iter(lambda:source.read(1024*1024),b''):observed.update(block)
  if observed.hexdigest()!=digest.hexdigest():raise ValueError('Compressed evidence read-back differs')
  if target.exists() or path.exists():raise ValueError('Evidence appeared concurrently')
  os.rename(tmp,target)
  directory=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
  try:os.fsync(directory)
  finally:os.close(directory)
  with target.open('rb') as source:compressed_sha=hashlib.file_digest(source,'sha256').hexdigest()
  manifest={'format':'gzip-json-complete','path':target.name,'logical_sha256':digest.hexdigest(),'compressed_sha256':compressed_sha,
            'logical_bytes':logical_size,'compressed_bytes':target.stat().st_size,'fields_omitted':False}
  save(path.with_name(path.name+'.manifest.json'),manifest)
  return manifest
 finally:tmp.unlink(missing_ok=True)
def read(path):
 path=Path(path);manifest=json.loads(path.with_name(path.name+'.manifest.json').read_text());target=path.with_name(manifest['path'])
 if target.parent!=path.parent or target.is_symlink():raise ValueError('Unsafe compressed evidence target')
 with target.open('rb') as source:
  if hashlib.file_digest(source,'sha256').hexdigest()!=manifest['compressed_sha256']:raise ValueError('Compressed evidence checksum differs')
 with gzip.open(target,'rb') as source:data=source.read()
 if hashlib.sha256(data).hexdigest()!=manifest['logical_sha256']:raise ValueError('Logical evidence checksum differs')
 return json.loads(data)
def seed_path(folder):
 folder=Path(folder);reference=folder/'seed-reference.json';private_parent(reference)
 info=reference.lstat()
 if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_nlink!=1 or info.st_mode&0o077:raise ValueError('Unsafe fresh-seed reference')
 data=json.loads(reference.read_text());cfg=json.loads((folder/'input.json').read_text());run=data['run_id']
 if not run.isdigit():raise ValueError('Invalid fresh-backup transaction')
 expected=Path(cfg['server']['env']['HOME'])/'.local/state/opencode-rollout'/run/'opencode.db'
 source=Path(data['source']);s=source.lstat()
 if source!=expected or source.resolve()!=source or not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or stat.S_IMODE(s.st_mode)!=0o400:raise ValueError('Seed is not the exact private read-only transaction backup')
 with source.open('rb') as f:
  if hashlib.file_digest(f,'sha256').hexdigest()!=data['sha256']:raise ValueError('Fresh seed checksum changed')
 return source
def activate(d,a,folder,database):
 folder=Path(folder).resolve();database=Path(database).resolve();fresh=folder/'opencode.db'
 original_save=d.private_save;original_snapshot=a.database_snapshot
 def save(path,value):
  path=Path(path)
  if path.parent.resolve()==folder and path.name in LARGE:return packed(path,value,original_save)
  return original_save(path,value)
 def snapshot(source,backup):
  source=Path(source).resolve()
  if backup is None or source!=database:return original_snapshot(source,backup)
  backup=Path(backup)
  is_fresh=backup==fresh
  is_seed=backup.name=='seed.db' and backup.parent.parent==Path('/var/tmp') and backup.parent.name.startswith('catalog-preflight-')
  if not (is_fresh or is_seed):return original_snapshot(source,backup)
  if not fresh.exists():
   if shutil.disk_usage(folder).free<database.stat().st_size+64*1024**2:raise ValueError('Fresh database backup and reserve do not fit')
   original_snapshot(source,fresh);fresh.chmod(0o400)
  if fresh.is_symlink():raise ValueError('Fresh backup is a symlink')
  expected=original_snapshot(fresh,None)
  if expected!=original_snapshot(source,None):raise ValueError('Live database changed after fresh online backup; never overwrite backup')
  if is_seed:
   private_parent(backup)
   reference=backup.with_name('seed-reference.json')
   if backup.exists() or reference.exists():raise ValueError('Private seed path already exists')
   with fresh.open('rb') as f:checksum=hashlib.file_digest(f,'sha256').hexdigest()
   original_save(reference,{'kind':'fresh-read-only-transaction-backup','run_id':folder.name,'source':str(fresh),'sha256':checksum})
  return expected
 d.private_save=save;a.database_snapshot=snapshot
 return original_save,original_snapshot
