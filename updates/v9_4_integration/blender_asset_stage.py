"""Execute one Director-selected trusted GLB scene with the original Blender."""
import hashlib,json,os,re,struct,subprocess
from pathlib import Path
from sequence_assembly import inside,sha

def validate_glb(path):
 data=path.read_bytes()
 if len(data)<20 or len(data)>250_000_000:raise ValueError('invalid GLB size')
 magic,version,total=struct.unpack_from('<4sII',data)
 if magic!=b'glTF' or version!=2 or total!=len(data):raise ValueError('invalid GLB header')
 n,kind=struct.unpack_from('<II',data,12)
 if kind!=0x4E4F534A or n>len(data)-20:raise ValueError('invalid GLB JSON')
 doc=json.loads(data[20:20+n])
 for section in ('buffers','images'):
  for x in doc.get(section,[]):
   uri=x.get('uri')
   if uri is not None and (not isinstance(uri,str) or not uri.startswith('data:')):raise ValueError('external GLB resource forbidden')
 return doc

def run(job,state,save,scene_id,blender,ffmpeg,ffprobe):
 if not isinstance(scene_id,str) or not re.fullmatch('[A-Za-z0-9_-]{1,64}',scene_id):raise ValueError('invalid scene id')
 planfile=job/'scene_plan.json';record=state['stages'].get('scene_plan')
 if not record or planfile.is_symlink() or not planfile.is_file() or sha(planfile)!=record.get('sha256'):raise ValueError('verified scene plan required')
 plan=json.loads(planfile.read_text());scene=next((x for x in plan['scenes'] if x['id']==scene_id),None)
 if not scene or scene.get('selected_engine')!='blender' or scene.get('preset')!='trusted_glb' or scene.get('blockers'):raise ValueError('scene is not executable by trusted GLB adapter')
 spec=scene['specification'];asset=spec['assets'][0];model=inside(job,asset['reference'])
 if model.suffix.lower()!='.glb' or sha(model)!=asset['sha256']:raise ValueError('model hash or format mismatch')
 validate_glb(model)
 action=spec.get('animation',[{}])[0].get('action','') if spec.get('animation') else ''
 if not isinstance(action,str) or len(action)>80 or '\x00' in action:raise ValueError('invalid action')
 for binary in (blender,ffmpeg,ffprobe):
  if not Path(binary).is_absolute() or not Path(binary).is_file() or not os.access(binary,os.X_OK):raise ValueError('trusted executable required')
 frames=scene['end_frame']-scene['start_frame']
 if not 2<=frames<=1800:raise ValueError('frame count out of range')
 root=job/'director_scenes'
 if root.is_symlink():raise ValueError('unsafe scene root')
 root.mkdir(mode=0o700,exist_ok=True);dest=root/scene_id;key='director_scene_'+scene_id
 script=Path(__file__).with_name('blender_asset_scene.py')
 identity=hashlib.sha256(json.dumps({'scene':scene['specification'],'width':plan['width'],'height':plan['height'],'fps':plan['fps'],'asset':asset['sha256'],'script':sha(script),'adapter':sha(Path(__file__)),'blender':sha(Path(blender)),'ffmpeg':sha(Path(ffmpeg)),'ffprobe':sha(Path(ffprobe))},sort_keys=True).encode()).hexdigest()
 old=state['stages'].get(key)
 if old:
  out=inside(job,old['artifact'])
  if old.get('fingerprint')!=identity or sha(out)!=old['sha256']:raise ValueError('existing scene differs')
  return {'status':'PARTIAL','scene':'REUSED','artifact':old['artifact']}
 if dest.exists() or dest.is_symlink():raise ValueError('untracked scene directory')
 dest.mkdir(mode=0o700);env={'PATH':'/usr/bin:/bin','HOME':str(dest),'BLENDER_USER_CONFIG':str(dest),'OMP_NUM_THREADS':'2','LANG':'C.UTF-8'}
 def execute(cmd,timeout):
  result=subprocess.run(cmd,cwd=dest,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
  if result.returncode:raise ValueError('trusted Blender scene failed; retained for inspection')
  return result
 execute([blender,'--background','--factory-startup','--disable-autoexec','--threads','2','--python',str(script.resolve()),'--',str(dest),str(model),action,str(plan['width']),str(plan['height']),str(plan['fps']),str(frames)],1800)
 report=json.loads((dest/'import_report.json').read_text())
 if not report.get('meshes') or (action and (not report.get('armatures') or not report.get('action_selected'))):raise ValueError('imported animation not verified')
 out=dest/'scene.mp4';execute([ffmpeg,'-v','error','-nostdin','-n','-framerate',str(plan['fps']),'-i',str(dest/'frame_%04d.png'),'-frames:v',str(frames),'-c:v','libx264','-pix_fmt','yuv420p',str(out)],600)
 probe=json.loads(execute([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames','-of','json',str(out)],60).stdout)['streams'][0]
 if probe.get('width')!=plan['width'] or probe.get('height')!=plan['height'] or int(probe.get('nb_read_frames',0))!=frames:raise ValueError('scene probe mismatch')
 execute([ffmpeg,'-v','error','-nostdin','-i',str(out),'-map','0:v:0','-f','null','-'],600)
 relative=out.relative_to(job).as_posix();state['stages'][key]={'status':'PARTIAL','artifact':relative,'sha256':sha(out),'fingerprint':identity,'frames':frames,'armatures':report['armatures'],'action_selected':report['action_selected'],'pose_changed':report.get('pose_changed',False),'scope':'trusted GLB Blender render; visual and editorial review not performed'};save()
 return {'status':'PARTIAL','scene':'CREATED','artifact':relative,'frames':frames,'armatures':report['armatures'],'action_selected':report['action_selected'],'pose_changed':report.get('pose_changed',False),'technical_decode':'PASS'}
