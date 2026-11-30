"""Optional fixed storybook forest adapter for a trusted, hash-verified GLB.

Rendering trusted GLB is not a sandbox for untrusted files. This narrow preset
is not a general scene editor, a hand-contact solver or a lip-sync system.
"""
import hashlib,json,os,re,subprocess
from pathlib import Path
from sequence_assembly import inside,sha
from blender_asset_stage import validate_glb

def run(job,state,save,scene_id,blender,ffmpeg,ffprobe):
 if not isinstance(scene_id,str) or not re.fullmatch('[A-Za-z0-9_-]{1,64}',scene_id):raise ValueError('invalid scene id')
 planfile=job/'scene_plan.json';rec=state.get('stages',{}).get('scene_plan')
 if not rec or planfile.is_symlink() or not planfile.is_file() or sha(planfile)!=rec.get('sha256'):raise ValueError('verified scene plan required')
 plan=json.loads(planfile.read_text());scene=next((s for s in plan['scenes'] if s['id']==scene_id),None)
 if not scene or scene.get('selected_engine')!='blender' or scene.get('preset')!='lantern_forest' or scene.get('blockers'):raise ValueError('unsupported forest scene')
 # Recompile to reject a forged or stale plan even when its recorded hash matches.
 from scene_director import compile_plan
 spec=scene['specification'];source={'schema':'v94-scenes/1','fps':plan['fps'],'width':plan['width'],'height':plan['height'],'scenes':[{**spec,'start_frame':0,'end_frame':scene['end_frame']-scene['start_frame']}]}
 if compile_plan(source)['scenes'][0]['blockers']:raise ValueError('forest scene specification invalid')
 asset=spec['assets'][0];model=inside(job,asset['reference'])
 if model.suffix.lower()!='.glb' or sha(model)!=asset['sha256']:raise ValueError('model hash or format mismatch')
 validate_glb(model)
 for binary in (blender,ffmpeg,ffprobe):
  if not Path(binary).is_absolute() or not Path(binary).is_file() or not os.access(binary,os.X_OK):raise ValueError('trusted executable required')
 frames=scene['end_frame']-scene['start_frame']
 if not 2<=frames<=1800:raise ValueError('frame count out of range')
 script=Path(__file__).with_name('blender_forest_scene.py')
 fingerprint=hashlib.sha256(json.dumps({'scene':spec,'width':plan['width'],'height':plan['height'],'fps':plan['fps'],'asset':asset['sha256'],'script':sha(script),'adapter':sha(Path(__file__)),'glb_validator':sha(Path(__file__).with_name('blender_asset_stage.py')),'blender':sha(Path(blender)),'ffmpeg':sha(Path(ffmpeg)),'ffprobe':sha(Path(ffprobe))},sort_keys=True).encode()).hexdigest()
 root=job/'director_scenes'
 if root.is_symlink():raise ValueError('unsafe scene root')
 root.mkdir(mode=0o700,exist_ok=True);dest=root/scene_id;key='director_scene_'+scene_id;old=state['stages'].get(key)
 if old:
  file=inside(job,old['artifact'])
  if old.get('fingerprint')!=fingerprint or sha(file)!=old.get('sha256'):raise ValueError('existing scene differs')
  return {'status':'PARTIAL','scene':'REUSED','artifact':old['artifact']}
 if dest.exists() or dest.is_symlink():raise ValueError('untracked scene directory')
 dest.mkdir(mode=0o700);env={'PATH':'/usr/bin:/bin','HOME':str(dest),'BLENDER_USER_CONFIG':str(dest),'OMP_NUM_THREADS':'2','LANG':'C.UTF-8'}
 def execute(cmd,timeout):
  result=subprocess.run(cmd,cwd=dest,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
  if result.returncode:
   # Local private diagnostic only, never automatically included in Actions logs.
   with (dest/'stage_error.txt').open('xb') as f:f.write(result.stderr[-12000:])
   raise ValueError('forest scene failed; private diagnostic retained')
  return result
 actions=[x['action'] for x in spec['characters']];shot=spec['environment']['shot']
 execute([blender,'--background','--factory-startup','--disable-autoexec','--threads','2','--python',str(script.resolve()),'--',str(dest),str(model),shot,json.dumps(actions),str(plan['width']),str(plan['height']),str(plan['fps']),str(frames)],1800)
 report=json.loads((dest/'import_report.json').read_text())
 if report.get('characters')!=len(actions) or report.get('armatures',0)<len(actions) or report.get('actions')!=actions:raise ValueError('character import or action selection not verified')
 out=dest/'scene.mp4';execute([ffmpeg,'-v','error','-nostdin','-n','-framerate',str(plan['fps']),'-i',str(dest/'frame_%04d.png'),'-frames:v',str(frames),'-c:v','libx264','-pix_fmt','yuv420p',str(out)],600)
 stream=json.loads(execute([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames','-of','json',str(out)],60).stdout)['streams'][0]
 if stream.get('width')!=plan['width'] or stream.get('height')!=plan['height'] or int(stream.get('nb_read_frames',0))!=frames:raise ValueError('scene probe mismatch')
 execute([ffmpeg,'-v','error','-nostdin','-i',str(out),'-map','0:v:0','-f','null','-'],600)
 relative=out.relative_to(job).as_posix();state['stages'][key]={'status':'PARTIAL','artifact':relative,'sha256':sha(out),'fingerprint':fingerprint,'frames':frames,'characters':report['characters'],'actions':actions,'pose_changed':report.get('pose_changed'),'scope':'fixed forest preset; interaction and visual quality require review'};save()
 return {'status':'PARTIAL','scene':'CREATED','artifact':relative,'frames':frames,'characters':report['characters'],'pose_changed':report.get('pose_changed'),'technical_decode':'PASS'}
