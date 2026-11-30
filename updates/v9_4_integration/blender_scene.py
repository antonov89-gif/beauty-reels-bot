"""Trusted procedural scene, run by Blender with factory startup and autoexec disabled.

Only validated command-line numbers and a private destination enter this script.
No imported models, external scripts, textures, network, credentials or plugins.
"""
import bpy, math, sys
from mathutils import Vector
args=sys.argv[sys.argv.index('--')+1:]
output,width,height,fps,count=args[0],int(args[1]),int(args[2]),int(args[3]),int(args[4])
s=bpy.context.scene
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=8
s.render.resolution_x=width;s.render.resolution_y=height;s.render.resolution_percentage=100;s.render.fps=fps;s.frame_start=1;s.frame_end=count
s.world.color=(0.025,0.035,0.07)
s.render.image_settings.file_format='PNG';s.render.filepath=output+'/frame_'
s.view_settings.view_transform='AgX' if 'AgX' in s.view_settings.bl_rna.properties['view_transform'].enum_items.keys() else 'Standard'
def mat(name,color,metallic=0,rough=.4):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True
 bs=m.node_tree.nodes.get('Principled BSDF');bs.inputs['Base Color'].default_value=(*color,1);bs.inputs['Metallic'].default_value=metallic;bs.inputs['Roughness'].default_value=rough
 return m
def sphere(name,loc,scale,material):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=24,ring_count=16,location=loc);o=bpy.context.object;o.name=name;o.scale=scale;o.data.materials.append(material);bpy.ops.object.shade_smooth();return o
def cube(name,loc,scale,material):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.scale=scale;o.data.materials.append(material)
 bevel=o.modifiers.new('Soft edges','BEVEL');bevel.width=.12;bevel.segments=3;o.modifiers.new('Normals','WEIGHTED_NORMAL');return o
navy=mat('midnight',(0.025,0.055,0.12),.15); gold=mat('warm accent',(0.95,.42,.08),.45,.25); teal=mat('teal',(0.025,.5,.56),.22); white=mat('eyes',(0.8,.9,.94));black=mat('pupils',(.008,.01,.02))
cube('floor',(0,0,-1.4),(18,18,.3),navy)
# Construct an expressive, stylized character from independently animated objects.
body=cube('body',(0,0,0),(1.1,.65,1.3),teal)
head=sphere('head',(0,-.04,1.15),(.7,.55,.68),gold)
for x in (-.25,.25):
 sphere('eye',(x,-.555,1.27),(.12,.08,.15),white)
 sphere('pupil',(x,-.625,1.27),(.05,.035,.07),black)
for x in (-.7,.7):
 arm=sphere('arm',(x,0,.15),(.16,.2,.62),teal)
 for f,a in [(1,0),(max(2,count//2),(.35 if x>0 else -.35)),(count,0)]:
  arm.rotation_euler[1]=a;arm.keyframe_insert(data_path='rotation_euler',frame=f)
for x in (-.3,.3):sphere('foot',(x,-.08,-.88),(.24,.32,.25),navy)
for i in range(5):
 o=sphere('orbit_%d'%i,(1.8*math.cos(i*1.25),.45,1.0+1.5*math.sin(i*1.25)),(.12,.12,.12),gold)
 for f in (1,count):
  a=i*1.25+(f-1)/max(1,count-1)*1.1;o.location=(1.8*math.cos(a),.45,1+1.5*math.sin(a));o.keyframe_insert(data_path='location',frame=f)
def light(loc,energy,size,color):
 bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.data.energy=energy;o.data.shape='DISK';o.data.size=size;o.data.color=color;o.rotation_euler=(Vector((0,0,.5))-o.location).to_track_quat('-Z','Y').to_euler()
light((3,-5,6),650,5,(1,.76,.55));light((-4,-2,3),450,4,(.3,.65,1));light((0,4,5),950,3,(1,.65,.22))
bpy.ops.object.camera_add();cam=bpy.context.object;s.camera=cam;cam.data.lens=42
for f,loc in [(1,(3,-7,2.7)),(count,(-2.3,-7,2.2))]:
 cam.location=loc;cam.rotation_euler=(Vector((0,0,.45))-cam.location).to_track_quat('-Z','Y').to_euler();cam.keyframe_insert(data_path='location',frame=f);cam.keyframe_insert(data_path='rotation_euler',frame=f)
bpy.ops.render.render(animation=True)
