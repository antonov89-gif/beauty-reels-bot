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
# Search only exact known V9.2 model basenames; never print paths or other content.
import hashlib,tempfile
wanted={'kokoro-q8.onnx':'fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478','af_heart.bin':'d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b'}
verified={k:False for k in wanted}
for root in roots+[Path('/home/codespace/.cache')]:
 stack=[(root,0)];n=0
 while stack and n<30000:
  p,depth=stack.pop();n+=1
  try:entries=list(os.scandir(p))
  except OSError:continue
  for e in entries:
   try:
    if e.name in wanted and e.is_file(follow_symlinks=False):
     h=hashlib.sha256()
     with open(e.path,'rb') as f:
      for b in iter(lambda:f.read(1048576),b''):h.update(b)
     verified[e.name]|=h.hexdigest()==wanted[e.name]
    elif depth<8 and e.is_dir(follow_symlinks=False) and e.name not in ('.git','node_modules','site-packages','__pycache__','.ssh','.gnupg','.config','.local'):stack.append((Path(e.path),depth+1))
   except OSError:pass
emit('pinned_kokoro_model_verified',verified['kokoro-q8.onnx'])
emit('pinned_kokoro_voice_verified',verified['af_heart.bin'])
# Limited filesystem and network namespace proof, not a complete browser sandbox.
try:
 parent=os.readlink('/proc/self/ns/net')
 with tempfile.TemporaryDirectory(prefix='arena-boundary-') as d:
  canary=Path(d)/'private-canary';canary.write_text('local-only')
  cmd=['bwrap','--die-with-parent','--unshare-user','--unshare-net','--ro-bind','/usr','/usr','--symlink','usr/bin','/bin','--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64','--proc','/proc','--dev','/dev','--tmpfs','/tmp','--clearenv','--setenv','PATH','/usr/bin:/bin','/bin/sh','-c','test ! -e "$1" && test ! -e /home/codespace && test "$(readlink /proc/self/ns/net)" != "$2"','sh',str(canary),parent]
  r=subprocess.run(cmd,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
  emit('limited_bwrap_filesystem_and_network_test',r.returncode==0)
except (OSError,subprocess.SubprocessError):emit('limited_bwrap_filesystem_and_network_test',False)
