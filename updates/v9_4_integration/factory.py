#!/usr/bin/env python3
"""Stateful local integration controller; explicit agent handoff, no cloud or paid calls."""
import argparse,fcntl,hashlib,json,math,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
V92=ROOT/'updates/v9_2_engine'
sys.path.insert(0,str(V92))
from reference import PIN
from audio import digest
PIN_MONTAGE='2e003e65fa99a0f329478a2c1cdcf26bc481933a'

def put(path,data):
    path=Path(path)
    if path.is_symlink():raise ValueError('refusing symlink')
    tmp=path.parent/f'.{path.name}.{os.getpid()}.tmp'
    with tmp.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
    os.replace(tmp,path)

def atomic_new(path,data):
    with Path(path).open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')

def snapshot(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file():raise ValueError('missing or unsafe input')
    return {'path':str(p.absolute()),'sha256':digest(p)}

def valid_ref(ref):
    if not ref or snapshot(ref['path'])['sha256']!=ref['sha256']:raise ValueError('reference missing or changed')
    return ref['path']

def as_plan(data,refsha):
    shots=data.get('shots');source=data.get('source') or {}
    duration=float(source.get('duration',0));
    if not math.isfinite(duration) or not 0<duration<=1800 or not isinstance(shots,list) or not 0<len(shots)<=1000:raise ValueError('invalid analysis duration or shots')
    result=[];last=0
    for i,s in enumerate(shots):
        start=float(s['start']);end=float(s['end']);
        if not all(map(math.isfinite,(start,end))) or start<last-0.04 or start<0 or end<=start or end>duration+.1:raise ValueError('invalid shot boundaries')
        color=s.get('colour_rgb');
        if not isinstance(color,list) or len(color)!=3 or not all(isinstance(x,(int,float)) and math.isfinite(x) and 0<=x<=255 for x in color):color=None
        cam=s.get('camera') or {}; transition=s.get('transition_in','unknown')
        result.append({'index':i+1,'source_start':round(start,3),'source_end':round(end,3),'action':'trim_reference','transition':'cut','measured_transition':str(transition)[:30],'camera_estimate':str(cam.get('label','unknown'))[:80],'mean_rgb':color,'brightness':s.get('brightness')})
        last=end
    return {'schema':'v94-reference-montage/1','reference_sha256':refsha,'source_duration':duration,'shots':result,'scope':'Only measured shot boundaries drive a reference cut; camera/color are advisory, not recreated. Composition, lighting and typography require human analysis. Does not produce a new original story.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    init=sub.add_parser('init');init.add_argument('--job',required=True);init.add_argument('--topic');init.add_argument('--reference')
    for n in ('status','handoff'):sub.add_parser(n).add_argument('--job',required=True)
    a=sub.add_parser('analyze');a.add_argument('--job',required=True);a.add_argument('--reverse-script',required=True);a.add_argument('--ffmpeg',required=True)
    b=sub.add_parser('accept');b.add_argument('--job',required=True);b.add_argument('--plan',required=True)
    c=sub.add_parser('montage');c.add_argument('--job',required=True);c.add_argument('--openmontage',required=True);c.add_argument('--python',required=True);c.add_argument('--ffmpeg',required=True);c.add_argument('--ffprobe',required=True)
    args=p.parse_args();job=Path(args.job).absolute()
    try:
        if args.command=='init':
            if not args.topic and not args.reference:raise ValueError('topic or reference required')
            if job.exists() or job.is_symlink():raise ValueError('job must be a new directory')
            ref=snapshot(args.reference) if args.reference else None
            job.mkdir(parents=False)
            state={'schema':'v94-factory/1','topic':args.topic,'reference':ref,'stages':{},'status':'AWAITING_AGENT','E2E_VERIFIED':False,'paid_calls':0}
            put(job/'state.json',state);print(json.dumps(state,indent=2));return 0
        if job.is_symlink() or not (job/'state.json').is_file() or (job/'state.json').is_symlink():raise ValueError('job state missing or unsafe')
        with (job/'.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);state=json.loads((job/'state.json').read_text())
            if state['schema']!='v94-factory/1':raise ValueError('unsupported state schema')
            if args.command=='status':
                issues=[]
                if state.get('reference'):
                    try:valid_ref(state['reference'])
                    except (ValueError,OSError):issues.append('reference changed or missing')
                for k,v in state['stages'].items():
                    if 'artifact' in v:
                        try:
                            if digest(job/v['artifact'])!=v['sha256']:issues.append(k+' artifact changed')
                        except OSError:issues.append(k+' artifact missing')
                print(json.dumps({'state':state,'integrity':'BLOCKED' if issues else 'PASS','issues':issues},indent=2));return 2 if issues else 0
            if args.command=='handoff':
                packet={'schema':'v94-agent-handoff/1','topic':state['topic'],'reference':state['reference'],'analysis':state['stages'].get('analysis'),'task':'Create an original English script, factual sources and a storyboard of timed scenes. Return JSON with title, script, sources (URLs), scenes [{start,end,description}]. Never request paid services or publishing. Mark uncertainty; do not invent tool results.','acceptance':'Use factory.py accept --plan PATH. Acceptance records a plan; it does not prove or trigger its visual production.'}
                print(json.dumps(packet,indent=2));return 0
            if args.command=='analyze':
                ref=valid_ref(state.get('reference'));script=Path(args.reverse_script).absolute()
                for name,h in PIN.items():
                    if snapshot(script.parent/name)['sha256']!=h:raise ValueError('simcraft source pin mismatch: '+name)
                out=job/'analysis'
                if out.exists() or out.is_symlink():raise ValueError('analysis exists; inspect/reuse via status, never overwrite')
                env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':'/tmp','FFMPEG':str(Path(args.ffmpeg).absolute())}
                cmd=['unshare','-Urn',sys.executable,str(script),ref,'-o',str(out),'--no-transcript','--no-ocr']
                r=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=300)
                if r.returncode:raise ValueError('original simcraft analysis failed; check isolation and FFmpeg drawtext')
                source=out/'breakdown.json';analysis=json.loads(source.read_text());plan=as_plan(analysis,state['reference']['sha256']);put(job/'reference_plan.json',plan)
                state['stages']['analysis']={'status':'PASS','artifact':'analysis/breakdown.json','sha256':digest(source),'scope':'original simcraft; analysis not factual or creative approval'}
                state['stages']['reference_plan']={'status':'PARTIAL','artifact':'reference_plan.json','sha256':digest(job/'reference_plan.json'),'shots':len(plan['shots'])};put(job/'state.json',state)
                print(json.dumps(state['stages'],indent=2));return 0
            if args.command=='accept':
                f=Path(args.plan);plan=json.loads(f.read_text());
                if not isinstance(plan,dict) or not isinstance(plan.get('title'),str) or not plan['title'].strip() or not isinstance(plan.get('script'),str) or not plan['script'].strip():raise ValueError('title and script required')
                if not isinstance(plan.get('sources'),list) or not plan['sources'] or not all(isinstance(u,str) and u.startswith('https://') for u in plan['sources']):raise ValueError('HTTPS source URLs required')
                scenes=plan.get('scenes');
                if not isinstance(scenes,list) or not 0<len(scenes)<=500:raise ValueError('scenes required')
                last=0
                for scene in scenes:
                    x=float(scene['start']);y=float(scene['end']);
                    if not math.isfinite(x) or not math.isfinite(y) or x<last or y<=x or y>1800 or not isinstance(scene.get('description'),str) or not scene['description'].strip():raise ValueError('invalid scene timeline')
                    last=y
                out=job/'agent_plan.json'
                if out.exists() or out.is_symlink():raise ValueError('plan exists; do not overwrite')
                atomic_new(out,plan);state['stages']['agent_plan']={'status':'ACCEPTED_NOT_VERIFIED','artifact':'agent_plan.json','sha256':digest(out)};state['status']='PARTIAL';put(job/'state.json',state)
                print(json.dumps(state['stages']['agent_plan']));return 0
            if args.command=='montage':
                ref=valid_ref(state.get('reference'));record=state['stages'].get('reference_plan')
                if not record or digest(job/record['artifact'])!=record['sha256']:raise ValueError('reference plan missing or changed')
                plan=json.loads((job/record['artifact']).read_text());
                if plan['reference_sha256']!=state['reference']['sha256']:raise ValueError('reference plan mismatch')
                root=Path(args.openmontage).resolve(); git=subprocess.run(['git','-C',str(root),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
                if git!=PIN_MONTAGE:raise ValueError('OpenMontage commit mismatch')
                dirty=subprocess.run(['git','-C',str(root),'status','--porcelain','--untracked-files=no'],capture_output=True,text=True,check=True).stdout
                if dirty:raise ValueError('OpenMontage tree modified')
                out=job/'reference-cut.mp4';parts=job/'cut-parts'
                if out.exists() or out.is_symlink() or parts.exists() or parts.is_symlink():raise ValueError('montage output exists; inspect manually')
                parts.mkdir();ffmpeg=str(Path(args.ffmpeg).resolve());ffprobe=str(Path(args.ffprobe).resolve())
                env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':'/tmp'};clips=[]
                for s in plan['shots']:
                    outpart=parts/f"{s['index']:04}.mp4";start=s['source_start'];duration=s['source_end']-start
                    cmd=['unshare','-Urn',ffmpeg,'-hide_banner','-loglevel','error','-n','-ss',str(start),'-i',ref,'-t',str(duration),'-map','0:v:0','-an','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',str(outpart)]
                    subprocess.run(cmd,env=env,check=True,timeout=300,capture_output=True);clips.append(str(outpart))
                with tempfile.TemporaryDirectory(prefix='v94-bin-') as d:
                    os.symlink(ffmpeg,Path(d)/'ffmpeg');os.symlink(ffprobe,Path(d)/'ffprobe')
                    script="from tools.video.video_stitch import VideoStitch;import json,sys;r=VideoStitch().execute({'operation':'stitch','clips':json.loads(sys.argv[1]),'output_path':sys.argv[2],'transition':'cut'});print(json.dumps({'success':r.success,'error':r.error}));sys.exit(0 if r.success else 1)"
                    run=subprocess.run(['unshare','-Urn',str(Path(args.python).resolve()),'-c',script,json.dumps(clips),str(out)],cwd=root,env={'PATH':d+':/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=600)
                    if run.returncode:raise ValueError('original OpenMontage stitch failed')
                state['stages']['reference_montage']={'status':'PARTIAL','artifact':'reference-cut.mp4','sha256':digest(out),'scope':'silent reference re-edit, not original creative production'};put(job/'state.json',state);print(json.dumps(state['stages']['reference_montage']));return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)[:220]}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
