"""Real immutable OpenCode ELF, controlled HTTP catalog; no inference or user data."""
import base64,copy,hashlib,http.client,importlib.util,json,os,shutil,signal,sqlite3,subprocess,sys,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
 spec=importlib.util.spec_from_file_location(name,ROOT/'scripts'/(name+'.py'));v=importlib.util.module_from_spec(spec);sys.modules[name]=v;spec.loader.exec_module(v);return v
c=load('opencode-catalog-consistency');t=load('opencode-managed-transition');m=t.m;r=m.r
STOCK='aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173'
def wait(fn,seconds=35):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  try:
   value=fn()
   if value:return value
  except (OSError,ValueError,http.client.HTTPException):pass
  time.sleep(.1)
 raise AssertionError('Bounded native fixture deadline')
def request(path,method='GET',body=None,anonymous=False):
 conn=http.client.HTTPConnection('127.0.0.1',4096,timeout=12)
 headers={'Connection':'close','Content-Type':'application/json'}
 if not anonymous:headers['Authorization']='Basic '+base64.b64encode(b'opencode:catalog-fixture-password').decode()
 try:
  conn.request(method,path,json.dumps(body) if body is not None else None,headers)
  res=conn.getresponse();raw=res.read();return res.status,json.loads(raw) if raw and res.status==200 else None
 finally:conn.close()
def main(stock,signed):
 assert os.geteuid()==0 and c.digest(stock)==STOCK
 # Entire test namespace has synthetic HOME; no real Codespace/runner data is used.
 for path in ('/home/codespace','/workspaces'):Path(path).mkdir(parents=True,exist_ok=True)
 subprocess.run(['mount','--make-rprivate','/'],check=True)
 subprocess.run(['mount','-t','tmpfs','-o','mode=0700,size=1g','tmpfs','/home/codespace'],check=True)
 subprocess.run(['ip','link','set','lo','up'],check=True)
 home=Path('/home/codespace');project=home/'youtube-factory';project.mkdir()
 cfg=home/'.config/opencode';cfg.mkdir(parents=True)
 (cfg/'opencode.json').write_text(json.dumps({'enabled_providers':['catalog-fixture']}))
 base=Path(tempfile.mkdtemp(prefix='catalog-native-',dir='/var/tmp'));base.chmod(0o700)
 model={'id':'catalog-model','name':'Fixture','release_date':'2026-01-01','attachment':False,'reasoning':False,'temperature':True,'tool_call':True,'limit':{'context':16000,'output':1000},'cost':{'input':0.1,'output':0.2}}
 a={'catalog-fixture':{'id':'catalog-fixture','name':'Fixture catalog','env':[],'npm':'@ai-sdk/openai-compatible','api':'http://127.0.0.1:1/v1','models':{'catalog-model':model}}}
 b=copy.deepcopy(a);b['catalog-fixture']['models']['catalog-model']['cost']['input']=0.9
 state={'data':a,'requests':0}
 class Handler(BaseHTTPRequestHandler):
  def do_GET(self):
   state['requests']+=1;raw=json.dumps(state['data']).encode();self.send_response(200);self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
  def log_message(self,*_):pass
 http=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=http.serve_forever,daemon=True).start()
 env={'HOME':str(home),'PATH':os.environ['PATH'],'OPENCODE_SERVER_PASSWORD':'catalog-fixture-password',
      'OPENCODE_MODELS_URL':'http://127.0.0.1:'+str(http.server_port),'OPENCODE_DISABLE_AUTOUPDATE':'1',
      'OPENCODE_DISABLE_DEFAULT_PLUGINS':'1','OPENCODE_DISABLE_EXTERNAL_SKILLS':'1'}
 for key,path in [('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')]:env['XDG_'+key+'_HOME']=str(home/path)
 # Exercise Node's lexical normalization in the real lock-key interoperability test.
 env['XDG_CACHE_HOME']=str(home)+'/unused-cache-parent/../cache-catalog'
 env['XDG_STATE_HOME']=str(home)+'/unused-state-parent/../state-catalog'
 _,cache,lock=c.paths(env);cache.parent.mkdir(parents=True);cache.write_text(json.dumps(a));os.utime(cache,(1,1))
 managed=home/'.local/share/opencode-managed/opencode';managed.parent.mkdir(parents=True,mode=0o700);shutil.copyfile(stock,managed);managed.chmod(0o755)
 original=c.digest(stock);process=None;log=(base/'native.log').open('ab');passes=[]
 def start(binary,launch_env=None):
  nonlocal process
  process=subprocess.Popen(['opencode','serve','--hostname','127.0.0.1','--port','4096'],executable=binary,cwd=project,env=launch_env or env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
  wait(lambda:request('/global/health')[0]==200)
  assert request('/global/health',anonymous=True)[0]==401
 def stop():
  nonlocal process
  if process and process.poll() is None:
   process.send_signal(signal.SIGTERM)
   try:process.wait(timeout=15)
   except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait();raise AssertionError('Native server failed graceful stop')
  process=None
 def provider():
  status,value=request('/provider?directory='+str(project));assert status==200;return value
 def cli(launch_env=None):return subprocess.Popen([str(stock),'models','--refresh'],cwd=project,env=launch_env or env,stdout=log,stderr=log)
 def folder(name):
  value=base/name;value.mkdir(mode=0o700);return value
 try:
  # Existing native Flock prevents a changed external source from replacing A.
  lease=c.Lease(env,folder('success'));state['data']=b;start(stock);warm=provider();assert c.digest(cache)==lease.sha
  wait(lambda:state['requests']>=0);time.sleep(.5);assert c.digest(cache)==lease.sha
  _,session=request('/session?directory='+str(project),'POST',{'title':'catalog fixture'})
  assert session and session['id'];server=r.Server.discover();before=m.audit.database_snapshot(server.database(),None)
  c.preflight(lease,m,server,r.inventory(server),lease.folder)
  contender=cli();time.sleep(.7);assert contender.poll() is None and c.digest(cache)==lease.sha
  stop();start(managed);assert provider()==warm;assert m.audit.database_snapshot(r.Server.discover().database(),None)==before
  # The same lease spans the approved, unchanged combined binary swap.
  assert c.digest(signed)=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
  stop();temporary=managed.with_name('verified-signed');shutil.copyfile(signed,temporary);temporary.chmod(0o755);os.replace(temporary,managed)
  start(managed);assert provider()==warm and m.audit.database_snapshot(r.Server.discover().database(),None)==before
  assert r.Server.discover().env==env;lease.check();lease.release()
  contender.wait(timeout=25);assert contender.returncode==0;wait(lambda:c.digest(cache)!=lease.sha)
  wait(lambda:not lock.exists());assert c.digest(stock)==original and managed.stat().st_nlink==1
  passes.append('full-provider-and-session-preservation; cold-preflight; stock-and-signed-transition; startup-refresh-blocked; concurrent-native-cli-blocked; native-refresh-restored-without-env-change')
  stop()
  # Native flag semantics: PATH pins reads but alone does not prevent cache writes.
  pinned=folder('native-flags')/'raw.json';pinned.write_text(json.dumps(a));cache.write_text(json.dumps(a));os.utime(cache,(1,1))
  disabled={**env,'OPENCODE_MODELS_PATH':str(pinned),'OPENCODE_DISABLE_MODELS_FETCH':'1'};requests=state['requests'];start(stock,disabled);pinned_api=provider();time.sleep(.5)
  assert state['requests']==requests
  forced=cli(disabled);forced.wait(timeout=25);assert forced.returncode==0 and state['requests']>requests
  assert json.loads(cache.read_text())==b and provider()==pinned_api;stop()
  cache.write_text(json.dumps(a));os.utime(cache,(1,1));requests=state['requests']
  unpinned_refresh={**env,'OPENCODE_MODELS_PATH':str(pinned)};start(stock,unpinned_refresh);assert provider()==pinned_api
  wait(lambda:json.loads(cache.read_text())==b);assert state['requests']>requests
  stop();passes.append('native-disable-fetch-suppresses-background-but-not-explicit-refresh; custom-path-alone-does-not-suppress-cache-writes')
  # A warm in-memory A with on-disk B is refused before source shutdown.
  cache.write_text(json.dumps(a));start(stock,{**env,'OPENCODE_DISABLE_MODELS_FETCH':'1'});live=provider();source_pid=process.pid
  updater=cli();updater.wait(timeout=25);assert json.loads(cache.read_text())==b
  lease=c.Lease(env,folder('mismatch'))
  try:c.preflight(lease,m,r.Server.discover(),r.inventory(r.Server.discover()),lease.folder);raise AssertionError('Mismatch accepted')
  except c.CatalogError:pass
  assert process.pid==source_pid and process.poll() is None and provider()==live
  assert (lease.folder/'catalog-preflight-diff.json').exists();lease.release();stop();passes.append('warm-memory-versus-disk-mismatch-blocks-before-shutdown-with-evidence')
  # Failed candidate validation restores original executable, complete provider and session data.
  cache.write_text(json.dumps(a));os.utime(cache,(1,1));lease=c.Lease(env,folder('rollback'));start(stock);warm=provider();before=m.audit.database_snapshot(r.Server.discover().database(),None)
  stop();start(managed)
  try:raise RuntimeError('Injected post-start validation failure')
  except RuntimeError:
   stop();start(stock);assert provider()==warm and m.audit.database_snapshot(r.Server.discover().database(),None)==before;lease.release()
  stop();updater=cli();updater.wait(timeout=25);assert json.loads(cache.read_text())==b
  passes.append('post-start-failure-original-recovered; complete-state-equal; refresh-restored-after-rollback')
  # Controller crash: real native CLI honors the orphan for its actual 60s lease TTL.
  crash=folder('crash');child=os.fork()
  if child==0:c.Lease(env,crash);os._exit(77)
  os.waitpid(child,0);updater=cli();time.sleep(.7);assert updater.poll() is None
  updater.wait(timeout=80);assert updater.returncode==0 and not lock.exists();passes.append('controller-sigkill-equivalent-exit-native-stale-lease-recovered-with-real-60s-ttl')
  assert env.get('OPENCODE_DISABLE_MODELS_FETCH') is None and env.get('OPENCODE_MODELS_PATH') is None
  result={'status':'passed','tests':passes,'snapshot_sha256':json.loads((base/'success/catalog-manifest.json').read_text())['sha256'],'fixture_catalog_revision':'A; raw SHA256 version','binary_sha256':original,'no_user_data':True,'paid_calls':0}
  (base/'result.json').write_text(json.dumps(result));print(json.dumps(result),flush=True)
 finally:stop();http.shutdown();log.close()
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
