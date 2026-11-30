#!/usr/bin/env python3
"""Isolated offline Blender CPU animation to ffmpeg integration test, no user files."""
import json,os,shutil,subprocess,tempfile
from pathlib import Path

def emit(k,v):print(k+'='+str(v),flush=True)
if not shutil.which('blender') or not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
 emit('e2e_dependencies_present',False);raise SystemExit(0)
emit('e2e_dependencies_present',True)
with tempfile.TemporaryDirectory(prefix='arena-blender-e2e-') as d:
 p=Path(d);script=p/'scene.py'
 script.write_text('''import bpy, math
from mathutils import Vector
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
s=bpy.context.scene; s.render.engine="CYCLES"; s.cycles.device="CPU";s.cycles.samples=4
s.render.resolution_x=160;s.render.resolution_y=284;s.render.resolution_percentage=100;s.render.fps=12;s.frame_start=1;s.frame_end=8
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,location=(0,0,0));o=bpy.context.object
mat=bpy.data.materials.new("Surface");mat.diffuse_color=(0.02,0.5,0.8,1);o.data.materials.append(mat)
for f,ang in [(1,0),(8,1.1)]:
 o.rotation_euler=(ang,ang/2,ang/3);o.keyframe_insert(data_path="rotation_euler",frame=f)
bpy.ops.object.light_add(type="AREA",location=(2,-3,4));bpy.context.object.data.energy=750;bpy.context.object.data.shape="DISK";bpy.context.object.data.size=5
bpy.ops.object.camera_add(location=(0,-5,1.7));cam=bpy.context.object;cam.rotation_euler=(Vector((0,0,0))-cam.location).to_track_quat("-Z","Y").to_euler();s.camera=cam
s.world.color=(0.08,0.08,0.08);s.render.image_settings.file_format="PNG";s.render.filepath="'''+str(p)+'''/frame_";bpy.ops.render.render(animation=True)
''')
 env={'HOME':d,'PATH':os.environ.get('PATH',''),'BLENDER_USER_CONFIG':d,'OMP_NUM_THREADS':'2'}
 try:
  r=subprocess.run(['blender','--background','--factory-startup','--disable-autoexec','--threads','2','--python',str(script)],capture_output=True,timeout=160,env=env)
  frames=sorted(p.glob('frame_*.png'));emit('blender_render_exit',r.returncode);emit('blender_frames',len(frames))
  if r.returncode or len(frames)!=8:raise RuntimeError('render')
  r=subprocess.run(['ffmpeg','-nostdin','-y','-v','error','-framerate','12','-i',str(p/'frame_%04d.png'),'-f','lavfi','-i','sine=frequency=440:duration=0.667','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(p/'test.mp4')],capture_output=True,timeout=40,env=env)
  emit('ffmpeg_mux_exit',r.returncode)
  if r.returncode:raise RuntimeError('mux')
  r=subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,nb_frames','-of','json',str(p/'test.mp4')],capture_output=True,timeout=10,env=env)
  data=json.loads(r.stdout);streams=data.get('streams',[]);v=[x for x in streams if x.get('codec_type')=='video'];a=[x for x in streams if x.get('codec_type')=='audio']
  emit('ffprobe_exit',r.returncode);emit('video_and_audio_verified',len(v)==1 and len(a)==1);emit('portrait_dimensions_verified',len(v)==1 and v[0].get('width')==160 and v[0].get('height')==284);emit('eight_frames_verified',len(v)==1 and v[0].get('nb_frames')=='8')
  import hashlib
  emit('first_last_frames_differ',hashlib.sha256(frames[0].read_bytes()).digest()!=hashlib.sha256(frames[-1].read_bytes()).digest())
 except Exception as e:emit('e2e_error',type(e).__name__)
