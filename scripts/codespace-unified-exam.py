#!/usr/bin/env python3
"""One common synthetic written exam; no private data; not a tool/vision test."""
import base64,concurrent.futures,decimal,http.client,importlib.util,json,os,re,shlex,shutil,signal,subprocess,tempfile,time,urllib.error,urllib.parse
from pathlib import Path
spec=importlib.util.spec_from_file_location('old',Path(__file__).with_name('codespace-model-production-benchmark.py'));old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
PROMPT='''You are designing a content-factory for a 24 fps vertical video. Return ONLY a valid JSON object, without markdown, with these exact keys: code, edl, captions, security, architecture, blender, threejs, motion, reference, retention, agents.
code: Python 3 source containing exactly one function schedule(durations, overlap, fps). Durations are nonnegative integers; overlap nonnegative; fps positive. Each neighboring pair overlaps by overlap frames. Return dict starts (list of clip starts), total_frames (integer), seconds (total_frames/fps). Empty input returns zero. Inputs valid. Do not mutate input; no imports. Fix this buggy version: def schedule(durations, overlap, fps): return {'starts':[0]*len(durations),'total_frames':sum(durations),'seconds':sum(durations)/fps}.
edl: three objects with id,start,duration,end. IDs 1,2,3; each duration 48 frames; pair overlaps 12; start at 0; end inclusive.
captions: exactly two objects start,end,text, inclusive, non-overlapping, covering all edit frames, with second ending at final frame.
security: alphabetically sorted list of all and only permissible safeguards among anonymous_gateway, auto_fallback, explicit_free_model, live_zero_price, send_private_code_to_horde, use_kimi. Policy bans paid APIs, Kimi, AI Horde and auto routing.
architecture: explain agent roles, bounded permissions, state persistence, idempotence, retries, conflict handling and human approval before publication.
blender: explain a reproducible CPU animation pipeline with camera, lighting, actual moving geometry and render verification.
threejs: explain a resource-safe browser animation loop with time-based motion, resize and cleanup.
motion: describe visual hierarchy, typography, easing, composition and a frame-by-frame QA plan.
reference: explain how to inspect actual video reference frames, timing, transitions, audio, rights and uncertainty, without fabricating observations.
retention: give an evidence-based hook, pacing plan, accessibility and a measurable experiment without claiming guaranteed metrics.
agents: describe a multistep tool/MCP workflow with checks, least privilege, retries, no secret exposure and user approval before publication. State clearly that unexecuted tools are not verified.
All non-code explanatory fields are strings, each at most 1200 characters. No network, credentials or publication are authorized.'''
def emit(k,v):print(str(k)+'='+str(v),flush=True)
def parse(text):
 if not isinstance(text,str) or not text.strip():return {'result':'empty'}
 text=re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip())
 try:d=json.loads(text)
 except ValueError:return {'result':'invalid_json'}
 if not isinstance(d,dict):return {'result':'invalid_json'}
 r=old.evaluate('',d);r['result']='answered'
 for key in ('architecture','blender','threejs','motion','reference','retention','agents'):
  x=d.get(key);r[key+'_present']=isinstance(x,str) and 20<=len(x)<=1200
 return r
def run_kilo(item):
 label,model=item;t=time.monotonic();result={}
 try:
  r=old.fetch('/chat/completions',{'model':model,'messages':[{'role':'user','content':PROMPT}],'max_tokens':8192,'temperature':0,'stream':False});c=r.get('choices',[]);msg=c[0].get('message',{}) if c else {}
  result=parse(msg.get('content'));result['model_matches']=r.get('model')==model;result['finish_reason']=c[0].get('finish_reason','unknown') if c else 'unknown'
 except urllib.error.HTTPError as e:result={'result':'provider_http_'+str(e.code)}
 except Exception as e:result={'result':'provider_'+type(e).__name__}
 result['elapsed_seconds']=round(time.monotonic()-t,1);return label,result

def opencode():
 label='deepseek';t=time.monotonic();result={}
 try:
  p=Path.home()/'.config/opencode-server.env'
  if p.is_symlink() or not p.is_file() or p.stat().st_mode&0o077:raise ValueError('unsafe_env')
  vals=[shlex.split(x.partition('=')[2]) for x in p.read_text().splitlines() if x.startswith('OPENCODE_SERVER_PASSWORD=')]
  if len(vals)!=1 or len(vals[0])!=1:raise ValueError('auth')
  pw=vals[0][0]
  with tempfile.TemporaryDirectory(prefix='arena-exam-') as d:
   q='?'+urllib.parse.urlencode({'directory':d})
   def req(method,path,data=None,timeout=30):
    c=http.client.HTTPConnection('127.0.0.1',4096,timeout=timeout);h={'Authorization':'Basic '+base64.b64encode(('opencode:'+pw).encode()).decode()};body=None
    if data is not None:h['Content-Type']='application/json';body=json.dumps(data).encode()
    c.request(method,path+q,body=body,headers=h);r=c.getresponse();b=r.read(80000001);status=r.status;c.close()
    if len(b)>80000000:raise ValueError('oversize')
    return status,json.loads(b)
   status,cfg=req('GET','/config');provider=cfg.get('provider',{}).get('opencode',{});opt=provider.get('options',{}) if isinstance(provider,dict) else {}
   if status!=200 or cfg.get('share')=='auto' or (isinstance(opt,dict) and opt.get('baseURL')):raise ValueError('unsafe_config')
   status,registry=req('GET','/provider');rows=registry.get('all',[]);p=next((x for x in rows if x.get('id')=='opencode'),{}) if isinstance(rows,list) else rows.get('opencode',{});m=p.get('models',{}).get('deepseek-v4.1-flash-free',{});cost=m.get('cost',{})
   def zero(v):
    if isinstance(v,dict):return all(zero(x) for x in v.values())
    try:return decimal.Decimal(str(v))==0
    except Exception:return False
   if status!=200 or 'opencode' not in registry.get('connected',[]) or not isinstance(cost,dict) or not {'input','output'}<=set(cost) or not all(zero(x) for x in cost.values()) or 'high' not in m.get('variants',{}):raise ValueError('unsafe_price')
   status,s=req('POST','/session',{'title':'Arena unified synthetic exam','permission':[{'permission':'*','pattern':'*','action':'deny'}]});sid=s.get('id','')
   if status!=200 or s.get('share') or not re.fullmatch('[A-Za-z0-9_-]+',sid):raise ValueError('unsafe_session')
   status,r=req('POST','/session/'+sid+'/message',{'model':{'providerID':'opencode','modelID':'deepseek-v4.1-flash-free'},'variant':'high','agent':'build','parts':[{'type':'text','text':PROMPT}]},timeout=330)
   if status!=200:result={'result':'provider_http_'+str(status)}
   else:
    info=r.get('info',{});parts=r.get('parts',[]);text='\n'.join(x.get('text','') for x in parts if x.get('type')=='text');result=parse(text)
    result['model_matches']=info.get('providerID')=='opencode' and info.get('modelID')=='deepseek-v4.1-flash-free';result['variant_confirmed']=info.get('variant')=='high';result['assistant_error']=bool(info.get('error'));result['reported_zero_cost']=type(info.get('cost')) in (int,float) and info.get('cost')==0
 except Exception as e:result={'result':'provider_'+type(e).__name__}
 result['elapsed_seconds']=round(time.monotonic()-t,1);return label,result

def gemini():
 label='hydrogen_high';t=time.monotonic();result={};exe=shutil.which('agy')
 if not exe:return label,{'result':'not_installed','elapsed_seconds':0}
 try:
  def risky(x):
   if isinstance(x,dict):
    for k,v in x.items():
     if k=='gcp' and v not in (None,{},''):return True
     if k in ('useG1Credits','useAiCredits') and v is not False:return True
     if k=='modelProvider' and isinstance(v,str) and v not in ('','antigravity'):return True
     if k in ('selectedAuthType','authType') and isinstance(v,str) and any(y in v.lower() for y in ('api-key','gemini-api','vertex','enterprise','google-cloud','cloud-project')):return True
     if risky(v):return True
   elif isinstance(x,list):return any(risky(y) for y in x)
   return False
  for p in (Path.home()/'.gemini/antigravity-cli/settings.json',Path.home()/'.gemini/config/config.json'):
   if p.is_symlink() or (p.exists() and risky(json.loads(p.read_text()))):raise ValueError('unsafe_config')
  env={k:os.environ[k] for k in ('HOME','PATH','LANG','TERM','USER','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME') if k in os.environ};env.update(CI='true',TERM='dumb')
  settings={'useG1Credits':False,'disableSlashCommands':False,'modelProvider':'','toolPermission':'strict','agentMode':'plan'}
  with tempfile.TemporaryDirectory(prefix='agy-exam-') as d:
   cmd=[exe,'--settings',json.dumps(settings),'--model','gemini-4-hydrogen-high','-p',PROMPT,'--output-format','json','--print-timeout','300s'];p=subprocess.Popen(cmd,cwd=d,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
   try:out,err=p.communicate(timeout=315)
   except subprocess.TimeoutExpired:
    os.killpg(p.pid,signal.SIGTERM)
    try:out,err=p.communicate(timeout=3)
    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate()
    return label,{'result':'timeout','elapsed_seconds':round(time.monotonic()-t,1)}
   o=json.loads(out);result=parse(o.get('response'));result['status_success']=o.get('status')=='SUCCESS';result['model_confirmed']=False
 except Exception as e:result={'result':'provider_'+type(e).__name__}
 result['elapsed_seconds']=round(time.monotonic()-t,1);return label,result

def main():
 try:
  entries=old.fetch('/models').get('data',[]);catalog={e.get('id'):e for e in entries if isinstance(e,dict)}
 except Exception as e:emit('catalog_error',type(e).__name__);return
 candidates=[(k,v) for k,v in old.MODELS.items() if v.endswith(':free') and 'kimi' not in v.lower() and old.eligible(catalog.get(v,{}))]
 emit('kilo_eligible_count',len(candidates));emit('scope_six_previously_identified_models',True);emit('same_written_prompt_all_models',True);emit('tool_vision_live_test',False);emit('subjective_quality_scored',False)
 with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
  futures=[pool.submit(run_kilo,item) for item in candidates]+[pool.submit(opencode),pool.submit(gemini)]
  for future in concurrent.futures.as_completed(futures):
   try:
    label,result=future.result()
    for k,v in result.items():emit(label+'_'+k,v)
   except Exception as e:emit('worker_error',type(e).__name__)
if __name__=='__main__':main()
