#!/usr/bin/env python3
"""Check new scene mux against a private existing local video; no media leaves Codespace."""
import hashlib,json,os,shutil,subprocess,tempfile
from fractions import Fraction
from pathlib import Path
root=Path(__file__).resolve().parents[1];source=Path('/workspaces/codespaces-blank/state/shorts_test.mp4');bins=[shutil.which(x) for x in ('ffmpeg','ffprobe')]
def emit(k,v):print(k+'='+str(v),flush=True)
emit('local_fixture_present',source.is_file() and not source.is_symlink());emit('dependencies_present',all(bins))
if not all(bins) or not source.is_file() or source.is_symlink():raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='v94-scene-audio-') as d:
 p=Path(d);job=p/'job';env={'HOME':d,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};base=['python3',str(root/'updates/v9_4_integration/factory.py')]
 def run(args):return subprocess.run(base+args,env=env,capture_output=True,text=True,timeout=650)
 try:
  pr=subprocess.run([bins[1],'-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=width,height,avg_frame_rate,nb_read_frames','-of','json',str(source)],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=150,check=True);v=json.loads(pr.stdout)['streams'][0];fps=Fraction(v['avg_frame_rate']);count=int(v['nb_read_frames'])
  if fps.denominator!=1 or fps.numerator<1 or not 1<=count<=108000:raise ValueError('fixture_format')
  fps=int(fps);emit('fixture_frames',count);emit('fixture_fps',fps);emit('fixture_is_1080_portrait',v['width']==1080 and v['height']==1920)
  r=run(['init','--job',str(job),'--topic','Audio mux integration fixture']);emit('factory_init_ok',r.returncode==0)
  if r.returncode:raise ValueError('init')
  video=job/'scene_sequence.mp4';shutil.copyfile(source,video)
  voice=job/'voice.wav';r=subprocess.run([bins[0],'-v','error','-nostdin','-n','-i',str(video),'-map','0:a:0','-ac','1','-ar','24000',str(voice)],env=env,capture_output=True,timeout=150);emit('existing_audio_extracted',r.returncode==0)
  if r.returncode:raise ValueError('audio')
  sub=job/'whisper.srt';sub.write_text('1\n00:00:00,000 --> 00:00:00,900\nTiming verification only\n')
  spec={'schema':'v94-scenes/1','fps':fps,'width':v['width'],'height':v['height'],'voice':{'stage':'voice'},'subtitles':{'stage':'whisper'},'scenes':[{'id':'existing','kind':'character','start_frame':0,'end_frame':count,'preset':'trusted_glb'}]};path=p/'spec.json';path.write_text(json.dumps(spec));r=run(['scene-director','--job',str(job),'--spec',str(path)]);emit('timed_plan_created',r.returncode==0)
  if r.returncode:raise ValueError('plan')
  statepath=job/'state.json';state=json.loads(statepath.read_text())
  def entry(f):return {'status':'PARTIAL','artifact':f.name,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}
  state['stages'].update(scene_sequence=entry(video),voice=entry(voice),whisper=entry(sub));statepath.write_text(json.dumps(state))
  args=['scene-audio','--job',str(job),'--ffmpeg',bins[0],'--ffprobe',bins[1],'--animated-subtitles'];r=run(args);emit('audio_mux_exit',r.returncode)
  if r.returncode:
   try:reason=json.loads(r.stderr).get('reason','unknown')
   except ValueError:reason='unknown'
   import re
   emit('failure_category',re.sub('[^A-Za-z0-9_]+','_',reason)[:120]);raise ValueError('mux')
  x=json.loads(r.stdout);emit('video_audio_subtitle_decoded',x.get('final')=='CREATED' and x.get('technical_decode')=='PASS');emit('all_frames_preserved',x.get('frames')==count);emit('animated_caption_stage_created',x.get('animated_captions') is True and (job/'captions_animated.ass').is_file())
  def sample(movie):
   c=[bins[0],'-v','error','-nostdin','-ss','0.5','-i',str(movie),'-vf','crop=iw*0.8:ih*0.2:iw*0.1:ih*0.65,scale=180:64','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-']
   return subprocess.run(c,env=env,capture_output=True,timeout=30,check=True).stdout
  before=sample(video);after=sample(job/'scene_final.mp4');emit('caption_region_changed',len(before)==len(after) and len(before)>0 and sum(abs(a-b) for a,b in zip(before,after))/len(before)>0.5)
  r=run(args);emit('final_reused',r.returncode==0 and json.loads(r.stdout).get('final')=='REUSED')
  sub.write_text(sub.read_text()+'changed');r=run(args);emit('modified_subtitles_refused',r.returncode==2)
  emit('fixture_audio_kokoro_verified',False);emit('fixture_subtitles_whisper_verified',False);emit('creative_or_listening_qa_verified',False)
 except Exception as e:emit('test_error',type(e).__name__)
