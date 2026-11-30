"""Assemble pre-rendered approved scenes through pinned original OpenMontage.

Trusted local media only. This is silent assembly, not automatic scene rendering,
narration, subtitle generation, audio design or editorial QA.
"""
import hashlib,json,os,re,subprocess,sys,tempfile
from pathlib import Path
PIN='2e003e65fa99a0f329478a2c1cdcf26bc481933a'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def inside(job,name):
 if not isinstance(name,str):raise ValueError('invalid asset path')
 rel=Path(name)
 if rel.is_absolute() or '..' in rel.parts or not rel.parts:raise ValueError('unsafe asset path')
 p=job/rel
 if any(x.is_symlink() for x in (p,*list(p.parents)[:len(rel.parts)-1])) or not p.is_file() or not p.resolve().is_relative_to(job.resolve()):raise ValueError('unsafe asset')
 return p.resolve()
def run(job,state,save,manifest_path,repo,ffmpeg,ffprobe):
 info=state.get('stages',{}).get('scene_plan');p=job/'scene_plan.json'
 if not info or p.is_symlink() or not p.is_file() or sha(p)!=info.get('sha256'):raise ValueError('verified scene plan required')
 plan=json.loads(p.read_text());m=Path(manifest_path)
 if m.is_symlink() or not m.is_file() or m.stat().st_size>1000000:raise ValueError('unsafe clip manifest')
 data=json.loads(m.read_text());rows=data.get('clips') if isinstance(data,dict) else None;scenes=plan.get('scenes',[])
 if not isinstance(rows,list) or len(rows)!=len(scenes) or len(rows)<2:raise ValueError('one clip per scene, minimum two, required')
 if any('transition_not_implemented' in scene.get('blockers',[]) for scene in scenes):raise ValueError('only cut transitions are supported')
 for e in (ffmpeg,ffprobe):
  if not Path(e).is_absolute() or not Path(e).is_file() or not os.access(e,os.X_OK):raise ValueError('trusted executables required')
 repo=Path(repo)
 if not repo.is_absolute() or repo.is_symlink() or not repo.is_dir() or (repo/'.env').exists() or (repo/'.env').is_symlink():raise ValueError('unsafe OpenMontage repository')
 def git(*args):return subprocess.run(['git','-C',str(repo),*args],env={'PATH':'/usr/bin:/bin','HOME':'/tmp'},stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=20,check=True).stdout.strip()
 if git('rev-parse','HEAD')!=PIN or git('status','--porcelain','--untracked-files=all') or not re.search(r'github\.com[:/]OpenMontageInc/OpenMontage(?:\.git)?$',git('config','--get','remote.origin.url'),re.I):raise ValueError('original OpenMontage provenance not verified')
 clips=[];hashes=[]
 for scene,item in zip(scenes,rows):
  if not isinstance(item,dict) or set(item)!={'id','path','sha256'} or item['id']!=scene['id'] or not re.fullmatch('[0-9a-f]{64}',item['sha256']):raise ValueError('invalid clip manifest')
  clip=inside(job,item['path'])
  if sha(clip)!=item['sha256']:raise ValueError('clip hash mismatch')
  out=subprocess.run([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames,avg_frame_rate','-of','json',str(clip)],stdin=subprocess.DEVNULL,capture_output=True,timeout=90,check=True)
  stream=json.loads(out.stdout).get('streams',[{}])[0]
  if stream.get('width')!=plan['width'] or stream.get('height')!=plan['height'] or stream.get('avg_frame_rate')!=str(plan['fps'])+'/1' or int(stream.get('nb_read_frames',0))!=scene['end_frame']-scene['start_frame']:raise ValueError('clip does not match scene format or timing')
  clips.append(str(clip));hashes.append(item['sha256'])
 final=job/'scene_sequence.mp4';old=state['stages'].get('scene_sequence')
 identity=hashlib.sha256(json.dumps({'plan':info['sha256'],'clips':hashes,'montage':PIN,'ffmpeg':sha(Path(ffmpeg)),'ffprobe':sha(Path(ffprobe))},sort_keys=True).encode()).hexdigest()
 if old:
  if final.is_symlink() or not final.is_file() or sha(final)!=old['sha256'] or old['fingerprint']!=identity:raise ValueError('existing scene sequence differs')
  return {'status':'PARTIAL','sequence':'REUSED'}
 if final.exists() or final.is_symlink():raise ValueError('untracked sequence exists')
 with tempfile.TemporaryDirectory(prefix='v94-stitch-') as tmp:
  os.symlink(ffmpeg,Path(tmp)/'ffmpeg');os.symlink(ffprobe,Path(tmp)/'ffprobe')
  code="from tools.video.video_stitch import VideoStitch;import json,sys;r=VideoStitch().execute({'operation':'stitch','clips':json.loads(sys.argv[1]),'output_path':sys.argv[2],'transition':'cut'});sys.exit(0 if r.success else 1)"
  env={'PATH':tmp+':/usr/bin:/bin','HOME':tmp,'PYTHONPATH':str(repo),'LANG':'C.UTF-8'}
  r=subprocess.run([sys.executable,'-c',code,json.dumps(clips),str(final)],cwd=tmp,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=900)
  if r.returncode or final.is_symlink() or not final.is_file():raise ValueError('original OpenMontage stitch failed; inspect output')
  out=subprocess.run([ffprobe,'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames,avg_frame_rate','-of','json',str(final)],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=90,check=True)
  stream=json.loads(out.stdout).get('streams',[{}])[0]
  if stream.get('width')!=plan['width'] or stream.get('height')!=plan['height'] or stream.get('avg_frame_rate')!=str(plan['fps'])+'/1' or int(stream.get('nb_read_frames',0))!=plan['total_frames']:raise ValueError('sequence probe mismatch')
  subprocess.run([ffmpeg,'-v','error','-nostdin','-i',str(final),'-map','0:v:0','-f','null','-'],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=900,check=True)
 state['stages']['scene_sequence']={'status':'PARTIAL','artifact':final.name,'sha256':sha(final),'fingerprint':identity,'frames':plan['total_frames'],'scope':'silent pre-rendered clips; no narration, captions, editorial QA or automatic engine dispatch'};save()
 return {'status':'PARTIAL','sequence':'CREATED','technical_decode':'PASS','frames':plan['total_frames']}
