"""Read-only host capture, private COW namespace reproduction. Never serves on host."""
import importlib.util,json,os,shutil,signal,sqlite3,subprocess,sys,time,fcntl,re,collections,copy
from pathlib import Path
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
t=mod('opencode-managed-transition');m=t.m;r=m.r;d=mod('opencode-state-diff')

def ids(database,contexts):
 projects={};sessions={}
 with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
  for context in contexts:
   rows=db.execute('select id,project_id from session where directory=? and workspace_id IS ?',context).fetchall()
   key=json.dumps(context);projects[key]=sorted(set(row[1] for row in rows));sessions[key]=sorted(row[0] for row in rows)
 return projects,sessions

def collect(folder):
 state=json.loads((folder/'input.json').read_text());server=m.stored_server(state['server']);contexts=state['contexts']
 pids,sids=ids(server.database(),contexts);result={'samples':{},'comparisons':{},'environment':{},'database':{}}
 original=server.executable;target=Path(server.env['HOME'])/'.local/share/opencode-managed/opencode'
 if r.digest(original)!=t.STOCK or r.digest(target)!=t.STOCK:raise ValueError('Stock binary identity mismatch')
 def checkpoint():d.private_save(folder/'private-result.json',result)
 for mode,executable in [('original',original),('managed',target)]:
  # A new SQLite online backup image for each process, only in COW home.
  database=server.database()
  database.unlink()
  for suffix in ('-wal','-shm'):Path(str(database)+suffix).unlink(missing_ok=True)
  shutil.copyfile(folder/'seed.db',database)
  # Materialize fresh COW sidecars with a writable connection before a read-only
  # audit. Never use lower-layer live WAL/shm in a private snapshot.
  with sqlite3.connect(database) as db:
   db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA journal_mode=WAL')
  result['database'][mode+'-before']=t.a.database_snapshot(database,None)
  argv=server.argv if mode=='original' else [str(target),*server.argv[1:]]
  log=(folder/(mode+'.log')).open('ab')
  process=subprocess.Popen(argv,executable=executable,cwd=server.cwd,env=server.env,
                           stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
  try:
   end=time.monotonic()+45
   while process.poll() is None:
    try:current=r.Server.discover();current.health();break
    except Exception:
     if time.monotonic()>end:raise TimeoutError('Isolated authenticated health deadline')
     time.sleep(.25)
   else:raise RuntimeError('Isolated process exited')
   if current.pid!=process.pid:raise RuntimeError('Unexpected isolated listener')
   env_diff=list(d.differences(server.env,current.env))
   result['environment'][mode]={'expected':m.record_server(server),'actual':m.record_server(current),
     'env_differences':env_diff,'cwd_equal':server.cwd==current.cwd,'argv_tail_equal':server.argv[1:]==current.argv[1:],
     'executable_sha256':r.digest(current.executable),'executable_nlink':current.executable.stat().st_nlink,
     'resource_limits':Path('/proc/'+str(current.pid)+'/limits').read_text()}
   result['samples'][mode]=[]
   for delay in (0,2,8):
    if delay:time.sleep(delay)
    started=time.monotonic();value,skills=m.project_state(current,contexts)
    sample={'delay':delay,'seconds':time.monotonic()-started,'projects':value,'physical_skill_roots':sorted(map(str,skills))}
    result['samples'][mode].append(sample);checkpoint()
   result['database'][mode+'-after']=t.a.database_snapshot(database,None)
  finally:
   if process.poll() is None:
    process.send_signal(signal.SIGTERM)
    try:process.wait(timeout=20)
    except subprocess.TimeoutExpired:
     # Only private fixture process group, never the working instance.
     os.killpg(process.pid,signal.SIGKILL);process.wait()
   log.close();checkpoint()
 for a,b in [('original','original'),('managed','managed'),('original','managed')]:
  for i,j in ((0,1),(0,2),(1,2)) if a==b else ((0,0),(1,1),(2,2)):
   key=f'{a}-{i}__{b}-{j}'
   result['comparisons'][key]=d.project_diff(result['samples'][a][i]['projects'],result['samples'][b][j]['projects'],pids,sids)
 checkpoint()

def namespace(folder):
 if os.geteuid()!=0:raise ValueError('Mount namespace setup requires root')
 subprocess.run(['mount','--make-rprivate','/'],check=True)
 # Codespaces itself uses overlayfs; an overlayfs upper cannot be nested there.
 # A bounded tmpfs upper supplies COW without copying model caches or projects.
 cow=folder/'cow';cow.mkdir(mode=0o700)
 subprocess.run(['mount','-t','tmpfs','-o','mode=0700,size=512m','tmpfs',str(cow)],check=True)
 for index,path in enumerate(('/home/codespace','/workspaces')):
  lower=folder/f'lower{index}';upper=cow/f'upper{index}';work=cow/f'work{index}'
  for p in (lower,upper,work):p.mkdir(mode=0o700)
  info=Path(path).stat();os.chown(upper,info.st_uid,info.st_gid);upper.chmod(info.st_mode&0o7777)
  subprocess.run(['mount','--bind',path,str(lower)],check=True)
  subprocess.run(['mount','-o','remount,bind,ro',str(lower)],check=True)
  subprocess.run(['mount','-t','overlay','overlay','-o',f'lowerdir={lower},upperdir={upper},workdir={work}',path],check=True)
 subprocess.run(['mount','-t','tmpfs','-o','mode=1777,size=128m','tmpfs','/tmp'],check=True)
 # Loopback only. No relay, inference, internet, forwarding or public listeners.
 subprocess.run(['ip','link','set','lo','up'],check=True)
 cfg=json.loads((folder/'input.json').read_text());uid,gid=cfg['uid'],cfg['gid']
 if cfg.get('transaction'):
  root=Path(cfg['server']['env']['HOME'])/'.local/state/opencode-rollout';root.mkdir(mode=0o700,exist_ok=True)
  target=root/cfg['run'];target.mkdir(mode=0o700)
  private=folder/'transaction';private.mkdir(mode=0o700);os.chown(private,uid,gid)
  subprocess.run(['mount','--bind',str(private),str(target)],check=True)
 os.setgroups(cfg['groups']);os.setgid(gid);os.setuid(uid)
 if cfg.get('transaction'):collect_transaction(folder)
 else:collect(folder)

def collect_transaction(folder):
 cfg=json.loads((folder/'input.json').read_text());source=m.stored_server(cfg['server'])
 source_identity=t.source_identity(source.executable)
 os.environ.clear();os.environ.update(source.env)
 database=source.database();database.unlink()
 for suffix in ('-wal','-shm'):Path(str(database)+suffix).unlink(missing_ok=True)
 shutil.copyfile(folder/'seed.db',database)
 with sqlite3.connect(database) as db:db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA journal_mode=WAL')
 out={'mode':'private-exact-transaction','samples':{},'comparisons':{},'database':{}}
 logfile=(folder/'transaction-original.log').open('ab')
 process=subprocess.Popen(source.argv,executable=source.executable,cwd=source.cwd,env=source.env,
                          stdin=subprocess.DEVNULL,stdout=logfile,stderr=logfile,start_new_session=True)
 tx=Path(source.env['HOME'])/'.local/state/opencode-rollout'/cfg['run']
 try:
  deadline=time.monotonic()+45
  while process.poll() is None:
   try:current=r.Server.discover();current.health();break
   except Exception:
    if time.monotonic()>deadline:raise TimeoutError('Private original health deadline')
    time.sleep(.25)
  else:raise RuntimeError('Private original exited')
  with (tx.parent/'controller.lock').open('ab') as lock:
   os.fchmod(lock.fileno(),0o600);fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   original_project_state=m.project_state
   if cfg.get('fixture_fault'):
    def injected(server,contexts):
     value,skills=original_project_state(server,contexts)
     if server.executable==Path(server.env['HOME'])/'.local/share/opencode-managed/opencode':
      value=copy.deepcopy(value)
      value[next(iter(value))]['/config']['diagnostic_fixture_only']='intentional-preservation-gate-test'
     return value,skills
    m.project_state=injected
   try:out['transaction_result']=t.transition(tx)
   except Exception as error:out['transaction_result']={'status':'blocked-or-rolled-back','error_class':type(error).__name__,'error':str(error)}
   finally:m.project_state=original_project_state
  for name in ('state-diff.json','state-diff-failure.json','recovery.json','keeper-closed.json'):
   if (tx/name).exists():out[name]=json.loads((tx/name).read_text())
  if 'state-diff.json' in out:
   value=out['state-diff.json'];out['comparisons']['exact-transaction']=value['project_differences']
   out['database']={'differences':value['database_differences']};out['file_differences']=value['file_differences']
  if cfg.get('fixture_fault'):
   current=r.Server.discover();current.health()
   journal=json.loads((tx/'journal.json').read_text())
   out['fixture_assertions']={
    'synthetic_in_memory_fault_only':True,
    'strict_gate_blocked':out['transaction_result'].get('error')=='Managed copy does not preserve the complete session and tool state',
    'one_exact_diff':len(out['comparisons'].get('exact-transaction',[]))==1,
    'diagnostic_predates_recovery':(tx/'state-diff.json').stat().st_mtime_ns<(tx/'recovery.json').stat().st_mtime_ns,
    'error_saved_before_recovery':(tx/'state-diff-failure.json').stat().st_mtime_ns<(tx/'recovery.json').stat().st_mtime_ns,
    'original_restarted':current.executable==source.executable,
    'database_unchanged':t.a.database_snapshot(current.database(),None)==t.a.database_snapshot(folder/'seed.db',None),
    'files_unchanged':r.files_state(t.a,{key:list(map(Path,values)) for key,values in journal['paths'].items()})==journal['files'],
    'original_hardlinks_unchanged':t.source_identity(source.executable)==source_identity}
   if not all(out['fixture_assertions'].values()):raise AssertionError('Private diagnostic rollback regression')
  d.private_save(folder/'private-result.json',out)
 finally:
  # Only listeners visible in this PID+network namespace can be stopped here.
  for pid in r.listener_pids():
   if pid!=process.pid and Path('/proc/'+str(pid)+'/ns/net').readlink()!=Path('/proc/self/ns/net').readlink():
    raise RuntimeError('Unexpected namespace identity during private cleanup')
   os.kill(pid,signal.SIGTERM)
  try:process.wait(timeout=20)
  except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
  logfile.close()

def host(run,transaction=False,fixture_fault=False):
 if not run.isdigit():raise ValueError('Invalid run')
 os.umask(0o077);live=r.Server.discover();live.health();contexts=r.inventory(live)
 report=Path(live.env['HOME'])/'.local/state/opencode-archive-diagnostics'/run;report.mkdir(mode=0o700)
 scratch=Path('/var/tmp')/('opencode-state-diff-'+run);scratch.mkdir(mode=0o700)
 for p in Path(__file__).parent.glob('*.py'):shutil.copyfile(p,scratch/p.name)
 d.private_save(scratch/'input.json',{'server':m.record_server(live),'contexts':contexts,'uid':os.getuid(),'gid':os.getgid(),'groups':os.getgroups(),'run':run,'transaction':transaction,'fixture_fault':fixture_fault})
 before=t.a.database_snapshot(live.database(),scratch/'seed.db');identity=t.source_identity(live.executable)
 # Captured source/backup is owner-private; never copied to an external runner.
 journal=Path(live.env['HOME'])/'.local/state/opencode-rollout/47105817490/journal.json'
 previous=json.loads(journal.read_text());d.private_save(scratch/'prior-environment-diff.json',list(d.differences(previous['server'],m.record_server(live))))
 with (scratch/'namespace.log').open('ab') as log:
  try:cp=subprocess.run(['sudo','-n','unshare','--mount','--net','--pid','--fork','--kill-child=KILL','--mount-proc',sys.executable,'-B',str(scratch/Path(__file__).name),'namespace',str(scratch)],stdout=log,stderr=log,timeout=420)
  except subprocess.TimeoutExpired:cp=subprocess.CompletedProcess([],124)
 result_path=scratch/'private-result.json'
 if result_path.exists():
  result=json.loads(result_path.read_text());summary={key:{'count':len(val),'first':val[:30]} for key,val in result.get('comparisons',{}).items()}
 else:result={};summary={}
 after=r.Server.discover()
 unchanged=(after.pid,after.start_time)==(live.pid,live.start_time) and t.source_identity(after.executable)==identity and t.a.database_snapshot(after.database(),None)==before
 out={'exit_code':cp.returncode,'host_unchanged':unchanged,'private_folder':str(scratch),'comparisons':summary,
      'transaction_result':result.get('transaction_result'),'file_differences':result.get('file_differences'),
      'failure':result.get('state-diff-failure.json'),
      'fixture_assertions':result.get('fixture_assertions'),
      'database':result.get('database',{}),'environments':{key:{k:v for k,v in val.items() if k not in ('expected','actual','resource_limits')} for key,val in result.get('environment',{}).items()},
      'namespace_log':(scratch/'namespace.log').read_text()[-12000:] if cp.returncode else None,
      'report_sha256':r.digest(result_path) if result_path.exists() else None}
 if fixture_fault:out['cached_facts']=cached_facts()
 d.private_save(report/'report.json',out)
 print(json.dumps({'status':'isolated-complete' if cp.returncode==0 else 'isolated-blocked','exit_code':cp.returncode,'host_unchanged':unchanged,'report_sha256':r.digest(report/'report.json')}))
 if not unchanged:raise RuntimeError('Host changed during read-only diagnosis; do not retry production')

def compare_host(run,prior):
 if not run.isdigit() or not prior.isdigit():raise ValueError('Invalid diagnostic ID')
 os.umask(0o077);live=r.Server.discover();live.health();contexts=r.inventory(live)
 scratch=Path('/var/tmp')/('opencode-state-diff-'+prior)
 previous=json.loads((scratch/'private-result.json').read_text())
 folder=Path(live.env['HOME'])/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
 before=t.a.database_snapshot(live.database(),None)
 projects,skills=d.capture(m,live,contexts,folder/'host-api.json');pids,sids=ids(live.database(),contexts)
 full={};summary={}
 for mode in ('original','managed'):
  value=previous['samples'][mode][-1]['projects'];changes=d.project_diff(projects,value,pids,sids)
  full[mode]=changes;summary[mode]={'count':len(changes),'first':changes[:60]}
 d.private_save(folder/'host-comparison.json',full)
 log=Path(live.env['HOME'])/'.local/state/opencode-rollout/47105817490/server.log'
 loglines=log.read_text(errors='replace').splitlines()
 selected=[line for line in loglines if any(x in line.lower() for x in ('error','failed','mcp','provider','config'))]
 d.private_save(folder/'previous-candidate-log.json',{'lines':selected})
 after=r.Server.discover();unchanged=(after.pid,after.start_time)==(live.pid,live.start_time) and t.a.database_snapshot(after.database(),None)==before
 out={'host_unchanged':unchanged,'comparisons':summary,'previous_log_lines':selected[-50:],
      'comparison_sha256':r.digest(folder/'host-comparison.json'),'api_sha256':r.digest(folder/'host-api.json')}
 d.private_save(folder/'report.json',out)
 print(json.dumps({'status':'read-only-host-compared','host_unchanged':unchanged,'differences':{k:v['count'] for k,v in summary.items()},'report_sha256':r.digest(folder/'report.json')}))
 if not unchanged:raise RuntimeError('Working state changed during read-only comparison')

def historical(run):
 if not run.isdigit():raise ValueError('Invalid diagnostic ID')
 os.umask(0o077);live=r.Server.discover();live.health()
 folder=Path(live.env['HOME'])/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
 path=live.base('DATA')/'log/opencode.log';selected=[];window=('2026-12-03T12:27:20','2026-12-03T12:29:15')
 with path.open(errors='replace') as f:
  for line in f:
   stamp=re.search(r'timestamp="?([0-9T:.Z+-]+)',line)
   if stamp and window[0]<=stamp[1][:19]<=window[1]:selected.append(line.rstrip())
 d.private_save(folder/'historical-application-log.json',{'file':str(path),'window':window,'lines':selected})
 out={'window':window,'lines':len(selected),'log_sha256':r.digest(folder/'historical-application-log.json'),
      'warnings_errors':[line for line in selected if re.search(r'level=(?:Warn|Error|Fatal)',line,re.I)],
      'all_lines':selected if len(selected)<=500 else selected[-500:]}
 d.private_save(folder/'report.json',out)
 print(json.dumps({'status':'read-only-historical-logs','lines':len(selected),'warnings_errors':len(out['warnings_errors']),'report_sha256':r.digest(folder/'report.json')}))

def cached_facts():
 home=Path.home();root=home/'.local/state/opencode-archive-diagnostics'
 tx=json.loads(Path('/var/tmp/opencode-state-diff-47112571036/transaction/state-diff.json').read_text())
 host=json.loads((root/'47111615077/host-api.json').read_text())
 timed=json.loads(Path('/var/tmp/opencode-state-diff-47110161180/private-result.json').read_text())
 before,after=tx['launch_before'],tx['launch_after']
 out={'limits_equal_original_managed':before['limits']==after['limits'],'limits_equal_host_fixture':host['launch']['limits']==after['limits'],
      'host_limits':host['launch']['limits'],'fixture_limits':after['limits'],
      'env_diff_keys':[field for field,*_ in d.differences(before['env'],after['env'])],
      'cwd_equal':before['cwd']==after['cwd'],'argv_tail_equal':before['argv'][1:]==after['argv'][1:],
      'executable_before':before['executable'],'executable_after':after['executable'],
      'contexts':[{'context':json.loads(key),'skills':len(value['/skill']),'agents':len(value['/agent']),
                   'builtin_available':'customize-opencode' in value['/skill'],
                   'mcp_status_counts':dict(collections.Counter(x.get('status','unknown') for x in value['/mcp'].values()))}
                  for key,value in tx['actual_projects'].items()],
      'timings':{mode:[{'wait_before_seconds':sample['delay'],'capture_seconds':round(sample['seconds'],3)} for sample in values] for mode,values in timed['samples'].items()},
      'project_diff_count':len(tx['project_differences']),'database_diff_count':len(tx['database_differences']),'file_diff_count':len(tx['file_differences'])}
 return out

def facts(run):
 if not run.isdigit():raise ValueError('Invalid diagnostic ID')
 os.umask(0o077);folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
 d.private_save(folder/'report.json',cached_facts());print(json.dumps({'status':'read-only-cached-facts','report_sha256':r.digest(folder/'report.json')}))

def live_result(run,prior):
 if not run.isdigit() or not prior.isdigit():raise ValueError('Invalid run ID')
 os.umask(0o077);root=Path.home()/'.local/state/opencode-rollout'/prior
 out={'transaction':prior}
 for name in ('result.json','recovery.json','keeper-closed.json','backup-checksums.json','state-diff-failure.json'):
  if (root/name).exists():out[name]=json.loads((root/name).read_text())
 journal=json.loads((root/'journal.json').read_text())
 if (root/'state-diff.json').exists():
  diff=json.loads((root/'state-diff.json').read_text())
  out['project_difference_count']=len(diff['project_differences'])
  out['project_differences']=diff['project_differences'][:20]
  out['difference_endpoints']=dict(collections.Counter(x['endpoint'] for x in diff['project_differences']))
  out['provider_analysis']=[]
  for key,before in diff['expected_projects'].items():
   after=diff['actual_projects'].get(key,{})
   expected=before.get('/provider',{});actual=after.get('/provider',{})
   left=expected.get('all',[]);right=actual.get('all',[])
   a={x['id']:x for x in left};b={x['id']:x for x in right}
   out['provider_analysis'].append({'context':json.loads(key),'expected_ids':[x['id'] for x in left],'actual_ids':[x['id'] for x in right],
    'unique_ids':len(a)==len(left) and len(b)==len(right),'by_id_equal':a==b,
    'other_fields_equal':{k:v for k,v in expected.items() if k!='all'}=={k:v for k,v in actual.items() if k!='all'},
    'by_id_differences':list(d.differences(a,b))[:15]})
  out['database_differences']=diff['database_differences'];out['file_differences']=diff['file_differences']
  out['environment_differences']=list(d.differences(diff['launch_before']['env'],diff['launch_after']['env']))
  out['cwd_equal']=diff['launch_before']['cwd']==diff['launch_after']['cwd']
  out['limits_equal']=diff['launch_before']['limits']==diff['launch_after']['limits']
  out['state_diff_sha256']=r.digest(root/'state-diff.json')
 cached=Path.home()/'.local/state/opencode-archive-diagnostics/47139143073/report.json'
 reuse=json.loads(cached.read_text()) if cached.exists() and prior=='47116701465' else None
 if reuse:
  for key in ('backup_verified','current','database_matches_backup','files_match_backup','original_identity_unchanged','current_error'):
   if key in reuse:out[key]=reuse[key]
  out['verification_reused_from']='47139143073'
 else:
  out['backup_verified']=all(r.digest(root/name)==sha for name,sha in out.get('backup-checksums.json',{}).items())
 try:
  if reuse:raise StopIteration
  current=r.Server.discover();current.health()
  out['current']={'pid':current.pid,'executable':str(current.executable),'sha256':r.digest(current.executable),'health_401_200':True}
  out['database_matches_backup']=t.a.database_snapshot(current.database(),None)==journal['database']
  out['files_match_backup']=r.files_state(t.a,{k:list(map(Path,v)) for k,v in journal['paths'].items()})==journal['files']
  out['original_identity_unchanged']=t.source_identity(Path(journal['source_identity']['path']))==journal['source_identity']
 except StopIteration:pass
 except Exception as error:out['current_error']=type(error).__name__
 folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700)
 d.private_save(folder/'report.json',out)
 print(json.dumps({'status':'read-only-live-result','differences':out.get('project_difference_count',0),'report_sha256':r.digest(folder/'report.json')}))

if __name__=='__main__':
 if sys.argv[1]=='namespace':namespace(Path(sys.argv[2]))
 elif sys.argv[1]=='compare-host':compare_host(sys.argv[2],sys.argv[3])
 elif sys.argv[1]=='transaction':host(sys.argv[2],True)
 elif sys.argv[1]=='transaction-fault':host(sys.argv[2],True,True)
 elif sys.argv[1]=='historical':historical(sys.argv[2])
 elif sys.argv[1]=='facts':facts(sys.argv[2])
 elif sys.argv[1]=='live-result':live_result(sys.argv[2],sys.argv[3])
 else:host(sys.argv[1])
