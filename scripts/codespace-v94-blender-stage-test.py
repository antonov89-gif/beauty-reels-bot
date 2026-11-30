#!/usr/bin/env python3
"""Exercise the V9.4 controller's new local Blender stage on synthetic data."""
import hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def emit(k,v):print(k+'='+str(v),flush=True)
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')]
if not all(bins):emit('dependencies_present',False);raise SystemExit(0)
emit('dependencies_present',True)
with tempfile.TemporaryDirectory(prefix='arena-v94-blender-') as d:
 job=Path(d)/'job';base=['python3',str(root/'updates/v9_4_integration/factory.py')]
 env={'HOME':d,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'}
 def run(args,timeout=240):return subprocess.run(base+args,capture_output=True,text=True,env=env,timeout=timeout)
 try:
  a=run(['init','--job',str(job),'--topic','Synthetic character animation']);emit('factory_init_ok',a.returncode==0)
  if a.returncode:raise ValueError('init')
  args=['blender-scene','--job',str(job),'--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2],'--width','160','--height','284','--fps','12','--frames','12']
  r=run(args);emit('controller_blender_exit',r.returncode)
  if r.returncode:
   try:reason=json.loads(r.stderr).get('reason','unknown')
   except ValueError:reason='unknown'
   emit('failure_category',reason.replace(' ','_')[:120]);raise ValueError('render')
  x=json.loads(r.stdout);state=json.loads((job/'state.json').read_text());emit('scene_created',x.get('scene')=='CREATED');emit('technical_decode_pass',x.get('technical_decode')=='PASS');emit('stage_checkpointed',state.get('stages',{}).get('blender_scene',{}).get('frames')==12)
  f=job/'blender_scene';emit('first_last_frame_differ',hashlib.sha256((f/'frame_0001.png').read_bytes()).digest()!=hashlib.sha256((f/'frame_0012.png').read_bytes()).digest())
  repeat=run(args);emit('cached_scene_reused',repeat.returncode==0 and json.loads(repeat.stdout).get('scene')=='REUSED')
  changed=run(args[:-1]+['10']);emit('changed_scene_refused',changed.returncode==2)
 except Exception as e:emit('test_error',type(e).__name__)
