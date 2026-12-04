"""Bounded read-only maintenance evidence; never treats an absent backup as verified."""
import copy,hashlib,importlib.util,json,os,stat,sys,subprocess,time
from pathlib import Path
def load(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
t=load('opencode-managed-transition');r=t.r;d=load('opencode-state-diff')
def proc_audit(uid):
 wanted=sorted(t.m.MISSING);findings=[];handles=0;missing=[]
 def inside(value):
  value=value.removesuffix(' (deleted)')
  return any(value==p or value.startswith(p+'/') for p in wanted)
 for entry in Path('/proc').iterdir():
  if not entry.name.isdigit():continue
  try:
   if entry.stat().st_uid!=uid:continue
  except OSError:continue
  try:start=r.pid_start(int(entry.name))
  except OSError:start=None
  try:comm=(entry/'comm').read_text().strip()
  except OSError:comm='unreadable'
  item={'pid':int(entry.name),'start':start,'comm':comm};phase='cwd'
  try:
   cwd=os.readlink(entry/'cwd')
   if inside(cwd):item['reference']={'kind':'cwd','target':cwd};findings.append(item);continue
   phase='fd-list';fds=list((entry/'fd').iterdir());handles+=len(fds)
   if handles>200000:findings.append({'error':'handle-cap'});break
   for fd in fds:
    try:target=os.readlink(fd)
    except OSError:continue
    if inside(target):item['reference']={'kind':'fd','number':fd.name,'target':target};findings.append(item);break
  except PermissionError as error:
   item.update(operation=phase,errno=error.errno,error='PermissionError')
   try:item['alive_same_start']=r.pid_start(int(entry.name))==start
   except OSError:item['alive_same_start']=False
   findings.append(item)
  except OSError as error:missing.append({'pid':item['pid'],'operation':phase,'errno':error.errno})
 return {'euid':os.geteuid(),'target_uid':uid,'findings':findings,'handles':handles,'transient_errors':missing,'timestamp_ns':time.time_ns()}
def quiet_worker(folder):
 import time
 samples=[]
 for delay in (3,2,2):
  time.sleep(delay);pids,unknown=r.proc_activity(sorted(t.m.MISSING))
  samples.append({'pids':pids,'unknown':unknown,'timestamp_ns':time.time_ns()})
 d.private_save(Path(folder)/'quiet-proc.json',{'samples':samples,'strict_guard_passes':all(not x['pids'] and x['unknown']==0 for x in samples)})
def quiet_launch(run):
 import shutil,subprocess
 os.umask(0o077);folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
 pids,unknown=r.proc_activity(sorted(t.m.MISSING));d.private_save(folder/'connected-proc.json',{'pids':pids,'unknown':unknown})
 inputs=folder/'probe-inputs';inputs.mkdir(mode=0o700)
 for path in Path(__file__).parent.glob('*.py'):shutil.copyfile(path,inputs/path.name)
 subprocess.Popen([sys.executable,'-B',str(inputs/Path(__file__).name),'quiet-worker',str(folder)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=(folder/'quiet-worker.log').open('ab'),start_new_session=True)
 print('Detached read-only guard probe started; no service operation')
def quiet_read(run):
 folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run
 d.private_save(folder/'report.json',{'connected':small(folder/'connected-proc.json'),'disconnected':small(folder/'quiet-proc.json')})
 print('Read-only transport experiment saved')
def capacity_plan(run):
 import shutil,zlib
 if not run.isdigit():raise ValueError('Invalid run')
 os.umask(0o077);os.nice(10);folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
 names=('catalog-preflight-gp3mrxyr','catalog-preflight-3rl036gx','catalog-preflight-jy0lyp09',
  'opencode-state-diff-47109733608','opencode-state-diff-47110161180','opencode-state-diff-47109371455',
  'opencode-state-diff-47112571036','opencode-state-diff-47114326192')
 report={'mode':'read-only-capacity-plan','sources_modified':False,'archives_created':False,'entries':[],'free_before':shutil.disk_usage(Path.home()).free}
 for name in names:
  path=Path('/var/tmp')/name;info=path.lstat()
  if not stat.S_ISDIR(info.st_mode) or path.is_symlink() or info.st_uid!=os.getuid():raise ValueError('Unexpected diagnostic root')
  size=subprocess.run(['sudo','-n','du','-s','-x','-B1','--',str(path)],capture_output=True,text=True,check=True,timeout=30)
  with (folder/(name+'.tar-stderr')).open('wb') as log:
   process=subprocess.Popen(['sudo','-n','timeout','75','tar','--sort=name','--numeric-owner','--acls','--xattrs','--format=posix','--pax-option=exthdr.name=%d/PaxHeaders/%f,delete=atime,delete=ctime','-C','/var/tmp','-cf','-',name],stdout=subprocess.PIPE,stderr=log)
   compressor=zlib.compressobj(1,zlib.DEFLATED,31);compressed=hashlib.sha256();raw=hashlib.sha256();count=0;raw_count=0
   while True:
    chunk=process.stdout.read(1024*1024)
    if not chunk:break
    raw_count+=len(chunk);raw.update(chunk);encoded=compressor.compress(chunk);compressed.update(encoded);count+=len(encoded)
   encoded=compressor.flush();compressed.update(encoded);count+=len(encoded)
   code=process.wait(timeout=5)
  if code:raise RuntimeError('Diagnostic archive dry run failed; sources unchanged')
  report['entries'].append({'path':str(path),'inode':info.st_ino,'uid':info.st_uid,'mode':oct(stat.S_IMODE(info.st_mode)),'allocated_bytes':int(size.stdout.split()[0]),'tar_bytes':raw_count,'tar_sha256':raw.hexdigest(),'gzip_estimated_bytes':count,'gzip_sha256':compressed.hexdigest()})
 report['estimated_reclaimed_bytes']=sum(e['allocated_bytes']-e['gzip_estimated_bytes'] for e in report['entries'])
 report['requires_separate_archive_approval']=True;report['inactivity_must_be_reverified_before_archiving']=True
 d.private_save(folder/'report.json',report)
 print(json.dumps({'status':'read-only-capacity-plan','report_sha256':r.digest(folder/'report.json'),'sources_modified':False}))
def small(path):
 if not path.exists():return None
 info=path.lstat()
 if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:raise ValueError('Unsafe private evidence')
 if info.st_size>4*1024*1024:return {'not_loaded':'size-bound','bytes':info.st_size,'sha256':r.digest(path)}
 return json.loads(path.read_text())
def functional(server):
 import base64,concurrent.futures,http.client,sqlite3,shutil
 from urllib.parse import urlencode
 contexts=r.inventory(server);answer={'contexts':[]};agents=set();skills=set();mcps={}
 for context in contexts:
  query=r.query_for(context);row={'directory':context[0],'workspace':context[1],'exists':Path(context[0]).is_dir()}
  for route in ('/pty','/command','/session/status'):
   try:
    code,value=server.get(route,query);row[route]={'status':code,'count':len(value)}
   except Exception as error:row[route]={'error':str(error)}
  if row['exists']:
   for route,names in (('/agent',agents),('/skill',skills)):
    _,values=server.get(route,query);names.update(item['name'] for item in values)
   _,values=server.get('/mcp',query);mcps[context[0]]={key:value.get('status') for key,value in values.items()}
  answer['contexts'].append(row)
 answer.update(agents=sorted(agents),skills=sorted(skills),mcp=mcps)
 query=r.query_for(next(context for context in contexts if Path(context[0]).is_dir()))
 credentials=server.env.get('OPENCODE_SERVER_USERNAME','opencode')+':'+server.env['OPENCODE_SERVER_PASSWORD']
 headers={'Authorization':'Basic '+base64.b64encode(credentials.encode()).decode(),'Connection':'close'}
 answer['sse_connections']=[]
 for _ in range(2):
  connection=http.client.HTTPConnection('127.0.0.1',r.PORT,timeout=12)
  try:
   connection.request('GET','/event?'+urlencode(query),headers=headers);response=connection.getresponse()
   line='';total=0
   while total<65536:
    raw=response.readline(4096);total+=len(raw)
    if not raw:break
    if raw.startswith(b'data:'):line=raw.decode(errors='replace');break
   answer['sse_connections'].append({'status':response.status,'event_stream':'text/event-stream' in response.getheader('Content-Type',''),'data_received':bool(line)})
  except Exception as error:answer['sse_connections'].append({'error':type(error).__name__})
  finally:connection.close()
 def command(_):
  start=time.monotonic();code,value=server.get('/command',query)
  return {'status':code,'seconds':round(time.monotonic()-start,3),'valid_list':isinstance(value,list)}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:answer['concurrent_command']=list(pool.map(command,range(12)))
 with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
  answer['sqlite_quick_check']=db.execute('pragma quick_check').fetchall()
  answer['sessions']=db.execute('select count(*) from session').fetchone()[0]
  answer['unfinished_tools']=db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchone()[0]
 shared=Path('/workspaces/.arena-shared-memory');answer['memory_snapshots']=sorted(p.name for p in (shared/'snapshots').iterdir())
 answer['services']={}
 for port,route in ((4097,'/'),(3001,'/v1/models'),(20128,'/api/health'),(7801,'/')):
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
  try:c.request('GET',route,headers={'Connection':'close'});response=c.getresponse();answer['services'][port]={'status':response.status};response.read(4096)
  except Exception as error:answer['services'][port]={'error':type(error).__name__}
  finally:c.close()
 answer['cli_presence']={name:shutil.which(name,path=server.env.get('PATH','')) for name in ('rtk','graphify','specify','agy','ffmpeg','bun','node')}
 answer['resources']={'disk_free':shutil.disk_usage(Path.home()).free,'load_average':os.getloadavg(),'process_status':{line.split(':',1)[0]:line.split(':',1)[1].strip() for line in (Path('/proc')/str(server.pid)/'status').read_text().splitlines() if line.startswith(('VmRSS:','VmSize:','Threads:'))}}
 managed=Path(server.executable);info=managed.lstat()
 answer['managed_identity']={'owner':info.st_uid,'mode':oct(stat.S_IMODE(info.st_mode)),'nlink':info.st_nlink,'sha256':r.digest(Path('/proc')/str(server.pid)/'exe')}
 answer['opencode_server_pids']=[]
 for path in Path('/proc').glob('[0-9]*'):
  try:
   if path.stat().st_uid!=os.getuid():continue
   args=(path/'cmdline').read_bytes().split(b'\0')
   if b'serve' in args and args and Path(os.fsdecode(args[0])).name in ('opencode','opencode.exe'):answer['opencode_server_pids'].append(int(path.name))
  except (FileNotFoundError,ProcessLookupError):pass
 answer['startup_files']={}
 for path in (Path.home()/'.local/bin/opencode-guardian.sh',Path('/workspaces/.opencode-recovery/start-opencode.sh'),Path('/usr/local/share/ssh-init.sh')):
  if path.is_file():answer['startup_files'][str(path)]={'sha256':r.digest(path),'mode':oct(stat.S_IMODE(path.stat().st_mode))}
 return answer
def main(run,operation):
 if not run.isdigit() or not operation.isdigit():raise ValueError('Invalid operation')
 os.umask(0o077);root=Path.home()/'.local/state/opencode-rollout'/operation
 out={'operation':operation}
 for name in ('result.json','recovery.json','keeper-closed.json','backup-checksums.json','state-diff-failure.json','catalog-manifest.json'):
  out[name]=small(root/name)
 for name in ('state-diff.json','catalog-preflight-diff.json','state-before-api.json','state-after-api.json'):
  path=root/name
  if path.exists():out[name]={'bytes':path.stat().st_size,'sha256':r.digest(path)}
 log=root/'catalog-preflight.log'
 if log.exists():
  with log.open('rb') as f:f.seek(max(0,log.stat().st_size-6000));out['preflight_log_tail']=f.read().decode(errors='replace')
 journal=small(root/'journal.json') or {}
 checksums=out['backup-checksums.json'];out['backup_verified']=None
 if isinstance(checksums,dict) and set(checksums)=={'opencode.db','private-files.tar','private-files-index.json'}:
  out['backup_verified']=all(r.digest(root/name)==sha for name,sha in checksums.items())
 out['committed']=journal.get('committed');out['session_tables']=journal.get('database')
 try:
  server=r.Server.discover();server.health()
  out['current']={'pid':server.pid,'executable':str(server.executable),'sha256':r.digest(server.executable),'health_401_200':True}
  import shutil,sqlite3
  usage=shutil.disk_usage(Path.home());out['disk_bytes']={'total':usage.total,'used':usage.used,'free':usage.free}
  out['directory_allocated_bytes']={}
  for path in (Path.home()/'.local/state/opencode-rollout',Path.home()/'.local/state/opencode-bootstrap-inputs',Path('/var/tmp'),Path('/tmp'),Path('/workspaces/.arena-shared-memory')):
   if not path.is_dir():continue
   measured=subprocess.run(['du','-x','-B1','--max-depth=1','--',str(path)],capture_output=True,text=True,timeout=40)
   out['directory_allocated_bytes'][str(path)]={'exit':measured.returncode,'measurements':measured.stdout.splitlines(),'unreadable':bool(measured.stderr)}
  with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
   out['current_sessions']=db.execute('select count(*) from session').fetchone()[0]
   out['sqlite_quick_check']=db.execute('pragma quick_check').fetchall()
  if 'database' not in journal:
   reference=Path.home()/'.local/state/opencode-rollout/47161220197'
   reference_journal=small(reference/'journal.json');reference_sums=small(reference/'backup-checksums.json')
   if reference_journal and reference_sums and set(reference_sums)=={'opencode.db','private-files.tar','private-files-index.json'}:
    out['previous_verified_backup']={'operation':'47161220197','checksums_match':all(r.digest(reference/name)==sha for name,sha in reference_sums.items()),'session_tables_match':t.a.database_snapshot(server.database(),None)==reference_journal['database'],'files_match':r.files_state(t.a,{k:list(map(Path,v)) for k,v in reference_journal['paths'].items()})==reference_journal['files']}
  if out['current']['sha256']=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478':out['functional']=functional(server)
  old=journal.get('server')
  if old:
   out['original_process_unchanged']=(server.pid==old['pid'] and server.start_time==old['start_time'])
   out['environment_unchanged']=server.env==old['env']
  if 'source_identity' in journal:
   out['npm_source_unchanged']=t.source_identity(Path(journal['source_identity']['path']))==journal['source_identity']
  if 'database' in journal:
   out['session_tables_match_backup']=t.a.database_snapshot(server.database(),None)==journal['database']
  if 'files' in journal and 'paths' in journal:
   expected=copy.deepcopy(journal['files'])
   if journal.get('committed') and journal.get('guardian'):
    expected['launch'][journal['guardian']]['sha256']=journal['guardian_after']
   out['files_match_expected']=r.files_state(t.a,{k:list(map(Path,v)) for k,v in journal['paths'].items()})==expected
 except Exception as error:out['current_error']=type(error).__name__
 out['normal_proc_audit']=proc_audit(os.getuid())
 root_probe=subprocess.run(['sudo','-n',sys.executable,'-B',str(Path(__file__)),'root-proc',str(os.getuid())],capture_output=True,text=True,timeout=35)
 out['root_proc_audit']=json.loads(root_probe.stdout) if root_probe.returncode==0 else {'error':'root-read-only-probe-failed','code':root_probe.returncode}
 target=Path.home()/'.local/state/opencode-archive-diagnostics'/run;target.mkdir(mode=0o700)
 d.private_save(target/'report.json',out)
 print(json.dumps({'status':'read-only-catalog-result','operation':operation,'report_sha256':r.digest(target/'report.json')}))
if __name__=='__main__':
 if sys.argv[1]=='root-proc':print(json.dumps(proc_audit(int(sys.argv[2]))))
 elif sys.argv[1]=='quiet-worker':quiet_worker(sys.argv[2])
 elif sys.argv[1]=='quiet-launch':quiet_launch(sys.argv[2])
 elif sys.argv[1]=='quiet-read':quiet_read(sys.argv[2])
 elif sys.argv[1]=='capacity-plan':capacity_plan(sys.argv[2])
 else:main(sys.argv[1],sys.argv[2])
