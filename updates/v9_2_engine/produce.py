#!/usr/bin/env python3
"""Offline narrated 3D preview with resumable hashed stages; no auto-publication."""
import argparse, hashlib, json, math, os, sqlite3, subprocess, sys, wave
from pathlib import Path
from audio import digest,synthesize,transcribe,make_music
from reference import analyze as analyze_reference
HERE=Path(__file__).resolve().parent

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('prefix','script','kokoro-model','voice-bin','whisper-model','job'):p.add_argument('--'+n,required=True)
    p.add_argument('--reference');p.add_argument('--reverse-script');p.add_argument('--reference-ffmpeg')
    p.add_argument('--width',type=int,default=360);p.add_argument('--height',type=int,default=640);p.add_argument('--fps',type=int,default=30);p.add_argument('--hdr')
    a=p.parse_args();job=Path(a.job).absolute()
    if job.is_symlink():p.error('job cannot be a symlink')
    job.mkdir(parents=True,exist_ok=True)
    state=job/'production.json'
    if state.is_symlink():p.error('state cannot be a symlink')
    try:
        text=Path(a.script).read_text(encoding='utf8').strip()
        identity={'script_sha256':digest(a.script),'kokoro_sha256':digest(a.kokoro_model),'voice_sha256':digest(a.voice_bin),'whisper_sha256':digest(Path(a.whisper_model)/'model.bin'),'width':a.width,'height':a.height,'fps':a.fps,'hdr_sha256':digest(a.hdr) if a.hdr else None,'reference_sha256':digest(a.reference) if a.reference and Path(a.reference).is_file() else None,'reverse_sha256':digest(a.reverse_script) if a.reverse_script and Path(a.reverse_script).is_file() else None,'reference_ffmpeg_sha256':digest(a.reference_ffmpeg) if a.reference_ffmpeg and Path(a.reference_ffmpeg).is_file() else None}
        if state.exists():
            rep=json.loads(state.read_text())
            if rep['identity']!=identity:raise ValueError('job settings/inputs changed; use a new job')
        else:rep={'identity':identity,'stages':{},'status':'IN_PROGRESS','paid_calls':0,'E2E_VERIFIED':False}
        def save():
            tmp=job/f'.production-{os.getpid()}.tmp'
            with tmp.open('x',encoding='utf8') as f:json.dump(rep,f,indent=2);f.write('\n')
            os.replace(tmp,state)
        def cached(stage,file):
            prev=rep['stages'].get(stage);file=Path(file)
            if not prev:
                if file.exists() or file.is_symlink():raise ValueError(f'untracked {stage} output exists; inspect manually')
                return False
            if file.is_symlink() or not file.is_file() or prev.get('sha256')!=digest(file):raise ValueError(f'{stage} output changed; inspect manually')
            return True
        refout=job/'reference-analysis'
        prev=rep['stages'].get('reference')
        if a.reference and a.reverse_script and a.reference_ffmpeg and not (prev and prev.get('status')=='PASS'):
            try:rep['stages']['reference']=analyze_reference(a.reference,a.reverse_script,a.reference_ffmpeg,refout)
            except (OSError,ValueError,subprocess.SubprocessError) as e:rep['stages']['reference']={'status':'BLOCKED','reason':str(e)[:180]}
            save()
        elif prev and prev.get('status')=='PASS':
            if not (refout/'breakdown.json').is_file() or digest(refout/'breakdown.json')!=prev.get('sha256'):raise ValueError('reference analysis changed; inspect manually')
        elif not prev:
            rep['stages']['reference']={'status':'BLOCKED','reason':'reference or pinned original analyzer/full FFmpeg not supplied'};save()
        wav=job/'speech.wav'
        if not cached('voice',wav): rep['stages']['voice']=synthesize(text,a.kokoro_model,a.voice_bin,wav);save()
        srt=job/'words.srt'
        if not cached('whisper',srt): rep['stages']['whisper']=transcribe(wav,a.whisper_model,srt,text);save()
        with wave.open(str(wav)) as w:seconds=w.getnframes()/w.getframerate()
        count=math.ceil(seconds*a.fps)
        if not 0<count<=a.fps*1800:raise ValueError('duration outside 30-minute limit')
        music=job/'music.wav'
        if not cached('music',music):rep['stages']['music']=make_music(seconds,music);save()
        cmd=[sys.executable,str(HERE/'engine.py'),'render','--prefix',a.prefix,'--job',str(job/'frames'),'--start','0','--end',str(count),'--width',str(a.width),'--height',str(a.height),'--fps',str(a.fps),'--captions',str(srt)]
        if a.hdr:cmd+=['--hdr',a.hdr]
        render=subprocess.run(cmd,capture_output=True,text=True,timeout=1800)
        if render.returncode:raise ValueError('3D rendering blocked; frame progress preserved')
        rep['stages']['3d_frames']=json.loads(render.stdout.strip().splitlines()[-1]);save()
        db=sqlite3.connect(f'file:{job / "frames" / "frames.sqlite"}?mode=ro',uri=True)
        frame_rows=db.execute('SELECT n,sha256 FROM frames WHERE n>=0 AND n<? ORDER BY n',(count,)).fetchall();db.close()
        if len(frame_rows)!=count:raise ValueError('frame ledger incomplete')
        frame_set=hashlib.sha256(json.dumps(frame_rows,separators=(',',':')).encode()).hexdigest()
        out=job/'preview.mp4'
        mux_cached=cached('mux',out)
        if mux_cached and rep['stages']['mux'].get('frame_set_sha256')!=frame_set:raise ValueError('rendered frame set changed; cached video must not be reused')
        if not mux_cached:
            import imageio_ffmpeg
            cmd=[imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-n','-framerate',str(a.fps),'-i',str(job/'frames/frame-%06d.png'),'-i',str(wav),'-i',str(music),'-i',str(srt),'-filter_complex','[1:a]volume=1[voice];[2:a]volume=0.25[music];[voice][music]amix=inputs=2:duration=first:normalize=0[a]','-frames:v',str(count),'-map','0:v:0','-map','[a]','-map','3:0','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-c:s','mov_text','-movflags','+faststart',str(out)]
            subprocess.run(cmd,check=True,timeout=1800);rep['stages']['mux']={'sha256':digest(out),'frame_set_sha256':frame_set,'duration_audio_sec':round(seconds,3),'subtitle':'word-level Whisper mov_text stream'};save()
        rep['status']='PARTIAL';rep['blocked']=['automatic script/storyboard and LLM not integrated','HDRI asset not supplied' if not a.hdr else 'HDRI visual quality not reviewed','professional quality and visual lip-sync not verified','Remotion/OpenMontage/HyperFrames not integrated in this video'];
        if rep['stages']['reference'].get('status')!='PASS':rep['blocked'].append('reference analysis blocked')
        save()
        print(json.dumps(rep,indent=2));return 2
    except (OSError,ValueError,ImportError,subprocess.SubprocessError,KeyError) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)[:200],'note':'completed stage state is preserved; no paid calls'}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
