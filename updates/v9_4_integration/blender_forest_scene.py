"""Fixed, local storybook forest scene for a trusted rigged GLB, Blender only.

No user-authored code or external resources are loaded. Shot timing is provisional;
this preset is not a general Blender scene editor or a lip-sync implementation.
"""
import bpy,json,math,random,sys
from mathutils import Vector

args=sys.argv[sys.argv.index('--')+1:]
out,asset,shot,actions_json=args[:4]
width,height,fps,count=map(int,args[4:8])
resume=len(args)>8
if resume:
 if len(args)!=12 or args[8] not in ('cycles','eevee'):raise RuntimeError('invalid resumable render options')
 engine=args[8];first_frame,last_frame=map(int,args[9:11]);identity=args[11]
 if not 1<=first_frame<=last_frame<=count:raise RuntimeError('invalid frame range')
actions=json.loads(actions_json)
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
s=bpy.context.scene
if resume and engine=='eevee':
 s.render.engine='BLENDER_EEVEE_NEXT' if bpy.app.version >= (4,2,0) else 'BLENDER_EEVEE'
 if hasattr(s,'eevee'):s.eevee.taa_render_samples=16
else:
 s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=4
s.render.resolution_x=width;s.render.resolution_y=height;s.render.resolution_percentage=100;s.render.fps=fps;s.frame_start=1;s.frame_end=count
s.render.image_settings.file_format='PNG';s.render.filepath=out+'/frame_'
s.world.use_nodes=True
background=s.world.node_tree.nodes.get('Background');background.inputs['Color'].default_value=(.025,.045,.10,1);background.inputs['Strength'].default_value=.35

def material(name,color,metallic=0,roughness=.65,emission=None):
 m=bpy.data.materials.new(name);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Metallic'].default_value=metallic;p.inputs['Roughness'].default_value=roughness
 if emission:
  key='Emission Color' if 'Emission Color' in p.inputs else 'Emission';p.inputs[key].default_value=(*color,1);p.inputs['Emission Strength'].default_value=emission
 return m

def mat(obj,m):obj.data.materials.append(m);return obj

def cube(name,loc,scale,material):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=scale;mat(o,material);return o

def cone(name,loc,radius,depth,material):
 bpy.ops.mesh.primitive_cone_add(vertices=8,radius1=radius,radius2=.05,depth=depth,location=loc);o=bpy.context.object;o.name=name;mat(o,material);return o

def area(loc,energy,size,color,target=(0,0,1)):
 bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.data.energy=energy;o.data.size=size;o.data.color=color;o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()

floor=material('Forest floor',(.045,.105,.09));wood=material('Tree bark',(.12,.071,.045));leaves=material('Pine needles',(.025,.15,.11));leaves2=material('Pine blue',(.035,.12,.18));stone=material('Stones',(.15,.20,.23));water=material('River reflections',(.035,.16,.21),.65,.16);metal=material('Lantern metal',(.22,.15,.06),.75,.28);glow=material('Lantern light',(.95,.48,.08) if shot in ('offer','home') else (.08,.10,.12),0,.35,1.5 if shot in ('offer','home') else None)
cube('Ground',(0,0,-.13),(32,32,.2),floor)
random.seed(53)
for i in range(28):
 x=random.uniform(-10,10);y=random.uniform(3.5,13)
 if abs(x)<2.4 and y<6:continue
 z=random.uniform(3.4,5.5);h=random.uniform(2.8,4.0)
 cone('Trunk',(x,y,h*.3),.23,h*.6,wood)
 cone('Pine lower',(x,y,h*.7),random.uniform(.8,1.2),h*.9,leaves if i%2 else leaves2)
 cone('Pine upper',(x,y,h*1.05),random.uniform(.6,.9),h*.75,leaves if i%2 else leaves2)
if shot=='river':
 cube('River',(0,0,-.005),(32,3,.04),water)
 for i in range(8):
  bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1,radius=.45,location=(-2+i*.65,(i%2-.5)*.7,.08));o=bpy.context.object;o.scale=(1.1,.8,.3);mat(o,stone)
area((2,-5,7),550,5,(.48,.67,1));area((-5,1,6),440,5,(.25,.44,1));area((1,6,5),850,4,(1,.5,.22))

actors=[];rigsets=[];actor_meshes=[];mesh_count=0
for idx,action in enumerate(actions):
 before=set(bpy.context.scene.objects);before_actions=set(bpy.data.actions);bpy.ops.import_scene.gltf(filepath=asset)
 imported=set(bpy.context.scene.objects)-before;meshes=[o for o in imported if o.type=='MESH'];rigs=[o for o in imported if o.type=='ARMATURE']
 if not meshes or not rigs:raise RuntimeError('asset needs a mesh and rig')
 # Each import has its own animation slots: never bind a later rig to the
 # first import's action, even when the shared base name is identical.
 matches=[a for a in set(bpy.data.actions)-before_actions if a.name==action or a.name.startswith(action+'.')]
 if not matches:raise RuntimeError('action not found')
 for rig in rigs:rig.animation_data_create();rig.animation_data.action=matches[0]
 bpy.context.view_layer.update();pts=[o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
 lo=Vector(tuple(min(v[i] for v in pts) for i in range(3)));hi=Vector(tuple(max(v[i] for v in pts) for i in range(3)));scale=2.0/max((hi-lo).length,.01)
 ctrl=bpy.data.objects.new('Character_'+str(idx+1),None);s.collection.objects.link(ctrl)
 for o in imported:
  if o.parent not in imported:o.parent=ctrl
 ctrl.scale=(scale,)*3;ctrl.location=(-.5 if idx==0 else .5,0 if idx==0 else .35,-lo.z*scale)
 if shot in ('walk','river','home'):
  ctrl.location.y=-.45;ctrl.keyframe_insert(data_path='location',frame=1)
  ctrl.location.y=1.15;ctrl.keyframe_insert(data_path='location',frame=count)
 else:
  ctrl.keyframe_insert(data_path='location',frame=1)
  if shot=='offer' and idx==0:
   ctrl.location.x=-.35;ctrl.keyframe_insert(data_path='location',frame=count)
 actors.append(ctrl);rigsets.append(rigs);actor_meshes.extend(meshes);mesh_count+=len(meshes)

# A deliberately simple prop follows the hero on journeys. In the offer beat it
# moves between characters; this is staged interaction, not hand-contact proof.
lantern=cube('Lantern glass',(-.1,-.6,.46),(.22,.22,.30),glow)
for suffix,z in (('base',.29),('cap',.63)):
 part=cube('Lantern '+suffix,(-.1,-.6,z),(.27,.27,.045),metal)
 part.parent=lantern;part.matrix_parent_inverse=lantern.matrix_world.inverted()
if shot in ('walk','river','home'):
 lantern.location.y=-.65;lantern.keyframe_insert(data_path='location',frame=1);lantern.location.y=.95;lantern.keyframe_insert(data_path='location',frame=count)
elif shot=='offer':
 lantern.location.x=-.35;lantern.keyframe_insert(data_path='location',frame=1);lantern.location.x=.45;lantern.keyframe_insert(data_path='location',frame=count)
if shot in ('offer','home'):
 bpy.ops.object.light_add(type='POINT',location=(0,-.7,1.35));warm=bpy.context.object;warm.data.energy=110;warm.data.color=(1,.43,.10)

bpy.ops.object.camera_add();cam=bpy.context.object;s.camera=cam;cam.data.lens=42;cam.data.dof.use_dof=True;cam.data.dof.focus_distance=5.0;cam.data.dof.aperture_fstop=8.0
views={'hook':((1.8,-4.8,2.2),(1.4,-4.2,2.0)), 'walk':((3.0,-4.4,2.0),(2.4,-3.9,1.9)), 'river':((3.6,-4.0,2.5),(3.0,-3.5,2.3)), 'pause':((2.0,-5.1,2.6),(1.5,-4.5,2.2)), 'meeting':((2.2,-5.2,2.3),(1.8,-4.7,2.1)), 'offer':((2.0,-4.8,2.1),(1.6,-4.3,1.9)), 'home':((1.8,-4.8,2.4),(3.0,-6.5,3.5))}
for frame,pos in ((1,views[shot][0]),(count,views[shot][1])):
 # Aim at the evaluated characters, not a fixed world point: imported rigs
 # need not be centred at the origin. This remains a provisional composition.
 target=Vector((0,.3,1))
 if resume:
  s.frame_set(frame);bpy.context.view_layer.update();deps=bpy.context.evaluated_depsgraph_get()
  points=[evaluated.matrix_world @ Vector(c) for obj in actor_meshes for evaluated in [obj.evaluated_get(deps)] for c in evaluated.bound_box]
  if not points:raise RuntimeError('character bounds unavailable')
  target=Vector(tuple((min(p[i] for p in points)+max(p[i] for p in points))/2 for i in range(3)))
 cam.location=pos;cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler();cam.keyframe_insert(data_path='location',frame=frame);cam.keyframe_insert(data_path='rotation_euler',frame=frame)
def pose(rigs,frame):
 s.frame_set(frame);bpy.context.view_layer.update();return [float(v) for r in rigs for bone in r.pose.bones for row in bone.matrix for v in row]
changed=[]
for rigs in rigsets:
 first=pose(rigs,1);middle=pose(rigs,max(2,count//2));changed.append(bool(first) and len(first)==len(middle) and any(abs(a-b)>1e-5 for a,b in zip(first,middle)))
s.frame_set(1)
report={'meshes':mesh_count,'characters':len(actors),'armatures':sum(map(len,rigsets)),'actions':actions,'pose_changed':changed,'shot':shot,'prop':'staged_lantern'}
if resume:
 import os,sys,tempfile
 from pathlib import Path
 sys.path.insert(0,str(Path(__file__).resolve().parent))
 import frame_checkpoint as checkpoints
 target=Path(out);record=target/'import_report.json'
 if record.is_symlink():raise RuntimeError('unsafe import report')
 if record.exists():
  if json.loads(record.read_text())!=report:raise RuntimeError('import report changed')
 else:
  with record.open('x') as f:json.dump(report,f)
 frames=target/'frames';contract=checkpoints.initialize(frames,identity,width,height,count)
 s.render.use_file_extension=False
 for number in range(first_frame,last_frame+1):
  if checkpoints.verify(frames,number,contract):continue
  fd,name=tempfile.mkstemp(prefix='pending_',suffix='.png',dir=frames)
  os.close(fd)
  # tempfile random suffix is not necessarily hexadecimal; claim a controlled
  # unique name without overwriting anything before Blender writes the file.
  import uuid
  pending=frames/('pending_'+uuid.uuid4().hex+'.png')
  os.link(name,pending);os.unlink(name)
  s.frame_set(number);s.render.filepath=str(pending);bpy.ops.render.render(write_still=True)
  checkpoints.register(frames,number,contract,pending)
else:
 with open(out+'/import_report.json','w') as f:json.dump(report,f)
 bpy.ops.render.render(animation=True)
