#!/usr/bin/env python3
"""Metadata-only provenance and auth-mode classification, no model calls."""
import json,os,re,shutil,subprocess
from pathlib import Path
F=Path('/home/codespace/youtube-factory');H=Path.home()
def emit(k,v):print(k+'='+str(v),flush=True)
for label,cmd in [('agy','agy'),('gemini','gemini'),('graphify','graphify')]:
 found=shutil.which(cmd)
 if not found:continue
 try:
  p=Path(found).resolve();head=p.open('rb').read(128);emit(label+'_elf',head.startswith(b'\x7fELF'));emit(label+'_script',head.startswith(b'#!'));emit(label+'_under_factory',str(p).startswith(str(F)+'/'))
 except OSError:emit(label+'_readable',False)
for name,p in {'agy_settings':H/'.gemini/antigravity-cli/settings.json','gemini_settings':H/'.gemini/settings.json'}.items():
 emit(name+'_present',p.is_file())
 try:
  cfg=json.loads(p.read_text());
  for provider in ('gemini','antigravity','google','vertex','enterprise'):
   # Values are only classified; names and credentials are never emitted.
   def walk(obj):
    if isinstance(obj,dict):
     for k,v in obj.items():
      if k in ('modelProvider','selectedAuthType','authType') and isinstance(v,str):yield v.lower()
      else:yield from walk(v)
    elif isinstance(obj,list):
     for x in obj:yield from walk(x)
   emit(name+'_mentions_mode_'+provider,any(provider in x for x in walk(cfg)))
 except (OSError,ValueError,TypeError):pass
for name,rel in {'three':'node_modules/three/package.json','remotion':'node_modules/remotion/package.json','react':'node_modules/react/package.json'}.items():
 try:
  x=json.loads((F/rel).read_text());v=x.get('version','');emit(name+'_package_version',v if isinstance(v,str) and re.fullmatch(r'\d+\.\d+\.\d+(?:[-.A-Za-z0-9]+)?',v) else 'unknown')
 except (OSError,ValueError):pass
# Find original tool checkouts only; merely having a matching directory is not integration.
targets={'openmontage':r'github\.com[:/]OpenMontageInc/OpenMontage(?:\.git)?$','hyperframes':r'github\.com[:/]heygen-com/hyperframes(?:\.git)?$','reverse_video':r'github\.com[:/]simcraft/Reverse.Engineer.Video(?:\.git)?$','spec_kit':r'github\.com[:/]github/spec-kit(?:\.git)?$'}
found={k:[] for k in targets};stack=[(F,0)];visited=0
while stack:
 p,d=stack.pop();visited+=1
 if visited>12000:break
 try:entries=list(os.scandir(p))
 except OSError:continue
 if any(e.name=='.git' for e in entries):
  try:
   r=subprocess.run(['git','-C',str(p),'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=3)
   for n,pat in targets.items():
    if re.search(pat,r.stdout.strip(),re.I):found[n].append(p)
  except Exception:pass
 for e in entries:
  try:
   if d<6 and e.is_dir(follow_symlinks=False) and e.name not in {'.git','node_modules','.cache','.venv','venv','__pycache__'} and not e.name.startswith('.'):stack.append((Path(e.path),d+1))
  except OSError:pass
for name,paths in found.items():
 emit(name+'_verified_origin_trees',len(paths))
 if len(paths)==1:
  try:
   r=subprocess.run(['git','-C',str(paths[0]),'diff','--quiet'],timeout=5);emit(name+'_tracked_worktree_clean',r.returncode==0)
  except Exception:emit(name+'_tracked_worktree_clean','Unknown')
