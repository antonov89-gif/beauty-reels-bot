"""Read existing catalog snapshots/cache and current public API metadata only.
Never refreshes catalogs, changes model config, starts services or invokes LLMs.
"""
import hashlib,http.client,importlib.util,json,os,re,stat,sys,time
from pathlib import Path
run=sys.argv[1];assert run.isdigit();os.umask(0o077);home=Path.home()
inputs=home/'.local/state/opencode-cold-inputs/47229952449';root=home/'.local/state/opencode-cold-validation/47229952449'
spec=importlib.util.spec_from_file_location('rollout',inputs/'opencode-codespace-rollout.py');r=importlib.util.module_from_spec(spec);sys.modules[spec.name]=r;spec.loader.exec_module(r)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def fingerprint(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def filemeta(p):
 s=p.lstat();return {'path':str(p),'sha256':sha(p),'bytes':s.st_size,'mtime_ns':s.st_mtime_ns,'uid':s.st_uid,'nlink':s.st_nlink,'mode':oct(s.st_mode&0o777)}
from types import SimpleNamespace
live_healthy=False;live_error=None
try:
 server=r.Server.discover();server.health();live_healthy=True
except Exception as error:
 live_error={'class':type(error).__name__,'detail':str(error)}
 saved=json.loads((root/'journal.json').read_text())['server']
 server=SimpleNamespace(env=saved['env'])
before=json.loads((root/'api-before.json').read_text());after=json.loads((root/'api-after.json').read_text());context=json.dumps(['/home/codespace/youtube-factory',None])
before_provider=before[context]['/provider'];after_provider=after[context]['/provider']
old_snapshot=home/'.local/state/opencode-rollout/47222285305/catalog-snapshot.json'
install_manifest=json.loads((old_snapshot.parent/'catalog-manifest.json').read_text())
source=server.env.get('OPENCODE_MODELS_URL') or 'https://models.opencode.ai'
cache_root=Path(server.env.get('XDG_CACHE_HOME') or home/'.cache')/'opencode'
cache=cache_root/('models.json' if source=='https://models.opencode.ai' else 'models-'+hashlib.sha1(source.encode()).hexdigest()+'.json')
old=json.loads(old_snapshot.read_text());new=json.loads(cache.read_text())
models=[('mistral','zai-glm-5-4'),('superbot-gg','superbot-fast'),('vercel','openai/gpt-4.1-mini-fast'),('vercel','openai/gpt-5-fast'),('vercel','openai/gpt-5-mini-fast')]
out={'mode':'read-only-catalog-origin','source_url':source,'old_snapshot':filemeta(old_snapshot),'current_cache':filemeta(cache),
 'install_catalog_manifest':install_manifest,'current_model_environment':{k:server.env.get(k) for k in ('OPENCODE_DISABLE_MODELS_FETCH','OPENCODE_MODELS_PATH','OPENCODE_MODELS_URL')},
 'connected_provider_ids_before':sorted(before_provider['connected']),'connected_provider_ids_after':sorted(after_provider['connected']),
 'default_models_unchanged':before_provider['default']==after_provider['default'],'models':[],'cache_modified_after_boot':cache.stat().st_mtime_ns/1e9>r.boot_epoch_seconds(),
 'http_401_200':live_healthy,'live_error':live_error,'environment_source':'live-process' if live_healthy else 'private-pre-stop-journal','services':{},'gateway_units':[],'cli_files':{}}
for provider,model in models:
 row={'provider':provider,'model':model,'connected':provider in after_provider['connected']}
 for key,raw,api in (('before',old,before_provider),('after',new,after_provider)):
  raw_model=raw.get(provider,{}).get('models',{}).get(model)
  api_provider=next((p for p in api['all'] if p['id']==provider),{});api_model=api_provider.get('models',{}).get(model)
  row[key]={'raw_catalog_model':raw_model,'public_api_model':api_model,'raw_sha256':fingerprint(raw_model),'api_sha256':fingerprint(api_model)}
 out['models'].append(row)
# Authenticated catalog GET uses only an already-configured local key, no guessing.
config=server.get('/config',{'directory':'/home/codespace/youtube-factory'})[1] if live_healthy else {}
for name,provider in config.get('provider',{}).items():
 options=provider.get('options',{});url=options.get('baseURL','');key=options.get('apiKey')
 if not isinstance(url,str) or not re.fullmatch(r'http://(?:127\.0\.0\.1|localhost):3001/v1/?',url):continue
 if not isinstance(key,str) or not key or key.startswith('{'):continue
 c=http.client.HTTPConnection('127.0.0.1',3001,timeout=10)
 try:
  c.request('GET','/v1/models',headers={'Authorization':'Bearer '+key,'Connection':'close'});res=c.getresponse();payload=res.read(1024*1024)
  out['services']['freellmapi_authenticated_models']={'status':res.status,'configured_provider':name}
  if res.status==200:out['services']['freellmapi_authenticated_models']['model_count']=len(json.loads(payload).get('data',[]))
 except Exception as error:out['services']['freellmapi_authenticated_models']={'error':type(error).__name__}
 finally:c.close()
 break
out['opencode_version']=server.get('/global/health')[1].get('version') if live_healthy else None
# Collect only selected non-secret systemd fields; never execute an old unit.
for p in sorted((home/'.config/systemd/user').glob('*gateway*.service')):
 if p.is_symlink() or not p.is_file():continue
 lines=p.read_text().splitlines();fields={}
 for line in lines:
  if any(line.startswith(k+'=') for k in ('ExecStart','WorkingDirectory','EnvironmentFile','Restart')):
   k,v=line.split('=',1)
   if k!='ExecStart' or re.fullmatch(r'[^\s]+/node [^\s]+/opencode-browser-gateway\.js',v):fields[k]=v
   else:fields[k+'_sha256']=fingerprint(v)
 out['gateway_units'].append({'file':filemeta(p),'fields':fields})
for name in ('rtk','graphify','agy','bun','specify','ffmpeg','node'):
 found=[]
 for directory in (home/'.local/bin',home/'.cargo/bin',home/'.bun/bin',home/'nvm/current/bin',Path('/usr/local/bin'),Path('/usr/bin')):
  p=directory/name
  if p.exists() and p.is_file():found.append({'path':str(p),'executable':os.access(p,os.X_OK),'resolved_path':str(p.resolve())})
 out['cli_files'][name]=found
out['startup_files']={}
for p in (home/'.local/bin/opencode-guardian.sh',Path('/workspaces/.opencode-recovery/start-opencode.sh'),Path('/usr/local/share/ssh-init.sh')):
 if p.is_file():out['startup_files'][str(p)]=filemeta(p)
out['runtime_logs']={}
for p in (home/'.local/state/opencode-startup/container.log',home/'.opencode-serve.log'):
 if p.is_file():
  with p.open('rb') as f:f.seek(max(0,p.stat().st_size-24000));out['runtime_logs'][str(p)]=f.read().decode(errors='replace')
out['maintenance_journals']=[]
for p in sorted((home/'.local/state/opencode-rollout').glob('[0-9]*/journal.json')):
 j=json.loads(p.read_text());row={'operation':p.parent.name,'committed':j.get('committed'),'original':j.get('original'),'intended':j.get('intended')}
 for name in ('result.json','keeper-closed.json'):
  q=p.with_name(name)
  if q.is_file():
   value=json.loads(q.read_text());row[name]={k:value.get(k) for k in ('status','sha256','authenticated_health')}
 out['maintenance_journals'].append(row)
out['listeners']={}
for port in (4096,4097,3001,20128):
 proc=__import__('subprocess').run(['ss','-Hltnp','sport = :'+str(port)],capture_output=True,text=True,timeout=5)
 out['listeners'][str(port)]={'present':bool(proc.stdout.strip()),'pids':re.findall(r'pid=(\d+)',proc.stdout)}
for port,route in ((3001,'/api/ping'),(20128,'/api/health')):
 c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
 try:c.request('GET',route);res=c.getresponse();out['services'][str(port)]={'status':res.status};res.read(65536)
 except Exception as error:out['services'][str(port)]={'error':type(error).__name__}
 finally:c.close()
out['disk_free']=__import__('shutil').disk_usage(home).free
out['paid_inference_calls']=0;out['catalog_written_by_diagnostic']=False
folder=home/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700,exist_ok=True);p=folder/'report.json';p.write_text(json.dumps(out));p.chmod(0o600)
print(json.dumps({'status':'catalog-origin-collected','source_sha256':out['current_cache']['sha256'],'report_sha256':sha(p),'paid_inference_calls':0}))
