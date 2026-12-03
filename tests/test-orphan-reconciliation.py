"""New regressions only: actual stock 1.19.6 + private copied database, no inference."""
import base64,hashlib,http.client,importlib.util,json,os,shutil,socket,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def mod(name):
 s=importlib.util.spec_from_file_location(name,ROOT/'scripts'/f'{name}.py');m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
p=mod('opencode-orphan-plan');m=mod('opencode-bootstrap-maintenance');r=m.r
class Client:
 def __init__(self,password,directory,mark=None):self.password=password;self.directory=directory;self.mark=mark;self.count={}
 def request(self,method,path,data=None,anonymous=False):
  from urllib.parse import urlencode
  c=http.client.HTTPConnection('127.0.0.1',4096,timeout=20)
  try:
   if self.mark:
    s=socket.socket();s.settimeout(20);s.setsockopt(socket.SOL_SOCKET,socket.SO_MARK,self.mark);s.connect(('127.0.0.1',4096));c.sock=s
   h={'Content-Type':'application/json','Connection':'close'}
   if not anonymous:h['Authorization']='Basic '+base64.b64encode(('opencode:'+self.password).encode()).decode()
   c.request(method,path+'?'+urlencode({'directory':self.directory}),json.dumps(data) if data is not None else None,h)
   response=c.getresponse();raw=response.read();return response.status,json.loads(raw) if raw else None
  finally:c.close()
 def get_part(self,x):
  code,v=self.request('GET',f"/session/{x['session_id']}/message/{x['message_id']}");assert code==200
  return next(v for v in v['parts'] if v['id']==x['id'])
 def patch_part(self,x,data):
  code,_=self.request('PATCH',f"/session/{x['session_id']}/message/{x['message_id']}/part/{x['id']}",data);assert code==200
  self.count[x['id']]=self.count.get(x['id'],0)+1
def tables(database):
 with sqlite3.connect(database) as db:
  return {name:sorted(db.execute('select * from "'+name+'"').fetchall(),key=repr) for (name,) in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")}
def main(binary,source,planfile):
 assert os.geteuid()==0
 with tempfile.TemporaryDirectory(prefix='orphan-copy-') as tmp:
  home=Path(tmp);work=home/'work';work.mkdir();cfg=home/'.config/opencode';cfg.mkdir(parents=True)
  for name in ('.local/state','.local/share','.cache'):
   private=home/name;private.mkdir(parents=True,exist_ok=True);private.chmod(0o700)
  database=home/'.local/share/opencode/opencode.db';database.parent.mkdir(parents=True);shutil.copy2(source,database)
  source_sha=r.digest(source);canary=work/'preserved-artifact';canary.write_bytes(os.urandom(10000));artifact_sha=r.digest(canary)
  password='isolated-forensic-no-provider-key'
  env={'HOME':str(home),'PATH':os.environ['PATH'],'OPENCODE_SERVER_PASSWORD':password,'OPENCODE_DISABLE_AUTOUPDATE':'1',
       'OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_DEFAULT_PLUGINS':'1','OPENCODE_DISABLE_EXTERNAL_SKILLS':'1',
       'OPENCODE_CONFIG_CONTENT':json.dumps({'permission':'deny','mcp':{},'plugin':[]})}
  for category,tail in [('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')]:env['XDG_'+category+'_HOME']=str(home/tail)
  client=Client(password,str(work));fence=None
  with (home/'server.log').open('ab') as log:
   server=subprocess.Popen([str(binary),'serve','--hostname','127.0.0.1','--port','4096'],cwd=work,env=env,stdout=log,stderr=log)
  try:
   deadline=time.monotonic()+60
   while True:
    try:
     if client.request('GET','/global/health')[0]==200:break
    except OSError:pass
    if time.monotonic()>deadline:raise AssertionError('Fixture startup failed')
    time.sleep(.2)
   with sqlite3.connect(database) as db:
    db.row_factory=sqlite3.Row
    rows=[dict(v) for v in db.execute("select * from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running') order by id")]
   assert len(rows)==7
   plan=json.loads(planfile.read_text());p.validate(plan)
   assert {p.sha(p.wire(row)) for row in rows}=={x['before_sha256'] for x in plan}
   for x in plan:assert p.sha(client.get_part(x))==x['before_sha256']
   before=tables(database)
   # Native cancel has no historical runner to finalize: prove no state changes.
   for session in sorted(set(x['session_id'] for x in plan)):
    assert client.request('POST',f'/session/{session}/abort')[0]==200
   assert tables(database)==before
   print('PASS native abort leaves seven historical orphan records unchanged',flush=True)
   class Stale:
    writes=0
    def get_part(self,x):
     v=client.get_part(x);v['state']['input']['forensic_race']=True;return v
    def patch_part(self,*args):self.writes+=1
   stale=Stale()
   try:p.reconcile(stale,plan);raise AssertionError('Stale preimage accepted')
   except ValueError:pass
   assert stale.writes==0 and tables(database)==before
   print('PASS all-seven preimage check refuses changed work without writes',flush=True)
   folder=home/'.local/state/opencode-rollout/100';folder.mkdir(parents=True,mode=0o700)
   current=r.Server.discover();m.save(folder/'journal.json',{'port':4096,'server':m.record_server(current),'original':r.STOCK_SHA256,'intended':r.STOCK_SHA256,'committed':True})
   try:fence=m.Fence(folder,[4096,4097])
   except Exception:
    # This helper has seen only fixture network configuration, never tool input
    # or copied database content. Expose its bounded infrastructure error only.
    print('ISOLATED FENCE DIAGNOSTIC:',(folder/'fence.log').read_text()[-3500:],flush=True)
    d=Path(current.env['HOME'])/'.local/state';s=d.lstat()
    print('FIXTURE DIRECTORY:',str(d),s.st_uid,oct(s.st_mode),'controller uid',os.getuid(),flush=True)
    raise
   fence.quiesce();client.mark=json.loads((folder/'fence.json').read_text())['mark']
   assert client.request('GET','/global/health',anonymous=True)[0]==401
   assert client.request('GET','/global/health')[0]==200
   class LostResponse:
    def get_part(self,x):return client.get_part(x)
    def patch_part(self,x,data):
     client.patch_part(x,data)
     if sum(client.count.values())==3:raise TimeoutError('Injected lost response after acceptance')
   try:p.reconcile(LostResponse(),plan);raise AssertionError('Expected lost response')
   except TimeoutError:pass
   assert sum(client.count.values())==3
   assert len(p.reconcile(client,plan))==7 and len(p.reconcile(client,plan))==7
   assert client.count=={x['id']:1 for x in plan}
   after=tables(database)
   assert set(before)==set(after)
   allowed={'part','event','event_sequence'}
   assert all(before[name]==after[name] for name in before if name not in allowed),[name for name in before if before[name]!=after[name] and name not in allowed]
   oldevents={row[0]:row for row in before['event']};newevents={row[0]:row for row in after['event']}
   assert all(newevents.get(key)==value for key,value in oldevents.items())
   appended=[value for key,value in newevents.items() if key not in oldevents]
   assert len(appended)==7
   expected={x['id']:x for x in plan};seen=set()
   for event in appended:
    assert event[3].startswith('message.part.updated')
    data=json.loads(event[4]);part=data['part'];seen.add(part['id'])
    assert p.sha(part)==expected[part['id']]['after_sha256']
    assert data['sessionID']==event[1]==expected[part['id']]['session_id']
   assert seen==set(expected)
   seqold={row[0]:row for row in before['event_sequence']};seqnew={row[0]:row for row in after['event_sequence']}
   sessions={x['session_id'] for x in plan}
   assert set(seqold)<=set(seqnew) and set(seqnew)-set(seqold)<=sessions
   for sid,row in seqnew.items():
    if sid not in sessions:assert row==seqold[sid];continue
    prior=seqold.get(sid,(sid,0,None))
    assert row[1]==prior[1]+sum(x['session_id']==sid for x in plan) and row[2:]==prior[2:]
   old={row[0]:row for row in before['part']};new={row[0]:row for row in after['part']}
   changed={key for key in old if old[key]!=new[key]}
   assert set(old)==set(new) and changed=={x['id'] for x in plan}
   for x in plan:
    v=client.get_part(x);assert v['state']['status']=='error'
    assert v['state']['metadata']['orphan_recovery']['original_state']==x['before']['state']
   assert r.digest(source)==source_sha and r.digest(canary)==artifact_sha
   with sqlite3.connect(database) as db:assert db.execute('pragma quick_check').fetchall()==[('ok',)]
   print('PASS exact seven native PATCH updates; lost accepted response resumes without duplicate writes',flush=True)
   print('PASS seven append-only native part-update events; original events retained and per-session sequences exact',flush=True)
   print('PASS every unrelated database row/table, parent messages, source backup and artifact unchanged; original states preserved; SQLite OK',flush=True)
  finally:
   if fence:fence.release()
   server.terminate();server.wait(timeout=30)
 print('SUMMARY: isolated copied-database recovery passed; no production writes or model/tool execution',flush=True)
if __name__=='__main__':main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
