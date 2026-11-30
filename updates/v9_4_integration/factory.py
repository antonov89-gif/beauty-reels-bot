#!/usr/bin/env python3
"""Stateful local integration controller; explicit agent handoff, no cloud or paid calls."""
import argparse,fcntl,hashlib,importlib.metadata,json,math,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
V92=ROOT/'updates/v9_2_engine'
sys.path.insert(0,str(V92))
from reference import PIN
from audio import digest, WHISPER, MODEL_SHA, VOICE_SHA, check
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
    route=sub.add_parser('route');route.add_argument('--job',required=True);route.add_argument('--plan-file',help='optional local structured advisory routing inputs')
    doctor=sub.add_parser('doctor');doctor.add_argument('--job',required=True);doctor.add_argument('--config',required=True)
    restore=sub.add_parser('restore');restore.add_argument('--job',required=True);restore.add_argument('--kind',choices=['base','models'],required=True);restore.add_argument('--target',required=True);restore.add_argument('--allow-download',action='store_true')
    speech=sub.add_parser('speech');speech.add_argument('--job',required=True);speech.add_argument('--kokoro-model',required=True);speech.add_argument('--voice-bin',required=True);speech.add_argument('--whisper-model',required=True)
    director=sub.add_parser('scene-director');director.add_argument('--job',required=True);director.add_argument('--spec',required=True)
    editorial=sub.add_parser('editorial-check');editorial.add_argument('--job',required=True);editorial.add_argument('--plan',required=True)
    revision=sub.add_parser('scene-fork');revision.add_argument('--job',required=True);revision.add_argument('--source',required=True);revision.add_argument('--spec',required=True)
    draft=sub.add_parser('scene-draft');draft.add_argument('--job',required=True);draft.add_argument('--source',required=True)
    render_scene=sub.add_parser('scene-render');render_scene.add_argument('--job',required=True);render_scene.add_argument('--scene',required=True);render_scene.add_argument('--blender',required=True);render_scene.add_argument('--ffmpeg',required=True);render_scene.add_argument('--ffprobe',required=True)
    resume_scene=sub.add_parser('scene-render-resume');resume_scene.add_argument('--job',required=True);resume_scene.add_argument('--scene',required=True);resume_scene.add_argument('--blender',required=True);resume_scene.add_argument('--ffmpeg',required=True);resume_scene.add_argument('--ffprobe',required=True);resume_scene.add_argument('--engine',choices=('cycles','eevee'),required=True);resume_scene.add_argument('--max-frames',type=int,default=20)
    run_scenes=sub.add_parser('scene-run');run_scenes.add_argument('--job',required=True);run_scenes.add_argument('--blender',required=True);run_scenes.add_argument('--openmontage',required=True);run_scenes.add_argument('--ffmpeg',required=True);run_scenes.add_argument('--ffprobe',required=True);run_scenes.add_argument('--animated-subtitles',action='store_true')
    assemble=sub.add_parser('scene-assemble');assemble.add_argument('--job',required=True);assemble.add_argument('--clips',required=True);assemble.add_argument('--openmontage',required=True);assemble.add_argument('--ffmpeg',required=True);assemble.add_argument('--ffprobe',required=True)
    mux=sub.add_parser('scene-audio');mux.add_argument('--job',required=True);mux.add_argument('--ffmpeg',required=True);mux.add_argument('--ffprobe',required=True);mux.add_argument('--animated-subtitles',action='store_true')
    finalqc=sub.add_parser('final-qc');finalqc.add_argument('--job',required=True);finalqc.add_argument('--ffmpeg',required=True);finalqc.add_argument('--ffprobe',required=True)
    blender=sub.add_parser('blender-scene');blender.add_argument('--job',required=True);blender.add_argument('--blender',required=True);blender.add_argument('--ffmpeg',required=True);blender.add_argument('--ffprobe',required=True);blender.add_argument('--width',type=int,default=360);blender.add_argument('--height',type=int,default=640);blender.add_argument('--fps',type=int,default=24);blender.add_argument('--frames',type=int,default=24)
    a=sub.add_parser('analyze');a.add_argument('--job',required=True);a.add_argument('--reverse-script',required=True);a.add_argument('--ffmpeg',required=True)
    b=sub.add_parser('accept');b.add_argument('--job',required=True);b.add_argument('--plan',required=True)
    c=sub.add_parser('montage');c.add_argument('--job',required=True);c.add_argument('--openmontage',required=True);c.add_argument('--python',required=True);c.add_argument('--ffmpeg',required=True);c.add_argument('--ffprobe',required=True)
    args=p.parse_args();job=Path(args.job).absolute()
    try:
        if args.command=='scene-fork':
            from scene_fork import fork
            print(json.dumps(fork(args.source,job,args.spec),indent=2));return 0
        if args.command=='scene-draft':
            from scene_draft import create
            print(json.dumps(create(args.source,job),indent=2));return 0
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
            if args.command=='editorial-check':
                from editorial_check import validate
                source=Path(args.plan)
                if source.is_symlink() or not source.is_file() or source.stat().st_size>1000000:raise ValueError('invalid editorial input')
                raw=source.read_bytes();plan=json.loads(raw);result=validate(plan)
                result['input_sha256']=hashlib.sha256(raw).hexdigest()
                result['scope']='structural editorial validation only; not executable scenes or artistic approval'
                print(json.dumps(result,ensure_ascii=False,indent=2));return 2 if result['status']=='FAIL' else 0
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
            if args.command=='doctor':
                cfg=json.loads(Path(args.config).read_text());checks={}
                prefix=Path(cfg.get('node_prefix','/nonexistent'))
                for name,pin in {'three':'0.180.0','puppeteer-core':'24.15.0','@sparticuz/chromium':'138.0.2'}.items():
                    f=prefix/'node_modules'/name/'package.json'
                    try:
                        version=json.loads(f.read_text())['version'];checks[name]={'status':'VERSION_MATCH' if version==pin else 'MISMATCH','observed_version':version,'required_version':pin}
                    except (OSError,ValueError,KeyError):checks[name]={'status':'MISSING','required_version':pin}
                models=Path(cfg.get('model_dir','/nonexistent'))
                for name,sha in {'kokoro-q8.onnx':MODEL_SHA,'af_heart.bin':VOICE_SHA,**{'whisper-small/'+n:h for n,h in WHISPER.items()}}.items():
                    try:check(models/name,sha);checks[name]={'status':'HASH_MATCH'}
                    except (OSError,ValueError):checks[name]={'status':'MISSING_OR_MISMATCH'}
                try:
                    py=Path(cfg['python']).absolute()
                    if not py.is_file():raise ValueError('Python interpreter missing')
                    probe='import importlib.metadata,json; names=["numpy","Pillow","imageio-ffmpeg","kokoro-onnx","faster-whisper"]; print(json.dumps({n:importlib.metadata.version(n) for n in names}))'
                    r=subprocess.run(['unshare','-Urn',str(py),'-I','-c',probe],capture_output=True,text=True,timeout=20,env={'PATH':'/usr/bin:/bin','HOME':'/tmp'})
                    if r.returncode:raise ValueError('one or more Python modules not installed')
                    versions=json.loads(r.stdout);required={'numpy':'2.2.6','Pillow':'11.3.0','imageio-ffmpeg':'0.6.0','kokoro-onnx':'0.6.1','faster-whisper':'1.2.1'}
                    for name,pin in required.items():checks[name]={'status':'VERSION_MATCH' if versions.get(name)==pin else 'MISMATCH','observed_version':versions.get(name),'required_version':pin}
                except (OSError,ValueError,KeyError,subprocess.SubprocessError):checks['python_runtime']={'status':'MISSING_OR_INCOMPLETE'}
                if cfg.get('openmontage'):
                    r=subprocess.run(['git','-C',str(Path(cfg['openmontage']).resolve()),'rev-parse','HEAD'],capture_output=True,text=True,timeout=20)
                    checks['openmontage']={'status':'COMMIT_MATCH' if r.returncode==0 and r.stdout.strip()==PIN_MONTAGE else 'MISSING_OR_MISMATCH'}
                print(json.dumps({'status':'PARTIAL','checks':checks,'scope':'metadata and model hashes, not a functional or complete recovery certification; no installs'},indent=2));return 0
            if args.command=='restore':
                if not args.allow_download:raise ValueError('restore requires explicit --allow-download')
                target=Path(args.target).expanduser()
                if not target.is_absolute() or target.exists() or target.is_symlink():raise ValueError('target must be a new absolute path')
                if args.kind=='models':cmd=[sys.executable,str(V92/'fetch_models.py'),'--target',str(target),'--allow-download']
                else:cmd=[sys.executable,str(ROOT/'updates/v9_production/recover.py'),'--restore','--runtime',str(target)]
                r=subprocess.run(cmd,capture_output=True,text=True,timeout=1200,env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':'/tmp','PIP_NO_INPUT':'1'})
                if r.returncode:raise ValueError('isolated restoration failed; inspect target before retry')
                summary=r.stdout.strip().splitlines()[-1] if r.stdout.strip() else 'completed'
                print(json.dumps({'status':'PARTIAL','kind':args.kind,'result':summary[:250],'scope':'existing recovery mechanism only; other dependencies not automatically restored'}));return 0
            if args.command=='route':
                # Advisory planning never dispatches or enables providers.
                topic=state.get('topic') or 'analyze reference'
                router=ROOT/'scripts/studio/model_router.py'
                advisory=None
                if router.is_file():
                    sys.path.insert(0,str(router.parent))
                    import model_router
                    complexity=model_router.classify(topic)
                    if args.plan_file:
                        planner=getattr(model_router,'plan',None)
                        if not callable(planner):raise ValueError('structured routing planner unavailable')
                        pp=Path(args.plan_file)
                        if pp.is_symlink() or not pp.is_file() or pp.stat().st_size>1000000:raise ValueError('unsafe routing plan')
                        data=json.loads(pp.read_text(encoding='utf8'))
                        advisory=planner(data['requirements'],data['candidates'])
                elif args.plan_file:raise ValueError('routing planner unavailable')
                else:complexity='unclassified (existing router not available)'
                selection=['agent_handoff','existing_local_kokoro','existing_local_whisper']
                if state.get('reference'):selection.insert(0,'original_simcraft_reference_analysis')
                print(json.dumps({'complexity':complexity,'complexity_source':'legacy keyword heuristic; not used for model selection','advisory_plan':advisory,'selected':selection,'model_route':'CURRENT_AGENT_HANDOFF','reason':'no live authorized free model verified; no automatic paid fallback','conditional':['Graphify project questions','OpenMontage for real edit','Three.js for authored 3D','HyperFrames or guarded Remotion for approved compositions'],'status':'PARTIAL'},indent=2));return 0
            if args.command=='scene-director':
                from scene_director import load as load_scene_plan
                plan=load_scene_plan(args.spec);out=job/'scene_plan.json';record=state['stages'].get('scene_plan')
                if record:
                    if out.is_symlink() or not out.is_file() or digest(out)!=record['sha256'] or json.loads(out.read_text())!=plan:raise ValueError('existing scene plan differs')
                    print(json.dumps({'status':'PARTIAL','scene_plan':'REUSED','plan':plan},indent=2));return 0
                if out.exists() or out.is_symlink():raise ValueError('untracked scene plan exists')
                atomic_new(out,plan);state['stages']['scene_plan']={'status':'PARTIAL','artifact':out.name,'sha256':digest(out),'scope':'selection and validation only; no assembly'};put(job/'state.json',state)
                print(json.dumps({'status':'PARTIAL','scene_plan':'CREATED','plan':plan},indent=2));return 0
            if args.command=='scene-run':
                from blender_asset_stage import run as render_trusted_asset
                from sequence_assembly import run as assemble_scenes
                plan_path=job/'scene_plan.json';plan_record=state['stages'].get('scene_plan')
                if not plan_record or plan_path.is_symlink() or not plan_path.is_file() or digest(plan_path)!=plan_record['sha256']:raise ValueError('verified scene plan required')
                scene_plan=json.loads(plan_path.read_text());scenes=scene_plan['scenes']
                if len(scenes)<2 or scene_plan.get('audio_blockers') or any(s.get('blockers') or s.get('selected_engine')!='blender' or s.get('preset') not in ('trusted_glb','lantern_forest') for s in scenes):raise ValueError('scene plan requires unsupported engines, audio or other features')
                if scene_plan.get('audio_requirements'):
                    from scene_audio import preflight as audio_preflight
                    audio_preflight(job,state,scene_plan)
                clips=[];created=0;reused=0
                for scene in scenes:
                    if scene['preset']=='lantern_forest':
                        from blender_forest_stage import run as render_forest
                        renderer=render_forest
                    else:renderer=render_trusted_asset
                    rendered=renderer(job,state,lambda:put(job/'state.json',state),scene['id'],args.blender,args.ffmpeg,args.ffprobe)
                    created+=rendered['scene']=='CREATED';reused+=rendered['scene']=='REUSED'
                    item=state['stages']['director_scene_'+scene['id']];clips.append({'id':scene['id'],'path':item['artifact'],'sha256':item['sha256']})
                manifest=job/'director_clips.json';contents={'clips':clips}
                if manifest.exists():
                    if manifest.is_symlink() or json.loads(manifest.read_text())!=contents:raise ValueError('existing director clip manifest differs')
                else:atomic_new(manifest,contents)
                result=assemble_scenes(job,state,lambda:put(job/'state.json',state),manifest,args.openmontage,args.ffmpeg,args.ffprobe)
                audio=None
                if scene_plan.get('audio_requirements'):
                    from scene_audio import run as mux_scene_audio
                    audio=mux_scene_audio(job,state,lambda:put(job/'state.json',state),args.ffmpeg,args.ffprobe,animated=args.animated_subtitles)
                print(json.dumps({'status':'PARTIAL','rendered':created,'reused':reused,'assembly':result,'audio':audio,'note':'trusted GLB Blender scenes only; no final quality approval'},indent=2));return 0
            if args.command=='scene-render-resume':
                from blender_forest_resume import run as resume_forest
                result=resume_forest(job,state,lambda:put(job/'state.json',state),args.scene,args.blender,args.ffmpeg,args.ffprobe,args.engine,args.max_frames)
                print(json.dumps(result,indent=2));return 0
            if args.command=='scene-render':
                planpath=job/'scene_plan.json';planrec=state['stages'].get('scene_plan')
                if not planrec or planpath.is_symlink() or not planpath.is_file() or digest(planpath)!=planrec.get('sha256'):raise ValueError('verified scene plan required')
                plan=json.loads(planpath.read_text());scene=next((x for x in plan['scenes'] if x['id']==args.scene),None)
                if scene and scene.get('preset')=='lantern_forest':
                    from blender_forest_stage import run as render_scene
                else:
                    from blender_asset_stage import run as render_scene
                result=render_scene(job,state,lambda:put(job/'state.json',state),args.scene,args.blender,args.ffmpeg,args.ffprobe)
                print(json.dumps(result,indent=2));return 0
            if args.command=='final-qc':
                from final_qc_stage import run as check_final
                result=check_final(job,state,lambda:put(job/'state.json',state),args.ffmpeg,args.ffprobe)
                print(json.dumps(result,indent=2));return 2 if result['technical_status']=='FAIL' else 0
            if args.command=='scene-audio':
                from scene_audio import run as mux_scene_audio
                result=mux_scene_audio(job,state,lambda:put(job/'state.json',state),args.ffmpeg,args.ffprobe,animated=args.animated_subtitles)
                print(json.dumps(result,indent=2));return 0
            if args.command=='scene-assemble':
                from sequence_assembly import run as assemble_scenes
                result=assemble_scenes(job,state,lambda:put(job/'state.json',state),args.clips,args.openmontage,args.ffmpeg,args.ffprobe)
                print(json.dumps(result,indent=2));return 0
            if args.command=='blender-scene':
                from blender_stage import run as render_blender_scene
                result=render_blender_scene(job,state,lambda:put(job/'state.json',state),args.blender,args.ffmpeg,args.ffprobe,args.width,args.height,args.fps,args.frames)
                print(json.dumps(result,indent=2));return 0
            if args.command=='speech':
                plan_record=state['stages'].get('agent_plan')
                if not plan_record:raise ValueError('accepted agent plan required')
                plan_path=job/plan_record['artifact']
                if plan_path.is_symlink() or not plan_path.is_file() or digest(plan_path)!=plan_record['sha256']:raise ValueError('accepted plan changed')
                plan=json.loads(plan_path.read_text());text=plan['script'].strip()
                if len(text)>4000:raise ValueError('speech script exceeds 4000-character per-job bound')
                model=Path(args.kokoro_model).absolute();voice=Path(args.voice_bin).absolute();whisper=Path(args.whisper_model).absolute()
                check(model,MODEL_SHA);check(voice,VOICE_SHA)
                for name,sha in WHISPER.items():check(whisper/name,sha)
                def version(name):
                    try:return importlib.metadata.version(name)
                    except importlib.metadata.PackageNotFoundError:return 'MISSING'
                common={'plan_sha256':plan_record['sha256'],'audio_source_sha256':digest(V92/'audio.py'),'stage_source_sha256':digest(Path(__file__).with_name('speech_stage.py')),'python':sys.version.split()[0],'numpy':version('numpy'),'kokoro_onnx':version('kokoro-onnx'),'faster_whisper':version('faster-whisper'),'kokoro':MODEL_SHA,'voice':VOICE_SHA,'whisper':WHISPER}
                identity=hashlib.sha256(json.dumps(common,sort_keys=True).encode()).hexdigest()
                textfile=job/'script.txt'
                sr=state['stages'].get('speech_script')
                if sr:
                    if textfile.is_symlink() or not textfile.is_file() or digest(textfile)!=sr['sha256'] or sr['plan_sha256']!=plan_record['sha256']:raise ValueError('speech script changed')
                else:
                    with textfile.open('x',encoding='utf8') as f:f.write(text+'\n')
                    state['stages']['speech_script']={'status':'PASS','artifact':'script.txt','sha256':digest(textfile),'plan_sha256':plan_record['sha256']};put(job/'state.json',state)
                env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':'/tmp','HF_HUB_OFFLINE':'1','OMP_NUM_THREADS':'2'}
                def stage(name,extension,opts):
                    final=job/(name+extension);old=state['stages'].get(name)
                    if old:
                        if old['identity']!=identity or final.is_symlink() or not final.is_file() or digest(final)!=old['sha256']:raise ValueError(name+' cache identity or output changed')
                        return 'REUSED'
                    if final.exists() or final.is_symlink():raise ValueError('untracked '+name+' output; inspect manually')
                    tmp=job/f'.{name}-{os.getpid()}{extension}'
                    if tmp.exists() or tmp.is_symlink():raise ValueError('temporary output already exists')
                    cmd=['unshare','-Urn',sys.executable,str(Path(__file__).with_name('speech_stage.py')),'voice' if name=='voice' else 'whisper','--text',str(textfile),'--output',str(tmp),*opts]
                    r=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=600)
                    if r.returncode:raise ValueError(name+' failed; inspect temporary files')
                    result=json.loads(r.stdout.strip().splitlines()[-1]);os.link(tmp,final);tmp.unlink()
                    state['stages'][name]={'status':'PASS','artifact':final.name,'sha256':digest(final),'identity':identity,'metrics':result};put(job/'state.json',state)
                    return 'CREATED'
                created_voice=stage('voice','.wav',['--model',str(model),'--voice',str(voice)])
                created_whisper=stage('whisper','.srt',['--wav',str(job/'voice.wav'),'--whisper',str(whisper)])
                state['status']='PARTIAL';put(job/'state.json',state)
                print(json.dumps({'status':'PARTIAL','voice':created_voice,'whisper':created_whisper,'note':'local speech and transcript only; visuals, montage, quality and fact review not verified'},indent=2));return 0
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
                    run=subprocess.run(['unshare','-Urn',str(Path(args.python).absolute()),'-c',script,json.dumps(clips),str(out)],cwd=root,env={'PATH':d+':/usr/bin:/bin','HOME':'/tmp'},capture_output=True,text=True,timeout=600)
                    if run.returncode:raise ValueError('original OpenMontage stitch failed')
                state['stages']['reference_montage']={'status':'PARTIAL','artifact':'reference-cut.mp4','sha256':digest(out),'scope':'silent reference re-edit, not original creative production'};put(job/'state.json',state);print(json.dumps(state['stages']['reference_montage']));return 0
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)[:220]}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
