"""Synthetic-only transaction fixture. Not imported by the workflow.
Does not implement a production admission fence or safe production deletion.
"""
import json, os, shutil, stat, subprocess, tempfile
from pathlib import Path
import archive_diagnostics as a

class FixtureError(RuntimeError): pass

def fsync_dir(p):
 fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)

def save(root, data):
 fd,name=tempfile.mkstemp(prefix='.journal-',dir=root)
 try:
  with os.fdopen(fd,'w') as f: json.dump(data,f);f.flush();os.fsync(f.fileno())
  os.replace(name,root/'transaction.json');fsync_dir(root)
 finally:
  if os.path.exists(name):os.unlink(name)

def fixture_check(root):
 root=Path(root)
 if root.is_symlink() or not str(root.resolve()).startswith('/tmp/') or not (root/'ONLY_SYNTHETIC_FIXTURE').is_file():
  raise FixtureError('synthetic fixture marker and /tmp required')
 if root.stat().st_uid != os.getuid(): raise FixtureError('wrong owner')
 return root

def restore(root, snapshot):
 root=fixture_check(root);data=json.loads((root/'transaction.json').read_text());archive=root/'private'/'source'/'archive.tar.gz'
 if a.sha(archive)!=data['archive_sha256']:raise FixtureError('archive checksum mismatch')
 a.verify(archive,'source',snapshot)
 if (root/'source').exists():
  if a.manifest(root/'source')!=snapshot:raise FixtureError('source conflict')
  return
 temp=Path(tempfile.mkdtemp(prefix='restore-fixture-',dir=root))
 try:
  subprocess.run(['tar','--numeric-owner','--same-owner','--same-permissions','--acls','--xattrs','--xattrs-include=*','-xzf',str(archive),'-C',str(temp)],check=True)
  if a.manifest(temp/'source')!=snapshot:raise FixtureError('restored data mismatch')
  os.rename(temp/'source',root/'source');fsync_dir(root)
 finally:shutil.rmtree(temp)
 save(root,{**data,'state':'restored'})

def run(root,hook=lambda state:None):
 root=fixture_check(root);source=root/'source';private=root/'private';snapshot=a.manifest(source)
 # Fixtures are deliberately private and single-process. This does not validate
 # the live gate: no one may use this as a production fence.
 out=a.archive_one(source,private,1,process_check=lambda _:None)
 data={'state':'verified','archive_sha256':a.sha(out/'archive.tar.gz')}
 save(root,data);hook('verified')
 if a.manifest(source)!=snapshot:raise FixtureError('source changed')
 os.rename(source,root/'source.fixture-tomb');fsync_dir(root)
 data['state']='quarantined';save(root,data);hook('quarantined')
 # The archive was already fully verified; crash during this phase needs restore.
 data['state']='deleting';save(root,data);hook('deleting')
 shutil.rmtree(root/'source.fixture-tomb');fsync_dir(root)
 data['state']='archived';save(root,data);hook('archived')
 return snapshot
