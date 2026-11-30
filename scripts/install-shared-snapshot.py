#!/usr/bin/env python3
"""Verify and install an additive reference snapshot; never overwrite project state."""
import hashlib,io,json,os,re,shutil,sys,tarfile,tempfile
from pathlib import Path
os.umask(0o077)
W=Path('/workspaces');ROOT=W/'.arena-shared-memory';F=Path('/home/codespace/youtube-factory');R=W/'codespaces-blank'
INSTRUCTIONS='''# Shared project memory (additive reference)

For this project, read `/workspaces/.arena-shared-memory/ACTIVE.json` to identify the checked Git reference snapshot under `/workspaces/.arena-shared-memory/snapshots/`, then consult its `shared_memory/README.md` and `shared_memory/contract.json`. Also consult the existing private `/home/codespace/youtube-factory/state/project_state.json` when relevant. These are separate sources: retain differences and provenance; do not silently overwrite either one or assume a listed tool is installed or safe. No secrets, personal project data, private code, media or credentials in the public repository. No Kimi, paid APIs, private code to AI Horde or public ports. The snapshot is not yet an automatic bidirectional sync; preserve existing sessions and state.
'''
def safe_dir(p):return p.is_dir() and not p.is_symlink() and p.stat().st_uid==os.getuid()
def main():
 if not all(safe_dir(p) for p in (W,F,R,F/'state',R/'state')):raise RuntimeError('unsafe_parent')
 raw=sys.stdin.buffer.read(10_000_001)
 if len(raw)>10_000_000:raise RuntimeError('oversize')
 with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as tar:
  members=tar.getmembers();names=[x.name for x in members]
  if len(members)>200 or len(names)!=len(set(names)) or any(not m.isfile() or m.size>1_000_000 or m.name.startswith('/') or '..' in Path(m.name).parts for m in members):raise RuntimeError('unsafe_archive')
  if 'SNAPSHOT.json' not in names:raise RuntimeError('metadata_missing')
  meta=json.load(tar.extractfile('SNAPSHOT.json'));files=meta.get('files',{});rev=meta.get('revision','')
  if meta.get('schema')!='arena-reference-snapshot/v1' or not isinstance(files,dict) or not re.fullmatch(r'[a-f0-9]{40}',rev) or set(names)!=(set(files)|{'SNAPSHOT.json'}):raise RuntimeError('invalid_metadata')
  items={}
  for n,digest in files.items():
   if not isinstance(digest,str) or not re.fullmatch(r'[a-f0-9]{64}',digest):raise RuntimeError('invalid_digest')
   b=tar.extractfile(n).read()
   if hashlib.sha256(b).hexdigest()!=digest:raise RuntimeError('hash_mismatch')
   items[n]=b
  manifest=json.dumps(meta,sort_keys=True,indent=2).encode()+b'\n'
 for p in (F/'state/project_state.json',R/'state/project_state.json'):
  if p.is_symlink() or not p.is_file():raise RuntimeError('state_unavailable')
 if ROOT.is_symlink() or (ROOT.exists() and not safe_dir(ROOT)):raise RuntimeError('unsafe_target')
 if ROOT.exists():raise RuntimeError('target_exists_no_overwrite')
 for p in (F/'AGENTS.md',R/'AGENTS.md'):
  if p.exists() or p.is_symlink():raise RuntimeError('instruction_exists_no_overwrite')
 backup=Path(tempfile.mkdtemp(prefix='.arena-shared-before-',dir=str(W)))
 shutil.copyfile(F/'state/project_state.json',backup/'factory-state.json');shutil.copyfile(R/'state/project_state.json',backup/'checkout-state.json')
 for p in backup.iterdir():os.chmod(p,0o600)
 staging=Path(tempfile.mkdtemp(prefix='.arena-shared-stage-',dir=str(W)))
 try:
  snap=staging/'snapshots'/rev;snap.mkdir(parents=True,mode=0o700)
  for n,b in items.items():
   dest=snap/n;dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700);dest.write_bytes(b);os.chmod(dest,0o600)
  (snap/'SNAPSHOT.json').write_bytes(manifest);os.chmod(snap/'SNAPSHOT.json',0o600)
  (staging/'ACTIVE.json').write_text(json.dumps({'schema':'arena-reference-active/v1','revision':rev,'snapshot_manifest_sha256':hashlib.sha256(manifest).hexdigest()},indent=2)+'\n');os.chmod(staging/'ACTIVE.json',0o600)
  if ROOT.exists() or ROOT.is_symlink():raise RuntimeError('target_changed')
  os.rename(staging,ROOT)
 finally:
  if staging.exists():shutil.rmtree(staging)
 written=0
 for p in (F/'AGENTS.md',R/'AGENTS.md'):
  fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
  with os.fdopen(fd,'w') as f:f.write(INSTRUCTIONS)
  written+=1
 print('shared_snapshot_installed=True');print('snapshot_revision='+rev);print('snapshot_verified_files='+str(len(items)));print('instruction_files_created='+str(written));print('original_states_unchanged=True');print('backup_id='+backup.name.lstrip('.'));print('bidirectional_sync_verified=False')
if __name__=='__main__':
 try:main()
 except Exception as e:
  allowed={'unsafe_parent','oversize','unsafe_archive','metadata_missing','invalid_metadata','invalid_digest','hash_mismatch','state_unavailable','unsafe_target','target_exists_no_overwrite','instruction_exists_no_overwrite','target_changed'}
  print('install_error='+str(e) if str(e) in allowed else 'install_error=other');sys.exit(1)
