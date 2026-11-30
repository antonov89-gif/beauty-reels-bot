#!/usr/bin/env python3
"""Static, metadata-only interface inspection; never imports user code or calls a provider."""
import ast,base64,hashlib,importlib.util,re,sys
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
for f in functions:
 if f.name in ('kokoro_synthesize','piper_synthesize','synthesize','transcribe','srt_to_scene_timings'):
  calls=[]
  for x in ast.walk(f):
   if isinstance(x,ast.Call):
    name=x.func.id if isinstance(x.func,ast.Name) else x.func.attr if isinstance(x.func,ast.Attribute) else ''
    if re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,40}',name) and name not in calls:calls.append(name)
  emit('calls_'+f.name,'_'.join(calls)[:350] or 'none')
  defaults=[]
  for a in f.args.defaults+f.args.kw_defaults:
   if isinstance(a,ast.Constant) and (a.value is None or isinstance(a.value,(bool,int,float)) or a.value in ('kokoro','piper','auto','af_heart','en','en-us')):defaults.append(str(a.value).replace('-','_'))
  emit('defaults_'+f.name,'_'.join(defaults) or 'none')
for name in ('kokoro','piper','elevenlabs','whisper','argparse','requests','subprocess'):
 emit('source_mentions_'+name,name in raw.decode('utf8','replace').lower())
emit('python_uses_codespace_python',str(Path(sys.executable).resolve()).startswith('/home/codespace/'))
emit('python_executable_b64',base64.b64encode(sys.executable.encode()).decode().replace('+','-').replace('/','_').rstrip('='))
for name in ('numpy','soundfile','kokoro_onnx','onnxruntime','espeakng_loader','typing_extensions'):
 found=importlib.util.find_spec(name);emit('python_has_'+name,found is not None)
 if name=='typing_extensions' and found and found.origin:emit('typing_origin_b64',base64.urlsafe_b64encode(found.origin.encode()).decode().rstrip('='))
for name,p in {'kokoro_model':Path('/tmp/opencode/models/kokoro/model.onnx'),'kokoro_voices':Path('/tmp/opencode/models/kokoro/voices-v1.0.bin'),'piper_binary':Path('/home/codespace/.python/current/bin/piper'),'piper_amy':Path('/tmp/opencode/models/voices/en_US-amy-medium.onnx'),'voice_lock':root/'assets/voice_director.lock'}.items():
 emit(name+'_present',p.is_file() and not p.is_symlink())
if doc.is_file() and not doc.is_symlink():
 text=doc.read_text(encoding='utf8').lower()
 for name in ('kokoro','piper','elevenlabs','whisper','offline','srt','wav','license','paid'):
  emit('handover_mentions_'+name,name in text)
