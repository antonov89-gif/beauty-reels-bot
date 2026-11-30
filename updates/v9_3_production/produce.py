#!/usr/bin/env python3
"""Run the existing local 3D scene from a prewritten English script; no LLM calls."""
import argparse,hashlib,json,math,os,sqlite3,subprocess,sys,wave
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'v9_2_engine'))
from audio import digest,synthesize,transcribe,WHISPER
from sound import build

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('prefix','script','kokoro-model','voice-bin','whisper-model','job'):p.add_argument('--'+n,required=True)
    p.add_argument('--hdr');p.add_argument('--width',type=int,default=360);p.add_argument('--height',type=int,default=640);p.add_argument('--fps',type=int,default=30);p.add_argument('--draft-seconds',type=float)
    a=p.parse_args();job=Path(a.job).absolute()
    try:
        if job.is_symlink():raise ValueError('job is a symlink')
        job.mkdir(parents=True,exist_ok=True)
        model=Path(a.whisper_model);text=Path(a.script).read_text(encoding='utf8').strip()
        prefix=Path(a.prefix).resolve()
        files=[HERE/x for x in ('produce.py','assemble.py','engine.py','render.mjs','scene.mjs','browser_prepare.py','sound.py')]+[HERE.parent/'v9_2_engine/audio.py']+[prefix/'node_modules'/x/'package.json' for x in ('three','@sparticuz/chromium','puppeteer-core')]
        ident={'script':digest(a.script),'kokoro':digest(a.kokoro_model),'voice':digest(a.voice_bin),'whisper':{n:digest(model/n) for n in WHISPER},'source':{str(i):digest(f) for i,f in enumerate(files)},'hdr':digest(a.hdr) if a.hdr else None,'width':a.width,'height':a.height,'fps':a.fps,'draft_seconds':a.draft_seconds}
        state=job/'production.json'
        if state.is_symlink():raise ValueError('state is a symlink')
        if state.exists():
            rep=json.loads(state.read_text());
            if rep['identity']!=ident:raise ValueError('identity mismatch; use a different job')
        else:rep={'identity':ident,'stages':{},'status':'IN_PROGRESS','E2E_VERIFIED':False,'paid_calls':0}
        def save():
            tmp=job/f'.state-{os.getpid()}.tmp'
            with tmp.open('x',encoding='utf8') as f:json.dump(rep,f,indent=2);f.write('\n')
            os.replace(tmp,state)
        def stage(name,path,make):
            old=rep['stages'].get(name)
            if old:
                if path.is_symlink() or not path.is_file() or digest(path)!=old['sha256']:raise ValueError(name+' output changed')
            else:
                if path.exists() or path.is_symlink():raise ValueError('untracked '+name+' output')
                info=make();rep['stages'][name]={'sha256':digest(path),'info':info};save()
        wav=job/'voice.wav';srt=job/'words.srt';bed=job/'bed.wav'
        stage('voice',wav,lambda:synthesize(text,a.kokoro_model,a.voice_bin,wav))
        stage('subtitles',srt,lambda:transcribe(wav,model,srt,text))
        with wave.open(str(wav)) as w:seconds=w.getnframes()/w.getframerate()
        if a.draft_seconds is not None:
            if a.draft_seconds<=0:raise ValueError('draft duration must be positive')
            seconds=min(seconds,a.draft_seconds)
        if seconds<=0 or seconds>1800:raise ValueError('duration outside limits')
        stage('bed',bed,lambda:build(bed,seconds))
        count=math.ceil(seconds*a.fps)
        cmd=[sys.executable,str(HERE/'engine.py'),'render','--prefix',str(prefix),'--job',str(job/'frames'),'--start','0','--end',str(count),'--width',str(a.width),'--height',str(a.height),'--fps',str(a.fps),'--captions',str(srt)]
        if a.hdr:cmd+=['--hdr',a.hdr]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=1800)
        if r.returncode:raise ValueError('render failed; inspect preserved frame ledger')
        rep['stages']['frames']=json.loads(r.stdout.strip().splitlines()[-1]);save()
        out=job/'preview.mp4'
        def mux():
            cmd=[sys.executable,str(HERE/'assemble.py'),'--frames',str(job/'frames'),'--voice',str(wav),'--bed',str(bed),'--subtitles',str(srt),'--output',str(out)]
            if a.draft_seconds is not None:cmd+=['--draft-seconds',str(a.draft_seconds)]
            r=subprocess.run(cmd,capture_output=True,text=True,timeout=1800)
            if r.returncode:raise ValueError('mux failed; inspect output and frame ledger')
            return json.loads(r.stdout)
        if rep['stages'].get('mux'):
            db=sqlite3.connect(f'file:{job / "frames" / "frames.sqlite"}?mode=ro',uri=True)
            rows=db.execute('SELECT n,sha256 FROM frames WHERE n>=0 AND n<? ORDER BY n',(count,)).fetchall();db.close()
            frame_set=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()
            if rep['stages']['mux']['info']['frame_set_sha256']!=frame_set:raise ValueError('frame set changed; cached mux cannot be reused')
        stage('mux',out,mux)
        rep['status']='PARTIAL';rep['blocked']=['no automatic LLM plan','reference is not interpreted automatically','professional QC, artistic direction, licenses and independent human review outstanding'];save();print(json.dumps(rep,indent=2));return 2
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)[:240]}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
