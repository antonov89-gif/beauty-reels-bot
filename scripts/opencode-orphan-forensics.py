#!/usr/bin/env python3
"""Bounded read-only seven-call forensics, with verified online backup. No execution."""
import hashlib,importlib.util,json,os,re,shlex,shutil,sqlite3,stat,sys,time
from pathlib import Path
IDS=['prt_229be7b0c0017KnEVnfyW1C9Fk','prt_22ecc889a001wm7lfq5D3xFrjI','prt_22f24cecf001g4bzvBFGkLfwXe','prt_22fe0924d001ZbEcRSX6KGJBc6','prt_2321519900017MQtHzqsODVoAb','prt_23426da06001KgUv5BZq3WwIcf','prt_236aa96b3001ycI67TJ6iTmSXo']
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
r=mod('opencode-codespace-rollout');a=mod('opencode-state-audit')
def save(p,v):
 with p.open('x') as f:json.dump(v,f);f.flush();os.fsync(f.fileno())
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def bounded(v,n=12000):
 s=json.dumps(v,ensure_ascii=False);return v if len(s)<=n else {'truncated':True,'bytes':len(s),'sha256':hashlib.sha256(s.encode()).hexdigest(),'preview':s[:n]}
def main(run):
 os.umask(0o077)
 if not re.fullmatch('[0-9]{1,20}',run):raise ValueError('Invalid run ID')
 deadline=time.monotonic()+60
 while True:
  try:server=r.Server.discover();server.health();break
  except (OSError,r.Gate):
   if time.monotonic()>deadline:raise
   time.sleep(.5)
 contexts=r.inventory(server)
 home=Path(server.env['HOME']);root=home/'.local/state/opencode-archive-diagnostics'/run;root.mkdir(mode=0o700)
 backup=root/'backup';backup.mkdir(mode=0o700)
 paths=[home/'.config/opencode',home/'.config/opencode-server.env',server.base('DATA')/'auth.json',Path('/workspaces/.arena-shared-memory')]
 paths += [p for d,_ in contexts if Path(d).is_dir() for p in (Path(d)/'state',Path(d)/'memory',Path(d)/'AGENTS.md',Path(d)/'.opencode') if p.exists()]
 paths += [p for p in (server.base('DATA')/'patches',server.base('STATE')/'patches',home/'youtube-factory/patches') if p.exists()]
 paths=sorted(set(p for p in paths if p.exists()))
 state=r.files_state(a,{'related-state':paths})
 def size(p,n):return p.stat().st_size if 'sha256' in n else sum(size(p/k,v) for k,v in n.get('files',{}).items())
 estimate=sum(size(Path(p),n) for p,n in state['related-state'].items())
 if shutil.disk_usage(root).free<estimate*2+server.database().stat().st_size*3:raise ValueError('Backup space insufficient; no pruning')
 dbbefore=a.database_snapshot(server.database(),backup/'opencode.db')
 r.backup_files(backup,state)
 manifest={'database':dbbefore,'files':state,'checksums':{n:digest(backup/n) for n in ('opencode.db','private-files.tar','private-files-index.json')}}
 save(backup/'manifest.json',manifest)
 out={'captured_at':time.time(),'backup':{'directory':str(backup),'manifest_sha256':digest(backup/'manifest.json'),**manifest['checksums']},'calls':[],'contexts':[]}
 for c in contexts:
  code,states=server.get('/session/status',r.query_for(c));out['contexts'].append({'context':c,'http':code,'states':states})
 ticks=os.sysconf('SC_CLK_TCK');boot=int(next(l.split()[1] for l in Path('/proc/stat').read_text().splitlines() if l.startswith('btime ')))
 out['server']={'pid':server.pid,'start_ticks':server.start_time,'start_wall':boot+int(server.start_time)/ticks,'executable':str(server.executable),'sha256':digest(server.executable)}
 with sqlite3.connect((backup/'opencode.db').as_uri()+'?mode=ro',uri=True) as db:
  db.row_factory=sqlite3.Row
  out['sessions']=db.execute('select count(*) from session').fetchone()[0]
  out['all_unfinished_ids']=[v[0] for v in db.execute("select id from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running') order by id")]
  out['queued_inputs']=db.execute('select count(*) from session_input where promoted_seq is null').fetchone()[0]
  for ident in IDS:
   row=dict(db.execute('select * from part where id=?',(ident,)).fetchone());data=json.loads(row['data'])
   msg=dict(db.execute('select * from message where id=?',(row['message_id'],)).fetchone());msg['data']=json.loads(msg['data'])
   sess=dict(db.execute('select * from session where id=?',(row['session_id'],)).fetchone())
   prev=db.execute("select * from message where session_id=? and time_created<=? and json_extract(data,'$.role')='user' order by time_created desc,id desc limit 1",(row['session_id'],msg['time_created'])).fetchone()
   task=[]
   if prev:
    for p in db.execute('select data from part where message_id=? order by id',(prev['id'],)):
     v=json.loads(p[0]);task.append(bounded(v,6000))
   peers=[bounded(json.loads(p[0]),6000) for p in db.execute('select data from part where message_id=? and id!=? order by id',(row['message_id'],ident))]
   later=[dict(x) for x in db.execute("select id,time_created,json_extract(data,'$.role') role,json_extract(data,'$.time.completed') completed,json_extract(data,'$.finish') finish,json_extract(data,'$.error.name') error_class from message where session_id=? and time_created>? order by time_created limit 20",(row['session_id'],msg['time_created']))]
   literals=[]
   inp=data.get('state',{}).get('input',{})
   def strings(v):
    if isinstance(v,str):yield v
    elif isinstance(v,dict):
     for x in v.values():yield from strings(x)
    elif isinstance(v,list):
     for x in v:yield from strings(x)
   for val in strings(inp):
    for match in re.findall(r'(?:/home/|/workspaces/|/tmp/)[^\s\x00"\'<>;|()]+',val):
     if '$' not in match and '`' not in match:literals.append(match.rstrip(',.:'))
   artifacts=[]
   for name in sorted(set(literals))[:80]:
    p=Path(name);item={'path':name,'exists':p.exists(),'symlink':p.is_symlink()}
    if p.exists():
     s=p.stat();item.update(size=s.st_size,mtime_ns=s.st_mtime_ns,mode=oct(stat.S_IMODE(s.st_mode)),directory=p.is_dir())
     if p.is_file() and s.st_size<32*1024*1024:item['sha256']=digest(p)
    artifacts.append(item)
   out['calls'].append({'row':{k:v for k,v in row.items() if k!='data'},'data':bounded(data,22000),'session':sess,'parent_message':msg,'task':task,'peer_parts':peers,'later_messages':later,'literal_artifacts':artifacts})
 out['processes']=[];out['unreadable_processes']=[]
 for p in Path('/proc').glob('[0-9]*'):
  try:
   if p.stat().st_uid!=os.getuid():continue
   argv=[os.fsdecode(x) for x in (p/'cmdline').read_bytes().split(b'\0') if x]
   st=(p/'stat').read_text().rsplit(')',1)[1].split();cwd=os.readlink(p/'cwd');exe=os.readlink(p/'exe')
   out['processes'].append({'pid':int(p.name),'ppid':int(st[1]),'start_ticks':int(st[19]),'start_wall':boot+int(st[19])/ticks,'cwd':cwd,'executable':exe,'argv':argv})
  except (FileNotFoundError,ProcessLookupError):continue
  except PermissionError:out['unreadable_processes'].append(int(p.name))
 out['unchanged_during_collection']={'database':a.database_snapshot(server.database(),None)==dbbefore,'related_state':r.files_state(a,{'related-state':paths})==state}
 out['shared_snapshots']=len(list(Path('/workspaces/.arena-shared-memory/snapshots').iterdir()))
 save(root/'report.json',out)
 print(json.dumps({'status':'private-forensics-collected','calls':len(out['calls']),'sessions':out['sessions'],'snapshots':out['shared_snapshots'],'consistent':out['unchanged_during_collection'],'backup_manifest_sha256':out['backup']['manifest_sha256'],'report_sha256':digest(root/'report.json')}))
if __name__=='__main__':main(sys.argv[1])
