#!/usr/bin/env python3
"""Execute a key-free, local reference-analysis and supplied-assets MP4 pipeline."""
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
from layout import discover, LayoutError

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--studio-root',default='.'); p.add_argument('--out',required=True)
    p.add_argument('--reference',help='optional reference; its absence does not block independent assembly')
    for n in ('script','storyboard','visual','voice','subtitles'): p.add_argument('--'+n,required=True)
    p.add_argument('--seconds',type=int,choices=range(30,61),default=30,metavar='30..60')
    p.add_argument('--width',type=int,default=720); p.add_argument('--height',type=int,default=1280)
    p.add_argument('--repair-runtime', help='opt-in: create a new isolated runtime outside the repo if supported modules are missing')
    a=p.parse_args()
    if a.repair_runtime:
        repair=Path(__file__).with_name('recover.py')
        try:
            rr=subprocess.run([sys.executable,str(repair),'--restore','--runtime',a.repair_runtime],capture_output=True,text=True,timeout=700,check=True)
            state=json.loads(rr.stdout.strip().splitlines()[-1])
            if state.get('action')=='RESTORED_IN_ISOLATED_VENV':
                args=[]; skip=False
                for arg in sys.argv[1:]:
                    if skip: skip=False; continue
                    if arg=='--repair-runtime': skip=True; continue
                    if arg.startswith('--repair-runtime='): continue
                    args.append(arg)
                os.execv(state['python'],[state['python'],str(Path(__file__).resolve()),*args])
            if state.get('action')!='NONE': raise ValueError('recovery blocked')
        except (OSError,ValueError,subprocess.SubprocessError,IndexError):
            print('BLOCKED: isolated recovery failed; no existing tools changed',file=sys.stderr); return 2
    try: root,studio=discover(a.studio_root)
    except (LayoutError,OSError) as e: p.error(str(e))
    output=Path(a.out).absolute()
    if a.width<16 or a.height<16 or a.width%2 or a.height%2 or a.width*16 != a.height*9: p.error('width/height must be even with 9:16 ratio')
    files={n:Path(getattr(a,n)).resolve() for n in ('script','storyboard','visual','voice','subtitles')}
    reference_error=None
    if a.reference:
        ref=Path(a.reference).resolve()
        if ref.is_file() and ref.stat().st_size: files['reference']=ref
        else: reference_error='reference not found or empty; independent assembly continues'
    for n,f in files.items():
        if not f.is_file() or f.stat().st_size==0: p.error(n+' must be a nonempty file')
    if output.exists() or output.is_symlink(): p.error('output directory must not already exist')
    output.mkdir(parents=False,exist_ok=False)
    result={'version':'9-alpha','scope':'offline supplied-assets assembly; not complete generation','stages':{},'inputs_sha256':{k:sha(v) for k,v in files.items()},'E2E_VERIFIED':False,'paid_calls':0}
    stages=result['stages']
    def save(): (output/'report.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    def blocked(name,reason):
        stages[name]={'status':'BLOCKED','reason':reason}; result['status']='BLOCKED'; save(); print(json.dumps(result,indent=2)); return 2
    # The studio modules are used as-is; V9 does not overwrite or patch them.
    sys.path.insert(0,str(studio))
    try:
        import media, subtitle_check
        ffmpeg=media.ffmpeg_exe()
        voice=media.probe(str(files['voice'])); visual=media.probe(str(files['visual']))
        if not visual['has_video'] or not voice['has_audio']: return blocked('inputs','visual needs video and voice needs audio')
        if (voice.get('duration_sec') or 0)<a.seconds: return blocked('inputs','narration audio shorter than requested duration')
        stages['inputs']={'status':'PASS','script_and_storyboard':'supplied; authorship and content NOT VERIFIED'}
        cues=subtitle_check.parse_srt(files['subtitles'].read_text(encoding='utf-8-sig'))
        sub=subtitle_check.check(cues,a.seconds); stages['subtitles']={'status':sub['verdict'],'cue_count':sub['cues'],'issues':sub['issues'],'scope':'SRT structure only'}
        if sub['verdict']!='PASS': return blocked('subtitles_gate','invalid SRT')
        if 'reference' not in files:
            stages['reference_analysis']={'status':'BLOCKED','reason':reference_error or 'no reference supplied; independent assembly continues'}
        else:
            try:
                import reverse_video
                rev=reverse_video.run(str(files['reference']),str(output/'reference-analysis'))
                stages['reference_analysis']={'status':rev.get('verdict','BLOCKED'),'shots':rev.get('shots'),'scope':'upstream Simcraft with documented Arena patch via existing adapter'}
            except Exception as e:
                stages['reference_analysis']={'status':'BLOCKED','reason':type(e).__name__+'; independent assembly continues'}
        dest=output/'short.mp4'
        cmd=[ffmpeg,'-nostdin','-hide_banner','-loglevel','error','-n','-stream_loop','-1','-i',str(files['visual']),'-i',str(files['voice']),'-i',str(files['subtitles']),'-t',str(a.seconds),'-vf',f'scale={a.width}:{a.height}:force_original_aspect_ratio=decrease,pad={a.width}:{a.height}:(ow-iw)/2:(oh-ih)/2','-map','0:v:0','-map','1:a:0','-map','2:0','-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-c:s','mov_text','-movflags','+faststart',str(dest)]
        rendered=subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True,timeout=600)
        if rendered.returncode or not dest.is_file(): return blocked('render','FFmpeg failed; partial output may remain')
        info=media.probe(str(dest)); duration=info.get('duration_sec') or 0
        if not (info.get('has_video') and info.get('has_audio') and 30<=duration<=60): return blocked('media_qc','output duration or video/audio streams invalid')
        stream_info=subprocess.run([ffmpeg,'-hide_banner','-i',str(dest)],capture_output=True,text=True,timeout=60).stderr
        if 'Subtitle:' not in stream_info: return blocked('media_qc','rendered MP4 does not contain a subtitle stream')
        stages['render']={'status':'PASS','duration_sec':duration,'sha256':sha(dest),'subtitles':'embedded selectable mov_text stream verified; not verified visually'}
        try:
            import color_check
            frames=media.extract_frames(str(dest),str(output/'qc-frames'),fps=1,max_frames=6)
            color=color_check.check(frames) if frames else {'verdict':'BLOCKED','issues':['no frames']}
            stages['color_exposure']={'status':color['verdict'],'issues':color.get('issues',[]),'scope':'sampled frames only'}
        except Exception as e: stages['color_exposure']={'status':'BLOCKED','reason':type(e).__name__}
        try:
            wav=media.extract_audio(str(dest),str(output/'qc-audio.wav')); stats=media.audio_stats(wav)
            stages['audio_measurement']={'status':'PASS' if stats.get('rms_db') is not None else 'BLOCKED','rms_db':stats.get('rms_db'),'peak_db':stats.get('peak_db'),'silence_segments':stats.get('silence_segments'),'scope':'signal only, not intelligibility or lip sync'}
        except Exception as e: stages['audio_measurement']={'status':'BLOCKED','reason':type(e).__name__}
        for key,reason in {'visual_quality':'sampled color only; semantic review missing','editing':'editing quality not assessed','narration':'intelligibility and voice identity not tested','lip_sync':'facial synchrony not measured','retention':'audience retention not measurable from file','reference_similarity':'semantic similarity not verified','tool_interoperability':'OpenMontage, HyperFrames, Graphify, Spec Kit, Code Mode, FreeLLMAPI, RTK and OpenCode not executed in this chain','generation':'script, storyboard, visuals and voice supplied rather than generated'}.items(): stages[key]={'status':'BLOCKED','reason':reason}
        result['status']='PARTIAL'; save(); print(json.dumps(result,indent=2,ensure_ascii=False)); return 2
    except Exception as e:
        return blocked('pipeline',type(e).__name__+': '+str(e)[:180])
if __name__=='__main__': sys.exit(run())
