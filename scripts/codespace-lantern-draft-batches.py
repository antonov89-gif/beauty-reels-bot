#!/usr/bin/env python3
"""Render bounded November draft batches, then stop; never runs into December."""
import datetime,json,os,shutil,signal,subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];project=Path('/workspaces/.arena-lantern-film');job=project/'film-draft-v03';factory=root/'updates/v9_4_integration/factory.py';cutoff=datetime.datetime(2026,11,30,23,35,tzinfo=datetime.timezone.utc)
def emit(k,v):print(f'{k}={v}',flush=True)
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')]
if not all(bins) or job.is_symlink() or not job.is_dir():raise SystemExit('preflight_failed')
plan=json.loads((job/'scene_plan.json').read_text());scenes=plan['scenes']
if (plan['width'],plan['height'],plan['fps'],plan['total_frames'])!=(360,640,15,495) or len(scenes)!=7:raise SystemExit('plan_invalid')
env={'HOME':str(project),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'};start=time.monotonic();batches=0
for scene in scenes:
 sid=scene['id']
 while True:
  remaining=(cutoff-datetime.datetime.now(datetime.timezone.utc)).total_seconds()
  if remaining<200 or batches>=16 or time.monotonic()-start>1000:
   emit('stop','NOVEMBER_TIME_LIMIT');emit('batches',batches);emit('elapsed_seconds',round(time.monotonic()-start,1));raise SystemExit(0)
  args=['python3',str(factory),'scene-render-resume','--job',str(job),'--scene',sid,'--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2],'--engine','eevee','--max-frames','8']
  p=subprocess.Popen(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True);t=time.monotonic()
  try:out,err=p.communicate(timeout=180)
  except subprocess.TimeoutExpired:
   os.killpg(p.pid,signal.SIGKILL);out,err=p.communicate();emit('stop','BATCH_TIMEOUT');emit('scene',sid);raise SystemExit(1)
  if p.returncode:
   diagnostic=job/('batch_failure_'+str(int(time.time()))+'.log')
   with diagnostic.open('xb') as f:f.write(out[-10000:]+b'\n'+err[-10000:])
   emit('stop','BATCH_FAILED');emit('scene',sid);raise SystemExit(1)
  result=json.loads(out);batches+=1;emit('batch_'+str(batches)+'_scene',sid);emit('batch_'+str(batches)+'_frames',result['frames_completed']);emit('batch_'+str(batches)+'_total',result['frames_total']);emit('batch_'+str(batches)+'_seconds',round(time.monotonic()-t,1))
  if result['scene'] in ('CREATED','REUSED'):break
emit('stop','ALL_SCENES_COMPLETE');emit('batches',batches);emit('elapsed_seconds',round(time.monotonic()-start,1))
