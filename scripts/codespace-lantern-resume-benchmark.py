#!/usr/bin/env python3
"""Small private EEVEE benchmark, no publication, no paid services.

The November authorization expires before UTC month rollover. Each process
has its own process group and hard timeout. Private diagnostics stay in job.
"""
import datetime,json,os,shutil,signal,subprocess,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];project=Path('/workspaces/.arena-lantern-film');source=project/'film-v01';job=project/'film-draft-v03';factory=root/'updates/v9_4_integration/factory.py'
cutoff=datetime.datetime(2026,11,30,23,40,tzinfo=datetime.timezone.utc)
def emit(k,v):print(f'{k}={v}',flush=True)
def run(args,timeout):
 if datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(seconds=timeout+30)>=cutoff:raise RuntimeError('november_deadline')
 env={'HOME':str(project),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'}
 p=subprocess.Popen(['python3',str(factory)]+args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
 try:out,err=p.communicate(timeout=timeout)
 except subprocess.TimeoutExpired:
  os.killpg(p.pid,signal.SIGKILL);p.communicate();return None,b'',b'timeout'
 return p.returncode,out,err
bins=[shutil.which(x) for x in ('blender','ffmpeg','ffprobe')]
if project.is_symlink() or not project.is_dir() or not all(bins):raise SystemExit('preflight_failed')
if not job.exists():
 rc,out,err=run(['scene-draft','--job',str(job),'--source',str(source)],90)
 if rc!=0:emit('draft_create','FAILED');raise SystemExit(1)
 result=json.loads(out);emit('draft_create','PASS');emit('draft_frames',result['draft_frames'])
else:emit('draft_create','EXISTING')
plan=json.loads((job/'scene_plan.json').read_text())
if (plan.get('width'),plan.get('height'),plan.get('fps'),plan.get('total_frames'))!=(360,640,15,495) or len(plan.get('scenes',[]))!=7:raise SystemExit('draft_plan_invalid')
for index,(scene,batch) in enumerate((('hook',1),('river',1),('meeting',1),('meeting',1),('meeting',8))):
 start=time.monotonic();rc,out,err=run(['scene-render-resume','--job',str(job),'--scene',scene,'--blender',bins[0],'--ffmpeg',bins[1],'--ffprobe',bins[2],'--engine','eevee','--max-frames',str(batch)],180);elapsed=round(time.monotonic()-start,1)
 emit('bench_'+str(index)+'_scene',scene);emit('bench_'+str(index)+'_seconds',elapsed)
 if rc!=0:
  # Restrict diagnostics to this private job, never transmit production text.
  diagnostic=job/('benchmark_failure_'+str(index)+'_'+str(int(time.time()))+'.log')
  with diagnostic.open('xb') as f:f.write(out[-10000:]+b'\n'+err[-10000:])
  emit('bench_'+str(index)+'_result','TIMEOUT' if rc is None else 'FAILED');raise SystemExit(1)
 data=json.loads(out);emit('bench_'+str(index)+'_result',data.get('scene','UNKNOWN'));emit('bench_'+str(index)+'_frames',data.get('frames_completed',0))
emit('artistic_review','NOT_REVIEWED');emit('film_rendered','NO')
