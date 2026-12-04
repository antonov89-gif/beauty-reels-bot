"""Read-only source/preservation audit. No archive or source replacement."""
import sys,os,json,hashlib,stat,fcntl,struct,subprocess,gzip
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'scripts'))
import archive_diagnostics as a
HOME=Path('/home/codespace');uid=HOME.stat().st_uid
run=sys.argv[1];assert run.isdigit()
folder=HOME/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
os.chown(folder,uid,HOME.stat().st_gid)
def save(name,value):
 data=json.dumps(value,ensure_ascii=False).encode();assert len(data)<16*1024*1024
 if __import__('shutil').disk_usage(folder).free-len(data)<a.RESERVE:raise RuntimeError('reserve')
 p=folder/name;p.write_bytes(data);p.chmod(0o600);os.chown(p,uid,HOME.stat().st_gid)
plan=HOME/'.local/state/opencode-archive-diagnostics/47172353143/report.json'
assert a.sha(plan)==a.PLAN_SHA and not plan.is_symlink()
data=json.loads(plan.read_text());entries=data['entries']
assert len(entries)==8 and {e['path'] for e in entries}=={'/var/tmp/'+n for n in a.ITEMS}
report={'mode':'read-only-preservation-audit','plan_sha256':a.sha(plan),'sources':[],'master_context_files':[],'original_candidates':[],'errors':[],'deletion_authorized_by_audit':False}
# Search names only in existing original worktrees, never follow links or scan backup trees.
roots=[HOME/'youtube-factory',Path('/workspaces')]
blocked={'.git','node_modules','.cache','.local','vendor','.venv','__pycache__','snapshots','.arena-shared-memory'}
words=('dragon','planet','cosmos','space','architect','antigravity','kimi','last_spark','last-spark','animation-pilot')
creative={'.mp4','.mov','.blend','.glb','.gltf','.fbx','.hdr','.exr'}
index={};visited=0
for root in roots:
 if not root.is_dir():continue
 for base,dirs,files in os.walk(root,followlinks=False):
  dirs[:]=[n for n in dirs if n not in blocked and not n.startswith(('.opencode-recovery','opencode-state-diff','catalog-preflight')) and not (Path(base)/n).is_symlink()]
  for n in files:
   visited+=1
   if visited>200000:raise RuntimeError('original inventory bound')
   p=Path(base)/n
   if p.is_symlink() or not p.is_file():continue
   text=str(p).lower()
   if ('master' in n.lower() and 'context' in n.lower()) or 'preservation-registry' in text:
    report['master_context_files'].append({'path':str(p),'sha256':a.sha(p)})
   if p.suffix.lower() in creative or (any(w in text for w in words) and p.suffix.lower() in {'.js','.ts','.tsx','.py','.html','.json','.zip'}):
    sha=a.sha(p);index.setdefault(sha,[]).append(str(p));report['original_candidates'].append({'path':str(p),'sha256':sha,'bytes':p.stat().st_size})
for e in sorted(entries,key=lambda e:list(a.ITEMS).index(Path(e['path']).name)):
 root=Path(e['path']);row={'path':str(root)}
 try:
  s=root.lstat();assert stat.S_ISDIR(s.st_mode) and not root.is_symlink() and s.st_uid==e['uid'] and s.st_ino==e['inode']
  m=a.manifest(root);save(root.name+'.manifest.json',m)
  row['manifest_sha256']=a.sha(folder/(root.name+'.manifest.json'));row['records']=len(m[0]);row['hardlink_groups']=len(m[1]);row['creative_candidates']=[]
  for name,v in m[0].items():
   if v['kind']=='f' and (Path(name).suffix.lower() in creative or any(w in name.lower() for w in words)):
    row['creative_candidates'].append({'relative':name,'sha256':v['sha256'],'independent_matching_originals':index.get(v['sha256'],[])})
  for key,fn in [('process_guard',a.check_processes),('current_namespace_mount_guard',a.check_mounts)]:
   try:fn(root);row[key]='passed'
   except Exception as exc:row[key]={'blocked':str(exc)}
  fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
  try:row['filesystem_flags']=struct.unpack('I',fcntl.ioctl(fd,0x80086601,struct.pack('I',0)))[0]
  except OSError as exc:row['filesystem_flags_error']=exc.errno
  finally:os.close(fd)
 except Exception as exc:row['error']=type(exc).__name__+': '+str(exc)
 report['sources'].append(row)
 save('report.json',report)
report['namespace_inventory']={};report['namespace_errors']=[]
for p in Path('/proc').glob('[0-9]*'):
 try:
  ns=os.readlink(p/'ns/mnt');report['namespace_inventory'].setdefault(ns,[]).append(int(p.name))
 except FileNotFoundError:pass
 except OSError:report['namespace_errors'].append(int(p.name))
cap=int(next(l.split()[1] for l in Path('/proc/self/status').read_text().splitlines() if l.startswith('CapEff:')),16)
report['cap_linux_immutable_available']=bool(cap&(1<<9));report['free_bytes']=__import__('shutil').disk_usage(folder).free
report['registry_known_assets']={}
for n,sha in [('The_Last_Spark_1080x1920.mp4','669e258de9fbebf1691c3a5786d6940f03fde87d488aaa6b77da30a1d8d24fa2'),('The_Last_Spark_исходники_студии.zip','8fdcf62202e8929501e174889b7caabb53f7a10b66b683e85fcfdc231e746e81')]:
 p=Path('/mnt/agents/output')/n;report['registry_known_assets'][n]={'exists':p.is_file(),'sha256_matches':a.sha(p)==sha if p.is_file() else None}
save('report.json',report)
print(json.dumps({'status':'read-only-audit-saved','report_sha256':a.sha(folder/'report.json'),'sources':len(report['sources'])}))
