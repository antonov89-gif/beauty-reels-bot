#!/usr/bin/env python3
"""Exercise two fixed forest scenes with two rigged characters and non-destructive revision."""
import hashlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1];fixture=root/'Fox.glb';expected='d97044e701822bac5a62696459b27d7b375aada5de8574ed4362edbba94771f7'
def emit(k,v):print(k+'='+str(v),flush=True)
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')];found=[];stack=[(Path('/home/codespace/youtube-factory'),0)]
while stack:
 p,d=stack.pop()
 try:es=list(os.scandir(p))
 except OSError:continue
 if any(x.name=='.git' for x in es):
  try:
   v=subprocess.run(['git','-C',str(p),'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=3)
   if re.search(r'github\.com[:/]OpenMontageInc/OpenMontage(?:\.git)?$',v.stdout.strip(),re.I):found.append(p)
  except Exception:pass
 for e in es:
  try:
   if d<6 and e.is_dir(follow_symlinks=False) and e.name not in ('.git','node_modules','.cache','.venv','venv','__pycache__') and not e.name.startswith('.'):stack.append((Path(e.path),d+1))
  except OSError:pass
emit('dependencies_present',all(bins));emit('fixture_verified',fixture.is_file() and hashlib.sha256(fixture.read_bytes()).hexdigest()==expected);emit('original_repositories_found',len(found))
if not all(bins) or not fixture.is_file() or hashlib.sha256(fixture.read_bytes()).hexdigest()!=expected or len(found)!=1:raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='v94-director-run-') as d:
 p=Path(d);job=p/'job';env={'HOME':d,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};base=['python3',str(root/'updates/v9_4_integration/factory.py')]
 def run(args):return subprocess.run(base+args,env=env,capture_output=True,text=True,timeout=320)
 try:
  clean=p/'openmontage';r=subprocess.run(['git','clone','--quiet','--no-local','--depth','1','file://'+str(found[0]),str(clean)],env=env,capture_output=True,timeout=90);emit('isolated_original_checkout',r.returncode==0)
  if r.returncode:raise ValueError('clone')
  subprocess.run(['git','-C',str(clean),'remote','set-url','origin','https://github.com/OpenMontageInc/OpenMontage'],env=env,capture_output=True,check=True,timeout=10)
  r=run(['init','--job',str(job),'--topic','Synthetic director execution']);emit('init_ok',r.returncode==0)
  if r.returncode:raise ValueError('init')
  (job/'assets').mkdir();shutil.copyfile(fixture,job/'assets/Fox.glb')
  def scene(name,start,shot,actions):return {'id':name,'kind':'character','start_frame':start,'end_frame':start+12,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/Fox.glb','sha256':expected}],'characters':[{'action':x} for x in actions],'environment':{'shot':shot}}
  spec={'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'scenes':[scene('walk',0,'meeting',['Walk','Run']),scene('run',12,'offer',['Run','Walk'])]};path=p/'spec.json';path.write_text(json.dumps(spec));r=run(['scene-director','--job',str(job),'--spec',str(path)]);emit('plan_created',r.returncode==0)
  if r.returncode:raise ValueError('plan')
  args=['scene-run','--job',str(job),'--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2],'--openmontage',str(clean)];r=run(args);emit('orchestration_exit',r.returncode)
  if r.returncode:
   try:reason=json.loads(r.stderr).get('reason','unknown')
   except ValueError:reason='unknown'
   emit('failure_category',re.sub('[^A-Za-z0-9_]+','_',reason)[:120])
   for file in (job/'director_scenes').glob('*/stage_error.txt'):
    lines=file.read_text(errors='replace').splitlines()
    if lines:emit('blender_error_category',re.sub('[^A-Za-z0-9_]+','_',lines[-1])[:120])
   raise ValueError('run')
  result=json.loads(r.stdout);emit('two_scenes_rendered',result.get('rendered')==2);emit('original_montage_created',result.get('assembly',{}).get('sequence')=='CREATED');emit('sequence_24_frames_decoded',result.get('assembly',{}).get('frames')==24 and result.get('assembly',{}).get('technical_decode')=='PASS')
  state=json.loads((job/'state.json').read_text());emit('four_rig_poses_moved',all(all(state['stages']['director_scene_'+x].get('pose_changed',[])) and len(state['stages']['director_scene_'+x].get('pose_changed',[]))==2 for x in ('walk','run')));emit('two_independent_actions',state['stages']['director_scene_walk']['actions']==['Walk','Run'])
  for scene_id in ('walk','run'):
   for index,value in enumerate(state['stages']['director_scene_'+scene_id].get('pose_changed',[])):emit(scene_id+'_character_'+str(index)+'_pose_changed',value)
  r=run(args);out=json.loads(r.stdout) if r.returncode==0 else {};emit('both_scenes_and_sequence_reused',out.get('reused')==2 and out.get('assembly',{}).get('sequence')=='REUSED')
  original=hashlib.sha256((job/'scene_sequence.mp4').read_bytes()).hexdigest();spec['scenes'][1]['characters'][0]['action']='Walk';revised_spec=p/'revised.json';revised_spec.write_text(json.dumps(spec));revised=p/'revised-job'
  fork=run(['scene-fork','--source',str(job),'--job',str(revised),'--spec',str(revised_spec)]);f=json.loads(fork.stdout) if fork.returncode==0 else {};emit('revision_forked',f.get('reusable_scenes')==1 and f.get('new_or_changed_scenes')==1)
  if fork.returncode:raise ValueError('fork')
  revised_args=['scene-run','--job',str(revised),'--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2],'--openmontage',str(clean)];r=run(revised_args);out=json.loads(r.stdout) if r.returncode==0 else {};emit('only_changed_scene_rendered',out.get('rendered')==1 and out.get('reused')==1);emit('revised_sequence_created',out.get('assembly',{}).get('sequence')=='CREATED');emit('original_video_unchanged',hashlib.sha256((job/'scene_sequence.mp4').read_bytes()).hexdigest()==original)
  if r.returncode:
   try:reason=json.loads(r.stderr).get('reason','unknown')
   except ValueError:reason='unknown'
   emit('revision_failure_category',re.sub('[^A-Za-z0-9_]+','_',reason)[:120])
  emit('audio_and_creative_qa_verified',False)
 except Exception as e:emit('test_error',type(e).__name__)
