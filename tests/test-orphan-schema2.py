"""Schema 2 only: exact private seven, upstream projection, bounded transport."""
import copy,importlib.util,json,multiprocessing,os,shutil,socket,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
d=mod('driver',ROOT/'scripts/opencode-orphan-apply.py');p=d.p;t=d.transport;m=d.m;r=d.r
helper=mod('old_harness',ROOT/'tests/test-orphan-reconciliation.py')
def trickle_server(portpipe):
 s=socket.socket();s.bind(('127.0.0.1',0));s.listen();portpipe.send(s.getsockname()[1]);c,_=s.accept()
 try:
  c.recv(8192);c.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 64\r\nConnection: close\r\n\r\n')
  for _ in range(64):c.sendall(b' ');time.sleep(.03)
 except OSError:pass
 finally:c.close();s.close()
def main(binary,source,oldplan,newplan,node,upstream):
 assert os.geteuid()==0;os.umask(0o077)
 old=json.loads(oldplan.read_text());new=json.loads(newplan.read_text());p.validate(new)
 assert len(new)==7 and all(x['before']==y['before'] for x,y in zip(old,new))
 projection=subprocess.run([str(node),str(ROOT/'tests/check-upstream-orphan-projection.mjs'),str(upstream)],input=json.dumps({'schema1':[x['after'] for x in old],'schema2':[x['after'] for x in new]}),capture_output=True,text=True,check=True,timeout=20)
 view=json.loads(projection.stdout)
 assert view['old_success_count']==2 and view['new_success_count']==0 and view['new_states']==['output-error']*7 and view['all_errors_match']
 print('PASS exact upstream 1.19.6 projection on actual seven: schema 1 success=2, schema 2 success=0, seven output-error',flush=True)
 for output in ('','partial-output'):
  bad=copy.deepcopy(new);bad[0]['after']['state']['metadata']['output']=output;bad[0]['after_sha256']=p.sha(bad[0]['after'])
  try:p.validate(bad);raise AssertionError('Success-shaped output accepted')
  except ValueError:pass
 for x in new:
  meta=x['after']['state']['metadata'];assert meta['orphan_recovery']['original_state']==x['before']['state']
  assert meta['orphan_recovery']['partial_output']==x['before']['state'].get('metadata',{}).get('output')
 print('PASS schema 2 preserves all original states and partial output, including empty string; success-shaped payloads refused',flush=True)
 recv,send=multiprocessing.Pipe(False);network=multiprocessing.Process(target=trickle_server,args=(send,));network.start();port=recv.recv();start=time.monotonic()
 try:
  try:t.request(port,'GET','/',None,{},deadline=.15,socket_timeout=1);raise AssertionError('Continuous data bypassed deadline')
  except TimeoutError:pass
  assert time.monotonic()-start<1.2
 finally:network.terminate();network.join(5)
 print('PASS hard HTTP wall deadline bounds a continuously trickling response',flush=True)
 called=[]
 try:t.run_once([sys.executable,'-c','pass'],lambda:called.append(1) or 'unchanged','expected-after',deadline=1);raise AssertionError('Unknown outcome accepted')
 except t.UncertainWrite:pass
 assert called==[1]
 print('PASS unchanged/unknown read-back stops after one transport attempt, never authorizes a blind retry',flush=True)
 with tempfile.TemporaryDirectory(prefix='schema2-private-copy-') as value:
  home=Path(value);work=home/'work';work.mkdir();(work/'artifact').write_bytes(b'untouched')
  for tail in ('.local/share/opencode','.local/state','.config/opencode','.cache'):
   path=home/tail;path.mkdir(parents=True,exist_ok=True);path.chmod(0o700)
  database=home/'.local/share/opencode/opencode.db';shutil.copyfile(source,database);source_sha=r.digest(source)
  env={'HOME':str(home),'PATH':os.environ['PATH'],'OPENCODE_SERVER_PASSWORD':'schema2-private-fixture',
       'OPENCODE_DISABLE_AUTOUPDATE':'1','OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_DEFAULT_PLUGINS':'1',
       'OPENCODE_DISABLE_EXTERNAL_SKILLS':'1','OPENCODE_CONFIG_CONTENT':json.dumps({'permission':'deny','mcp':{},'plugin':[]})}
  for category,tail in [('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')]:env['XDG_'+category+'_HOME']=str(home/tail)
  class Client(helper.Client):
   def request(self,method,path,data=None,anonymous=False):
    from urllib.parse import urlencode
    import base64
    headers={'Content-Type':'application/json','Connection':'close'}
    if not anonymous:headers['Authorization']='Basic '+base64.b64encode(('opencode:'+self.password).encode()).decode()
    return t.request(4096,method,path+'?'+urlencode({'directory':self.directory}),data,headers,self.mark,deadline=8,socket_timeout=3)
  client=Client(env['OPENCODE_SERVER_PASSWORD'],str(work));fence=None
  with (home/'server.log').open('ab') as log:server=subprocess.Popen([str(binary),'serve','--hostname','127.0.0.1','--port','4096'],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
  try:
   deadline=time.monotonic()+60
   while True:
    try:
     if client.request('GET','/global/health')[0]==200:break
    except OSError:pass
    if time.monotonic()>deadline:raise AssertionError('Fixture startup failed')
    time.sleep(.2)
   for x in new:assert p.sha(client.get_part(x))==x['before_sha256']
   folder=home/'.local/state/opencode-rollout/300';folder.mkdir(parents=True,mode=0o700)
   # Explicit private creation is independently checked on this filesystem.
   m.save(folder/'private-test.json',{'private':True});assert (folder/'private-test.json').stat().st_mode&0o777==0o600
   current=r.Server.discover();m.save(folder/'journal.json',{'port':4096,'server':m.record_server(current),'original':r.STOCK_SHA256,'intended':r.STOCK_SHA256,'committed':True})
   fence=m.Fence(folder,[4096,4097]);fence.quiesce();client.mark=json.loads((folder/'fence.json').read_text())['mark']
   m.audit.database_snapshot(database,folder/'opencode.db');before=d.db_audit(folder/'opencode.db')
   class AcceptedLostResponse:
    def get_part(self,x):return client.get_part(x)
    def patch_part(self,x,data):
     client.patch_part(x,data)
     if sum(client.count.values())==3:
      def persisted():
       with d.ro(database) as db:
        db.row_factory=sqlite3.Row;return p.sha(p.wire(dict(db.execute('select * from part where id=?',(x['id'],)).fetchone())))
      outcome=t.run_once([sys.executable,'-c','import time; time.sleep(2)'],persisted,x['after_sha256'],deadline=.1)
      assert outcome['transport_timed_out'] and outcome['accepted']
   assert len(p.reconcile(AcceptedLostResponse(),new))==7
   assert len(p.reconcile(client,new))==7 and client.count=={x['id']:1 for x in new}
   d.verify_db(database,folder/'opencode.db',new,before)
   assert r.digest(source)==source_sha and (work/'artifact').read_bytes()==b'untouched'
   assert client.request('GET','/global/health',anonymous=True)[0]==401 and client.request('GET','/global/health')[0]==200
   print('PASS exact private schema-2 plan on real stock binary: seven native PATCH, seven append-only events, no duplicate after lost response',flush=True)
   print('PASS original event history, all unrelated rows/tables, parents, sessions, backup and artifact preserved; SQLite and auth 401/200 OK',flush=True)
  finally:
   if fence:fence.release()
   server.terminate();server.wait(timeout=30)
 print('SUMMARY: schema 2 verified; production unchanged; renewed owner approval required',flush=True)
if __name__=='__main__':main(*(Path(v).resolve() for v in sys.argv[1:]))
