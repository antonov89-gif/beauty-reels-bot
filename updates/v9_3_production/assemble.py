#!/usr/bin/env python3
"""Verify frame ledger and assemble a local draft or full-resolution evaluation."""
import argparse,hashlib,json,math,sqlite3,subprocess,sys,wave
from pathlib import Path
import imageio_ffmpeg
from engine import frames

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('frames','voice','bed','subtitles','output'):p.add_argument('--'+arg,required=True)
    p.add_argument('--draft-seconds',type=float)
    a=p.parse_args(); directory=Path(a.frames).absolute();out=Path(a.output).absolute()
    if out.exists() or out.is_symlink():p.error('output exists')
    try:
        dbpath=directory/'frames.sqlite'
        if dbpath.is_symlink() or not dbpath.is_file():raise ValueError('missing or unsafe frame ledger')
        db=sqlite3.connect(f'file:{dbpath}?mode=ro',uri=True)
        config=json.loads(db.execute("SELECT v FROM meta WHERE k='config'").fetchone()[0]);fingerprint=db.execute("SELECT v FROM meta WHERE k='fingerprint'").fetchone()[0]
        with wave.open(a.voice,'rb') as w:duration=w.getnframes()/w.getframerate()
        if a.draft_seconds:duration=min(duration,a.draft_seconds)
        count=math.ceil(duration*config['fps']);bad=frames(db,directory,0,count)
        rows=db.execute('SELECT n,sha256 FROM frames WHERE n>=0 AND n<? ORDER BY n',(count,)).fetchall();db.close()
        frame_set=hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()
        if bad:raise ValueError('missing or corrupt frame(s): '+str(bad[:20]))
        ff=imageio_ffmpeg.get_ffmpeg_exe()
        command=[ff,'-hide_banner','-loglevel','error','-n','-framerate',str(config['fps']),'-i',str(directory/'frame-%06d.png'),'-i',a.voice,'-i',a.bed,'-i',a.subtitles,'-filter_complex','[1:a]volume=1[v];[2:a]volume=0.15[m];[v][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-2.5:LRA=7[a]','-map','0:v:0','-map','[a]','-map','3:0','-frames:v',str(count),'-t',str(duration),'-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-c:s','mov_text','-movflags','+faststart',str(out)]
        subprocess.run(command,check=True,timeout=1800)
        print(json.dumps({'status':'PARTIAL','output_sha256':sha(out),'voice_sha256':sha(a.voice),'bed_sha256':sha(a.bed),'subtitles_sha256':sha(a.subtitles),'frame_fingerprint':fingerprint,'frame_set_sha256':frame_set,'frames':count,'seconds':duration,'width':config['width'],'height':config['height'],'fps':config['fps'],'note':'automatic technical checks only; no claim of professional quality or authenticity review'}))
        return 0
    except (OSError,ValueError,sqlite3.Error,subprocess.SubprocessError) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)[:240]}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
