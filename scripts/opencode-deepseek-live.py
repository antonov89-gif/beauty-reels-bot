#!/usr/bin/env python3
"""One synthetic High request via the existing OpenCode server and provider."""
import base64,decimal,http.client,json,os,re,shlex,tempfile,time,urllib.parse
from pathlib import Path
MODEL='deepseek-v4.1-flash-free'
def emit(k,v):print(k+'='+str(v),flush=True)
def get_password():
 p=Path.home()/'.config/opencode-server.env'
 if p.is_symlink() or not p.is_file() or p.stat().st_mode&0o077:raise ValueError('unsafe_env')
 vals=[shlex.split(line.partition('=')[2]) for line in p.read_text().splitlines() if line.startswith('OPENCODE_SERVER_PASSWORD=')]
 if len(vals)!=1 or len(vals[0])!=1:raise ValueError('auth')
 return vals[0][0]
pw=get_password()
def req(method,path,payload=None,timeout=30):
 c=http.client.HTTPConnection('127.0.0.1',4096,timeout=timeout);headers={'Authorization':'Basic '+base64.b64encode(('opencode:'+pw).encode()).decode()};data=None
 if payload is not None:headers['Content-Type']='application/json';data=json.dumps(payload).encode()
 c.request(method,path,body=data,headers=headers);r=c.getresponse();s=r.status;body=r.read(80000001);c.close()
 if len(body)>80000000:raise ValueError('oversize')
 try:obj=json.loads(body)
 except ValueError:obj=None
 return s,obj
def is_zero(value):
 if isinstance(value,dict):return all(is_zero(v) for v in value.values())
 try:return decimal.Decimal(str(value))==0
 except Exception:return False
try:
 with tempfile.TemporaryDirectory(prefix='arena-deepseek-test-',dir='/tmp') as d:
  query='?'+urllib.parse.urlencode({'directory':d});s,cfg=req('GET','/config'+query)
  if s!=200 or not isinstance(cfg,dict) or cfg.get('share')=='auto':raise ValueError('unsafe_config')
  provider=cfg.get('provider',{}).get('opencode',{}) if isinstance(cfg.get('provider'),dict) else {};options=provider.get('options',{}) if isinstance(provider,dict) else {}
  if isinstance(options,dict) and options.get('baseURL'):raise ValueError('custom_endpoint')
  s,reg=req('GET','/provider'+query);rows=reg.get('all',[]) if isinstance(reg,dict) else []
  source=next((x for x in rows if isinstance(x,dict) and x.get('id')=='opencode'),None) if isinstance(rows,list) else rows.get('opencode') if isinstance(rows,dict) else None
  m=source.get('models',{}).get(MODEL) if isinstance(source,dict) else None;cost=m.get('cost') if isinstance(m,dict) else None
  safe=s==200 and isinstance(reg,dict) and 'opencode' in reg.get('connected',[]) and isinstance(cost,dict) and {'input','output'}<=set(cost) and all(is_zero(v) for v in cost.values()) and 'high' in m.get('variants',{})
  emit('live_price_and_variant_verified',safe)
  if not safe:raise ValueError('model_not_free')
  s,session=req('POST','/session'+query,{'title':'Arena isolated DeepSeek synthetic benchmark','permission':[{'permission':'*','pattern':'*','action':'deny'}]});emit('session_create_status',s)
  sid=session.get('id','') if isinstance(session,dict) else '';emit('session_unshared',isinstance(session,dict) and not bool(session.get('share')))
  if s!=200 or not re.fullmatch(r'[A-Za-z0-9_-]+',sid) or (isinstance(session,dict) and session.get('share')):raise ValueError('session_refused')
  payload={'model':{'providerID':'opencode','modelID':MODEL},'variant':'high','agent':'build','parts':[{'type':'text','text':'Reply with the number only: 17 multiplied by 19. Do not use tools.'}]}
  start=time.monotonic();s,result=req('POST','/session/'+sid+'/message'+query,payload,timeout=180);emit('request_status',s);emit('elapsed_seconds',round(time.monotonic()-start,1))
  if isinstance(result,dict):
   info=result.get('info',{});parts=result.get('parts',[]);text='\n'.join(x.get('text','') for x in parts if isinstance(x,dict) and x.get('type')=='text' and isinstance(x.get('text'),str)) if isinstance(parts,list) else ''
   emit('assistant_role_confirmed',isinstance(info,dict) and info.get('role')=='assistant');emit('returned_provider_matches',isinstance(info,dict) and info.get('providerID')=='opencode');emit('returned_model_matches',isinstance(info,dict) and info.get('modelID')==MODEL)
   emit('returned_variant_high',isinstance(info,dict) and info.get('variant')=='high');emit('response_nonempty',bool(text.strip()));emit('answer_correct',bool(re.fullmatch(r'\s*323\s*[.!]?\s*',text)))
   emit('reported_cost_present',isinstance(info,dict) and isinstance(info.get('cost'),(int,float)));emit('reported_cost_zero',isinstance(info,dict) and type(info.get('cost')) in (int,float) and info.get('cost')==0)
   emit('tool_parts',sum(1 for x in parts if isinstance(x,dict) and x.get('type')=='tool') if isinstance(parts,list) else 0);emit('assistant_error_present',isinstance(info,dict) and bool(info.get('error')))
  emit('existing_configuration_modified',False)
except Exception as e:
 emit('live_test_error',type(e).__name__)
 if str(e) in {'unsafe_config','custom_endpoint','model_not_free','session_refused','oversize'}:emit('live_test_reason',str(e))
