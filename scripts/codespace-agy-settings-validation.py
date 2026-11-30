#!/usr/bin/env python3
"""Validate temporary CLI settings and slash-quota behavior with an empty HOME."""
import json,os,shutil,signal,subprocess,tempfile

def emit(k,v):print(k+'='+str(v),flush=True)
exe=shutil.which('agy')
if not exe:emit('agy_present',False);raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='agy-settings-test-') as d:
 env={'HOME':d,'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','TERM':'dumb','CI':'true'}
 for label,settings in [('valid',{'useG1Credits':False,'disableSlashCommands':False,'toolPermission':'strict','agentMode':'plan'}),('invalid',{'useG1Credits':'not-a-boolean'})]:
  p=subprocess.Popen([exe,'--settings',json.dumps(settings),'mcp','list'],cwd=d,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:out,err=p.communicate(timeout=25);emit(label+'_exit',p.returncode)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate();emit(label+'_timeout',True)
  text=(out+err).decode(errors='replace').lower()
  for marker in ('unknown option','invalid','error','boolean','authentication','settings','usage'):emit(label+'_mentions_'+marker.replace(' ','_'),marker in text)
