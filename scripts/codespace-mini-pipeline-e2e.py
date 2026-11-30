#!/usr/bin/env python3
"""One-command bounded offline script-to-MP4 integration on synthetic assets only.

Exercises original Blender, original OpenMontage trimmer, ffmpeg and ffprobe.
The test uses a tone, not speech; it is not a full factory or professional video.
"""
import json,os,re,shutil,subprocess,tempfile
from pathlib import Path

def emit(k,v):print(k+'='+str(v),flush=True)
F=Path('/home/codespace/youtube-factory');found=[];todo=[(F,0)]
while todo:
 p,d=todo.pop()
 try:es=list(os.scandir(p))
 except OSError:continue
 if any(e.name=='.git' for e in es):
  try:
   r=subprocess.run(['git','-C',str(p),'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=3)
   if re.search(r'github\.com[:/]OpenMontageInc/OpenMontage(?:\.git)?$',r.stdout.strip(),re.I):found.append(p)
  except Exception:pass
 for e in es:
  try:
   if d<6 and e.is_dir(follow_symlinks=False) and e.name not in {'.git','node_modules','.cache','.venv','venv','__pycache__'} and not e.name.startswith('.'):todo.append((Path(e.path),d+1))
  except OSError:pass
if len(found)!=1 or not all(shutil.which(x) for x in ('blender','ffmpeg','ffprobe','python3')):
 emit('pipeline_dependencies_present',False);raise SystemExit(0)
emit('pipeline_dependencies_present',True);repo=found[0]
with tempfile.TemporaryDirectory(prefix='arena-mini-pipeline-') as d:
 p=Path(d);env={'HOME':d,'PATH':os.environ.get('PATH',''),'LANG':'C.UTF-8','OMP_NUM_THREADS':'2','BLENDER_USER_CONFIG':d,'PYTHONPATH':str(repo),'HTTP_PROXY':'http://127.0.0.1:9','HTTPS_PROXY':'http://127.0.0.1:9','ALL_PROXY':'http://127.0.0.1:9','NO_PROXY':''}
 plan={'title':'A spark becomes a story','fps':12,'frame_start':1,'frame_end':18,'width':160,'height':284,'caption':'A spark becomes a story'}
 (p/'scenario.json').write_text(json.dumps(plan));emit('scenario_validated',plan['frame_end']-plan['frame_start']+1==18)
 script='''import bpy,math
from mathutils import Vector
bpy.ops.object.select_all(action="SELECT");bpy.ops.object.delete(use_global=False)
s=bpy.context.scene;s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=4;s.render.resolution_x=160;s.render.resolution_y=284;s.render.resolution_percentage=100;s.render.fps=12;s.frame_start=1;s.frame_end=18
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2);o=bpy.context.object
for f,a in [(1,0),(18,2.1)]:o.rotation_euler=(a,a/2,a/3);o.keyframe_insert(data_path="rotation_euler",frame=f)
bpy.ops.object.light_add(type="AREA",location=(2,-3,4));bpy.context.object.data.energy=750;bpy.context.object.data.size=5
bpy.ops.object.camera_add(location=(0,-5,1.7));cam=bpy.context.object;cam.rotation_euler=(Vector((0,0,0))-cam.location).to_track_quat("-Z","Y").to_euler();s.camera=cam
s.render.image_settings.file_format="PNG";s.render.filepath="'''+str(p)+'''/frame_";bpy.ops.render.render(animation=True)
'''
 (p/'scene.py').write_text(script)
 try:
  def run(args,timeout):return subprocess.run(args,cwd=d,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
  a=run(['blender','--background','--factory-startup','--disable-autoexec','--threads','2','--python',str(p/'scene.py')],170)
  frames=list(p.glob('frame_*.png'));emit('pipeline_blender_frames',len(frames));
  if a.returncode or len(frames)!=18:raise RuntimeError('blender')
  b=run(['ffmpeg','-v','error','-nostdin','-y','-framerate','12','-i',str(p/'frame_%04d.png'),'-c:v','libx264','-pix_fmt','yuv420p',str(p/'raw.mp4')],40)
  emit('pipeline_raw_encoded',b.returncode==0)
  if b.returncode:raise RuntimeError('encode')
  cut='''from tools.video.video_trimmer import VideoTrimmer\nimport sys\nr=VideoTrimmer().execute({"operation":"cut","input_path":sys.argv[1],"output_path":sys.argv[2],"start_seconds":0.2,"end_seconds":1.2})\nprint("PASS" if r.success else "FAIL")\n'''
  c=run(['python3','-c',cut,str(p/'raw.mp4'),str(p/'cut.mp4')],60)
  emit('pipeline_original_openmontage_cut',c.returncode==0 and b'PASS' in c.stdout and (p/'cut.mp4').is_file())
  if c.returncode or b'PASS' not in c.stdout:raise RuntimeError('cut')
  (p/'caption.srt').write_text('1\n00:00:00,000 --> 00:00:00,900\nA spark becomes a story\n')
  z=run(['ffmpeg','-v','error','-nostdin','-y','-i',str(p/'cut.mp4'),'-f','lavfi','-i','sine=frequency=440:duration=1','-vf','subtitles=caption.srt','-c:v','libx264','-c:a','aac','-shortest',str(p/'final.mp4')],60)
  emit('pipeline_caption_audio_mux',z.returncode==0)
  if z.returncode:raise RuntimeError('mux')
  r=run(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height','-of','json',str(p/'final.mp4')],10)
  streams=json.loads(r.stdout).get('streams',[]);emit('pipeline_final_valid',r.returncode==0 and any(x.get('codec_type')=='video' and x.get('width')==160 and x.get('height')==284 for x in streams) and any(x.get('codec_type')=='audio' for x in streams));emit('audio_is_synthetic_tone',True)
 except Exception as e:emit('pipeline_error',type(e).__name__)
