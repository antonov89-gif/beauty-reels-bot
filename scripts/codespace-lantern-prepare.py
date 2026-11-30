#!/usr/bin/env python3
"""Create a private seven-scene film job from verified local Voice Director outputs.

This prepares a real job only; no rendering, publication, model call or
artistic approval is implied. All source artifacts remain untouched.
"""
import array,fcntl,hashlib,json,math,os,random,shutil,subprocess,sys,wave
from pathlib import Path
root=Path(__file__).resolve().parents[1];project=Path('/workspaces/.arena-lantern-film');voice=project/'voice-run-04';fixture=root/'Fox.glb';foxsha='d97044e701822bac5a62696459b27d7b375aada5de8574ed4362edbba94771f7'
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def emit(k,v):print(f'{k}={v}',flush=True)
if project.is_symlink() or not project.is_dir() or voice.is_symlink() or not voice.is_dir() or fixture.is_symlink() or not fixture.is_file() or sha(fixture)!=foxsha:raise SystemExit('source_preflight_failed')
report=json.loads((voice/'voice_report.json').read_text());story=json.loads((voice/'editorial.json').read_text());wav=voice/'voice.wav';sub=voice/'subtitles.srt'
if report.get('provider')!='kokoro' or report.get('clips')!=7 or report.get('duration_seconds')!=33 or wav.is_symlink() or sub.is_symlink() or sha(wav)!=report.get('wav_sha256') or sha(sub)!=report.get('srt_sha256'):raise SystemExit('voice_preflight_failed')
beats=story.get('beats');shots=['hook','walk','river','pause','meeting','offer','home']
if story.get('fps')!=30 or story.get('total_frames')!=990 or not isinstance(beats,list) or len(beats)!=7 or [b.get('id') for b in beats]!=shots:raise SystemExit('story_preflight_failed')
job=project/'film-v01'
if job.exists() or job.is_symlink():raise SystemExit('film_job_exists')
env={'HOME':str(project),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};factory=['python3',str(root/'updates/v9_4_integration/factory.py')]
def run(args):return subprocess.run(factory+args,env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=120)
if run(['init','--job',str(job),'--topic','Private fictional animated short']).returncode:raise SystemExit('init_failed')
(job/'assets').mkdir(mode=0o700);shutil.copyfile(fixture,job/'assets/Fox.glb');shutil.copyfile(wav,job/'voice.wav');shutil.copyfile(sub,job/'subtitles.srt')
if sha(job/'assets/Fox.glb')!=foxsha or sha(job/'voice.wav')!=report['wav_sha256'] or sha(job/'subtitles.srt')!=report['srt_sha256']:raise SystemExit('copy_check_failed')
# Original procedural effects only, no third-party recordings and no music.
# Quiet filtered wind plus small, scene-timed footfalls and a lantern chime.
rng=random.Random(204);rate=24000;noise=0.0;samples=array.array('h');falltimes=[4.4,5.1,5.8,6.5,7.2,9.5,10.3,11.1,11.9,12.7,29.1,29.8,30.5,31.2]
for i in range(33*rate):
 t=i/rate;noise=.985*noise+.015*(rng.random()*2-1);value=noise*.055
 for t0 in falltimes:
  dt=t-t0
  if 0<=dt<.12:value+=math.sin(2*math.pi*90*dt)*math.exp(-dt*36)*.025
 dt=t-25.0
 if 0<=dt<1.5:value+=(math.sin(2*math.pi*880*dt)+.4*math.sin(2*math.pi*1320*dt))*math.exp(-dt*3)*.045
 samples.append(max(-32767,min(32767,round(value*32767))))
if sys.byteorder!='little':samples.byteswap()
with wave.open(str(job/'effects.wav'),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(samples.tobytes())
scenes=[]
for i,b in enumerate(beats):
 shot=shots[i];actions=({'hook':['Survey'],'walk':['Walk'],'river':['Walk'],'pause':['Survey'],'meeting':['Survey','Survey'],'offer':['Survey','Survey'],'home':['Walk','Walk']})[shot]
 scenes.append({'id':shot,'kind':'character','start_frame':b['start_frame'],'end_frame':b['end_frame'],'preset':'lantern_forest','assets':[{'format':'glb','reference':'assets/Fox.glb','sha256':foxsha}],'characters':[{'action':a} for a in actions],'environment':{'shot':shot}})
spec={'schema':'v94-scenes/1','fps':30,'width':1080,'height':1920,'voice':{'stage':'voice'},'subtitles':{'stage':'subtitles'},'effects':{'stage':'effects'},'scenes':scenes}
specpath=job/'editorial_scene_spec.json';specpath.write_text(json.dumps(spec,indent=2));result=run(['scene-director','--job',str(job),'--spec',str(specpath)])
if result.returncode:raise SystemExit('director_plan_failed')
plan=json.loads((job/'scene_plan.json').read_text())
if plan.get('audio_blockers') or len(plan.get('scenes',[]))!=7 or any(s.get('blockers') for s in plan['scenes']):raise SystemExit('director_plan_blocked')
with (job/'.lock').open('a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);statefile=job/'state.json';state=json.loads(statefile.read_text())
 for key,path,scope in [('voice',job/'voice.wav','OpenCode Voice Director local Kokoro af_bella'),('subtitles',job/'subtitles.srt','script phrases aligned to measured clips; not Whisper'),('effects',job/'effects.wav','original procedural wind footfalls and chime; listening review pending')]:state['stages'][key]={'status':'PARTIAL','artifact':path.name,'sha256':sha(path),'scope':scope}
 temp=job/'.state-lantern-prepare.tmp'
 with temp.open('x') as f:json.dump(state,f,indent=2);f.write('\n')
 os.replace(temp,statefile)
sys.path.insert(0,str(root/'updates/v9_4_integration'));from scene_audio import preflight
preflight(job,state,plan)
emit('job_prepared',True);emit('scenes',len(scenes));emit('frames',plan['total_frames']);emit('fps',plan['fps']);emit('voice_and_subtitles_verified',True);emit('sound_effects_created',True);emit('rendered',False);emit('artistic_and_listening_review','NOT_REVIEWED')
