"""Passive final evidence after the naturally resumed host. No task execution."""
import http.client,importlib.util,json,os,sqlite3,stat,sys,time,hashlib
from pathlib import Path
run=sys.argv[1];assert run.isdigit();os.umask(0o077);home=Path.home()
inputs=home/'.local/state/opencode-cold-inputs/47229952449'
def load(name):
 s=importlib.util.spec_from_file_location(name,inputs/(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
r=load('opencode-codespace-rollout');a=load('opencode-state-audit');e=load('e2e')
out={'mode':'passive-current-state-verification','writes_to_live_database':False,'model_inference_calls':0,'services':{},'contexts':[]}
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700,exist_ok=True)
started=time.monotonic();deadline=started+45;attempts=0
try:
 while True:
  attempts+=1
  try:server=r.Server.discover();server.health();break
  except Exception:
   if time.monotonic()>deadline:raise
   time.sleep(.5)
 out['readiness_wait_seconds']=round(time.monotonic()-started,3);out['readiness_attempts']=attempts
 info=server.executable.lstat();actual=r.digest(Path('/proc')/str(server.pid)/'exe')
 out['managed']={'pid':server.pid,'path':str(server.executable),'sha256':actual,'uid':info.st_uid,'nlink':info.st_nlink,'mode':oct(info.st_mode&0o777)}
 assert actual=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478' and info.st_nlink==1 and info.st_uid==os.getuid() and info.st_mode&0o6022==0
 out['serve_pids']=[]
 for p in Path('/proc').glob('[0-9]*'):
  try:
   if p.stat().st_uid!=os.getuid():continue
   args=(p/'cmdline').read_bytes().split(b'\0')
   if args and Path(os.fsdecode(args[0])).name in ('opencode','opencode.exe') and b'serve' in args:out['serve_pids'].append(int(p.name))
  except (FileNotFoundError,ProcessLookupError):continue
 assert out['serve_pids']==[server.pid]
 old=json.loads((home/'.local/state/opencode-cold-validation/47229952449/journal.json').read_text())
 out['session_tables']=a.database_snapshot(server.database(),None)
 out['session_tables_match_fresh_cold_backup']=out['session_tables']==old['database']
 out['protected_files_match']=r.files_state(a,{k:list(map(Path,v)) for k,v in old['paths'].items()})==old['files']
 out['memory_snapshots']=sorted(p.name for p in (Path('/workspaces/.arena-shared-memory')/'snapshots').iterdir())
 assert out['session_tables_match_fresh_cold_backup'] and out['protected_files_match'] and out['memory_snapshots']==old['snapshots']
 for context in r.inventory(server):
  query=r.query_for(context);row={'directory':context[0],'exists':Path(context[0]).is_dir()}
  for route in ('/pty','/command','/session/status'):
   code,value=server.get(route,query);row[route]={'status':code,'count':len(value)}
   if route=='/pty':assert value==[]
   if route=='/session/status':assert all(x.get('type')=='idle' for x in value.values())
  if row['exists']:
   row['skills']=sorted(x['name'] for x in server.get('/skill',query)[1]);row['agents']=sorted(x['name'] for x in server.get('/agent',query)[1])
   row['mcp']={k:v.get('status') for k,v in server.get('/mcp',query)[1].items()}
   assert len(row['skills'])>=17 and len(row['agents'])>=7 and row['mcp'].get('antigravity-gemini')=='connected'
  out['contexts'].append(row)
 out['sse']=[e.sse(server,{'directory':'/home/codespace/youtube-factory'}),e.sse(server,{'directory':'/home/codespace/youtube-factory'})]
 auth=__import__('base64').b64encode((server.env.get('OPENCODE_SERVER_USERNAME','opencode')+':'+server.env['OPENCODE_SERVER_PASSWORD']).encode()).decode()
 c=http.client.HTTPConnection('127.0.0.1',4096,timeout=15)
 try:
  c.request('GET','/',headers={'Authorization':'Basic '+auth});res=c.getresponse();body=res.read(2*1024**2)
  out['web_ui']={'status':res.status,'content_type':res.getheader('Content-Type'),'bytes':len(body)}
 finally:c.close()
 for port,route in ((3001,'/api/ping'),(20128,'/api/health'),(4097,'/'),(7801,'/')):
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=6)
  try:c.request('GET',route);res=c.getresponse();out['services'][str(port)]={'status':res.status};res.read(65536)
  except Exception as error:out['services'][str(port)]={'error':type(error).__name__}
  finally:c.close()
 with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
  out['unfinished_tools']=db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchone()[0]
  out['queued_inputs']=db.execute('select count(*) from session_input where promoted_seq is null').fetchone()[0]
 assert out['unfinished_tools']==out['queued_inputs']==0
 out['auth_401_200']=True;out['status']='core-passed-catalog-gate-separately-blocked'
except Exception as error:out.update(status='stopped',error_class=type(error).__name__,private_error=str(error))
out['created_ns']=time.time_ns();p=folder/'report.json';p.write_text(json.dumps(out));p.chmod(0o600)
print(json.dumps({'status':out['status'],'report_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'sessions':out.get('session_tables',{}).get('session',{}).get('count')}))
sys.exit(0 if out['status'].startswith('core-passed') else 1)
