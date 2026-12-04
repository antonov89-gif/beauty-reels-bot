"""Remaining files inside the SAME eight owner-approved diagnostic roots.
Uses the unchanged tested file_pack worker; never selects working backups/cache.
"""
import fcntl,hashlib,importlib.util,json,os,shutil,sqlite3,stat,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]/'disk-recovery'))
import file_pack as p
h=Path('/home/codespace');uid=h.stat().st_uid;gid=h.stat().st_gid
def sha(path):return p.arena.sha(path)
def load(name,pin):
 path=h/'.local/state/opencode-cold-inputs/47229952449'/(name+'.py');data=path.read_bytes()
 assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==pin
 spec=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(spec);sys.modules[name]=v;spec.loader.exec_module(v);return v
r=load('opencode-codespace-rollout','4069debc3eb62533ae6e00f3afcfde96fc4f8f7c')
a=load('opencode-state-audit','46391d5c4e173a5576bb506bf88f161916b44f44')
def live():
 ids=r.listener_pids();assert len(ids)==1;pid=next(iter(ids));root=Path('/proc')/str(pid);assert root.stat().st_uid==uid
 env=dict(os.fsdecode(x).split('=',1) for x in (root/'environ').read_bytes().split(b'\0') if x)
 argv=[os.fsdecode(x) for x in (root/'cmdline').read_bytes().split(b'\0') if x]
 s=r.Server(pid,(root/'exe').resolve(),(root/'cwd').resolve(),argv,env,r.pid_start(pid));s.health()
 assert str(s.executable)==str(h/'.local/share/opencode-managed/opencode') and sha(s.executable)=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
 for context in r.inventory(s):
  q=r.query_for(context);assert s.get('/pty',q)[1]==[]
  assert all(v.get('type')=='idle' for v in s.get('/session/status',q)[1].values())
 with sqlite3.connect(s.database().as_uri()+'?mode=ro',uri=True) as db:
  assert db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchone()[0]==0
  assert db.execute('select count(*) from session_input where promoted_seq is null').fetchone()[0]==0
 return s
def eligible():
 plan=h/'.local/state/opencode-archive-diagnostics/47172353143/report.json';assert sha(plan)==p.arena.PLAN_SHA
 roots=json.loads(plan.read_text())['entries'];assert len(roots)==8
 ref=h/'.local/state/opencode-archive-diagnostics/47184318953';assert sha(ref/'report.json')=='91c2b9a64813034390a273499d63a8e068535df4c52cb3a151ce51fc12bef1a5'
 audit={x['path']:x for x in json.loads((ref/'report.json').read_text())['sources']};selected=[]
 for entry in roots:
  root=Path(entry['path']);assert root.parent==Path('/var/tmp') and root.name in p.arena.ITEMS
  s=root.lstat();assert s.st_ino==entry['inode'] and stat.S_ISDIR(s.st_mode) and not root.is_symlink()
  manifest=ref/(root.name+'.manifest.json');assert sha(manifest)==audit[str(root)]['manifest_sha256']
  records,links=json.loads(manifest.read_text())
  for rel in ('seed.db','transaction/opencode.db','transaction/private-files.tar'):
   if rel not in records:continue
   source=root/rel;node=records[rel]
   assert node['kind']=='f' and node.get('xattrs')=={}
   selected.append({'source':str(source),'expected_sha256':node['sha256'],'original_record':node,'approved_root':str(root)})
 return selected
def rows(path,ids):
 answer={}
 with sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True) as db:
  db.execute('BEGIN');assert db.execute('pragma quick_check').fetchall()==[('ok',)]
  for table in a.SESSION_TABLES:
   cols=[x[1] for x in db.execute('pragma table_info("'+table+'")')]
   key='id' if table=='session' else 'session_id' if 'session_id' in cols else None
   if key is None:continue
   data=sorted(row for row in db.execute('select * from "'+table+'"') if row[cols.index(key)] in ids)
   digest=hashlib.sha256()
   for row in data:digest.update(repr(row).encode()+b'\n')
   answer[table]={'count':len(data),'sha256':digest.hexdigest()}
 return answer
def prove_source(entry,server,memo):
 source=Path(entry['source']);expected=entry['expected_sha256'];assert source.resolve()==source and sha(source)==expected
 record=p.record(source);assert record==entry['original_record'],'Diagnostic file metadata changed since audited manifest'
 if expected in memo:return memo[expected]
 if source.name.endswith('.db'):
  with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as db:ids={x[0] for x in db.execute('select id from session')}
  assert len(ids)==135 and rows(source,ids)==rows(server.database(),ids),'Historical content not proven identical in current retained sessions'
  proof={'kind':'all-seven-session-table-hashes-equal-to-retained-live-history','sessions':len(ids)}
 else:
  assert source.name=='private-files.tar'
  peers=[h/'.local/state/opencode-rollout'/run/'private-files.tar' for run in ('47105817490','47161220197','47116701465','47159877326','47222285305')]
  peers.append(h/'.local/state/opencode-cold-validation/47229952449/private-files.tar')
  equal=next((x for x in peers if x.is_file() and x.stat().st_size==source.stat().st_size and sha(x)==expected),None)
  assert equal,'Diagnostic tar is not proven byte-identical to a retained real backup'
  proof={'kind':'byte-identical-to-untouched-retained-real-backup','retained_path':str(equal)}
 memo[expected]=proof;return proof
def save_report(folder,value):
 p.save(folder/'report.json',value);os.chown(folder/'report.json',uid,gid)
def plan(run):
 server=live();folder=h/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700);os.chown(folder,uid,gid)
 out={'mode':'same-eight-remaining-file-plan','owner_approved_original_plan_sha256':p.arena.PLAN_SHA,'changes_performed':False,'entries':[],
      'free_before':shutil.disk_usage(h).free,'target_binary_bytes':server.executable.stat().st_size,'database_bytes':server.database().stat().st_size}
 memo={}
 try:
  for entry in eligible():
   source=Path(entry['source'])
   if not source.exists():continue
   entry['proof']=prove_source(entry,server,memo)
   entry['allocated']=source.stat().st_blocks*512
   child=subprocess.Popen(['gzip','-n','-1','-c',str(source)],stdout=subprocess.PIPE,stderr=subprocess.PIPE);size=0;deadline=time.monotonic()+120
   while True:
    block=child.stdout.read(1024*1024)
    if not block:break
    size+=len(block)
    if time.monotonic()>deadline:child.kill();child.wait();raise TimeoutError('Bounded compression estimate')
   assert child.wait(timeout=10)==0;entry['estimated_compressed_bytes']=size+65536;out['entries'].append(entry);save_report(folder,out)
  out['estimated_free_after']=out['free_before']+sum(x['allocated']-x['estimated_compressed_bytes'] for x in out['entries'])
  out['memory']={'meminfo':Path('/proc/meminfo').read_text(),'cgroup_max':Path('/sys/fs/cgroup/memory.max').read_text().strip(),'cgroup_current':int(Path('/sys/fs/cgroup/memory.current').read_text())}
  out['status']='plan-proven-original-eight-only'
 except Exception as exc:out.update(status='blocked',error_class=type(exc).__name__,private_error=str(exc))
 save_report(folder,out);print(json.dumps({'status':out['status'],'files':len(out['entries']),'report_sha256':sha(folder/'report.json'),'free_before':out['free_before'],'estimated_free_after':out.get('estimated_free_after')}))
 if out['status']=='blocked':raise SystemExit(1)
if __name__=='__main__':
 assert os.geteuid()==0;os.umask(0o077);os.nice(10)
 mode,run=sys.argv[1:3];assert mode=='plan' and run.isdigit();plan(run)
