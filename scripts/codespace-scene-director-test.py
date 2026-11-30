#!/usr/bin/env python3
"""Synthetic V9.4 Blender + FFmpeg clip + original OpenMontage assembly test."""
import hashlib,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def emit(k,v):print(k+'='+str(v),flush=True)
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')]
base=Path('/home/codespace/youtube-factory');found=[];todo=[(base,0)]
while todo:
 p,d=todo.pop()
 try:entries=list(os.scandir(p))
 except OSError:continue
 if any(x.name=='.git' for x in entries):
  try:
   r=subprocess.run(['git','-C',str(p),'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=3)
   if re.search(r'github\.com[:/]OpenMontageInc/OpenMontage(?:\.git)?$',r.stdout.strip(),re.I):found.append(p)
  except Exception:pass
 for e in entries:
  try:
   if d<6 and e.is_dir(follow_symlinks=False) and e.name not in {'.git','node_modules','.cache','.venv','venv','__pycache__'} and not e.name.startswith('.'):todo.append((Path(e.path),d+1))
  except OSError:pass
emit('dependencies_present',all(bins));emit('original_repositories_found',len(found))
if not all(bins) or len(found)!=1:raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='v94-scenedirector-') as d:
 p=Path(d);job=p/'job';env={'HOME':d,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};factory=['python3',str(root/'updates/v9_4_integration/factory.py')]
 def run(args,timeout=240):return subprocess.run(factory+args,env=env,capture_output=True,text=True,timeout=timeout)
 try:
  # The existing checkout may contain a private .env. Clone its Git objects to a
  # separate temporary checkout; never read or copy that file into the test.
  clean=p/'openmontage';clone=subprocess.run(['git','clone','--quiet','--no-local','--depth','1','file://'+str(found[0]),str(clean)],env=env,capture_output=True,timeout=90)
  emit('isolated_original_checkout',clone.returncode==0)
  if clone.returncode:raise ValueError('clean_checkout')
  subprocess.run(['git','-C',str(clean),'remote','set-url','origin','https://github.com/OpenMontageInc/OpenMontage'],env=env,check=True,capture_output=True,timeout=10)
  r=run(['init','--job',str(job),'--topic','Synthetic scene director test']);emit('init_ok',r.returncode==0)
  if r.returncode:raise ValueError('init')
  spec={'schema':'v94-scenes/1','fps':12,'width':160,'height':284,'scenes':[{'id':'character','kind':'character','start_frame':0,'end_frame':12,'preset':'stylized_character'},{'id':'graphic','kind':'motion_graphics','start_frame':12,'end_frame':24}]};sp=p/'spec.json';sp.write_text(json.dumps(spec));r=run(['scene-director','--job',str(job),'--spec',str(sp)]);emit('director_created',r.returncode==0)
  if r.returncode:raise ValueError('director')
  r=run(['blender-scene','--job',str(job),'--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2],'--width','160','--height','284','--fps','12','--frames','12']);emit('blender_rendered',r.returncode==0)
  if r.returncode:raise ValueError('blender')
  r=subprocess.run([bins[1],'-v','error','-nostdin','-n','-f','lavfi','-i','testsrc2=size=160x284:rate=12:duration=1','-c:v','libx264','-pix_fmt','yuv420p',str(job/'synthetic.mp4')],env=env,capture_output=True,timeout=60);emit('synthetic_clip_created',r.returncode==0)
  if r.returncode:raise ValueError('fixture')
  def h(f):return hashlib.sha256(f.read_bytes()).hexdigest()
  clip=job/'blender_scene/scene.mp4';other=job/'synthetic.mp4';manifest=p/'clips.json';manifest.write_text(json.dumps({'clips':[{'id':'character','path':'blender_scene/scene.mp4','sha256':h(clip)},{'id':'graphic','path':'synthetic.mp4','sha256':h(other)}]}))
  args=['scene-assemble','--job',str(job),'--clips',str(manifest),'--openmontage',str(clean),'--ffmpeg',bins[1],'--ffprobe',bins[2]];r=run(args,180);emit('assemble_exit',r.returncode)
  if r.returncode:
   try:reason=json.loads(r.stderr).get('reason','unknown')
   except ValueError:reason='unknown'
   emit('failure_category',re.sub('[^A-Za-z0-9_]+','_',reason)[:120]);raise ValueError('assemble')
  result=json.loads(r.stdout);emit('original_openmontage_sequence_created',result.get('sequence')=='CREATED');emit('decoded_24_frames',result.get('frames')==24 and result.get('technical_decode')=='PASS')
  r=run(args);emit('sequence_reused',r.returncode==0 and json.loads(r.stdout).get('sequence')=='REUSED')
  state=json.loads((job/'state.json').read_text());emit('both_checkpoints_recorded',all(x in state.get('stages',{}) for x in ('scene_plan','blender_scene','scene_sequence')))
  emit('second_clip_was_test_pattern',True);emit('audio_or_editorial_qa_verified',False)
 except Exception as e:emit('test_error',type(e).__name__)
