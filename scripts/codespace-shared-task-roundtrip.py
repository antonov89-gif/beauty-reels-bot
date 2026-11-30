#!/usr/bin/env python3
"""Test public synthetic task handoff using an isolated OpenCode process, no user state."""
import decimal,hashlib,json,os,shutil,signal,subprocess,tempfile,urllib.request
from pathlib import Path
MODEL='nvidia/nemotron-3.5-super-vl:free';PROVIDER='kilo-anon-nvidia'
def emit(k,v):print(k+'='+str(v),flush=True)
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a):return None
try:
 root=Path('/workspaces/.arena-shared-memory');active=json.loads((root/'ACTIVE.json').read_text());rev=active['revision'];base=root/'snapshots'/rev;manifest=(base/'SNAPSHOT.json').read_bytes()
 if hashlib.sha256(manifest).hexdigest()!=active['snapshot_manifest_sha256']:raise ValueError('manifest')
 meta=json.loads(manifest);rel='shared_memory/tasks/frame-duration.json';raw=(base/rel).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=meta['files'][rel]:raise ValueError('task_hash')
 task=json.loads(raw)
 if task.get('id')!='verify-shorts-frame-duration-2026-11-30' or task.get('status')!='pending' or task.get('fps')!=24 or task.get('frames')!=120:raise ValueError('unexpected_task')
 emit('synced_unfinished_task_verified',True)
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 with opener.open('https://ai-gateway.kilo.ai/api/v1/models',timeout=30) as response:catalog=json.loads(response.read(8000000)).get('data',[])
 entry=next((e for e in catalog if isinstance(e,dict) and e.get('id')==MODEL),{});prices=entry.get('pricing',{})
 free=isinstance(prices,dict) and {'prompt','completion'}<=set(prices) and all(decimal.Decimal(str(v))==0 for v in prices.values())
 emit('live_zero_price_verified',free)
 if not free:raise ValueError('price')
 binary=shutil.which('opencode') or str(Path.home()/'.opencode/bin/opencode')
 if not os.path.isfile(binary):raise ValueError('binary')
 with tempfile.TemporaryDirectory(prefix='oc-shared-task-',dir='/tmp') as tmp:
  work=Path(tmp);(work/'task.json').write_bytes(raw)
  config={'autoupdate':False,'share':'disabled','enabled_providers':[PROVIDER],
   'provider':{PROVIDER:{'npm':'@ai-sdk/openai-compatible','name':'Anonymous free NVIDIA','options':{'baseURL':'https://ai-gateway.kilo.ai/api/v1'},'models':{MODEL:{'name':'Nemotron Super VL free','tool_call':True,'limit':{'context':131072,'output':4096}}}}},
   'permission':{'*':'deny','read':{'*':'deny','task.json':'allow',str(work/'task.json'):'allow',str(work/'task.json').lstrip('/'):'allow'},'edit':{'*':'deny','result.json':'allow',str(work/'result.json'):'allow',str(work/'result.json').lstrip('/'):'allow'},'external_directory':'deny'}}
  env={'HOME':tmp,'PATH':os.path.dirname(binary)+':/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','TERM':'dumb','XDG_CONFIG_HOME':tmp+'/.config','XDG_DATA_HOME':tmp+'/.local/share','XDG_CACHE_HOME':tmp+'/.cache','OPENCODE_CONFIG_CONTENT':json.dumps(config),'OPENCODE_DISABLE_AUTOUPDATE':'true','OPENCODE_DISABLE_LSP_DOWNLOAD':'true'}
  prompt='Read task.json using the read tool. Solve that task and write the specified JSON file using the write tool. Do not use shell or other tools.'
  p=subprocess.Popen([binary,'run','--format','json','-m',PROVIDER+'/'+MODEL,prompt],cwd=tmp,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:out,err=p.communicate(timeout=180)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGTERM);p.communicate(timeout=5);emit('opencode_timeout',True);raise ValueError('timeout')
  emit('opencode_exit',p.returncode)
  events=[]
  for line in out.decode(errors='replace').splitlines():
   try:
    x=json.loads(line)
    if isinstance(x,dict):events.append(x)
   except ValueError:pass
  parts=[e.get('part',{}) for e in events if e.get('type')=='tool_use' and isinstance(e.get('part'),dict)]
  for tool in ('read','write','edit','bash'):
   emit('tool_'+tool+'_completed',sum(1 for x in parts if x.get('tool')==tool and x.get('state',{}).get('status')=='completed'))
  target=work/'result.json';emit('result_created',target.is_file() and not target.is_symlink())
  if target.is_file() and not target.is_symlink() and target.stat().st_size<10000:
   result=json.loads(target.read_text());expected={'id':task['id'],'status':'completed','duration_seconds':5,'final_frame':119}
   emit('validated_exact_result',result==expected)
   if result==expected:emit('result_ready_for_safe_import',True)
except Exception as e:emit('roundtrip_error',type(e).__name__)
