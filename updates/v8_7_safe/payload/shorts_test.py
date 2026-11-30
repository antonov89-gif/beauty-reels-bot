#!/usr/bin/env python3
"""Local media assembly smoke test using supplied assets, not an AI generation pipeline."""
import argparse, hashlib, json, shutil, subprocess, sys
from pathlib import Path

def run(cmd, cwd=None, timeout=300):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=True)

def probe(exe, path):
    r=run([exe,'-v','error','-show_entries','format=duration:stream=codec_type','-of','json',str(path)])
    return json.loads(r.stdout)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description='Offline 30–60s supplied-asset FFmpeg smoke test; no generation or publishing')
    for name in ('reference','script','storyboard','visual','voice','subtitles','out-dir'): p.add_argument('--'+name,required=True)
    p.add_argument('--seconds',type=int,default=30,choices=range(30,61),metavar='30..60')
    a=p.parse_args(); inputs={n:Path(getattr(a,n)).resolve() for n in ('reference','script','storyboard','visual','voice','subtitles')}
    for n,path in inputs.items():
        if not path.is_file() or path.stat().st_size == 0: p.error(f'{n} must be a nonempty regular file')
    output=Path(a.out_dir).absolute()
    if output.exists() or output.is_symlink(): p.error('out-dir must not exist; refusing overwrite')
    ffmpeg=shutil.which('ffmpeg'); ffprobe=shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        print('BLOCKED: system ffmpeg and ffprobe are required',file=sys.stderr); return 2
    try:
        ref=probe(ffprobe,inputs['reference']); vis=probe(ffprobe,inputs['visual']); voice=probe(ffprobe,inputs['voice'])
        if not any(s.get('codec_type')=='video' for s in ref.get('streams',[])): raise ValueError('reference has no video stream')
        if not any(s.get('codec_type')=='video' for s in vis.get('streams',[])): raise ValueError('visual has no video stream')
        if not any(s.get('codec_type')=='audio' for s in voice.get('streams',[])): raise ValueError('voice has no audio stream')
        if float(voice.get('format',{}).get('duration',0)) < a.seconds: raise ValueError('voice shorter than selected duration')
        output.mkdir(parents=False,exist_ok=False)
        shutil.copyfile(inputs['subtitles'],output/'captions.srt')
        out=output/'short.mp4'
        run([ffmpeg,'-nostdin','-v','error','-n','-stream_loop','-1','-i',str(inputs['visual']),'-i',str(inputs['voice']),'-t',str(a.seconds),'-vf',"scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:(oh-ih)/2,subtitles=captions.srt",'-map','0:v:0','-map','1:a:0','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(out)],cwd=output)
        info=probe(ffprobe,out); duration=float(info.get('format',{}).get('duration',0)); streams={s.get('codec_type') for s in info.get('streams',[])}
        if not (30 <= duration <= 60 and {'video','audio'} <= streams): raise ValueError('output duration or streams failed QC')
        report={'status':'PARTIAL', 'local_assembly':'PASS', 'duration_seconds':duration, 'output_sha256':sha(out), 'input_sha256':{k:sha(v) for k,v in inputs.items()}, 'not_verified':['reference content analysis','script creation','storyboard creation','visual generation','animation creation','voice generation','tool interoperability','subtitle timing and legibility','human authenticity and quality review'], 'note':'Supplied assets assembled locally. Not full production E2E; no paid calls or publish.'}
        (output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2)); return 0
    except (OSError,ValueError,subprocess.SubprocessError,json.JSONDecodeError) as e:
        print('BLOCKED: media test failed ('+type(e).__name__+'); inspect input, ffmpeg codecs and libass; partial output may remain',file=sys.stderr); return 1
if __name__ == '__main__': sys.exit(main())
