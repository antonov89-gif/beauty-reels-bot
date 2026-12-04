"""Forensic comparison of already captured cold-start payloads, no live mutation."""
import base64,hashlib,http.client,importlib.util,json,os,shutil,subprocess,sys,time
from pathlib import Path
run=sys.argv[1];assert run.isdigit();os.umask(0o077)
home=Path.home();root=home/'.local/state/opencode-cold-validation/47229952449';inputs=home/'.local/state/opencode-cold-inputs/47229952449'
def load(name):
 s=importlib.util.spec_from_file_location(name,inputs/(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
r=load('opencode-codespace-rollout');e=load('e2e')
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def differences(a,b,path=''):
 if type(a)!=type(b):yield {'field':path,'expected':a,'actual':b,'kind':'type'};return
 if isinstance(a,dict):
  for key in sorted(a.keys()|b.keys()):
   p=path+'/'+str(key)
   if key not in a:yield {'field':p,'actual':b[key],'kind':'added'}
   elif key not in b:yield {'field':p,'expected':a[key],'kind':'removed'}
   else:yield from differences(a[key],b[key],p)
 elif isinstance(a,list):
  if a!=b and sorted(map(digest,a))==sorted(map(digest,b)):
   yield {'field':path,'kind':'list-reorder','entries':len(a),'contents_identical':True};return
  # Identity alignment is diagnostic only: raw payloads remain untouched.
  for key in ('id','name'):
   if a and b and all(isinstance(x,dict) and isinstance(x.get(key),str) for x in a+b) and len({x[key] for x in a})==len(a) and len({x[key] for x in b})==len(b):
    yield from differences({x[key]:x for x in a},{x[key]:x for x in b},path+'/by-'+key);return
  for i in range(max(len(a),len(b))):
   p=path+'/'+str(i)
   if i>=len(a):yield {'field':p,'actual':b[i],'kind':'added'}
   elif i>=len(b):yield {'field':p,'expected':a[i],'kind':'removed'}
   else:yield from differences(a[i],b[i],p)
 elif a!=b:yield {'field':path,'expected':a,'actual':b,'kind':'value'}
before=json.loads((root/'api-before.json').read_text());after=json.loads((root/'api-after.json').read_text())
full=[];metadata=[]
for context,row in before.items():
 for endpoint,value in row.items():
  actual=after.get(context,{}).get(endpoint)
  if value==actual:continue
  diff=list(differences(value,actual));full.append({'context':context,'endpoint':endpoint,'differences':diff})
  metadata.append({'context':context,'endpoint':endpoint,'expected_sha256':digest(value),'actual_sha256':digest(actual),'differences':diff if len(json.dumps(diff))<12000 else diff[:20],'total_differences':len(diff)})
p=root/'cold-state-field-diff.json';p.write_text(json.dumps(full));p.chmod(0o600)
old=json.loads((root/'journal.json').read_text());server=r.Server.discover();server.health()
envdiff=[{'key':k,'expected_sha256':digest(old['server']['env'].get(k)),'actual_sha256':digest(server.env.get(k))} for k in sorted(old['server']['env'].keys()|server.env.keys()) if old['server']['env'].get(k)!=server.env.get(k)]
launch=root/'cold-launch-after.json';launch.write_text(json.dumps({'cwd':str(server.cwd),'argv':server.argv,'env':server.env}));launch.chmod(0o600)
out={'status':'read-only-field-diagnostic','source_operation':'47229952449','differences':metadata,'env_differences':envdiff,
 'cwd_equal':str(server.cwd)==old['server']['cwd'],'argv_equal':server.argv==old['server']['argv'],
 'full_private_diff_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'full_private_diff':str(p),
 'health_401_200':True,'sessions':old['database']['session']['count'],'services':{},'sse':[e.sse(server,{'directory':'/home/codespace/youtube-factory'}),e.sse(server,{'directory':'/home/codespace/youtube-factory'})],
 'npm_original':{},'disk_free':shutil.disk_usage(home).free}
npm=Path('/usr/local/share/nvm/versions/node/v24.22.2/lib/node_modules/opencode-ai/bin/opencode.exe')
out['npm_original']={'sha256':r.digest(npm),'nlink':npm.stat().st_nlink}
for port,route in ((4097,'/'),(3001,'/api/ping'),(20128,'/api/health'),(7801,'/')):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=6)
 try:c.request('GET',route);res=c.getresponse();out['services'][port]={'status':res.status};res.read(65536)
 except Exception as error:out['services'][port]={'error':type(error).__name__}
 finally:c.close()
out['contexts']=[{'context':json.loads(k),'pty_empty':v.get('/pty')==[],'command_count':len(v.get('/command',[])),
 'skills':sorted(x['name'] for x in v.get('/skill',[])),'agents':sorted(x['name'] for x in v.get('/agent',[])),
 'mcp':{k:x.get('status') for k,x in v.get('/mcp',{}).items()}} for k,v in after.items()]
for name,path in (('container_log',home/'.local/state/opencode-startup/container.log'),('router_log',home/'.local/state/opencode-startup/omniroute.log'),('freellm_log',home/'.local/state/opencode-startup/freellmapi.log')):
 if path.is_file():
  with path.open('rb') as f:f.seek(max(0,path.stat().st_size-5000));out[name]=f.read().decode(errors='replace')
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700,exist_ok=True)
path=folder/'report.json';path.write_text(json.dumps(out));path.chmod(0o600)
print(json.dumps({'status':out['status'],'changed_endpoints':len(metadata),'report_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}))
