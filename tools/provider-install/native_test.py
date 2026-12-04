"""Real signed binaries and the staged reviewed installer in isolated CI only."""
import atexit,copy,fcntl,hashlib,importlib.util,json,os,shutil,signal,socket,sqlite3,stat,subprocess,sys,tempfile,time
from pathlib import Path
assert os.geteuid()==0 and os.getpid()==1 and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('CODESPACES')!='true'
# Match main() of the real owner-uid controller, including all fixture journals.
os.umask(0o077)
stage,control,candidate,stock,fixture,output=map(lambda x:Path(x).resolve(),sys.argv[1:7]);output.mkdir()
# Only these synthetic reports leave the namespace. Keep 0600/0700, but hand
# their ownership to the existing runner account so upload-artifact can read.
report_owner=output.parent.stat()
def handoff_synthetic_evidence():
 for path in [*output.rglob('*'),output]:
  info=path.lstat()
  if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):raise ValueError('Unexpected synthetic artifact node')
  os.chown(path,report_owner.st_uid,report_owner.st_gid,follow_symlinks=False)
atexit.register(handoff_synthetic_evidence)
OLD='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478';NEW='f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf';STOCK='aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173'
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(control)==OLD and sha(candidate)==NEW and sha(stock)==STOCK
assert sha(fixture)=='536b0a704c69f4d2be37fb10f6ef8e4be02ae9bc00e6bc4f281cb2942eb720f0'
subprocess.run(['mount','--make-rprivate','/'],check=True)
# Match the observed bind-mount topology, including cross-mount seed access.
subprocess.run(['mount','-t','tmpfs','-o','mode=0700,size=2g','tmpfs','/var/tmp'],check=True)
for path,name in (('/home/codespace','fixture-home'),('/workspaces','fixture-workspaces')):
 Path(path).mkdir(exist_ok=True);source=Path('/var/tmp')/name;source.mkdir(mode=0o700)
 subprocess.run(['mount','--bind',str(source),path],check=True)
subprocess.run(['ip','link','set','lo','up'],check=True)
sys.path.insert(0,str(Path(__file__).parent));import ram_input
print('SYNTHETIC RUNNER MEMORY CONTROLLERS',Path('/proc/self/cgroup').read_text(),flush=True)
ram_record=ram_input.prepare('900000000000000',0,0);incoming=Path(ram_record['path'])
shutil.copyfile(candidate,incoming/'opencode');(incoming/'opencode').chmod(0o700);assert sha(incoming/'opencode')==NEW
ram_input.verify('900000000000000',ram_record)
home=Path('/home/codespace');project=home/'youtube-factory';results=[]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
sys.path.insert(0,str(stage))
def wait(fn,limit=40):
 deadline=time.monotonic()+limit
 while time.monotonic()<deadline:
  try:
   value=fn()
   if value:return value
  except Exception:pass
  time.sleep(.1)
 raise RuntimeError('Bounded fixture readiness deadline')
def setup():
 for p in list(home.iterdir()):
  if p.is_dir() and not p.is_symlink():shutil.rmtree(p)
  else:p.unlink()
 for p in list(Path('/workspaces').iterdir()):
  if p.is_dir():shutil.rmtree(p)
  else:p.unlink()
 project.mkdir();m=load('provider_bootstrap_test',stage/'opencode-bootstrap-maintenance.py');r=m.r
 for tail in ('.local/state/opencode-startup','.local/state/opencode-rollout','.local/state/opencode-archive-diagnostics','.local/share/opencode-managed','.local/share/opencode','.config/opencode','.local/bin','.cache/opencode'):
  p=home/tail;p.mkdir(mode=0o700,parents=True,exist_ok=True);p.chmod(0o700)
 for p in (home/'.local/state/opencode-startup/startup.lock',home/'.local/state/opencode-rollout/controller.lock',home/'.local/state/opencode-guardian.lock'):p.touch(mode=0o600)
 target=home/'.local/share/opencode-managed/opencode';shutil.copyfile(control,target);target.chmod(0o755)
 guardian=home/'.local/bin/opencode-guardian.sh';shutil.copyfile(fixture,guardian);guardian.chmod(0o755)
 policy=target.with_name('policy.json');policy.write_text(json.dumps({'allowed_sha256':[STOCK,OLD],'package_run':'46990012307'}));policy.chmod(0o600)
 npm=home/'npm-original';shutil.copyfile(stock,npm);npm.chmod(0o755);os.link(npm,home/'npm-original-link')
 s=npm.stat();identity={'path':str(npm),'device':s.st_dev,'inode':s.st_ino,'nlink':s.st_nlink,'uid':s.st_uid,'gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode),'sha256':sha(npm)}
 migration=home/'.local/state/opencode-rollout/47159877326';migration.mkdir(mode=0o700)
 m.save(migration/'journal.json',{'source_identity':identity,'server':{'executable':str(npm)},'original':STOCK,'intended':STOCK,'committed':True})
 shared=Path('/workspaces/.arena-shared-memory');(shared/'snapshots').mkdir(parents=True)
 for i in range(7):(shared/'snapshots'/str(i)).write_text('preserved snapshot '+str(i))
 (shared/'ACTIVE.json').write_text('{"fixture":true}')
 (home/'.local/state/opencode-rollout/shared-memory').mkdir()
 skills=home/'.config/opencode/skills';skills.mkdir()
 for i in range(17):
  p=skills/('fixture-'+str(i));p.mkdir();(p/'SKILL.md').write_text('---\nname: fixture-'+str(i)+'\ndescription: synthetic preservation fixture\n---\n\nPreserve.\n')
 cold=home/'.local/state/opencode-cold-validation/47229952449';cold.mkdir(parents=True,mode=0o700)
 m.save(cold/'journal.json',{'paths':{'memory':[str(shared)],'complete-config':[str(home/'.config/opencode')]}})
 model={'id':'model','name':'Native metadata only','release_date':'2026-01-01','attachment':False,'reasoning':False,'temperature':True,'tool_call':True,'limit':{'context':16000,'output':1000},'cost':{'input':0,'output':0}}
 base={**model,'id':'example','name':'Base','cost':{'input':2,'output':10},'experimental':{'modes':{'fast':{'provider':{'body':{'service_tier':'priority'}}}}}}
 literal={**model,'id':'example-fast','name':'Literal fast','cost':{'input':1,'output':5},'limit':{'context':8000,'output':1000}}
 catalog={'active':{'id':'active','name':'Active offline fixture','env':['UNSET_ACTIVE_FIXTURE_KEY'],'npm':'@ai-sdk/openai-compatible','api':'http://127.0.0.1:1/v1','models':{'model':model}},
          'shadow':{'id':'shadow','name':'Unconnected alias fixture','env':['UNSET_SHADOW_FIXTURE_KEY'],'npm':'@ai-sdk/openai-compatible','api':'http://127.0.0.1:1/v1','models':{'example-fast':literal,'example':base}}}
 env={'HOME':str(home),'PATH':os.environ['PATH'],'OPENCODE_SERVER_PASSWORD':'ci-synthetic-password','OPENCODE_DISABLE_AUTOUPDATE':'1','OPENCODE_DISABLE_MODELS_FETCH':'1',
      'OPENCODE_DISABLE_DEFAULT_PLUGINS':'1','OPENCODE_DISABLE_EXTERNAL_SKILLS':'1','OPENCODE_DISABLE_LSP_DOWNLOAD':'1','OPENCODE_MODELS_URL':'http://127.0.0.1:1'}
 for key,tail in (('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')):env['XDG_'+key+'_HOME']=str(home/tail)
 _,cache,_=m.catalog_consistency.paths(env);cache.parent.mkdir(exist_ok=True,parents=True);cache.write_text(json.dumps(catalog));cache.chmod(0o600)
 config={'autoupdate':False,'model':'active/model','provider':{'active':{'options':{'apiKey':'offline-fixture','baseURL':'http://127.0.0.1:1/v1'},'models':{'model':{'name':'Native metadata only'}}}},
         'mcp':{'fixture':{'type':'local','command':[sys.executable,str(fixture.parents[1]/'provider-candidate/binary_regression.py'),'--mcp'],'timeout':8000}}}
 (home/'.config/opencode/opencode.json').write_text(json.dumps(config))
 (home/'.config/opencode-server.env').write_text("OPENCODE_SERVER_PASSWORD='ci-synthetic-password'\n");(home/'.config/opencode-server.env').chmod(0o600)
 log=(output/'servers.log').open('ab')
 process=subprocess.Popen(['opencode','serve','--hostname','127.0.0.1','--port','4096'],executable=target,cwd=project,env=env,stdout=log,stderr=log,start_new_session=True)
 server=wait(lambda:r.Server.discover() if r.Server.discover().get('/global/health')[0]==200 else None)
 e=load('native_helpers',stage/'e2e_provider.py')
 for i in range(136):assert e.request(server,'POST','/session',{'directory':str(project)},{'title':'Synthetic original '+str(i)})[0]==200
 server.get('/provider',{'directory':str(project)})
 return m,e,server,env,process,log,identity
def cleanup(m,log):
 for pid in list(m.r.listener_pids()):
  os.kill(pid,signal.SIGTERM)
 wait(lambda:not m.r.listener_pids(),20);log.close()
for index,scenario in enumerate(('positive','after-switch-rollback','unexpected-state-rollback','keeper-eof-rollback')):
 m,e,server,env,process,log,npm=setup();run=str(900000000000001+index);folder=home/'.local/state/opencode-rollout'/run
 if scenario!='keeper-eof-rollback':folder.mkdir(mode=0o700)
 (incoming/'request.json').write_text(json.dumps({'operation':'apply','approval':'I-APPROVE-OPENCODE-PROVIDER-47318627591','run_id':run}));saved_argv=sys.argv[:];sys.argv=[str(stage/'opencode-bootstrap-maintenance.py'),'worker',str(incoming/'request.json')]
 before=m.audit.database_snapshot(server.database(),None);original_state=m.project_state
 if scenario=='unexpected-state-rollback':
  def changed(current,contexts):
   value,roots=original_state(current,contexts)
   if sha(current.executable)==NEW:value[next(iter(value))]['/config']['unexpected_native_fixture_field']=True
   return value,roots
  m.project_state=changed
 try:
  caught=None
  if scenario=='keeper-eof-rollback':
   # Kill only the synthetic controller after switching. The actual independent
   # keeper must recover with persistent sources, without replay or DB restore.
   command="import importlib.util,sys; from pathlib import Path; p=Path(sys.argv[1]); sys.path.insert(0,str(p.parent)); s=importlib.util.spec_from_file_location('fixture_worker',p); m=importlib.util.module_from_spec(s); sys.modules[s.name]=m; s.loader.exec_module(m); original=m.transaction; m.transaction=lambda *a,**k:original(*a,**{**k,'testing':True,'fail':'keeper-eof'}); sys.argv=[str(p),'worker',sys.argv[2]]; lock=m.upgrade.startup_lock(); lock.__enter__(); m.main()"
   cp=subprocess.run([sys.executable,'-B','-c',command,str(stage/'opencode-bootstrap-maintenance.py'),str(incoming/'request.json')],env=env,cwd=project,capture_output=True,text=True,timeout=150)
   assert cp.returncode==77,(cp.returncode,cp.stderr[-1000:])
   wait(lambda:(folder/'result.json').exists() and json.loads((folder/'result.json').read_text()).get('status')=='rolled-back',100)
   caught=RuntimeError('Synthetic controller exit verified by independent keeper')
  else:
   with m.upgrade.startup_lock(home),(home/'.local/state/opencode-rollout/controller.lock').open('ab') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    try:result=m.transaction(folder,incoming/'opencode',testing=True,fail='after-switch' if scenario=='after-switch-rollback' else None)
    except Exception as error:caught=error
  current=m.r.Server.discover();current.health();journal=json.loads((folder/'journal.json').read_text())
  if scenario=='positive':
   if caught:raise caught
   assert result['status']=='passed' and sha(current.executable)==NEW and journal['committed'] is True
   expected=m.upgrade.storage.read(folder/'catalog-approved-expected.json');assert expected['changes']
   fast=next(p for p in current.get('/provider',{'directory':str(project)})[1]['all'] if p['id']=='shadow')['models']['example-fast']
   assert fast['cost']['input']==1 and fast['api']['id']=='example-fast'
   m.save(folder/'result.json',result)
   cp=subprocess.run([sys.executable,'-B',str(stage/'e2e_provider.py'),run+'9',run],env=env,cwd=project,capture_output=True,text=True,timeout=150)
   if cp.returncode:
    diagnostic=home/'.local/state/opencode-archive-diagnostics'/(run+'9')/'report.json'
    if diagnostic.exists():print('SYNTHETIC NATIVE ERROR',json.loads(diagnostic.read_text()).get('private_error'),flush=True);shutil.copyfile(diagnostic,output/'failed-native-report.json')
    print(cp.stdout[-1500:],cp.stderr[-2000:]);raise AssertionError('Actual signed native e2e failed')
   native=json.loads((home/'.local/state/opencode-archive-diagnostics'/(run+'9')/'report.json').read_text());assert native['status']=='passed' and native['original_sessions']==136 and native['shell_seconds']>=89
   shutil.copyfile(home/'.local/state/opencode-archive-diagnostics'/(run+'9')/'report.json',output/'native-long-task-report.json')
   cp=subprocess.run([sys.executable,'-B',str(stage/'postflight.py'),run+'8',run],env=env,cwd=project,capture_output=True,text=True,timeout=90)
   private=home/'.local/state/opencode-archive-diagnostics'/(run+'8')/'report.json'
   if not private.exists():raise AssertionError('Synthetic postflight failed before saving evidence: '+cp.stderr[-1000:])
   post=json.loads(private.read_text());shutil.copyfile(private,output/'native-postflight-report.json')
   # The CI fixture intentionally has no routers/gateway. Never label their
   # absence as success or replace the real services with fake production tools.
   assert cp.returncode==1 and post['status']=='core-passed-router-degraded',post.get('private_error')
   assert post['original_sessions']==136 and post['current_sessions']==137
   m.graceful_stop(current)
   cp=subprocess.run([str(home/'.local/bin/opencode-guardian.sh')],env={**env,'OPENCODE_PROJECT_DIR':str(project),'OPENCODE_HOST':'127.0.0.1'},capture_output=True,text=True,timeout=45)
   if cp.returncode:print(cp.stdout[-1000:],cp.stderr[-2000:]);raise AssertionError('Existing guardian restart fixture failed')
   current=wait(lambda:m.r.Server.discover());current.health();assert sha(Path('/proc')/str(current.pid)/'exe')==NEW
   assert (home/'npm-original').stat().st_nlink==2 and sha(home/'npm-original')==STOCK
   results.append({'scenario':scenario,'status':'passed','long_native_shell_seconds':native['shell_seconds'],'original_sessions_preserved':136,'guardian_selected_signed_candidate':True})
  else:
   assert caught is not None and sha(current.executable)==OLD and not journal.get('committed')
   assert sha(home/'.local/bin/opencode-guardian.sh')=='536b0a704c69f4d2be37fb10f6ef8e4be02ae9bc00e6bc4f281cb2942eb720f0'
   assert sha(home/'.local/share/opencode-managed/policy.json')=='d8a84311c0cab97e80d627ab0ccf2186665715bcf8cfac63775a29d99f362b49'
   assert m.audit.database_snapshot(current.database(),None)==before
   if scenario=='keeper-eof-rollback':
    assert (folder/'keeper-closed.json').exists()
    assert json.loads((folder/'result.json').read_text())['status']=='rolled-back'
    # A recovered transaction must leave no permanent guardian/controller lock.
    for path in (home/'.local/state/opencode-guardian.lock',home/'.local/state/opencode-rollout/controller.lock',home/'.local/state/opencode-startup/startup.lock'):
     with path.open('ab') as lock:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   if scenario=='unexpected-state-rollback':
    report=m.upgrade.storage.read(folder/'state-diff.json');assert any(x['field'].endswith('/unexpected_native_fixture_field') for x in report['project_differences'])
    assert (folder/'state-diff.json.gz').stat().st_mtime_ns<(folder/'recovery.json').stat().st_mtime_ns
   results.append({'scenario':scenario,'status':'passed','old_signed_binary_restored':True,'database_equal':True,'error_class':type(caught).__name__})
  print('PASS',scenario,flush=True)
 finally:
  # Preserve primary synthetic evidence before the private mounts disappear.
  evidence=output/(scenario+'-evidence');evidence.mkdir(exist_ok=True)
  for source in folder.rglob('*'):
   if source.is_file() and source.suffix in ('.log','.json','.gz') and source.stat().st_size<8*1024**2:
    destination=evidence/source.relative_to(folder);destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
  if sys.exc_info()[0] is not None:
   for name in ('candidate-cold-preflight.log','catalog-preflight.log','fence.log'):
    source=folder/name
    if source.is_file():print('SYNTHETIC PRIMARY LOG',name,source.read_text(errors='replace')[-5000:],flush=True)
   manifest=folder/'catalog-manifest.json'
   if manifest.is_file():
    value=json.loads(manifest.read_text())
    for key in ('preflight_folder','candidate_preflight_folder'):
     if value.get(key):
      for source in Path(value[key]).glob('*.log'):
       shutil.copyfile(source,evidence/(key+'-'+source.name));print('SYNTHETIC CHILD LOG',source.name,source.read_text(errors='replace')[-3000:],flush=True)
  sys.argv=saved_argv;m.project_state=original_state;cleanup(m,log)
(output/'native-summary.json').write_text(json.dumps({'status':'passed','production_codespace_access':False,'model_inference_calls':0,'scenarios':results},indent=2))
subprocess.run(['umount',str(incoming)],check=True)
print(json.dumps({'status':'passed','native_scenarios':len(results),'model_inference_calls':0}))
