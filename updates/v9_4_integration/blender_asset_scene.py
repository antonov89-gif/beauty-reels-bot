"""Trusted local GLB import, animation and studio camera for V9.4 Blender stage."""
import bpy,json,sys,math
from mathutils import Vector
args=sys.argv[sys.argv.index('--')+1:];out,asset,action=args[:3];width,height,fps,count=map(int,args[3:7])
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=asset)
meshes=[o for o in bpy.context.scene.objects if o.type=='MESH'];rigs=[o for o in bpy.context.scene.objects if o.type=='ARMATURE']
if not meshes:raise RuntimeError('no mesh in imported asset')
if action:
 matches=[a for a in bpy.data.actions if a.name==action or a.name.startswith(action+'.')]
 if not rigs or not matches:raise RuntimeError('requested rig action is unavailable')
 for r in rigs:
  r.animation_data_create();r.animation_data.action=matches[0]
s=bpy.context.scene;s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=8;s.render.resolution_x=width;s.render.resolution_y=height;s.render.resolution_percentage=100;s.render.fps=fps;s.frame_start=1;s.frame_end=count
s.render.image_settings.file_format='PNG';s.render.filepath=out+'/frame_'
bpy.context.view_layer.update();pts=[o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box];lo=Vector(tuple(min(v[i] for v in pts) for i in range(3)));hi=Vector(tuple(max(v[i] for v in pts) for i in range(3)));center=(lo+hi)/2;size=max((hi-lo).length,.1)
s.world.color=(.05,.06,.085)
# Preserve imported node-based PBR materials; use simple studio environment and lights.
def light(offset,energy,color):
 bpy.ops.object.light_add(type='AREA',location=center+Vector(offset)*size);l=bpy.context.object;l.data.energy=energy*size*size;l.data.size=size*1.6;l.data.color=color;l.rotation_euler=(center-l.location).to_track_quat('-Z','Y').to_euler()
light((1.5,-2,2.5),600,(1,.78,.63));light((-2,-1,1.2),400,(.48,.72,1));light((0,2,2),700,(1,.8,.55))
bpy.ops.object.camera_add();cam=bpy.context.object;s.camera=cam;cam.data.lens=42;cam.data.dof.use_dof=True;cam.data.dof.focus_distance=size*2.9;cam.data.dof.aperture_fstop=5.6
for frame,offset in [(1,(1.5,-2.8,1.0)),(count,(-.8,-3.0,.85))]:
 cam.location=center+Vector(offset)*size;cam.rotation_euler=(center-cam.location).to_track_quat('-Z','Y').to_euler();cam.keyframe_insert(data_path='location',frame=frame);cam.keyframe_insert(data_path='rotation_euler',frame=frame)
def pose_values(frame):
 s.frame_set(frame);bpy.context.view_layer.update()
 return [float(v) for r in rigs for bone in r.pose.bones for row in bone.matrix for v in row]
first=pose_values(1);last=pose_values(count);pose_changed=bool(first) and len(first)==len(last) and any(abs(a-b)>1e-5 for a,b in zip(first,last))
s.frame_set(1)
with open(out+'/import_report.json','w') as f:json.dump({'meshes':len(meshes),'armatures':len(rigs),'action_selected':bool(action),'pose_changed':pose_changed,'available_actions':[a.name for a in bpy.data.actions]},f)
bpy.ops.render.render(animation=True)
