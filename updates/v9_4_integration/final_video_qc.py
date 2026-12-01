#!/usr/bin/env python3
"""Offline final-MP4 technical QC and human-review packet; never edits the source."""
import argparse, hashlib, json, math, re, subprocess, sys
from fractions import Fraction
from pathlib import Path
from PIL import Image, ImageDraw


def run(args, timeout=180, binary=False):
    p=subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    if p.returncode:
        raise RuntimeError(f'{Path(args[0]).name} exited {p.returncode}: '+p.stderr.decode(errors='replace')[-500:])
    return (p.stdout if binary else p.stdout.decode(errors='replace'), p.stderr.decode(errors='replace'))


def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def number(x):
    try:
        f=float(x)
        return round(f,4) if math.isfinite(f) else None
    except (ValueError,TypeError): return None


def intervals(log, kind, duration):
    if kind=='black':
        return [{'start':float(a),'end':float(b)} for a,b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)',log)]
    ev=re.findall(r'\b'+kind+r'_(start|end):\s*(-?[\d.]+)',log)
    out=[]; start=None
    for tag,t in ev:
        t=max(0,float(t))
        if tag=='start': start=t
        elif start is not None:
            out.append({'start':start,'end':t});start=None
    if start is not None: out.append({'start':start,'end':duration})
    return out


def inspect(src,out,width=1080,height=1920,fps=30,min_duration=30,max_duration=45,timeout=300,samples=8):
    src=Path(src).resolve(strict=True);out=Path(out)
    if not src.is_file() or out.exists() or out.is_symlink(): raise ValueError('source must be file and output must be new')
    if not (0<min_duration<=max_duration<=1800 and 1<=samples<=12 and 1<=fps<=120 and width>0 and height>0): raise ValueError('invalid QC limits')
    before=sha(src)
    data=json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(src)],timeout)[0])
    streams=data.get('streams',[]);v=next((s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')),None);a=next((s for s in streams if s.get('codec_type')=='audio'),None)
    if not v: raise ValueError('no video stream')
    duration=number(data.get('format',{}).get('duration'))
    if duration is None or not 0<duration<=1800: raise ValueError('duration missing or outside 0–1800 seconds')
    try: actual_fps=float(Fraction(v.get('avg_frame_rate','0/1')))
    except (ValueError,ZeroDivisionError): actual_fps=0
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    failures=[];warnings=[]
    if (v.get('width'),v.get('height'))!=(width,height): failures.append('resolution_mismatch')
    if abs(actual_fps-fps)>.05: failures.append('average_fps_mismatch')
    if not min_duration-.05<=duration<=max_duration+.05: failures.append('duration_out_of_range')
    if v.get('codec_name')!='h264': warnings.append('video_codec_not_h264')
    # MP4 container duration can conceal unequal stream lengths.
    video_duration=number(v.get('duration'))
    audio_duration=number(a.get('duration')) if a else None
    tolerance=max(0.1,2/fps)
    if video_duration is None or video_duration<=0: failures.append('video_duration_unverified')
    elif not min_duration-.05<=video_duration<=max_duration+.05: failures.append('video_duration_out_of_range')
    if a and (audio_duration is None or audio_duration<=0): failures.append('audio_duration_unverified')
    if a and video_duration is not None and audio_duration is not None and abs(video_duration-audio_duration)>tolerance: failures.append('audio_video_duration_mismatch')
    if not a: failures.append('missing_audio')
    elif a.get('codec_name')!='aac': warnings.append('audio_codec_not_aac')
    cmd=['ffmpeg','-hide_banner','-nostdin','-xerror','-i',str(src),'-map',f'0:{v["index"]}','-vf','blackdetect=d=0.35:pix_th=0.10,freezedetect=n=-50dB:d=1.5']
    if a: cmd+=['-map',f'0:{a["index"]}','-af','silencedetect=n=-45dB:d=0.8,loudnorm=I=-14:TP=-1:LRA=11:print_format=json']
    cmd+=['-f','null','-']
    decoded=False;log=''
    try: _,log=run(cmd,timeout); decoded=True
    except (RuntimeError,subprocess.TimeoutExpired): failures.append('decode_failed_or_timed_out')
    black=intervals(log,'black',duration);freeze=intervals(log,'freeze',duration);silence=intervals(log,'silence',duration)
    loudness={}
    for match in re.findall(r'\{\s*"input_i".*?\}',log,re.S):
        try: loudness={k:number(x) for k,x in json.loads(match).items() if k.startswith('input_')}
        except ValueError: pass
    if black: warnings.append('black_intervals_review')
    if freeze: warnings.append('freeze_intervals_review')
    if silence: warnings.append('silence_intervals_review')
    if a and decoded and sum(x['end']-x['start'] for x in silence)>=duration*.95: failures.append('near_total_silence')
    if a and loudness.get('input_tp') is not None and loudness['input_tp']>-1: warnings.append('true_peak_above_minus_1_dbtp')
    if a and loudness.get('input_i') is not None and not -18<=loudness['input_i']<=-11: warnings.append('integrated_loudness_outside_review_band')
    if a and decoded and loudness.get('input_i') is None: warnings.append('integrated_loudness_unavailable')
    # Compact contact sheet for editorial review, not an automated quality score.
    thumbs=[]; tile_w,tile_h=180,320
    for i in range(samples):
        t=duration*(i+.5)/samples
        try:
            raw,_=run(['ffmpeg','-v','error','-nostdin','-ss',str(t),'-i',str(src),'-map',f'0:{v["index"]}','-frames:v','1','-vf',f'scale={tile_w}:{tile_h}:force_original_aspect_ratio=decrease,pad={tile_w}:{tile_h}:(ow-iw)/2:(oh-ih)/2','-f','image2pipe','-vcodec','png','-threads','1','-'],min(timeout,60),True)
            import io
            im=Image.open(io.BytesIO(raw)).convert('RGB');thumbs.append((t,im))
        except (RuntimeError,subprocess.TimeoutExpired,OSError): warnings.append('sample_frame_unavailable')
    if thumbs:
        cols=min(4,len(thumbs));rows=math.ceil(len(thumbs)/cols);sheet=Image.new('RGB',(cols*(tile_w+8),rows*(tile_h+30)),(24,24,24));draw=ImageDraw.Draw(sheet)
        for i,(t,im) in enumerate(thumbs):
            x=(i%cols)*(tile_w+8)+4;y=(i//cols)*(tile_h+30)+4;sheet.paste(im,(x,y));draw.text((x,y+tile_h+5),f'{t:.2f}s',fill='white')
        sheet.save(out/'contact_sheet.jpg',quality=88)
    if before!=sha(src): failures.append('source_changed_during_qc')
    report={'schema':'factory-final-mp4-qc/1','source_sha256':before,'technical_status':'FAIL' if failures else 'REVIEW_REQUIRED' if warnings else 'PASS','editorial_status':'NOT_REVIEWED','duration_seconds':duration,'video_duration_seconds':video_duration,'audio_duration_seconds':audio_duration,'video':{'width':v.get('width'),'height':v.get('height'),'average_fps':actual_fps,'codec':v.get('codec_name')},'audio':{'present':bool(a),'codec':a.get('codec_name') if a else None,'loudness':loudness},'subtitle_streams':sum(s.get('codec_type')=='subtitle' for s in streams),'decode_success':decoded,'failures':failures,'warnings':sorted(set(warnings)),'intervals':{'black':black,'freeze':freeze,'silence':silence},'contact_sheet':'contact_sheet.jpg' if thumbs else None,'sample_times_seconds':[round(t,3) for t,_ in thumbs],'unverified':['burned-in captions and timing','speech intelligibility and language','lip sync','storytelling and retention','visual quality and reference similarity','copyright and factual accuracy','constant frame pacing','all secondary streams']}
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('video');p.add_argument('output');p.add_argument('--width',type=int,default=1080);p.add_argument('--height',type=int,default=1920);p.add_argument('--fps',type=int,default=30);p.add_argument('--min-duration',type=float,default=30);p.add_argument('--max-duration',type=float,default=45);p.add_argument('--timeout',type=int,default=300);p.add_argument('--samples',type=int,default=8);a=p.parse_args()
    try:r=inspect(a.video,a.output,a.width,a.height,a.fps,a.min_duration,a.max_duration,a.timeout,a.samples);print(json.dumps(r));return 2 if r['technical_status']=='FAIL' else 0
    except (ValueError,OSError,RuntimeError,subprocess.TimeoutExpired) as e:print(str(e),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
