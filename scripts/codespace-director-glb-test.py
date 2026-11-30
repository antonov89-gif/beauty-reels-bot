#!/usr/bin/env python3
"""Run the existing Director with a pinned public rigged GLB fixture."""
import hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1];fixture=root/'Fox.glb';expected='d97044e701822bac5a62696459b27d7b375aada5de8574ed4362edbba94771f7'
def emit(k,v):print(k+'='+str(v),flush=True)
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')]
emit('dependencies_present',all(bins));emit('fixture_hash_verified',fixture.is_file() and hashlib.sha256(fixture.read_bytes()).hexdigest()==expected)
if not all(bins) or not fixture.is_file() or hashlib.sha256(fixture.read_bytes()).hexdigest()!=expected:raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='v94-director-glb-') as d:
 p=Path(d);job=p/'job';env={'HOME':d,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};base=['python3',str(root/'updates/v9_4_integration/factory.py')]
 def run(args):return subprocess.run(base+args,env=env,capture_output=True,text=True,timeout=240)
 try:
  r=run(['init','--job',str(job),'--topic','Trusted rigged asset integration test']);emit('init_ok',r.returncode==0)
  if r.returncode:raise ValueError('init')
  (job/'assets').mkdir();shutil.copyfile(fixture,job/'assets/Fox.glb')
  spec={'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'scenes':[{'id':'fox','kind':'character','start_frame':0,'end_frame':12,'preset':'trusted_glb','assets':[{'format':'glb','reference':'assets/Fox.glb','sha256':expected}],'animation':[{'action':'Walk'}]}]}
  path=p/'spec.json';path.write_text(json.dumps(spec));r=run(['scene-director','--job',str(job),'--spec',str(path)]);emit('plan_created',r.returncode==0)
  if r.returncode:raise ValueError('plan')
  plan=json.loads(r.stdout)['plan'];emit('blender_auto_selected',plan['scenes'][0]['selected_engine']=='blender' and plan['scenes'][0]['status']=='ADAPTER_AVAILABLE')
  args=['scene-render','--job',str(job),'--scene','fox','--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2]];r=run(args);emit('render_exit',r.returncode)
  if r.returncode:
   try:reason=json.loads(r.stderr).get('reason','unknown')
   except ValueError:reason='unknown'
   import re
   emit('failure_category',re.sub('[^A-Za-z0-9_]+','_',reason)[:120]);raise ValueError('render')
  result=json.loads(r.stdout);emit('scene_created',result.get('scene')=='CREATED');emit('armature_imported',result.get('armatures',0)>0);emit('action_selected',result.get('action_selected') is True);emit('bone_pose_changed',result.get('pose_changed') is True);emit('full_decode_pass',result.get('technical_decode')=='PASS')
  r=run(args);emit('matching_scene_reused',r.returncode==0 and json.loads(r.stdout).get('scene')=='REUSED')
  data=job/'assets/Fox.glb';data.write_bytes(data.read_bytes()+b'changed');r=run(args);emit('changed_asset_refused',r.returncode==2)
 except Exception as e:emit('test_error',type(e).__name__)
