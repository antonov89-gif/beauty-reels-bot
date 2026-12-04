"""Read-only live prerequisites for the one owner-approved provider candidate installation."""
import hashlib,importlib.util,json,os,shutil,sqlite3,stat,sys,time
from pathlib import Path
run=sys.argv[1];assert run.isdigit();os.umask(0o077)
home=Path.home();inputs=home/'.local/state/opencode-cold-inputs/47229952449'
out={'mode':'provider-candidate-install-prerequisites','live_database_modified':False,'server_stopped':False,'model_calls':0}
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700,exist_ok=False)
def digest(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(name,pin):
 p=inputs/(name+'.py');data=p.read_bytes()
 assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==pin,'Existing helper identity mismatch: '+name
 s=importlib.util.spec_from_file_location(name,p);v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
try:
 r=load('opencode-codespace-rollout','4069debc3eb62533ae6e00f3afcfde96fc4f8f7c')
 a=load('opencode-state-audit','46391d5c4e173a5576bb506bf88f161916b44f44')
 ready_deadline=time.monotonic()+180;attempts=0;started=time.monotonic()
 while True:
  attempts+=1
  try:server=r.Server.discover();server.health();break
  except (OSError,r.Gate):
   if time.monotonic()>=ready_deadline:raise
   time.sleep(1)
 out['opencode_readiness']={'authenticated':True,'attempts':attempts,'seconds':round(time.monotonic()-started,3)}
 info=server.executable.lstat()
 out['binary']={'pid':server.pid,'path':str(server.executable),'sha256':digest(Path('/proc')/str(server.pid)/'exe'),'nlink':info.st_nlink,'uid':info.st_uid,'mode':oct(stat.S_IMODE(info.st_mode))}
 assert out['binary']['sha256']=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
 assert str(server.executable)==str(home/'.local/share/opencode-managed/opencode') and info.st_nlink==1 and info.st_uid==os.getuid() and info.st_mode&0o6022==0
 out['disk']={str(p):{'free':shutil.disk_usage(p).free,'total':shutil.disk_usage(p).total} for p in (home,Path('/workspaces'),Path('/var/tmp'))}
 assert min(v['free'] for v in out['disk'].values())>=64*1024**2,'Less than 64 MiB free'
 out['database']=a.database_snapshot(server.database(),None)
 with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
  out['unfinished_tools']=db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchone()[0]
  out['queued_inputs']=db.execute('select count(*) from session_input where promoted_seq is null').fetchone()[0]
 assert out['database']['session']['count']>=136 and out['unfinished_tools']==out['queued_inputs']==0,'Session count or unfinished work blocks installation'
 out['contexts']=[]
 for context in r.inventory(server):
  q=r.query_for(context);row={'directory':context[0],'workspace':context[1],'exists':Path(context[0]).is_dir()}
  for route in ('/session/status','/pty'):
   code,value=server.get(route,q);row[route]={'status':code,'count':len(value)}
   assert (not value if route=='/pty' else all(v.get('type')=='idle' for v in value.values())),'Active work or PTY'
  if row['exists']:
   row['skills']=[{'name':s['name'],'location':s.get('location')} for s in server.get('/skill',q)[1]]
   row['agents']=[s['name'] for s in server.get('/agent',q)[1]]
   row['mcp']={k:v.get('status') for k,v in server.get('/mcp',q)[1].items()}
  out['contexts'].append(row)
 guardian=home/'.local/bin/opencode-guardian.sh';policy=home/'.local/share/opencode-managed/policy.json'
 for name,p in (('guardian',guardian),('managed_policy',policy)):
  s=p.lstat();assert stat.S_ISREG(s.st_mode) and not p.is_symlink() and s.st_uid==os.getuid() and s.st_nlink==1 and s.st_mode&0o022==0
  out[name]={'path':str(p),'sha256':digest(p),'mode':oct(stat.S_IMODE(s.st_mode))}
 out['managed_policy']['data']=json.loads(policy.read_text())
 out['guardian']['review_lines']=[s for s in guardian.read_text().splitlines() if any(word in s for word in ('pinned=','allowed_sha256','flock','maintenance.lock','controller.lock','startup.lock','policy.json','managed-ELF'))]
 cold=home/'.local/state/opencode-cold-validation/47229952449/journal.json'
 prior=json.loads(cold.read_text());out['prior_preservation_paths']=prior['paths']
 out['prior_backup_sha256']=digest(cold)
 out['shared_snapshots']=sorted(p.name for p in (Path('/workspaces/.arena-shared-memory')/'snapshots').iterdir());assert len(out['shared_snapshots'])>=7
 out['locks']={str(p):{'exists':p.exists(),'mode':oct(stat.S_IMODE(p.stat().st_mode)) if p.exists() else None} for p in (home/'.local/state/opencode-startup/startup.lock',home/'.local/state/opencode-rollout/controller.lock',home/'.local/state/opencode-guardian.lock',server.executable.with_name('.opencode.maintenance.lock'))}
 out['status']='prerequisites-read-only-passed'
except Exception as e:out.update(status='blocked-before-install',error_class=type(e).__name__,private_error=str(e))
out['created_ns']=time.time_ns();p=folder/'report.json';p.write_text(json.dumps(out));p.chmod(0o600)
print(json.dumps({'status':out['status'],'report_sha256':digest(p),'sessions':out.get('database',{}).get('session',{}).get('count'),'free_bytes':out.get('disk',{}).get(str(home),{}).get('free')}))
sys.exit(0 if out['status']=='prerequisites-read-only-passed' else 1)
