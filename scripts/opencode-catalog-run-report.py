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
def small(path):
 if not path.exists():return None
 info=path.lstat()
 if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:raise ValueError('Unsafe private evidence')
 if info.st_size>4*1024*1024:return {'not_loaded':'size-bound','bytes':info.st_size,'sha256':r.digest(path)}
 return json.loads(path.read_text())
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
 else:main(sys.argv[1],sys.argv[2])
