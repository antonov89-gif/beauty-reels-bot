#!/usr/bin/env python3
"""Render two actual forest frames at requested delivery resolution; preserve preview privately."""
import hashlib,json,os,shutil,subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];fixture=root/'Fox.glb';project=Path('/workspaces/.arena-lantern-film');expected='d97044e701822bac5a62696459b27d7b375aada5de8574ed4362edbba94771f7'
def emit(k,v):print(f'{k}={v}',flush=True)
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')]
if project.is_symlink() or not project.is_dir() or not all(bins) or not fixture.is_file() or hashlib.sha256(fixture.read_bytes()).hexdigest()!=expected:raise SystemExit('preflight_blocked')
name=os.environ.get('LANTERN_PREVIEW','preview-01')
if name not in ('preview-01','preview-02','preview-03'):raise SystemExit('preview_name_invalid')
preview=project/name
if preview.exists() or preview.is_symlink():raise SystemExit('preview_exists')
preview.mkdir(mode=0o700);job=preview/'job';env={'HOME':str(preview),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};factory=['python3',str(root/'updates/v9_4_integration/factory.py')]
def run(args,timeout=1200):return subprocess.run(factory+args,env=env,capture_output=True,text=True,timeout=timeout)
r=run(['init','--job',str(job),'--topic','Private forest render preview']);
if r.returncode:raise SystemExit('init_failed')
(job/'assets').mkdir();shutil.copyfile(fixture,job/'assets/Fox.glb')
width,height=(1080,1920) if name=='preview-01' else (360,640)
spec={'schema':'v94-scenes/1','fps':30,'width':width,'height':height,'scenes':[{'id':'preview','kind':'character','start_frame':0,'end_frame':2,'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/Fox.glb','sha256':expected}],'characters':[{'action':'Walk'},{'action':'Run'}],'environment':{'shot':'meeting'}}]}
path=preview/'spec.json';path.write_text(json.dumps(spec));r=run(['scene-director','--job',str(job),'--spec',str(path)]);
if r.returncode:raise SystemExit('plan_failed')
start=time.monotonic();r=run(['scene-render','--job',str(job),'--scene','preview','--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2]],1200);elapsed=time.monotonic()-start
emit('render_exit',r.returncode);emit('elapsed_seconds',round(elapsed,1));emit('frame_count',2)
if r.returncode:
 err=job/'director_scenes/preview/stage_error.txt'
 if err.is_file():
  import re
  lines=err.read_text(errors='replace').splitlines()
  if lines:emit('error_category',re.sub('[^A-Za-z0-9_]','_',lines[-1])[:100])
 raise SystemExit(1)
out=json.loads(r.stdout);emit('technical_decode',out.get('technical_decode','UNKNOWN'));emit('character_count',out.get('characters',0));emit('artistic_review','NOT_REVIEWED')
# Explicitly temporary small reference image, preserved privately for inspection.
png=job/'director_scenes/preview/frame_0001.png';jpg=preview/'preview.jpg'
r=subprocess.run([bins[1],'-v','error','-nostdin','-n','-i',str(png),'-vf','scale=270:480','-frames:v','1','-q:v','7',str(jpg)],env=env,capture_output=True,timeout=60)
emit('preview_image_created',r.returncode==0 and jpg.is_file())
if r.returncode:raise SystemExit(1)
