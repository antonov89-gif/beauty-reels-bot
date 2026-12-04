"""Bounded, temporary staging of the already signed ELF; no host lifecycle calls."""
import hashlib,json,os,pwd,shutil,stat,subprocess,sys
from pathlib import Path
SIZE=256*1024**2
HEADROOM=3*1024**3
BASE=Path('/var/tmp')

def cgroup_limits(root=Path('/sys/fs/cgroup'),membership=Path('/proc/self/cgroup'),mounts=Path('/proc/self/mountinfo')):
 maximum=root/'memory.max';current=root/'memory.current'
 if maximum.exists():return maximum.read_text().strip(),int(current.read_text())
 # The root cgroup v2 has no memory.max by kernel design. Prove both the
 # process membership and the mounted hierarchy root before using this case.
 rows=[row.split() for row in mounts.read_text().splitlines()]
 unified_root=any(row[3]=='/' and row[4]==str(root) and row[row.index('-')+1]=='cgroup2' for row in rows)
 if (membership.read_text().strip()=='0::/' and unified_root
     and 'memory' in (root/'cgroup.controllers').read_text().split()):
  return 'max',int(current.read_text())
 # Standard hosted Linux runners may still use the legacy memory controller.
 # Resolve its actual membership against its mounted root, then account for
 # every visible ancestor limit. Missing/unreadable evidence still blocks.
 groups=[row.split(':',2) for row in membership.read_text().splitlines()]
 memory=[row[2] for row in groups if len(row)==3 and 'memory' in row[1].split(',')]
 controllers=[row for row in rows if row[row.index('-')+1]=='cgroup' and 'memory' in row[row.index('-')+3].split(',')]
 if len(memory)==len(controllers)==1:
  mount=controllers[0];origin=Path(mount[3]);member=Path(memory[0]);base=Path(mount[4])
  if not member.is_absolute() or '..' in member.parts or not member.is_relative_to(origin):raise ValueError('Ambiguous legacy memory membership')
  node=base/member.relative_to(origin);limits=[]
  while True:
   limit=int((node/'memory.limit_in_bytes').read_text());used=int((node/'memory.usage_in_bytes').read_text());limits.append((limit-used,limit,used))
   if node==base:break
   node=node.parent
  _,limit,used=min(limits)
  return str(limit),used
 raise ValueError('Cannot prove the effective memory limit; installation blocked')

def memory_gate(meminfo=None,maximum=None,current=None):
 if meminfo is None:meminfo=Path('/proc/meminfo').read_text()
 values={row.split(':',1)[0]:int(row.split()[1])*1024 for row in meminfo.splitlines() if ':' in row}
 if values.get('MemAvailable',0)<HEADROOM:raise ValueError('Insufficient available RAM; no mount or installation')
 if maximum is None or current is None:
  observed_max,observed_current=cgroup_limits()
  if maximum is None:maximum=observed_max
  if current is None:current=observed_current
 if maximum!='max' and int(maximum)-current<HEADROOM:raise ValueError('Insufficient cgroup memory headroom')
 return {'mem_available':values['MemAvailable'],'cgroup_max':maximum,'cgroup_current':current,'required_headroom':HEADROOM,'tmpfs_limit':SIZE}

def target(run):
 if not run.isascii() or not run.isdigit() or not 1<=len(run)<=20:raise ValueError('Invalid operation ID')
 return BASE/('opencode-provider-input-'+run)

def mount_record(path):
 for row in Path('/proc/self/mountinfo').read_text().splitlines():
  fields=row.split();split=fields.index('-')
  if fields[4]==str(path):
   if fields[split+1]!='tmpfs' or not {'nosuid','nodev'}<=set(fields[5].split(',')):raise ValueError('Unexpected input mount')
   usage=os.statvfs(path)
   if usage.f_blocks*usage.f_frsize>SIZE:raise ValueError('RAM input exceeds the approved size bound')
   return {'mount_id':fields[0],'filesystem':fields[split+1]}
 raise ValueError('Input directory is not the exact bounded tmpfs mount')

def prepare(run,uid=None,gid=None):
 if os.geteuid()!=0:raise ValueError('Existing noninteractive sudo is required')
 if uid is None:
  owner=pwd.getpwnam('codespace');uid,gid=owner.pw_uid,owner.pw_gid
 path=target(run);memory=memory_gate()
 # An existing directory/mount is evidence to inspect, never a stale takeover.
 path.mkdir(mode=0o700)
 try:subprocess.run(['mount','-t','tmpfs','-o',f'size={SIZE},mode=0700,uid={uid},gid={gid},nosuid,nodev','tmpfs',str(path)],check=True,capture_output=True)
 except BaseException:path.rmdir();raise
 info=path.lstat()
 if path.is_symlink() or not stat.S_ISDIR(info.st_mode) or (info.st_uid,info.st_gid,stat.S_IMODE(info.st_mode))!=(uid,gid,0o700):raise ValueError('Unsafe input mount ownership')
 record={'run_id':run,'path':str(path),'uid':uid,'gid':gid,**memory,**mount_record(path)}
 print(json.dumps(record))
 return record

def verify(run,record):
 path=target(run);actual=mount_record(path);s=path.lstat()
 if record['path']!=str(path) or record['run_id']!=run or actual['mount_id']!=record['mount_id']:raise ValueError('Input mount changed')
 if path.is_symlink() or (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))!=(record['uid'],record['gid'],0o700):raise ValueError('Input directory identity changed')
 binary=path/'opencode';s=binary.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=record['uid'] or s.st_nlink!=1 or s.st_mode&0o077 or binary.is_symlink():raise ValueError('Unsafe incoming ELF')
 with binary.open('rb') as source:observed=hashlib.file_digest(source,'sha256').hexdigest()
 if observed!='f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf':raise ValueError('Incoming signed ELF checksum differs')
 memory_gate()
 return path

if __name__=='__main__':
 os.umask(0o077)
 if len(sys.argv)==3 and sys.argv[1]=='prepare':prepare(sys.argv[2])
 elif len(sys.argv)==4 and sys.argv[1]=='verify':
  record=json.loads(Path(sys.argv[3]).read_text());verify(sys.argv[2],record);print('Signed RAM input verified; all original disk gates remain mandatory')
 else:raise SystemExit('Only prepare and verify are supported; no deletion or host start/stop')
