#!/usr/bin/env python3
"""Recover corrupted frame files into a new V9.4 job; never change the source job."""
import argparse,fcntl,hashlib,json,os,shutil,sqlite3,subprocess,sys
from pathlib import Path
from urllib.parse import urlparse,unquote
from factory import V92,put
from production import sha,run

def safe_artifact(job, entry):
 name=entry['artifact'];p=Path(name)
 if p.is_absolute() or '..' in p.parts or not p.parts:raise ValueError('unsafe artifact path')
 current=job
 for part in p.parts:
  current=current/part
  if current.is_symlink():raise ValueError('symlink in artifact path')
 if not current.is_file() or sha(current)!=entry['sha256']:raise ValueError('source artifact missing or changed: '+name)
 return p

def repair(source,target,args):
 if source.is_symlink() or not source.is_dir() or (source/'state.json').is_symlink() or (source/'.lock').is_symlink() or not (source/'.lock').is_file():raise ValueError('unsafe source job')
 if target.exists() or target.is_symlink():raise ValueError('target must not exist')
 if source in target.parents:raise ValueError('target must be outside source')
 with (source/'.lock').open('r+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  state=json.loads((source/'state.json').read_text());stages=state['stages']
  if state.get('schema')!='v94-factory/1' or not all(k in stages for k in ('agent_plan','voice','whisper','render_shots','frames','production')):raise ValueError('incomplete source job')
  keep=('agent_plan','speech_script','voice','whisper','analysis','reference_plan','render_shots')
  paths=[safe_artifact(source,stages[k]) for k in keep if k in stages]
  for k in ('agent_plan','voice','whisper','render_shots'):
   if stages[k]['artifact']!=dict(agent_plan='agent_plan.json',voice='voice.wav',whisper='whisper.srt',render_shots='render_shots.json')[k]:raise ValueError('unexpected artifact location')
  frame_dir=source/'frames';dbpath=frame_dir/'frames.sqlite';html=frame_dir/'scene.html'
  if frame_dir.is_symlink() or dbpath.is_symlink() or not dbpath.is_file() or html.is_symlink() or not html.is_file():raise ValueError('unsafe frame ledger')
  for suffix in ('-wal','-journal'):
   side=Path(str(dbpath)+suffix)
   if side.exists() or side.is_symlink():raise ValueError('active SQLite journal: stop writers before repair')
  count=stages['production']['frames']
  if isinstance(count,bool) or not isinstance(count,int) or not 1<=count<=108000:raise ValueError('invalid frame count')
  db=sqlite3.connect(f'file:{dbpath}?mode=ro',uri=True)
  try:
   cfg=json.loads(db.execute("SELECT v FROM meta WHERE k='config'").fetchone()[0]);fingerprint=db.execute("SELECT v FROM meta WHERE k='fingerprint'").fetchone()[0]
   rows=db.execute('SELECT n,sha256 FROM frames WHERE n>=0 AND n<? ORDER BY n',(count,)).fetchall()
  finally:db.close()
  if len(rows)!=count or any(row[0]!=i for i,row in enumerate(rows)):raise ValueError('frame ledger incomplete; manual recovery needed')
  if fingerprint!=stages['frames']['fingerprint'] or hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()!=stages['production']['frame_set_sha256']:raise ValueError('frame ledger differs from production record')
  bad=[]
  for n,h in rows:
   f=frame_dir/f'frame-{n:06d}.png'
   if f.is_symlink():raise ValueError('symlink frame rejected')
   if not f.is_file() or sha(f)!=h:bad.append(n)
  if not bad:raise ValueError('no damaged frames found; no recovery needed')
  if len(bad)>args.max_frames:raise ValueError('damaged frame limit exceeded')
  if any(cfg.get(k)!=stages['production'][k] for k in ('width','height','fps')):raise ValueError('production configuration differs')
  target.mkdir(parents=False)
  for path in paths:
   dst=target/path;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source/path,dst)
   if sha(dst)!=sha(source/path):raise ValueError('artifact copy verification failed')
  dest=target/'frames';dest.mkdir()
  # Copy a read-only ledger snapshot and only known, regular frame files.
  srcdb=sqlite3.connect(f'file:{dbpath}?mode=ro',uri=True);dstdb=sqlite3.connect(dest/'frames.sqlite')
  try:srcdb.backup(dstdb)
  finally:dstdb.close();srcdb.close()
  shutil.copyfile(html,dest/'scene.html')
  for n,_ in rows:
   src=frame_dir/f'frame-{n:06d}.png'
   if src.is_file():shutil.copyfile(src,dest/src.name)
  new=dict(state);new['stages']={k:stages[k] for k in keep if k in stages};new['status']='PARTIAL';new['E2E_VERIFIED']=False
  put(target/'state.json',new)
  shots=json.loads((source/'render_shots.json').read_text())
  affected=sorted({i+1 for n in bad for i,shot in enumerate(shots) if shot['start']<=n/cfg['fps']<shot['end']})
  info={'schema':'v97-recovery/1','source_state_sha256':sha(source/'state.json'),'source_frame_set_sha256':stages['production']['frame_set_sha256'],'damaged_frames':bad,'affected_scenes':affected,'scope':'new derived job; original job not modified; review output manually'}
  put(target/'recovery.json',info)
  new['stages']['recovery']={'status':'PARTIAL','artifact':'recovery.json','sha256':sha(target/'recovery.json')};put(target/'state.json',new)
  hdr=cfg.get('hdr')
  if hdr:
   u=urlparse(hdr)
   if u.scheme!='file' or u.netloc or u.query or u.fragment:raise ValueError('unsupported HDR location')
   hdr=unquote(u.path)
  isolate=['unshare','-Urn','sh','-c','ip link set lo up && exec "$@"','sh']
  env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':'/tmp'}
  for n in bad:
   cmd=[sys.executable,str(V92/'engine.py'),'render','--prefix',args.prefix,'--job',str(dest),'--start',str(n),'--end',str(n+1),'--width',str(cfg['width']),'--height',str(cfg['height']),'--fps',str(cfg['fps']),'--shots',str(target/'render_shots.json'),'--captions',str(target/'whisper.srt'),'--repair']
   if hdr:cmd+=['--hdr',hdr]
   r=subprocess.run(isolate+cmd,env=env,capture_output=True,text=True,timeout=1800)
   if r.returncode:raise ValueError('frame repair blocked; target preserved for inspection')
  args.job=str(target);args.width=cfg['width'];args.height=cfg['height'];args.fps=cfg['fps'];args.hdr=hdr;args.reference_style=bool(stages['render_shots'].get('reference_plan_sha256'))
  result=run(target,new,args,lambda:put(target/'state.json',new),V92)
  from quality import check
  result['quality']=check(target,new,lambda:put(target/'state.json',new));result['repaired_frames']=bad;result['affected_scenes']=affected;result['source_unchanged_by_design']=True
  return result

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True);p.add_argument('--target',required=True);p.add_argument('--prefix',required=True);p.add_argument('--ffprobe',required=True);p.add_argument('--max-frames',type=int,default=20);args=p.parse_args()
 try:
  if not 1<=args.max_frames<=100:raise ValueError('max-frames must be 1..100')
  print(json.dumps(repair(Path(args.source).absolute(),Path(args.target).absolute(),args),indent=2));return 0
 except (ValueError,OSError,KeyError,TypeError,sqlite3.Error,subprocess.SubprocessError,ImportError) as e:
  print(json.dumps({'status':'BLOCKED','reason':str(e)}),file=sys.stderr);return 2
if __name__=='__main__':sys.exit(main())
