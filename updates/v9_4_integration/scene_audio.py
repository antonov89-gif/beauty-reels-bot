"""Add existing verified narration and timed subtitles to a V9.4 sequence.

This module muxes pre-existing outputs; it does not synthesize speech, transcribe,
animate captions, perform lip sync or judge audiovisual quality.
"""
import hashlib,json,math,os,re,subprocess,wave
from pathlib import Path
from sequence_assembly import inside,sha

SRT_TIME=re.compile(r'^(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2}):(\d{2}):(\d{2}),(\d{3})$')
def validate_subtitles(path,duration):
 raw=path.read_text(encoding='utf-8-sig')
 if len(raw)>1_000_000:raise ValueError('subtitle file too large')
 blocks=re.split(r'\n\s*\n',raw.replace('\r\n','\n').strip());last=0
 if not blocks or blocks==['']:raise ValueError('subtitles empty')
 for block in blocks:
  lines=block.strip().splitlines()
  if len(lines)<3 or not lines[0].isdigit() or not any(x.strip() for x in lines[2:]):raise ValueError('invalid subtitle cue')
  m=SRT_TIME.fullmatch(lines[1].strip())
  if not m:raise ValueError('invalid subtitle timestamp')
  values=[int(x) for x in m.groups()]
  if any(values[i]>=60 for i in (1,2,5,6)):raise ValueError('invalid subtitle timestamp')
  a=values[0]*3600+values[1]*60+values[2]+values[3]/1000
  b=values[4]*3600+values[5]*60+values[6]+values[7]/1000
  if a<last-0.001 or b<=a or b>duration+0.05:raise ValueError('subtitle timing out of bounds')
  last=b
 return len(blocks)

def verified(job,state,name):
 entry=state.get('stages',{}).get(name)
 if not isinstance(entry,dict) or not isinstance(entry.get('artifact'),str) or not isinstance(entry.get('sha256'),str):raise ValueError('verified '+name+' stage required')
 p=inside(job,entry['artifact'])
 if sha(p)!=entry['sha256']:raise ValueError(name+' artifact changed')
 return p,entry

def preflight(job,state,plan):
 if plan.get('audio_blockers'):raise ValueError('unsupported audio requirements')
 req=plan.get('audio_requirements',{})
 if req.get('voice')!={'stage':'voice'} or req.get('subtitles') not in ({'stage':'whisper'},{'stage':'subtitles'}):raise ValueError('voice and verified subtitle stages required')
 subtitle_stage=req['subtitles']['stage']
 voice,vr=verified(job,state,'voice');subtitle,sr=verified(job,state,subtitle_stage)
 with wave.open(str(voice),'rb') as w:
  if not w.getframerate() or not w.getnframes():raise ValueError('voice is empty')
  seconds=w.getnframes()/w.getframerate()
 duration=plan['total_frames']/plan['fps']
 if not math.isfinite(seconds) or seconds>duration+0.05:raise ValueError('voice exceeds sequence duration')
 cues=validate_subtitles(subtitle,min(duration,seconds))
 extras=[]
 for key in ('soundtrack','effects'):
  if key in req:
   if req[key]!={'stage':key}:raise ValueError('unsupported '+key+' stage')
   sound,record=verified(job,state,key)
   with wave.open(str(sound),'rb') as w:
    if not w.getframerate() or not w.getnframes() or w.getnframes()/w.getframerate()>duration+0.05:raise ValueError(key+' duration invalid')
   extras.append((key,sound,record))
 return voice,vr,subtitle,sr,extras,cues,duration

def wave_duration(path):
 with wave.open(str(path),'rb') as w:return w.getnframes()/w.getframerate()

def run(job,state,save,ffmpeg,ffprobe,animated=False):
 planfile,pr=verified(job,state,'scene_plan');plan=json.loads(planfile.read_text());seq,seqrecord=verified(job,state,'scene_sequence')
 voice,vr,subtitle,sr,extras,cues,duration=preflight(job,state,plan)
 for binary in (ffmpeg,ffprobe):
  if not Path(binary).is_absolute() or not Path(binary).is_file() or not os.access(binary,os.X_OK):raise ValueError('trusted executables required')
 data={'plan':pr['sha256'],'sequence':seqrecord['sha256'],'voice':vr['sha256'],'subtitles':sr['sha256'],'extras':[(k,r['sha256']) for k,_,r in extras],'ffmpeg':sha(Path(ffmpeg)),'ffprobe':sha(Path(ffprobe)),'adapter':sha(Path(__file__)),'animated':animated,'caption_design':sha(Path(__file__).with_name('caption_design.py')) if animated else None}
 fingerprint=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest();out=job/'scene_final.mp4';old=state['stages'].get('scene_final')
 if old:
  if out.is_symlink() or not out.is_file() or sha(out)!=old.get('sha256') or old.get('fingerprint')!=fingerprint:raise ValueError('existing final differs')
  return {'status':'PARTIAL','final':'REUSED'}
 if out.exists() or out.is_symlink():raise ValueError('untracked final exists')
 cmd=[ffmpeg,'-v','error','-nostdin','-n','-i',str(seq),'-i',str(voice),'-i',str(subtitle)]
 for _,sound,_ in extras:cmd+=['-i',str(sound)]
 # Input is explicitly trusted local media. Tracks are padded to video duration.
 filters=['[1:a]aresample=48000,apad[voice]'];mix=['[voice]']
 for i,(name,_,_) in enumerate(extras):
  label='x'+str(i);gain='0.18' if name=='soundtrack' else '0.35';filters.append(f'[{i+3}:a]aresample=48000,volume={gain},apad[{label}]');mix.append('['+label+']')
 filters.append(''.join(mix)+'amix=inputs='+str(len(mix))+':duration=longest:normalize=0,alimiter=limit=0.95[mix]')
 if animated:
  from caption_design import convert
  design=convert(subtitle,min(duration,wave_duration(voice)))
  ass=job/'captions_animated.ass'
  if ass.is_symlink():raise ValueError('unsafe caption design')
  if ass.exists():
   if ass.read_text(encoding='utf8')!=design:raise ValueError('existing caption design differs')
  else:
   with ass.open('x',encoding='utf8') as f:f.write(design)
  cmd+=['-vf','ass=captions_animated.ass','-c:v','libx264','-preset','veryfast','-crf','20']
 else:cmd+=['-c:v','copy']
 cmd+=['-filter_complex',';'.join(filters),'-map','0:v:0','-map','[mix]','-map','2:0','-t',format(duration,'.9f'),'-c:a','aac','-c:s','mov_text','-movflags','+faststart',str(out)]
 env={'PATH':'/usr/bin:/bin','HOME':'/tmp','LANG':'C.UTF-8'}
 subprocess.run(cmd,cwd=job,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=900,check=True)
 p=subprocess.run([ffprobe,'-v','error','-count_frames','-show_entries','stream=codec_type,width,height,nb_read_frames,avg_frame_rate','-of','json',str(out)],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=180,check=True)
 streams=json.loads(p.stdout).get('streams',[]);v=next((x for x in streams if x.get('codec_type')=='video'),{})
 if v.get('width')!=plan['width'] or v.get('height')!=plan['height'] or int(v.get('nb_read_frames',0))!=plan['total_frames'] or v.get('avg_frame_rate')!=str(plan['fps'])+'/1' or not all(any(x.get('codec_type')==t for x in streams) for t in ('audio','subtitle')):raise ValueError('final stream verification failed')
 subprocess.run([ffmpeg,'-v','error','-nostdin','-i',str(out),'-map','0:v:0','-map','0:a:0','-f','null','-'],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=900,check=True)
 state['stages']['scene_final']={'status':'PARTIAL','artifact':out.name,'sha256':sha(out),'fingerprint':fingerprint,'frames':plan['total_frames'],'subtitle_cues':cues,'animated_captions':animated,'scope':'existing audio and timed subtitles; no lip sync or quality approval'};save()
 return {'status':'PARTIAL','final':'CREATED','technical_decode':'PASS','frames':plan['total_frames'],'subtitle_cues':cues,'animated_captions':animated}
