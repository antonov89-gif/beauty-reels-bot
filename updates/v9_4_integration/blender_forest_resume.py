"""Bounded, resumable CPU Blender forest rendering for trusted local assets.

One call renders at most max_frames. Each PNG has a contract and hash marker.
EEVEE is explicit and fails closed if unsupported; it never falls back silently.
"""
import hashlib,json,os,re,subprocess,uuid
from pathlib import Path
from sequence_assembly import inside,sha
from blender_asset_stage import validate_glb
import frame_checkpoint as cp

def run(job,state,save,scene_id,blender,ffmpeg,ffprobe,engine='cycles',max_frames=20):
 if not isinstance(scene_id,str) or not re.fullmatch('[A-Za-z0-9_-]{1,64}',scene_id) or engine not in ('cycles','eevee') or type(max_frames) is not int or not 1<=max_frames<=120:raise ValueError('invalid render options')
 p=job/'scene_plan.json';rec=state.get('stages',{}).get('scene_plan')
 if not rec or p.is_symlink() or not p.is_file() or sha(p)!=rec.get('sha256'):raise ValueError('verified scene plan required')
 plan=json.loads(p.read_text());scene=next((s for s in plan['scenes'] if s['id']==scene_id),None)
 if not scene or scene.get('selected_engine')!='blender' or scene.get('preset')!='lantern_forest' or scene.get('blockers'):raise ValueError('unsupported forest scene')
 spec=scene['specification'];frames=scene['end_frame']-scene['start_frame']
 from scene_director import compile_plan
 candidate={'schema':'v94-scenes/1','fps':plan['fps'],'width':plan['width'],'height':plan['height'],'scenes':[{**spec,'start_frame':0,'end_frame':frames}]}
 if compile_plan(candidate)['scenes'][0]['blockers'] or not 2<=frames<=1800:raise ValueError('invalid forest specification')
 asset=spec['assets'][0];model=inside(job,asset['reference'])
 if model.suffix.lower()!='.glb' or sha(model)!=asset['sha256']:raise ValueError('model hash or format mismatch')
 validate_glb(model)
 for binary in (blender,ffmpeg,ffprobe):
  if not Path(binary).is_absolute() or not Path(binary).is_file() or not os.access(binary,os.X_OK):raise ValueError('trusted executable required')
 script=Path(__file__).with_name('blender_forest_scene.py');helper=Path(__file__).with_name('frame_checkpoint.py')
 identity=hashlib.sha256(json.dumps({'scene':spec,'width':plan['width'],'height':plan['height'],'fps':plan['fps'],'asset':asset['sha256'],'script':sha(script),'adapter':sha(Path(__file__)),'frame_helper':sha(helper),'glb_validator':sha(Path(__file__).with_name('blender_asset_stage.py')),'blender':sha(Path(blender)),'ffmpeg':sha(Path(ffmpeg)),'ffprobe':sha(Path(ffprobe)),'engine':engine},sort_keys=True).encode()).hexdigest()
 key='director_scene_'+scene_id;old=state['stages'].get(key)
 if old:
  video=inside(job,old['artifact'])
  if old.get('fingerprint')!=identity or sha(video)!=old.get('sha256'):raise ValueError('scene checkpoint differs')
  return {'status':'PARTIAL','scene':'REUSED','frames_completed':frames,'frames_total':frames}
 root=job/'director_scenes'
 if root.is_symlink():raise ValueError('unsafe scene root')
 root.mkdir(mode=0o700,exist_ok=True);dest=root/scene_id
 if dest.is_symlink():raise ValueError('unsafe scene directory')
 if not dest.exists():dest.mkdir(mode=0o700)
 elif not (dest/'frames'/'contract.json').is_file():raise ValueError('untracked scene directory')
 contract=cp.initialize(dest/'frames',identity,plan['width'],plan['height'],frames)
 def completed():return [n for n in range(1,frames+1) if cp.verify(dest/'frames',n,contract)]
 done=completed();done_set=set(done);missing=[n for n in range(1,frames+1) if n not in done_set]
 env={'PATH':'/usr/bin:/bin','HOME':str(dest),'BLENDER_USER_CONFIG':str(dest),'OMP_NUM_THREADS':'2','LANG':'C.UTF-8'}
 def execute(cmd,timeout):
  r=subprocess.run(cmd,cwd=dest,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
  if r.returncode:
   log=dest/('render_error_'+uuid.uuid4().hex+'.log')
   with log.open('xb') as f:f.write(r.stdout[-20000:]+b'\n'+r.stderr[-20000:])
   raise ValueError('bounded render failed; completed frames and private diagnostics retained')
  return r
 if missing:
  start=missing[0];end=min(frames,start+max_frames-1)
  actions=[x['action'] for x in spec['characters']];shot=spec['environment']['shot']
  execute([blender,'--background','--factory-startup','--disable-autoexec','--threads','2','--python',str(script.resolve()),'--',str(dest),str(model),shot,json.dumps(actions),str(plan['width']),str(plan['height']),str(plan['fps']),str(frames),engine,str(start),str(end),identity],1800)
  done=completed()
  if len(done)<frames:return {'status':'PARTIAL','scene':'IN_PROGRESS','frames_completed':len(done),'frames_total':frames,'engine':engine}
 reportpath=dest/'import_report.json'
 if reportpath.is_symlink() or not reportpath.is_file():raise ValueError('import report missing')
 report=json.loads(reportpath.read_text());actions=[x['action'] for x in spec['characters']]
 if report.get('characters')!=len(actions) or report.get('armatures',0)<len(actions) or report.get('actions')!=actions:raise ValueError('character import or actions not verified')
 out=dest/'scene.mp4';marker=dest/'scene_complete.json'
 if marker.is_symlink() or out.is_symlink():raise ValueError('unsafe encoded scene')
 if marker.exists():
  info=json.loads(marker.read_text())
  if info.get('identity')!=identity or not re.fullmatch(r'encoded_[0-9a-f]{32}\.mp4',info.get('pending','')) or not re.fullmatch('[0-9a-f]{64}',info.get('sha256','')):raise ValueError('invalid encoded scene checkpoint')
  pending=dest/info['pending']
  if not out.exists():
   if pending.is_symlink() or not pending.is_file() or sha(pending)!=info['sha256']:raise ValueError('pending video changed')
   os.link(pending,out,follow_symlinks=False);cp._sync_dir(dest)
  if not out.is_file() or sha(out)!=info['sha256']:raise ValueError('encoded video changed')
 else:
  if out.exists():raise ValueError('untracked scene video')
  pending=dest/('encoded_'+uuid.uuid4().hex+'.mp4')
  execute([ffmpeg,'-v','error','-nostdin','-n','-framerate',str(plan['fps']),'-i',str(dest/'frames/frame_%04d.png'),'-frames:v',str(frames),'-c:v','libx264','-pix_fmt','yuv420p',str(pending)],600)
  info={'identity':identity,'pending':pending.name,'sha256':sha(pending)}
  with pending.open('rb') as f:os.fsync(f.fileno())
  cp._json_new(marker,info)
  os.link(pending,out,follow_symlinks=False);cp._sync_dir(dest)
 stream=json.loads(execute([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames,avg_frame_rate','-of','json',str(out)],90).stdout)['streams'][0]
 if stream.get('width')!=plan['width'] or stream.get('height')!=plan['height'] or int(stream.get('nb_read_frames',0))!=frames or stream.get('avg_frame_rate')!=str(plan['fps'])+'/1':raise ValueError('scene output mismatch')
 execute([ffmpeg,'-v','error','-nostdin','-i',str(out),'-map','0:v:0','-f','null','-'],600)
 relative=out.relative_to(job).as_posix();state['stages'][key]={'status':'PARTIAL','artifact':relative,'sha256':sha(out),'fingerprint':identity,'frames':frames,'characters':report['characters'],'actions':actions,'pose_changed':report.get('pose_changed'),'engine':engine,'scope':'checkpointed forest render; artistic review pending'};save()
 return {'status':'PARTIAL','scene':'CREATED','frames_completed':frames,'frames_total':frames,'engine':engine,'technical_decode':'PASS'}
