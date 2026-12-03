#!/usr/bin/env python3
"""Owner-approved seven-part native API reconciliation. Never writes SQLite."""
import base64,fcntl,hashlib,http.client,importlib.util,json,os,re,shutil,socket,sqlite3,stat,subprocess,sys,time
from pathlib import Path
from urllib.parse import urlencode
PLAN_SHA='19f2b5f5c5cd253cdac509456f5f3595d5d14ffd869f77045fec3b9567a6faf9'
APPROVAL='I-APPROVE-OPENCODE-ORPHAN-RECOVERY-7-19F2B5F5'
REVIEW='c08dcf4d9ebe08db7b93c69c924ca079570fcf43'
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
m=mod('opencode-bootstrap-maintenance');r=m.r;a=m.audit;p=mod('opencode-orphan-plan');transport=mod('opencode-orphan-transport')
# Explicit private modes also cover inherited default ACLs. Guard checks remain
# unchanged; only creation of our own private transaction files is hardened.
m.save=transport.private_save
def ro(database):return sqlite3.connect(database.as_uri()+'?mode=ro',uri=True)
def file_hash(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def private(path,owner,directory=False):
 s=path.lstat()
 if s.st_uid!=owner or s.st_mode&0o077 or path.is_symlink() or (not directory and (not stat.S_ISREG(s.st_mode) or s.st_nlink!=1)):
  raise r.Gate(f'Unsafe private reconciliation file: {path.name}, uid={s.st_uid}, mode={oct(stat.S_IMODE(s.st_mode))}, nlink={s.st_nlink}, expected_uid={owner}')
 return s
def load_plan(path):
 if file_hash(path)!=PLAN_SHA:raise r.Gate('Approved plan SHA-256 differs')
 value=json.loads(path.read_text());p.validate(value);return value
def marked(method,route,data,env,mark):
 credentials=env.get('OPENCODE_SERVER_USERNAME','opencode')+':'+env['OPENCODE_SERVER_PASSWORD']
 code,value=transport.request(4096,method,route,data,{'Authorization':'Basic '+base64.b64encode(credentials.encode()).decode(),'Content-Type':'application/json','Connection':'close'},mark,deadline=15,socket_timeout=5)
 if code!=200:raise r.Gate('Native part endpoint rejected reconciliation')
 return value
def bridge(folder,index):
 if os.geteuid()!=0 or not 0<=index<7:raise r.Gate('Privileged fixed-scope bridge required')
 cfg=json.loads((folder/'fence.json').read_text());owner=cfg['uid']
 if owner!=int(os.environ.get('SUDO_UID',os.getuid())) and not (owner==0 and os.getuid()==0):raise r.Gate('Bridge owner differs')
 private(folder,owner,True)
 for name in ('journal.json','fence.json','plan.json','routing.json','approval.json'):private(folder/name,owner)
 approval=json.loads((folder/'approval.json').read_text())
 if approval!={'approval':APPROVAL,'review_commit':REVIEW,'plan_sha256':PLAN_SHA}:raise r.Gate('Missing exact owner approval')
 entries=load_plan(folder/'plan.json');x=entries[index]
 j=json.loads((folder/'journal.json').read_text());server=j['server'];proc=Path('/proc')/str(server['pid'])
 if proc.stat().st_uid!=owner or r.pid_start(server['pid'])!=server['start_time']:raise r.Gate('Server identity changed')
 if r.listener_pids()!={server['pid']} or cfg['ports']!=[4096,4097]:raise r.Gate('Listener/fence identity differs')
 if file_hash(Path(server['executable']))!=r.STOCK_SHA256:raise r.Gate('Unexpected executable during reconciliation')
 chain='OCM_'+format(cfg['mark'],'08x')
 for command in ('iptables','ip6tables'):
  subprocess.run([command,'--wait','5','-C','INPUT','-j',chain],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
 route='/session/'+x['session_id']+'/message/'+x['message_id'];query=urlencode(json.loads((folder/'routing.json').read_text())[x['id']]);suffix='?'+query
 def current():return next(part for part in marked('GET',route+suffix,None,server['env'],cfg['mark'])['parts'] if part['id']==x['id'])
 value=current()
 if p.sha(value)==x['after_sha256']:return {'status':'already-applied','id':x['id']}
 if p.sha(value)!=x['before_sha256']:raise r.Gate('Stale part; PATCH refused')
 marked('PATCH',route+'/part/'+x['id']+suffix,x['after'],server['env'],cfg['mark'])
 if p.sha(current())!=x['after_sha256']:raise r.Gate('Native API result differs; preserve ledger')
 return {'status':'applied','id':x['id']}
def table_hash(db,name,where='',args=()):
 columns=[v[1] for v in db.execute('pragma table_info("'+name+'")')]
 order=','.join('"'+v+'"' for v in columns);digest=hashlib.sha256();count=0
 for row in db.execute('select * from "'+name+'" '+where+' order by '+order,args):digest.update(repr(row).encode()+b'\n');count+=1
 return {'count':count,'sha256':digest.hexdigest()}
def db_audit(database):
 with ro(database) as db:
  db.execute('BEGIN')
  if db.execute('pragma quick_check').fetchall()!=[('ok',)]:raise r.Gate('SQLite integrity check failed')
  return {name:table_hash(db,name) for (name,) in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")}
def verify_db(database,backup,entries,before):
 after=db_audit(database);allowed={'part','event','event_sequence'}
 if set(after)!=set(before) or any(before[k]!=after[k] for k in before if k not in allowed):raise r.Gate('Unrelated database tables changed')
 with ro(database) as db:
  db.execute('attach database ? as saved',(backup.as_uri()+'?mode=ro',))
  names=','.join('?' for _ in entries);ids=[x['id'] for x in entries]
  if db.execute('select count(*) from part').fetchone()[0]!=before['part']['count']:raise r.Gate('Part set changed')
  for (key,raw,session,message,created) in db.execute('select id,data,session_id,message_id,time_created from part where id in ('+names+')',ids):
   x=next(x for x in entries if x['id']==key)
   if p.sha({**json.loads(raw),'id':key,'sessionID':session,'messageID':message})!=x['after_sha256']:raise r.Gate('Target part differs from approved terminal state')
   if db.execute('select time_created from saved.part where id=?',(key,)).fetchone()[0]!=created:raise r.Gate('Part creation timestamp changed')
  for (raw,) in db.execute('select data from part where id not in ('+names+') except select data from saved.part where id not in ('+names+')',ids+ids):raise r.Gate('Unrelated parts changed')
  # Compare complete non-target rows, not just their JSON payload.
  if db.execute('select * from part where id not in ('+names+') except select * from saved.part where id not in ('+names+')',ids+ids).fetchone():raise r.Gate('Unrelated part rows changed')
  if db.execute('select * from saved.event except select * from event').fetchone():raise r.Gate('Original event history changed')
  events=db.execute('select * from event where id not in (select id from saved.event)').fetchall()
  if len(events)!=7:raise r.Gate('Expected exactly seven new native events')
  expected={x['id']:x for x in entries};seen=set()
  for event in events:
   data=json.loads(event[4]);part=data.get('part',{});key=part.get('id')
   if not event[3].startswith('message.part.updated') or key not in expected or key in seen or p.sha(part)!=expected[key]['after_sha256'] or data['sessionID']!=event[1] or event[1]!=expected[key]['session_id']:raise r.Gate('Unexpected native event')
   seen.add(key)
  old={v[0]:v for v in db.execute('select * from saved.event_sequence')};new={v[0]:v for v in db.execute('select * from event_sequence')};sessions={x['session_id'] for x in entries}
  if not set(old)<=set(new) or not set(new)-set(old)<=sessions:raise r.Gate('Event sequence scope changed')
  for sid,row in new.items():
   prior=old.get(sid,(sid,0,None));delta=sum(x['session_id']==sid for x in entries)
   if row[1]!=prior[1]+delta or row[2:]!=prior[2:]:raise r.Gate('Event sequence increment differs')
 return after
def idle(server,contexts,entries,testing=False):
 for context in contexts:
  _,states=server.get('/session/status',r.query_for(context))
  if any(v.get('type')!='idle' for v in states.values()):raise r.Gate('Active session; no reconciliation')
 # Original PTY can fail for the known six archived directories. The existing
 # provenance and complete independent descriptor/process checks remain required.
 missing=m.archive_scope(server,contexts,testing=testing)
 for context in contexts:
  code,value=server.get('/pty',r.query_for(context),accepted=(200,500))
  if (code==500 and context[0] not in missing) or (code==200 and value!=[]):raise r.Gate('Live or unknown PTY state')
 m.no_pty_masters(server)
 processes,unknown=r.proc_activity(sorted(missing))
 if processes or unknown:raise r.Gate('Archived execution cannot be excluded')
 ancestors=set();pid=os.getpid()
 while pid>0 and pid not in ancestors:
  ancestors.add(pid)
  try:pid=int((Path('/proc')/str(pid)/'stat').read_text().rsplit(')',1)[1].split()[1])
  except FileNotFoundError:break
 commands=[x['before']['state'].get('input',{}).get('command','') for x in entries]
 for proc in Path('/proc').glob('[0-9]*'):
  try:
   if proc.stat().st_uid!=os.getuid() or int(proc.name) in ancestors:continue
   argv=[os.fsdecode(v) for v in (proc/'cmdline').read_bytes().split(b'\0') if v]
   if not argv:continue
   joined=' '.join(argv);base=Path(argv[0]).name
   if (base in ('ffmpeg','ffprobe','remotion') or ('agy' in base and 'acp' in argv)
       or any(command and command in joined for command in commands)
       or ('openmontage_bridge' in joined and base in ('grep','rg'))):
    raise r.Gate('A related live executor exists; no reconciliation')
  except (FileNotFoundError,ProcessLookupError):continue
  except PermissionError:raise r.Gate('A same-user process cannot be classified')
 with ro(server.database()) as db:
  rows=db.execute("select id,data from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchall()
  if {v[0] for v in rows}!={x['id'] for x in entries}:raise r.Gate('Unfinished call scope changed')
  if db.execute('select count(*) from session_input where promoted_seq is null').fetchone()[0]:raise r.Gate('Queued work exists')
  start=int(next(line.split()[1] for line in Path('/proc/stat').read_text().splitlines() if line.startswith('btime ')))+int(server.start_time)/os.sysconf('SC_CLK_TCK')
  for x in entries:
   created=db.execute('select time_created from part where id=?',(x['id'],)).fetchone()[0]
   if created/1000>=start:raise r.Gate('Call belongs to current instance; not historical')
class Client:
 def __init__(self,server,folder,fence,routing,lose_response=False):self.server=server;self.folder=folder;self.fence=fence;self.routing=routing;self.accepted=0;self.lose_response=lose_response
 def get_part(self,x):
  _,v=self.server.get('/session/'+x['session_id']+'/message/'+x['message_id'],self.routing[x['id']]);return next(v for v in v['parts'] if v['id']==x['id'])
 def patch_part(self,x,data):
  entries=load_plan(self.folder/'plan.json');index=next(i for i,v in enumerate(entries) if v['id']==x['id'])
  m.save(self.folder/'intent.json',{'index':index,'id':x['id'],'before':x['before_sha256'],'after':x['after_sha256']})
  command=[sys.executable,str(Path(__file__).resolve()),'bridge',str(self.folder),str(index)]
  if os.geteuid()!=0:command=['sudo','-n',*command]
  def persisted():
   with ro(self.server.database()) as db:
    db.execute('PRAGMA busy_timeout=2000');db.row_factory=sqlite3.Row
    row=db.execute('select * from part where id=?',(x['id'],)).fetchone()
    return p.sha(p.wire(dict(row))) if row else None
  result=transport.run_once(command,persisted,x['after_sha256'],deadline=45)
  self.accepted+=1
  # A missing response is resolved by a read, never by blind PATCH replay.
  if result['transport_returncode'] or result['transport_timed_out'] or (self.lose_response and self.accepted==3):
   if p.sha(self.get_part(x))!=x['after_sha256']:raise r.Gate('Uncertain PATCH outcome; preserve intent and stop')
  m.save(self.folder/'last-confirmed.json',{'id':x['id'],'after':x['after_sha256']})
def transaction(folder,plan_path,testing=False):
 server=r.Server.discover();server.health();entries=load_plan(plan_path)
 if r.digest(server.executable)!=r.STOCK_SHA256:raise r.Gate('Reconciliation expects the unchanged original stock binary')
 contexts=r.inventory(server);idle(server,contexts,entries,testing)
 source=plan_path.parent.parent/'47086581974/backup/opencode.db'
 if file_hash(source)!='d6f93f2459a997533e0b191287dba988be2ab51e843b55335f611959eb6e4da5':raise r.Gate('Original forensic database copy changed')
 def check_parents():
  with ro(source) as old,ro(server.database()) as current:
   for message in {x['message_id'] for x in entries}:
    if old.execute('select * from message where id=?',(message,)).fetchone()!=current.execute('select * from message where id=?',(message,)).fetchone():raise r.Gate('Parent evidence changed since approval')
 check_parents()
 home=Path(server.env['HOME']);routing={}
 with ro(server.database()) as db:
  for x in entries:
   directory,workspace=db.execute('select directory,workspace_id from session where id=?',(x['session_id'],)).fetchone()
   routing[x['id']]=r.query_for((str(server.cwd),None) if testing else (directory,workspace))
 if testing:paths={'fixture':[home/'.config',Path(server.cwd)]}
 else:
  old=home/'.local/state/opencode-archive-diagnostics/47086581974/backup/manifest.json'
  if r.digest(old)!='e64c44d7d805ca7c93bfcdae7d24f083d94096aca1220b658ba9e72290229551':raise r.Gate('Forensic backup manifest changed')
  paths={k:[Path(v) for v in scope] for k,scope in json.loads(old.read_text())['files'].items()}
  pilot=home/'animation-pilot';paths['creative-artifacts']=[x for x in pilot.iterdir() if x.name not in ('node_modules','.git')]
  if len(list((Path('/workspaces/.arena-shared-memory')/'snapshots').iterdir()))<7:raise r.Gate('Shared snapshot set incomplete')
 shutil.copyfile(plan_path,folder/'plan.json');(folder/'plan.json').chmod(0o600)
 m.save(folder/'routing.json',routing);m.save(folder/'approval.json',{'approval':APPROVAL,'review_commit':REVIEW,'plan_sha256':PLAN_SHA})
 m.save(folder/'journal.json',{'operation':'native-orphan-reconciliation','port':4096,'server':m.record_server(server),'original':r.STOCK_SHA256,'intended':r.STOCK_SHA256,'committed':True})
 fence=None
 try:
  fence=m.Fence(folder,[4096,4097]);server=m.attach(server,fence)
  idle(server,contexts,entries,testing);time.sleep(1);fence.quiesce();idle(server,contexts,entries,testing)
  client=Client(server,folder,fence,routing,lose_response=testing)
  for x in entries:
   if p.sha(client.get_part(x))!=x['before_sha256']:raise r.Gate('Approved preimage differs before backup')
  state=r.files_state(a,paths)
  def size(path,node):return path.stat().st_size if 'sha256' in node else sum(size(path/name,child) for name,child in node.get('files',{}).items())
  estimate=sum(size(Path(path),node) for scope in state.values() for path,node in scope.items())
  if shutil.disk_usage(folder).free<server.database().stat().st_size*3+estimate*2:raise r.Gate('Backup space insufficient; nothing pruned')
  a.database_snapshot(server.database(),folder/'opencode.db');before=db_audit(folder/'opencode.db')
  r.backup_files(folder,state)
  m.save(folder/'backup-manifest.json',{'database':before,'state':state,'checksums':{n:r.digest(folder/n) for n in ('opencode.db','private-files.tar','private-files-index.json')}})
  if db_audit(server.database())!=before or r.files_state(a,paths)!=state:raise r.Gate('Work changed during backup')
  idle(server,contexts,entries,testing)
  check_parents()
  p.reconcile(client,entries)
  verify_db(server.database(),folder/'opencode.db',entries,before)
  if r.files_state(a,paths)!=state:raise r.Gate('Preserved files changed; installation blocked')
  server.health();m.idle(server,contexts,m.archive_scope(server,contexts,testing),True)
  m.save(folder/'repair-result.json',{'status':'passed','changed_parts':7,'new_events':7,'plan_sha256':PLAN_SHA,'backup_manifest_sha256':r.digest(folder/'backup-manifest.json')})
  fence.release();fence=None
  return json.loads((folder/'repair-result.json').read_text())
 except Exception:
  # Never restore any database. A partial or unknown outcome remains visible in
  # intent/ledger and cannot authorize the later binary installation.
  if fence:
   try:server.health();fence.release();fence=None
   except Exception:pass
  raise
 finally:
  if fence:fence.process.stdin.close();fence.process.wait(timeout=100)
def main():
 os.umask(0o077)
 # Schema 1 authorization was superseded by the owner's stop instruction.
 # Schema 2 has no production authorization yet, so no writer mode is callable.
 raise r.Gate('Production recovery paused: schema 2 requires renewed owner approval')
 if sys.argv[1]=='bridge':
  try:print(json.dumps(bridge(Path(sys.argv[2]),int(sys.argv[3]))))
  except Exception as e:print(json.dumps({'status':'blocked','type':type(e).__name__,'detail':str(e) if isinstance(e,r.Gate) else type(e).__name__}));raise SystemExit(1)
  return
 request=json.loads(Path(sys.argv[2]).read_text())
 if request.get('approval')!=APPROVAL or request.get('review_commit')!=REVIEW or request.get('plan_sha256')!=PLAN_SHA:raise r.Gate('Exact owner approval required')
 run=request['run_id']
 if not re.fullmatch('[0-9]{1,20}',run):raise r.Gate('Invalid run ID')
 root=r.state_root();private(root,os.getuid(),True)
 fd=os.open(root/'controller.lock',os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,'ab') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  folder=root/run;folder.mkdir(mode=0o700)
  try:result=transaction(folder,Path.home()/'.local/state/opencode-archive-diagnostics/47088314552/recovery-plan.json')
  except Exception as e:
   result={'status':'blocked','type':type(e).__name__,'detail':str(e) if isinstance(e,r.Gate) else 'Inspect private error evidence'}
   import traceback
   (folder/'private-error.log').write_text(traceback.format_exc())
  m.save(folder/'repair-result.json',result);print(json.dumps(result))
if __name__=='__main__':main()
