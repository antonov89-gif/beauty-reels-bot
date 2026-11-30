#!/usr/bin/env python3
"""Probe an existing agy executable in isolated HOME; do not authenticate or prompt."""
import os,shutil,signal,subprocess,tempfile
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
binary=shutil.which('agy')
if not binary:emit('agy_present',False);raise SystemExit(0)
emit('agy_present',True)
with tempfile.TemporaryDirectory(prefix='agy-help-',dir='/tmp') as home:
 env={'HOME':home,'PATH':'/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','TERM':'dumb','CI':'true'}
 for label,arg in [('help','--help'),('version','--version')]:
  p=subprocess.Popen([binary,arg],cwd=home,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
  try:out,err=p.communicate(timeout=12);emit(label+'_timed_out',False);emit(label+'_exit',p.returncode)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGTERM)
   try:out,err=p.communicate(timeout=3)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate()
   emit(label+'_timed_out',True)
  text=(out+err).decode(errors='replace').lower()
  for marker in ('antigravity','usage','version','authentication','network','error'):emit(label+'_mentions_'+marker,marker in text)
  emit(label+'_output_nonempty',bool(text.strip()))
# The same non-prompting version flag with existing HOME checks local configuration interaction.
env=os.environ.copy();env['TERM']='dumb';env['CI']='true'
p=subprocess.Popen([binary,'--version'],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
try:
 out,err=p.communicate(timeout=12);emit('existing_home_version_timeout',False);emit('existing_home_version_exit',p.returncode)
except subprocess.TimeoutExpired:
 os.killpg(p.pid,signal.SIGTERM)
 try:out,err=p.communicate(timeout=3)
 except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate()
 emit('existing_home_version_timeout',True)
import re
v=out.decode(errors='replace').strip()
emit('existing_home_version_valid',bool(re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.]+)?',v)))
if re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.]+)?',v):emit('existing_home_version',v)
