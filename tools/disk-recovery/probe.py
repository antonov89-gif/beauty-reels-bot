import os,sys,json,fcntl,struct,tempfile,hashlib,subprocess
from pathlib import Path
home=Path('/home/codespace');uid=home.stat().st_uid;run=sys.argv[1];assert run.isdigit();os.umask(0o077)
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700);os.chown(folder,uid,home.stat().st_gid)
report={'mode':'capacity-alternatives-probe','mounts':{},'dedupe_fixture':{},'staging_files':[]}
for p in (home,Path('/workspaces'),Path('/var/tmp')):
 s=os.statvfs(p);report['mounts'][str(p)]={'dev':p.stat().st_dev,'free':s.f_bavail*s.f_frsize,'fs':subprocess.check_output(['stat','-f','-c','%T',str(p)],text=True).strip()}
with tempfile.TemporaryDirectory(prefix='dedupe-fixture-',dir='/var/tmp') as temp:
 a=Path(temp)/'a';b=Path(temp)/'b';payload=os.urandom(65536);a.write_bytes(payload);b.write_bytes(payload)
 with a.open('rb') as src,b.open('r+b') as dst:
  request=bytearray(struct.pack('QQHHI',0,len(payload),1,0,0)+struct.pack('qQQiI',dst.fileno(),0,0,0,0))
  try:
   fcntl.ioctl(src.fileno(),0xc0189436,request,True)
   fd,offset,count,status,reserved=struct.unpack_from('qQQiI',request,24)
   report['dedupe_fixture']={'status':status,'deduplicated_bytes':count,'data_unchanged':a.read_bytes()==b.read_bytes()==payload,'separate_inodes':a.stat().st_ino!=b.stat().st_ino}
  except OSError as e:report['dedupe_fixture']={'errno':e.errno,'error':e.strerror,'data_unchanged':a.read_bytes()==b.read_bytes()==payload}
root=home/'.local/state/opencode-bootstrap-inputs'
for name in ('47013827158','47018002274','47161220197','47168548805'):
 p=root/name/'opencode'
 if p.is_file() and not p.is_symlink():
  s=p.stat();report['staging_files'].append({'path':str(p),'sha256':hashlib.file_digest(p.open('rb'),'sha256').hexdigest(),'bytes':s.st_size,'allocated':s.st_blocks*512,'nlink':s.st_nlink})
# Exact installer capacity estimate, without creating another backup.
journal=json.loads((home/'.local/state/opencode-rollout/47161220197/journal.json').read_text())
def size(p,node):
 if 'sha256' in node:return p.stat().st_size
 return sum(size(p/n,v) for n,v in node.get('files',{}).items())
estimate=sum(size(Path(p),v) for section in journal['files'].values() for p,v in section.items())
managed=home/'.local/share/opencode-managed/opencode'
report['installer_capacity']={'file_bytes':estimate,'managed_binary_bytes':managed.stat().st_size,'required_gate_bytes':estimate*2+3*managed.stat().st_size}
report['diagnostic_binary_copies']=[]
old=home/'.local/state/opencode-archive-diagnostics/47184318953'
for manifest in old.glob('*.manifest.json'):
 records,links=json.loads(manifest.read_text())
 for rel,node in records.items():
  if node.get('sha256')=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478':
   p=Path('/var/tmp')/manifest.name.removesuffix('.manifest.json')/rel
   report['diagnostic_binary_copies'].append({'path':str(p),'sha_matches':hashlib.file_digest(p.open('rb'),'sha256').hexdigest()==node['sha256'],'bytes':p.stat().st_size,'nlink':p.stat().st_nlink})
# Kernel lease semantics tested on throwaway data only.
import signal,mmap,errno
signal.signal(signal.SIGIO,lambda *_:None)
with tempfile.TemporaryDirectory(prefix='lease-fixture-',dir='/var/tmp') as temp:
 p=Path(temp)/'file';p.write_bytes(b'x'*4096)
 with p.open('r+b') as f:
  try:
   fcntl.fcntl(f,fcntl.F_SETLEASE,fcntl.F_WRLCK);report['write_lease_supported']=True
   fcntl.fcntl(f,fcntl.F_SETLEASE,fcntl.F_UNLCK)
  except OSError as exc:report['write_lease_error']=exc.errno
  mapping=mmap.mmap(f.fileno(),4096)
  try:
   fcntl.fcntl(f,fcntl.F_SETLEASE,fcntl.F_WRLCK);report['write_lease_rejects_writable_mapping']=False
   fcntl.fcntl(f,fcntl.F_SETLEASE,fcntl.F_UNLCK)
  except OSError as exc:report['write_lease_rejects_writable_mapping']=exc.errno==errno.EAGAIN
  finally:mapping.close()
p=folder/'report.json';p.write_text(json.dumps(report));p.chmod(0o600);os.chown(p,uid,home.stat().st_gid)
print('Read-only capacity report and synthetic dedupe probe saved')
