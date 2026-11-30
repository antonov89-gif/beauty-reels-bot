"""Additive trusted offline Blender scene stage for existing V9.4 jobs."""
import hashlib,json,math,os,subprocess,tempfile
from pathlib import Path

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def run(job,state,save,blender,ffmpeg,ffprobe,width,height,fps,frames):
 if any(type(x) is not int for x in (width,height,fps,frames)) or not 16<=width<=1920 or not 16<=height<=1920 or width%2 or height%2 or not 1<=fps<=60 or not 2<=frames<=1800:raise ValueError('invalid Blender render bounds')
 for executable in (blender,ffmpeg,ffprobe):
  p=Path(executable)
  if not p.is_absolute() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError('trusted executable absolute path required')
 scene=Path(__file__).with_name('blender_scene.py');dest=job/'blender_scene'
 fingerprint=hashlib.sha256(json.dumps({'scene_sha256':digest(scene),'stage_sha256':digest(Path(__file__)),'blender_sha256':digest(Path(blender)),'ffmpeg_sha256':digest(Path(ffmpeg)),'ffprobe_sha256':digest(Path(ffprobe)),'width':width,'height':height,'fps':fps,'frames':frames},sort_keys=True).encode()).hexdigest()
 old=state['stages'].get('blender_scene')
 if old:
  result=job/old['artifact']
  if old.get('fingerprint')!=fingerprint or result.is_symlink() or not result.is_file() or digest(result)!=old['sha256']:raise ValueError('existing Blender scene does not match')
  return {'status':'PARTIAL','scene':'REUSED','artifact':old['artifact']}
 if dest.exists() or dest.is_symlink():raise ValueError('untracked Blender scene directory; inspect before retry')
 dest.mkdir(mode=0o700);script=str(scene.resolve());env={'PATH':'/usr/bin:/bin','HOME':str(dest),'LANG':'C.UTF-8','BLENDER_USER_CONFIG':str(dest),'OMP_NUM_THREADS':'2'}
 def execute(cmd,timeout):
  r=subprocess.run(cmd,env=env,cwd=dest,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
  if r.returncode:raise ValueError('Blender pipeline stage failed; untracked output retained for inspection')
  return r
 execute([str(blender),'--background','--factory-startup','--disable-autoexec','--threads','2','--python',script,'--',str(dest),str(width),str(height),str(fps),str(frames)],1800)
 for n in range(1,frames+1):
  f=dest/f'frame_{n:04d}.png'
  if f.is_symlink() or not f.is_file() or f.stat().st_size==0:raise ValueError('missing Blender output frame')
 out=dest/'scene.mp4'
 execute([str(ffmpeg),'-v','error','-nostdin','-n','-framerate',str(fps),'-i',str(dest/'frame_%04d.png'),'-frames:v',str(frames),'-c:v','libx264','-pix_fmt','yuv420p',str(out)],600)
 r=execute([str(ffprobe),'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,nb_read_frames','-of','json',str(out)],60)
 stream=json.loads(r.stdout).get('streams',[{}])[0]
 if stream.get('width')!=width or stream.get('height')!=height or int(stream.get('nb_read_frames',0))!=frames:raise ValueError('scene probe mismatch')
 execute([str(ffmpeg),'-v','error','-nostdin','-i',str(out),'-map','0:v:0','-f','null','-'],600)
 record={'status':'PARTIAL','artifact':'blender_scene/scene.mp4','sha256':digest(out),'fingerprint':fingerprint,'frames':frames,'width':width,'height':height,'fps':fps,'scope':'procedural stylized character scene; video only; no editorial or audiovisual QC'}
 state['stages']['blender_scene']=record;save()
 return {'status':'PARTIAL','scene':'CREATED','artifact':record['artifact'],'frames':frames,'technical_decode':'PASS'}
