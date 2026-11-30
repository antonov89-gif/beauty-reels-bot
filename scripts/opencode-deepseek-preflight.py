#!/usr/bin/env python3
"""Metadata-only preflight for the existing OpenCode provider; no model calls."""
import base64,decimal,http.client,json,os,shlex,urllib.parse
from pathlib import Path
MODEL='deepseek-v4.1-flash-free';DIR='/workspaces/codespaces-blank'
def emit(k,v):print(k+'='+str(v),flush=True)
def password():
 p=Path.home()/'.config/opencode-server.env'
 if p.is_symlink() or not p.is_file() or p.stat().st_mode&0o077:raise ValueError('unsafe_env')
 vals=[]
 for line in p.read_text().splitlines():
  if line.startswith('OPENCODE_SERVER_PASSWORD='):vals.append(shlex.split(line.partition('=')[2]))
 if len(vals)!=1 or len(vals[0])!=1:raise ValueError('auth')
 return vals[0][0]
def req(path,pw):
 c=http.client.HTTPConnection('127.0.0.1',4096,timeout=20);c.request('GET',path,headers={'Authorization':'Basic '+base64.b64encode(('opencode:'+pw).encode()).decode()});r=c.getresponse();data=r.read(80000001);s=r.status;c.close()
 emit('response_size_bytes',len(data))
 if len(data)>80000000:raise ValueError('oversize')
 emit('response_http_status',s);emit('response_nonempty',bool(data))
 try:return s,json.loads(data)
 except ValueError:emit('response_json_valid',False);raise
try:
 pw=password();emit('password_loaded',True);query='?'+urllib.parse.urlencode({'directory':DIR});s,registry=req('/provider'+query,pw);emit('provider_status',s)
 rows=registry.get('all',[]) if isinstance(registry,dict) else [];found=next((x for x in rows if isinstance(x,dict) and x.get('id')=='opencode'),None) if isinstance(rows,list) else rows.get('opencode') if isinstance(rows,dict) else None
 emit('opencode_provider_found',isinstance(found,dict));emit('opencode_provider_connected',isinstance(registry,dict) and 'opencode' in registry.get('connected',[]))
 model=found.get('models',{}).get(MODEL) if isinstance(found,dict) and isinstance(found.get('models'),dict) else None;emit('exact_model_found',isinstance(model,dict))
 if isinstance(model,dict):
  cost=model.get('cost');emit('cost_is_object',isinstance(cost,dict))
  if isinstance(cost,dict):
   emit('input_output_price_present',{'input','output'}<=set(cost))
   def zero(x):
    if isinstance(x,dict):return all(zero(v) for v in x.values())
    try:return decimal.Decimal(str(x))==0
    except Exception:return False
   emit('all_cost_fields_zero',bool(cost) and all(zero(x) for x in cost.values()))
  limit=model.get('limit',{});emit('context_limit',limit.get('context','unknown') if isinstance(limit,dict) and isinstance(limit.get('context'),int) else 'unknown');emit('output_limit',limit.get('output','unknown') if isinstance(limit,dict) and isinstance(limit.get('output'),int) else 'unknown')
  variants=model.get('variants',{});emit('high_variant_listed',isinstance(variants,dict) and 'high' in variants);emit('tool_call_advertised',model.get('tool_call',model.get('toolCall',False)) is True)
 s,cfg=req('/config'+query,pw);emit('config_status',s)
 if isinstance(cfg,dict):
  provider=cfg.get('provider',{}).get('opencode',{}) if isinstance(cfg.get('provider'),dict) else {};opts=provider.get('options',{}) if isinstance(provider,dict) else {}
  base=opts.get('baseURL') if isinstance(opts,dict) else None
  emit('opencode_custom_base_present',bool(base));emit('opencode_custom_base_official',isinstance(base,str) and urllib.parse.urlparse(base).hostname=='opencode.ai')
  default=cfg.get('model','');emit('default_is_deepseek_free',default=='opencode/'+MODEL)
  emit('auto_share_enabled',cfg.get('share')=='auto');emit('configured_mcp_count',len(cfg.get('mcp',{})) if isinstance(cfg.get('mcp'),dict) else 0)
except Exception as e:
 emit('preflight_error',type(e).__name__)
 if str(e) in {'unsafe_env','auth','oversize'}:emit('preflight_reason',str(e))
