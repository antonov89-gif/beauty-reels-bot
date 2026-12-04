"""Real original/candidate processes and admission fencing; no model inference."""
import importlib.util,json,os,shutil,socket,sqlite3,subprocess,sys,tempfile,time,signal,base64,http.client,fcntl
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('migration',ROOT/'scripts/opencode-managed-transition.py')
t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)

def call(port,route,method='GET',body=None):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
 try:
  auth='Basic '+base64.b64encode(b'opencode:migration-fixture-password').decode()
  c.request(method,route,json.dumps(body) if body is not None else None,{'Authorization':auth,'Content-Type':'application/json'})
  r=c.getresponse();raw=r.read();return r.status,json.loads(raw) if raw else None
 finally:c.close()

def wait(check,seconds=45):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  try:
   result=check()
   if result:return result
  except (OSError,t.r.Gate,AssertionError):pass
  time.sleep(.2)
 raise AssertionError('Fixture deadline exceeded')

def main(stock,candidate):
 assert os.geteuid()==0
 with tempfile.TemporaryDirectory(prefix='managed-transition-') as folder:
  base=Path(folder);home=base/'home';home.mkdir();project=home/'youtube-factory';project.mkdir()
  (project/'state').mkdir();(project/'state/checkpoint.json').write_text('{"saved":true}')
  (project/'AGENTS.md').write_text('Preserve fixture instructions')
  shared=home/'.local/share/shared-memory-fixture'
  for n in range(7):
   snap=shared/'snapshots'/str(n);snap.mkdir(parents=True);(snap/'memory.md').write_text('unchanged '+str(n))
  (home/'.config/opencode').mkdir(parents=True);(home/'.local/bin').mkdir(parents=True)
  for n in range(16):
   p=home/'.config/opencode/skills'/('fixture-'+str(n));p.mkdir(parents=True)
   (p/'SKILL.md').write_text(f'---\nname: fixture-{n}\ndescription: fixture\n---\n\nPreserve\n')
  guardian=home/'.local/bin/opencode-guardian.sh';shutil.copy2(ROOT/'scripts/guardian-before.sh',guardian);guardian.chmod(0o755)
  global_dir=base/'npm';global_dir.mkdir();source=global_dir/'opencode';shutil.copy2(stock,source);source.chmod(0o755)
  other=global_dir/'package-link';os.link(source,other);original=t.source_identity(source)
  s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();t.r.PORT=port
  env={'HOME':str(home),'PATH':os.environ['PATH'],'OPENCODE_SERVER_PASSWORD':'migration-fixture-password','OPENCODE_DISABLE_AUTOUPDATE':'1',
       'OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_DEFAULT_PLUGINS':'1','OPENCODE_DISABLE_EXTERNAL_SKILLS':'1'}
  for kind,part in [('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')]:env['XDG_'+kind+'_HOME']=str(home/part)
  config=home/'.config/opencode-server.env';config.write_text("OPENCODE_SERVER_PASSWORD='migration-fixture-password'\nOPENCODE_PORT="+str(port)+"\nOPENCODE_PROJECT_DIR='"+str(project)+"'\n");config.chmod(0o600)
  managed=home/'.local/share/opencode-managed/opencode'
  with (base/'original.log').open('ab') as log,patch.dict(os.environ,{'HOME':str(home)}):
   process=subprocess.Popen([str(source),'serve','--hostname','127.0.0.1','--port',str(port)],cwd=project,env=env,stdout=log,stderr=log,start_new_session=True)
   try:
    wait(lambda:call(port,'/global/health')[0]==200)
    _,seed=call(port,'/session?directory='+str(project),'POST',{'title':'Managed path fixture'})
    gone=base/'gone';gone.mkdir()
    database=home/'.local/share/opencode/opencode.db'
    with sqlite3.connect(database) as db:
     db.row_factory=sqlite3.Row;row=dict(db.execute('select * from session where id=?',(seed['id'],)).fetchone());cols=list(row)
     for n in range(134):
      v=dict(row);v['id']=f'ses_migration_{n:04d}';v['slug']=f'migration-{n}'
      if n<9:v['directory']=str(gone)
      db.execute('insert into session ('+','.join(cols)+') values ('+','.join('?' for c in cols)+')',tuple(v[c] for c in cols))
    gone.rmdir();before=t.a.database_snapshot(database,None)
    # Real production gate: API may be idle while durable tools remain unfinished.
    # Do not erase or relabel such work to make a deployment pass.
    with sqlite3.connect(database) as db:
     now=int(time.time()*1000)
     db.execute('insert into message (id,session_id,time_created,time_updated,data) values (?,?,?,?,?)',
                ('msg_unfinished_gate',seed['id'],now,now,json.dumps({'role':'assistant'})))
     for n in range(7):
      db.execute('insert into part (id,message_id,session_id,time_created,time_updated,data) values (?,?,?,?,?,?)',
                 (f'prt_unfinished_{n}','msg_unfinished_gate',seed['id'],now,now,
                  json.dumps({'type':'tool','tool':'bash','state':{'status':'pending' if n==6 else 'running'}})))
    unfinished=t.a.database_snapshot(database,None);live=t.r.Server.discover()
    out=base/'unfinished-gate';out.mkdir(mode=0o700)
    try:t.transition(out,testing=True);raise AssertionError('Unfinished tools must block migration')
    except t.r.Gate as e:assert 'Unfinished work: 7 tools, 0 inputs' in str(e),str(e)
    current=t.r.Server.discover()
    assert (current.pid,current.start_time)==(live.pid,live.start_time)
    assert not managed.exists() and not (out/'journal.json').exists()
    assert t.r.digest(guardian)==t.GUARDIAN_SHA and t.source_identity(source)==original
    assert t.a.database_snapshot(database,None)==unfinished
    print('PASS seven unfinished tools block before journal, backup, copy or shutdown; database unchanged',flush=True)
    # Remove only the artificial records inside this disposable CI fixture.
    with sqlite3.connect(database) as db:
     db.execute("delete from part where message_id='msg_unfinished_gate'")
     db.execute("delete from message where id='msg_unfinished_gate'")
    assert t.a.database_snapshot(database,None)==before
    # The keeper must refuse admission setup while the existing guardian holds
    # its lock. Nothing may stop, copy or replace the server in that case.
    lockpath=home/'.local/state/opencode-guardian.lock'
    with lockpath.open('ab') as held:
     lockpath.chmod(0o600);fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
     out=base/'busy-guardian';out.mkdir(mode=0o700);live=t.r.Server.discover()
     try:t.transition(out,testing=True);raise AssertionError('Guardian lock must exclude maintenance')
     except t.r.Gate as e:assert 'Admission helper unavailable' in str(e),str(e)
     current=t.r.Server.discover()
     assert (current.pid,current.start_time)==(live.pid,live.start_time)
     assert not managed.exists() and t.r.digest(guardian)==t.GUARDIAN_SHA
     assert t.a.database_snapshot(database,None)==before and t.source_identity(source)==original
    print('PASS active guardian lock blocks maintenance before copy or shutdown',flush=True)
    for fail in ('after-guardian','after-stop','after-start'):
     out=base/fail;out.mkdir(mode=0o700)
     try:t.transition(out,testing=True,fail=fail);raise AssertionError('Expected injected failure')
     except t.r.Gate as e:assert 'Injected' in str(e),str(e)
     wait(lambda:call(port,'/global/health')[0]==200)
     assert t.r.Server.discover().executable==source
     assert t.r.digest(guardian)==t.GUARDIAN_SHA and t.source_identity(source)==original
     assert t.a.database_snapshot(database,None)==before
     print('PASS automatic path-selection rollback',fail,'original hard links and 135 sessions preserved',flush=True)
    out=base/'keeper-death';out.mkdir(mode=0o700)
    child=os.fork()
    if child==0:
     t.transition(out,testing=True,fail='keeper-eof');os._exit(99)
    _,status=os.waitpid(child,0);assert os.waitstatus_to_exitcode(status)==77
    wait(lambda:t.r.Server.discover().executable==source and call(port,'/global/health')[0]==200,seconds=100)
    assert t.r.digest(guardian)==t.GUARDIAN_SHA and t.source_identity(source)==original
    print('PASS independent keeper restores original selection after controller death',flush=True)
    stopped=t.m.graceful_stop
    def guarded_stop(server):
     stopped(server)
     assert not t.r.listener_pids()
     check=subprocess.run(['/bin/bash',str(guardian)],env=env,capture_output=True,text=True,timeout=5)
     assert check.returncode==0,(check.stdout,check.stderr)
     assert not t.r.listener_pids(),'Concurrent guardian launched a server during maintenance'
     print('PASS keeper holds guardian exclusion across the stopped-server interval',flush=True)
    out=base/'migration-success';out.mkdir(mode=0o700)
    with patch.object(t.m,'graceful_stop',guarded_stop):result=t.transition(out,testing=True)
    assert result['status']=='passed' and result['sessions']==135
    assert t.r.Server.discover().executable==managed and managed.stat().st_nlink==1
    assert t.source_identity(source)==original and t.r.digest(other)==t.STOCK
    assert t.a.database_snapshot(database,None)==before
    check=subprocess.run(['/bin/bash',str(guardian)],env=env,capture_output=True,text=True,timeout=20)
    assert check.returncode==0,(check.stdout,check.stderr)
    print('PASS managed original active; original package still has both untouched hard links',flush=True)
    out=base/'approved-install';out.mkdir(mode=0o700)
    # Execute the approved installer unchanged against the now singly-linked target.
    with patch.object(t.m,'SHARED',shared):
     # Its fixture memory root is <transaction parent>/shared-memory.
     os.symlink(shared,base/'shared-memory')
     with patch.object(t.m,'graceful_stop',guarded_stop):result=t.m.transaction(out,candidate,testing=True)
    assert result['status']=='passed' and t.r.digest(managed)==t.CANDIDATE
    assert t.source_identity(source)==original and t.r.digest(other)==t.STOCK
    assert t.a.database_snapshot(database,None)==before
    t.atomic(managed.parent/'policy.json',json.dumps({'allowed_sha256':[t.CANDIDATE],'package_run':'46990012307'}).encode(),t.r.digest(managed.parent/'policy.json'))
    current=t.r.Server.discover();check=subprocess.run(['/bin/bash',str(guardian)],env=env,capture_output=True,text=True,timeout=20)
    assert check.returncode==0 and t.r.Server.discover().pid==current.pid
    # Policy mismatch must refuse fallback without killing the healthy service.
    t.atomic(managed.parent/'policy.json',json.dumps({'allowed_sha256':[t.STOCK]}).encode(),t.r.digest(managed.parent/'policy.json'))
    check=subprocess.run(['/bin/bash',str(guardian)],env=env,capture_output=True,text=True,timeout=20)
    assert check.returncode!=0 and t.r.Server.discover().pid==current.pid
    assert t.source_identity(source)==original
    print('PASS unchanged approved installer, signed managed ELF and guardian no-fallback policy',flush=True)
    # Exercise actual startup evidence classification, without changing live data.
    gate=guardian.read_text().split("<<'TRANSACTIONCHECKPY'\n",1)[1].split('\nTRANSACTIONCHECKPY',1)[0]
    txroot=home/'.local/state/opencode-rollout';txroot.mkdir(mode=0o700,exist_ok=True)
    def evidence(number,journal,result=None,closure=None):
     p=txroot/str(number);p.mkdir(mode=0o700)
     for name,value in (('journal',journal),('result',result),('keeper-closed',closure)):
      if value is not None:
       f=p/(name+'.json');f.write_text(json.dumps(value));f.chmod(0o600)
     return p
    def gated():return subprocess.run([sys.executable,'-',str(txroot)],input=gate,text=True,capture_output=True).returncode
    j={'server':{'executable':str(managed)},'original':t.STOCK,'intended':t.CANDIDATE,'committed':True}
    p=evidence(101,j);assert gated()==0;shutil.rmtree(p)
    j['committed']=False;j['candidate_pid']=999999
    p=evidence(102,j);assert gated()!=0;shutil.rmtree(p)
    # A confirmed recovery is accepted; actual hash is still checked.
    j['original']=t.CANDIDATE
    p=evidence(103,j,{'status':'rolled-back','sha256':t.CANDIDATE});assert gated()==0;shutil.rmtree(p)
    j['original']=t.STOCK
    p=evidence(104,j,{'status':'rolled-back','sha256':t.STOCK});assert gated()!=0;shutil.rmtree(p)
    # Historical transactions must not force their old version over a later one.
    p=evidence(105,{'server':{'executable':str(managed)},'original':t.CANDIDATE,'intended':t.STOCK,'committed':True})
    q=evidence(106,{'server':{'executable':str(managed)},'original':t.STOCK,'intended':t.CANDIDATE,'committed':True})
    assert gated()==0;shutil.rmtree(p);shutil.rmtree(q)
    j['original']=t.CANDIDATE
    p=evidence(107,j,{'status':'blocked-or-rolled-back'})
    assert gated()!=0;shutil.rmtree(p)
    p=evidence(108,j,{'status':'blocked-or-rolled-back'},
               {'status':'rolled-back','sha256':t.CANDIDATE,'authenticated_health':True})
    assert gated()==0;shutil.rmtree(p)
    print('PASS committed journal without result, unresolved journal refusal, confirmed recovery and latest-version reconciliation',flush=True)
    # Stop only the disposable fixture server. A held controller lock excludes
    # guardian launch even when no server exists; then concurrent normal starts
    # must create exactly one managed process and release both launch locks.
    t.atomic(managed.parent/'policy.json',json.dumps({'allowed_sha256':[t.CANDIDATE]}).encode(),t.r.digest(managed.parent/'policy.json'))
    t.m.graceful_stop(t.r.Server.discover())
    with (txroot/'controller.lock').open('ab') as held:
     fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
     check=subprocess.run(['/bin/bash',str(guardian)],env=env,capture_output=True,text=True,timeout=5)
     assert check.returncode==0 and not t.r.listener_pids()
    starts=[subprocess.Popen(['/bin/bash',str(guardian)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) for _ in range(3)]
    assert all(child.wait(timeout=60)==0 for child in starts)
    live=wait(lambda:t.r.Server.discover())
    assert live.executable==managed and t.r.digest(live.executable)==t.CANDIDATE and len(t.r.listener_pids())==1
    for lock in (txroot/'controller.lock',lockpath):
     with lock.open('ab') as f:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert t.a.database_snapshot(database,None)==before and t.source_identity(source)==original
    print('PASS controller exclusion, three concurrent guardian starts, one managed server and no inherited launch locks',flush=True)
   finally:
    if t.r.listener_pids():t.m.graceful_stop(t.r.Server.discover())
    process.wait(timeout=20)
 print('SUMMARY: managed transition and approved installation OK',flush=True)

if __name__=='__main__':main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
