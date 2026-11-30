#!/usr/bin/env python3
"""Local V9.2 frame engine: render, resume, verify and encode; no model/API calls."""
import argparse, hashlib, json, os, re, sqlite3, subprocess, sys, tempfile
from pathlib import Path
from browser_prepare import prepare
HERE=Path(__file__).resolve().parent

def hashfile(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def frames(db,job,start,end):
    rows=dict(db.execute('SELECT n,sha256 FROM frames WHERE n>=? AND n<?',(start,end)))
    bad=[]
    for n in range(start,end):
        f=job/f'frame-{n:06d}.png'
        if f.is_symlink() or not f.is_file() or n not in rows or hashfile(f)!=rows[n]: bad.append(n)
    return bad

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='action',required=True)
    r=sub.add_parser('render');r.add_argument('--prefix',required=True);r.add_argument('--job',required=True);r.add_argument('--width',type=int,default=360);r.add_argument('--height',type=int,default=640);r.add_argument('--fps',type=int,default=30);r.add_argument('--start',type=int,required=True);r.add_argument('--end',type=int,required=True);r.add_argument('--hdr');r.add_argument('--captions');r.add_argument('--shots');r.add_argument('--repair',action='store_true')
    s=sub.add_parser('status');s.add_argument('--job',required=True);s.add_argument('--start',type=int,required=True);s.add_argument('--end',type=int,required=True)
    e=sub.add_parser('encode');e.add_argument('--job',required=True);e.add_argument('--out',required=True);e.add_argument('--start',type=int,required=True);e.add_argument('--end',type=int,required=True)
    a=p.parse_args();job=Path(a.job).absolute()
    if a.end<=a.start or a.start<0: p.error('invalid frame range')
    try:
        if a.action=='render':
            if job.is_symlink(): raise ValueError('job directory is a symlink')
            cfg={k:getattr(a,k) for k in ('width','height','fps','start','end','hdr','repair')}
            cfg['captions']=[]
            cfg['shots']=json.loads(Path(a.shots).read_text(encoding='utf8')) if a.shots else None
            if a.captions:
                def secs(t):
                    h,m,rest=t.split(':');sec,ms=rest.split(',');return int(h)*3600+int(m)*60+int(sec)+int(ms)/1000
                for block in re.split(r'\n\s*\n',Path(a.captions).read_text(encoding='utf8').strip()):
                    lines=block.strip().splitlines()
                    if len(lines)<3 or ' --> ' not in lines[1]:raise ValueError('invalid SRT cue')
                    start,end=lines[1].split(' --> ',1);start=secs(start);end=secs(end)
                    if end<=start or (cfg['captions'] and start<cfg['captions'][-1]['end']):raise ValueError('invalid or overlapping SRT time range')
                    cfg['captions'].append({'start':start,'end':end,'text':' '.join(lines[2:])})
            with tempfile.TemporaryDirectory(prefix='v92-libs-') as tmp:
                libs=prepare(a.prefix,Path(tmp)/'lib'); config=Path(tmp)/'config.json';config.write_text(json.dumps(cfg))
                env=dict(os.environ);env['LD_LIBRARY_PATH']=libs+(':'+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
                r=subprocess.run(['node',str(HERE/'render.mjs'),str(Path(a.prefix).resolve()),str(job),str(config)],env=env,timeout=1800)
                return r.returncode
        dbpath=job/'frames.sqlite'
        if dbpath.is_symlink() or not dbpath.is_file(): raise ValueError('state database missing or unsafe')
        db=sqlite3.connect(f'file:{dbpath}?mode=ro',uri=True)
        cfg=json.loads(db.execute("SELECT v FROM meta WHERE k='config'").fetchone()[0]); bad=frames(db,job,a.start,a.end);db.close()
        if a.action=='status': print(json.dumps({'status':'PASS' if not bad else 'BLOCKED','bad_frames':bad,'frame_count':a.end-a.start,'config':cfg}));return 0 if not bad else 2
        if bad: raise ValueError('missing or changed frames: '+str(bad[:20]))
        out=Path(a.out).absolute()
        if out.exists() or out.is_symlink(): raise ValueError('output already exists')
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
        cmd=[ff,'-hide_banner','-loglevel','error','-n','-framerate',str(cfg['fps']),'-start_number',str(a.start),'-i',str(job/'frame-%06d.png'),'-frames:v',str(a.end-a.start),'-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(out)]
        subprocess.run(cmd,check=True,timeout=1800); print(json.dumps({'status':'PARTIAL','video':str(out),'sha256':hashfile(out),'note':'visual-only render: no narration, subtitles, quality approval or publication'}));return 0
    except (ValueError,OSError,sqlite3.Error,subprocess.SubprocessError,ImportError) as ex:
        print(json.dumps({'status':'BLOCKED','reason':str(ex)[:240]}),file=sys.stderr);return 2
if __name__=='__main__': sys.exit(main())
