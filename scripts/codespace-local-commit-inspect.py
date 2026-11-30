#!/usr/bin/env python3
"""Inspect known commit files, schema and secret indicators without printing contents."""
import json,re,subprocess
from pathlib import Path
R='/workspaces/codespaces-blank';HEAD='c691ae877ee1426a4f2171147ffc77fd697eb8cb'
def emit(k,v):print(k+'='+str(v),flush=True)
def git(*a):return subprocess.run(['git','-C',R,*a],capture_output=True,timeout=10)
for label,path in {'report':'docs/llm_comparison_results.json','state':'state/project_state.json','readme':'README.md','workflow':'.github/workflows/opencode-codespace.yml','ignore':'.gitignore'}.items():
 r=git('show',HEAD+':'+path);emit(label+'_available',r.returncode==0)
 if r.returncode:continue
 data=r.stdout;emit(label+'_bytes',len(data))
 pats=[rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',rb'gh[pousr]_[A-Za-z0-9_]{20,}',rb'github_pat_[A-Za-z0-9_]{20,}',rb'AIza[0-9A-Za-z_-]{30,}',rb'sk-[A-Za-z0-9_-]{20,}',rb'(?i)(?:password|api[_-]?key|secret|token)\s*[:=]\s*["\'][^"\']{8,}']
 emit(label+'_credential_pattern_matches',sum(bool(re.search(p,data)) for p in pats))
 if label in ('report','state'):
  try:
   x=json.loads(data);emit(label+'_valid_json',True);emit(label+'_root_object',isinstance(x,dict));emit(label+'_root_array',isinstance(x,list))
   def walk(o):
    if isinstance(o,dict):
     for k,v in o.items():yield str(k).lower();yield from walk(v)
    elif isinstance(o,list):
     for y in o:yield from walk(y)
   keys=list(walk(x));emit(label+'_nested_keys',len(keys))
   for name in ('model','models','results','score','prompt','answer','response','api_key','token','password','secret','credentials','tools','tests','status','provider'):
    emit(label+'_key_'+name,any(k==name for k in keys))
  except Exception:emit(label+'_valid_json',False)
try:
 rows=json.loads(git('show',HEAD+':docs/llm_comparison_results.json').stdout)
 emit('report_entries',len(rows) if isinstance(rows,list) else 0)
 keys=set(k for row in rows if isinstance(row,dict) for k in row)
 for i,key in enumerate(sorted(keys)):
  if re.fullmatch(r'[A-Za-z_]{1,40}',key) and not re.search(r'(?i)(secret|token|credential|password|key)',key):emit('report_field_'+str(i),key)
except Exception:pass
try:
 for i,row in enumerate(rows):
  if not isinstance(row,dict):continue
  for field in ('model','task'):
   value=row.get(field,'')
   if isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9_.:/-]{1,120}',value) and not re.search(r'(?i)(secret|password|token|key|kimi)',value):emit('row_'+str(i)+'_'+field,value.replace('/','_').replace(':','_'))
  for field in ('content_len','latency_ms'):
   value=row.get(field)
   if isinstance(value,(int,float)) and not isinstance(value,bool):emit('row_'+str(i)+'_'+field,value)
  emit('row_'+str(i)+'_error_present',bool(row.get('error')))
  q=row.get('quality_signals');emit('row_'+str(i)+'_quality_signal_count',len(q) if isinstance(q,(dict,list)) else 0)
except Exception:pass
try:
 for i,row in enumerate(rows):
  q=row.get('quality_signals') if isinstance(row,dict) else None
  emit('row_'+str(i)+'_quality_type',type(q).__name__)
  if isinstance(q,(int,float,bool)):emit('row_'+str(i)+'_quality_scalar',q)
  if isinstance(q,str):
   emit('row_'+str(i)+'_quality_empty',not bool(q));emit('row_'+str(i)+'_quality_string_length',len(q))
except Exception:pass
try:
 for i,row in enumerate(rows):
  m=row.get('model','') if isinstance(row,dict) else ''
  emit('row_'+str(i)+'_model_nvidia_pattern',bool(re.fullmatch(r'nvidia/nemotron-[a-z0-9.-]+:free',m)))
  emit('row_'+str(i)+'_model_kilo_auto_colon',m=='kilo-auto:free')
  emit('row_'+str(i)+'_model_kilo_auto_slash',m=='kilo-auto/free')
  emit('row_'+str(i)+'_model_ends_free',m.endswith(':free'))
except Exception:pass
