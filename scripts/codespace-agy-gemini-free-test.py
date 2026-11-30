#!/usr/bin/env python3
"""Two bounded personal-CLI requests with explicit credit-off and no API-key env."""
import json,os,re,shutil,signal,subprocess,tempfile,time
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
exe=shutil.which('agy');home=Path.home()
if not exe:emit('agy_present',False);raise SystemExit(0)
# Fail closed if non-personal Google Cloud/API selection or credit use is explicit.
for p in (home/'.gemini/antigravity-cli/settings.json',home/'.gemini/config/config.json'):
 if p.is_symlink():emit('preflight_refused_symlink',True);raise SystemExit(0)
 if p.exists():
  try:cfg=json.loads(p.read_bytes())
  except (OSError,ValueError):emit('preflight_refused_invalid_config',True);raise SystemExit(0)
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
  if risky(cfg):emit('preflight_refused_config',True);raise SystemExit(0)
settings={'useG1Credits':False,'disableSlashCommands':False,'modelProvider':'','toolPermission':'strict','agentMode':'plan'}
env={k:os.environ[k] for k in ('HOME','PATH','LANG','TERM','USER','XDG_RUNTIME_DIR','DBUS_SESSION_BUS_ADDRESS','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME') if k in os.environ};env['CI']='true';env['TERM']='dumb'
emit('no_credit_override_set',True);emit('api_credentials_in_child_env',False);emit('synthetic_prompt_only',True)
with tempfile.TemporaryDirectory(prefix='agy-gemini-free-test-') as d:
 for label,model in [('hydrogen_xhigh','gemini-4-hydrogen-xhigh'),('hydrogen_high','gemini-4-hydrogen-high')]:
  cmd=[exe,'--settings',json.dumps(settings),'--model',model,'-p','What is 17 multiplied by 19? Reply with the number only. Do not use tools.','--output-format','json','--print-timeout','65s']
  start=time.monotonic();p=subprocess.Popen(cmd,cwd=d,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:out,err=p.communicate(timeout=75);emit(label+'_exit',p.returncode)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGTERM)
   try:out,err=p.communicate(timeout=3)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate()
   emit(label+'_timeout',True)
  emit(label+'_elapsed_seconds',round(time.monotonic()-start,1))
  text=(out+err).decode(errors='replace').lower()
  for k,markers in {'auth_required':('authentication required','not authenticated','sign in','login required','not signed in'),'quota_exhausted':('usage limit reached','quota exhausted','quota exceeded','resource_exhausted','rate limit'),'api_key_mode':('api key authentication','using api key','gemini_api_key'),'config_error':('invalid settings','invalid configuration','unknown option'),'network_error':('network error','network unavailable','connection refused','enotfound')}.items():emit(label+'_'+k,any(x in text for x in markers))
  try:
   obj=json.loads(out);emit(label+'_json_envelope',isinstance(obj,dict))
   if isinstance(obj,dict):
    emit(label+'_status_success',obj.get('status')=='SUCCESS');answer=obj.get('response');emit(label+'_correct_answer',isinstance(answer,str) and bool(re.fullmatch(r'\s*323\s*[.!]?\s*',answer)))
    values=[obj.get('model'),obj.get('model_id'),obj.get('modelId')];known=[x for x in values if isinstance(x,str) and x];emit(label+'_returned_model_present',bool(known));emit(label+'_returned_model_matches',model in known)
    u=obj.get('usage');emit(label+'_usage_present',isinstance(u,dict))
  except ValueError:emit(label+'_json_envelope',False)
