#!/usr/bin/env python3
"""Read only named billing/auth configuration fields; do not output secrets."""
import json,os,shutil,signal,subprocess,tempfile
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
h=Path.home()
def read_known(label,p):
 emit(label+'_exists',p.is_file() and not p.is_symlink())
 try:
  if p.is_symlink() or not p.is_file() or p.stat().st_uid!=os.getuid() or p.stat().st_size>1000000:return None
  obj=json.loads(p.read_bytes());return obj if isinstance(obj,dict) else None
 except (ValueError,OSError):return None
cli=read_known('cli_settings',h/'.gemini/antigravity-cli/settings.json')
app=read_known('shared_settings',h/'.gemini/config/config.json')
def inspect(obj,target,label):
 found=[]
 def walk(x):
  if isinstance(x,dict):
   for k,v in x.items():
    if k==target:found.append(v)
    if isinstance(v,(dict,list)):walk(v)
  elif isinstance(x,list):
   for y in x:walk(y)
 if obj is not None:walk(obj)
 emit(label+'_field_count',len(found));emit(label+'_explicit_false',bool(found) and all(type(x) is bool and x is False for x in found));emit(label+'_explicit_true',any(x is True for x in found));emit(label+'_invalid_value',any(type(x) is not bool for x in found))
inspect(cli,'useG1Credits','cli_g1_credits')
inspect(app,'useAiCredits','shared_ai_credits')
for key in ('GEMINI_API_KEY','GOOGLE_API_KEY','GOOGLE_APPLICATION_CREDENTIALS','GOOGLE_CLOUD_PROJECT','GCLOUD_PROJECT','GOOGLE_GENAI_USE_VERTEXAI'):
 emit('env_'+key.lower()+'_present',bool(os.environ.get(key)))
exe=shutil.which('agy')
if exe:
 with tempfile.TemporaryDirectory(prefix='agy-config-help-') as d:
  env={'HOME':d,'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','TERM':'dumb','CI':'true'}
  p=subprocess.Popen([exe,'--help'],cwd=d,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:
   out,err=p.communicate(timeout=12);text=(out+err).decode(errors='replace');emit('cli_help_has_settings_flag','--settings' in text);emit('cli_help_has_model_flag','--model' in text)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGKILL);p.communicate();emit('cli_help_timeout',True)
