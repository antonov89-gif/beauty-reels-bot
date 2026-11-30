"""Adapter from declarative agent storyboard to the existing V9.2 renderer and FFmpeg."""
import hashlib,json,math,os,re,sqlite3,subprocess,sys,wave
from pathlib import Path

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def bounded_number(obj,key,default,low,high):
 value=obj.get(key,default)
 if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not low<=value<=high:raise ValueError('invalid '+key)
 return value

def compile_shots(plan,duration):
 scenes=plan.get('scenes')
 if not isinstance(scenes,list) or not 0<len(scenes)<=100:raise ValueError('one to 100 scenes required')
 result=[];last=0.0
 for scene in scenes:
  x=float(scene['start']);y=float(scene['end']);visual=scene.get('visual')
  if not all(map(math.isfinite,(x,y))) or abs(x-last)>.001 or y<=x:raise ValueError('scene times must be contiguous and start at zero')
  if not isinstance(visual,dict) or visual.get('kind') not in ('sphere','cube','torus','knot'):raise ValueError('each scene requires an approved visual.kind')
  if set(visual)-{'kind','color','metalness','roughness','rotation_speed','camera_speed','light_intensity','particles'}:raise ValueError('unsupported visual property')
  color=visual.get('color')
  if not isinstance(color,str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}',color):raise ValueError('visual.color must be #RRGGBB')
  title=scene.get('title',scene.get('description',''))
  if not isinstance(title,str) or not title.strip() or len(title)>80:raise ValueError('scene title must be 1 to 80 characters')
  settings={'kind':visual['kind'],'color':color,
   'metalness':bounded_number(visual,'metalness',.5,0,1),
   'roughness':bounded_number(visual,'roughness',.3,0,1),
   'rotation_speed':bounded_number(visual,'rotation_speed',.5,-3,3),
   'camera_speed':bounded_number(visual,'camera_speed',.22,-1,1),
   'light_intensity':bounded_number(visual,'light_intensity',4,0,10),
   'particles':bounded_number(visual,'particles',0,0,300)}
  if not isinstance(settings['particles'],int):raise ValueError('particles must be an integer')
  result.append({'start':x,'end':y,'title':title.strip(),'visual':settings});last=y
 if last>1800 or duration<=0:raise ValueError('invalid production duration')
 for s in result:s['start']=s['start']*duration/last;s['end']=s['end']*duration/last
 return result

def apply_reference(shots, reference):
 ref=reference.get('shots')
 if reference.get('schema')!='v94-reference-montage/1' or not isinstance(ref,list) or len(ref)!=len(shots):raise ValueError('reference-style requires the same number of measured shots and agent scenes')
 lengths=[]
 for r in ref:
  start=r.get('source_start');end=r.get('source_end')
  if isinstance(start,bool) or isinstance(end,bool) or not isinstance(start,(int,float)) or not isinstance(end,(int,float)) or not all(map(math.isfinite,(start,end))) or end<=start:raise ValueError('invalid measured timing')
  lengths.append(end-start)
 total=shots[-1]['end'];cursor=0
 for shot,r,length in zip(shots,ref,lengths):
  shot['start']=cursor;cursor+=total*length/sum(lengths);shot['end']=cursor
  color=r.get('mean_rgb')
  if isinstance(color,list) and len(color)==3 and all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and 0<=v<=255 for v in color):shot['visual']['color']='#'+''.join(f'{round(v):02x}' for v in color)
  camera=str(r.get('camera_estimate','')).lower()
  if camera=='static':shot['visual']['camera_speed']=0
  elif any(word in camera for word in ('pan','track','dolly')):shot['visual']['camera_speed']=.3
  # Unknown labels leave the agent setting untouched. Measurements are approximate.
 shots[-1]['end']=total
 return shots

def run(job,state,args,save,engine_dir):
 for name in ('agent_plan','voice','whisper'):
  entry=state['stages'].get(name)
  if not entry:raise ValueError(name+' stage required')
  p=job/entry['artifact']
  if p.is_symlink() or not p.is_file() or sha(p)!=entry['sha256']:raise ValueError(name+' output changed')
 plan=json.loads((job/state['stages']['agent_plan']['artifact']).read_text())
 wav=job/state['stages']['voice']['artifact'];srt=job/state['stages']['whisper']['artifact']
 with wave.open(str(wav)) as w: seconds=w.getnframes()/w.getframerate()
 if not 16<=args.width<=1920 or not 16<=args.height<=1920 or args.width%2 or args.height%2 or not 1<=args.fps<=60:raise ValueError('invalid format')
 count=math.ceil(seconds*args.fps)
 if not 1<=count<=args.fps*1800:raise ValueError('duration exceeds limit')
 shots=compile_shots(plan,count/args.fps)
 if args.reference_style:
  from factory import valid_ref
  valid_ref(state.get('reference'))
  rr=state['stages'].get('reference_plan');analysis=state['stages'].get('analysis')
  if not rr or not analysis:raise ValueError('verified reference analysis and plan required')
  for record in (rr,analysis):
   p=job/record['artifact']
   if p.is_symlink() or not p.is_file() or sha(p)!=record['sha256']:raise ValueError('reference analysis changed')
  ref=json.loads((job/rr['artifact']).read_text())
  if ref.get('reference_sha256')!=state['reference']['sha256']:raise ValueError('reference hash mismatch')
  shots=apply_reference(shots,ref)
 shotfile=job/'render_shots.json';canonical=json.dumps(shots,sort_keys=True,separators=(',',':'))
 if shotfile.exists():
  if shotfile.is_symlink() or json.dumps(json.loads(shotfile.read_text()),sort_keys=True,separators=(',',':'))!=canonical:raise ValueError('saved storyboard differs')
 else:
  with shotfile.open('x',encoding='utf8') as f:json.dump(shots,f,indent=2);f.write('\n')
  state['stages']['render_shots']={'status':'PASS','artifact':shotfile.name,'sha256':sha(shotfile),'scope':'declarative primitives; no semantic image verification','reference_plan_sha256':state['stages']['reference_plan']['sha256'] if args.reference_style else None};save()
 engine=engine_dir/'engine.py';frames=job/'frames';prefix=Path(args.prefix).absolute()
 cmd=[sys.executable,str(engine),'render','--prefix',str(prefix),'--job',str(frames),'--start','0','--end',str(count),'--width',str(args.width),'--height',str(args.height),'--fps',str(args.fps),'--shots',str(shotfile),'--captions',str(srt)]
 if args.hdr:cmd+=['--hdr',str(Path(args.hdr).absolute())]
 env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':'/tmp'}
 isolate=['unshare','-Urn','sh','-c','ip link set lo up && exec "$@"','sh']
 r=subprocess.run(isolate+cmd,env=env,capture_output=True,text=True,timeout=1800)
 if r.returncode:raise ValueError('3D renderer blocked; inspect existing ledger and configuration')
 render=json.loads(r.stdout.strip().splitlines()[-1])
 status=subprocess.run([sys.executable,str(engine),'status','--job',str(frames),'--start','0','--end',str(count)],capture_output=True,text=True,timeout=600,env=env)
 if status.returncode:raise ValueError('frame integrity failed')
 db=sqlite3.connect(f'file:{frames/"frames.sqlite"}?mode=ro',uri=True)
 rows=db.execute('SELECT n,sha256 FROM frames WHERE n>=0 AND n<? ORDER BY n',(count,)).fetchall();db.close()
 if len(rows)!=count:raise ValueError('frame ledger incomplete')
 framehash=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()
 state['stages']['frames']={'status':'PASS','renderer':render['renderer'],'fingerprint':render['fingerprint'],'frame_set_sha256':framehash,'count':count,'reused':render['frames_reused'],'rendered':render['frames_written']};save()
 out=job/'production.mp4';old=state['stages'].get('production')
 if old:
  if out.is_symlink() or not out.is_file() or sha(out)!=old['sha256'] or old['frame_set_sha256']!=framehash or old['voice_sha256']!=sha(wav) or old['subtitle_sha256']!=sha(srt):raise ValueError('cached production differs')
  return {'status':'PARTIAL','production':'REUSED','frames_reused':render['frames_reused'],'note':'technical output only; human review and tool integration incomplete'}
 if out.exists() or out.is_symlink():raise ValueError('untracked production output')
 import imageio_ffmpeg
 ff=imageio_ffmpeg.get_ffmpeg_exe();probe=str(Path(args.ffprobe).absolute());tmp=job/f'.production-{os.getpid()}.mp4'
 if tmp.exists() or tmp.is_symlink():raise ValueError('temporary production exists')
 mux=[ff,'-hide_banner','-loglevel','error','-n','-framerate',str(args.fps),'-i',str(frames/'frame-%06d.png'),'-i',str(wav),'-i',str(srt),'-map','0:v:0','-map','1:a:0','-map','2:0','-frames:v',str(count),'-t',str(count/args.fps),'-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-c:s','mov_text','-movflags','+faststart',str(tmp)]
 subprocess.run(['unshare','-Urn',*mux],env=env,check=True,capture_output=True,timeout=1800)
 q=subprocess.run(['unshare','-Urn',probe,'-v','error','-count_frames','-show_entries','stream=codec_type,width,height,avg_frame_rate,nb_read_frames:format=duration','-of','json',str(tmp)],env=env,check=True,capture_output=True,text=True,timeout=600)
 info=json.loads(q.stdout);streams=info.get('streams',[]);vid=next((s for s in streams if s.get('codec_type')=='video'),{})
 if vid.get('width')!=args.width or vid.get('height')!=args.height or int(vid.get('nb_read_frames',0))!=count or not all(any(s.get('codec_type')==x for s in streams) for x in ('audio','subtitle')):raise ValueError('ffprobe technical check failed')
 subprocess.run(['unshare','-Urn',ff,'-v','error','-i',str(tmp),'-map','0:v:0','-map','0:a:0','-f','null','-'],env=env,check=True,capture_output=True,timeout=600)
 os.link(tmp,out);tmp.unlink()
 state['stages']['production']={'status':'PARTIAL','artifact':out.name,'sha256':sha(out),'frame_set_sha256':framehash,'voice_sha256':sha(wav),'subtitle_sha256':sha(srt),'frames':count,'width':args.width,'height':args.height,'fps':args.fps,'seconds':seconds,'scope':'technical checks only; no review or publishing'};state['status']='PARTIAL';save()
 return {'status':'PARTIAL','production':'CREATED','frames_rendered':render['frames_written'],'frames_reused':render['frames_reused'],'ffprobe_decoded_frames':count,'note':'technical output only; human review and tool integration incomplete'}

def main():
 import argparse,fcntl
 from factory import V92,put
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--quality',action='store_true');p.add_argument('--reference-style',action='store_true');p.add_argument('--job',required=True);p.add_argument('--prefix',required=True);p.add_argument('--ffprobe',required=True);p.add_argument('--hdr');p.add_argument('--width',type=int,default=360);p.add_argument('--height',type=int,default=640);p.add_argument('--fps',type=int,default=30)
 args=p.parse_args();job=Path(args.job).absolute()
 try:
  if job.is_symlink() or (job/'state.json').is_symlink() or not (job/'state.json').is_file() or (job/'.lock').is_symlink():raise ValueError('unsafe job')
  with (job/'.lock').open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);state=json.loads((job/'state.json').read_text())
   if state.get('schema')!='v94-factory/1':raise ValueError('unsupported state schema')
   result=run(job,state,args,lambda:put(job/'state.json',state),V92)
   if args.quality:
    from quality import check
    result['quality']=check(job,state,lambda:put(job/'state.json',state))
  print(json.dumps(result,indent=2));return 0
 except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as e:
  print(json.dumps({'status':'BLOCKED','reason':str(e)}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
