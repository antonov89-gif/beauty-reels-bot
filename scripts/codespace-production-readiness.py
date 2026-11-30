#!/usr/bin/env python3
"""Read-only, aggregate production inventory. Never print filenames or private content."""
import importlib.util,os,shutil,subprocess
from pathlib import Path

def emit(k,v):print(f'{k}={v}',flush=True)
for name in ('blender','ffmpeg','ffprobe','bwrap','unshare'):
 emit(name+'_present',bool(shutil.which(name)))
for mod in ('kokoro_onnx','faster_whisper','onnxruntime'):
 emit('system_python_'+mod,bool(importlib.util.find_spec(mod)))
# Only metadata and a bounded, non-following walk; do not inspect credentials,
# read model contents, or expose asset names and private paths to Actions.
roots=[Path('/home/codespace/youtube-factory'),Path('/workspaces/codespaces-blank')]
counts={'glb':0,'gltf':0,'onnx':0,'wav':0,'srt':0,'python_venvs':0};visited=0
for root in roots:
 stack=[(root,0)]
 while stack and visited<20000:
  p,depth=stack.pop();visited+=1
  try:entries=list(os.scandir(p))
  except OSError:continue
  for e in entries:
   try:
    if e.is_file(follow_symlinks=False):
     suffix=Path(e.name).suffix.lower()[1:]
     if suffix in counts:counts[suffix]+=1
    elif e.is_dir(follow_symlinks=False):
     if e.name in ('.venv','venv'):counts['python_venvs']+=1
     elif depth<7 and not e.name.startswith('.') and e.name not in ('node_modules','__pycache__','site-packages','dist','build'):stack.append((Path(e.path),depth+1))
   except OSError:pass
for key,value in counts.items():emit('inventory_'+key,value)
emit('inventory_truncated',visited>=20000)
try:
 r=subprocess.run(['unshare','-Urn','true'],env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdin=subprocess.DEVNULL,capture_output=True,timeout=10)
 emit('user_network_namespace_available',r.returncode==0)
except (OSError,subprocess.SubprocessError):emit('user_network_namespace_available',False)
PY