#!/usr/bin/env python3
"""Read only /usage via official CLI with enforced no-credit settings and no API env."""
import json,os,shutil,signal,subprocess,tempfile
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
exe=shutil.which('agy');home=Path.home()
if not exe:emit('agy_present',False);raise SystemExit(0)
# Refuse non-personal Google Cloud configuration or explicit direct API model provider.
for p in (home/'.gemini/antigravity-cli/settings.json',home/'.gemini/config/config.json'):
 if p.is_symlink():emit('preflight_refused_symlink',True);raise SystemExit(0)
 if p.exists():
  try:cfg=json.loads(p.read_bytes())
  except (OSError,ValueError):emit('preflight_refused_invalid_config',True);raise SystemExit(0)
  def non_personal(x):
   if isinstance(x,dict):
    for k,v in x.items():
     if k=='gcp' and v not in (None,{},''):return True
     if k in ('modelProvider','selectedAuthType','authType') and isinstance(v,str) and any(y in v.lower() for y in ('gemini-api','api-key','vertex','enterprise','google-cloud','cloud-project')):return True
     if k=='modelProvider' and isinstance(v,str) and v not in ('','antigravity'):return True
     if non_personal(v):return True
   elif isinstance(x,list):return any(non_personal(y) for y in x)
   return False
  if non_personal(cfg):emit('preflight_refused_non_personal_config',True);raise SystemExit(0)
settings={'useG1Credits':False,'disableSlashCommands':False,'modelProvider':'','toolPermission':'strict','agentMode':'plan'}
env={k:os.environ[k] for k in ('HOME','PATH','LANG','TERM','USER','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME') if k in os.environ};env['CI']='true';env['TERM']='dumb'
with tempfile.TemporaryDirectory(prefix='agy-usage-check-') as d:
 cmd=[exe,'--settings',json.dumps(settings),'-p','/usage','--output-format','json','--print-timeout','45s']
 p=subprocess.Popen(cmd,cwd=d,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
 try:out,err=p.communicate(timeout=60);emit('usage_exit',p.returncode)
 except subprocess.TimeoutExpired:
  os.killpg(p.pid,signal.SIGTERM)
  try:out,err=p.communicate(timeout=3)
  except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate()
  emit('usage_timeout',True)
 text=(out+err).decode(errors='replace').lower()
 for key,markers in {'auth_required':('authentication required','not authenticated','sign in','login required','not signed in'),'quota_information':('quota','remaining','resets'),'api_key_mode':('api key authentication','using api key','gemini_api_key'),'config_error':('invalid settings','invalid configuration','unknown option'),'network_error':('network error','network unavailable','connection refused','enotfound'),'credits_mentioned':('credit',)}.items():emit('usage_'+key,any(x in text for x in markers))
 try:
  obj=json.loads(out);emit('usage_json_envelope',isinstance(obj,dict));status=obj.get('status','') if isinstance(obj,dict) else ''
  emit('usage_json_success',status=='SUCCESS');emit('usage_json_error',status in ('ERROR','FAILED'))
 except ValueError:emit('usage_json_envelope',False)
 emit('model_prompt_intended',False);emit('explicit_g1_credit_off',True);emit('api_credentials_in_child_env',False)
