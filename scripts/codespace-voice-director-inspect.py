#!/usr/bin/env python3
"""Static, metadata-only interface inspection; never imports user code or calls a provider."""
import ast,hashlib,re
from pathlib import Path
root=Path('/home/codespace/youtube-factory');source=root/'assets/catalog/voice_director.py';doc=root/'state/HANDOVER_PACKAGE_VOICE_DIRECTOR.md'
def emit(k,v):print(str(k)+'='+str(v),flush=True)
for name,p in [('source',source),('handover',doc)]:
 emit(name+'_present',p.is_file() and not p.is_symlink())
if not source.is_file() or source.is_symlink():raise SystemExit(0)
raw=source.read_bytes();emit('source_sha256',hashlib.sha256(raw).hexdigest());tree=ast.parse(raw)
functions=[x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.AsyncFunctionDef))]
for i,f in enumerate(functions[:35]):
 args=[a.arg for a in f.args.posonlyargs+f.args.args+f.args.kwonlyargs]
 s=f.name+'_'+('_'.join(args) if args else 'none')
 if re.fullmatch('[A-Za-z0-9_]{1,180}',s):emit('function_'+str(i),s)
flags=[]
for x in ast.walk(tree):
 if isinstance(x,ast.Call) and isinstance(x.func,ast.Attribute) and x.func.attr=='add_argument':
  for a in x.args:
   if isinstance(a,ast.Constant) and isinstance(a.value,str) and re.fullmatch('--[a-z0-9][a-z0-9-]{0,45}',a.value):flags.append(a.value[2:].replace('-','_'))
for i,x in enumerate(dict.fromkeys(flags)):emit('flag_'+str(i),x)
for name in ('kokoro','piper','elevenlabs','whisper','argparse','requests','subprocess'):
 emit('source_mentions_'+name,name in raw.decode('utf8','replace').lower())
if doc.is_file() and not doc.is_symlink():
 text=doc.read_text(encoding='utf8').lower()
 for name in ('kokoro','piper','elevenlabs','whisper','offline','srt','wav','license','paid'):
  emit('handover_mentions_'+name,name in text)
