"""Conservative technical QC for the existing V9.4 job; not editorial approval."""
import hashlib,json,math,re,wave
from pathlib import Path
from PIL import Image,ImageChops,ImageStat

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def check(job,state,save):
 from factory import put
 prod=state['stages'].get('production');shots=state['stages'].get('render_shots');frame_record=state['stages'].get('frames')
 if not all((prod,shots,frame_record)):raise ValueError('production, shots and frame ledger required')
 for item in (prod,shots,state['stages']['voice'],state['stages']['whisper'],state['stages']['agent_plan']):
  p=job/item['artifact']
  if p.is_symlink() or not p.is_file() or digest(p)!=item['sha256']:raise ValueError('QC input changed or missing')
 old=state['stages'].get('quality');out=job/'quality.json'
 if old:
  if out.is_symlink() or not out.is_file() or digest(out)!=old['sha256'] or old['production_sha256']!=prod['sha256']:raise ValueError('quality record differs')
  return {'quality':'REUSED','status':'PARTIAL'}
 if out.exists() or out.is_symlink():raise ValueError('untracked quality report')
 import sqlite3
 db=sqlite3.connect(f'file:{job/"frames"/"frames.sqlite"}?mode=ro',uri=True)
 rows=db.execute('SELECT n,sha256 FROM frames WHERE n>=0 AND n<? ORDER BY n',(prod['frames'],)).fetchall();db.close()
 if len(rows)!=prod['frames'] or any(row[0]!=i for i,row in enumerate(rows)) or hashlib.sha256(json.dumps(rows,separators=(',',':')).encode()).hexdigest()!=prod['frame_set_sha256']:raise ValueError('frame ledger changed')
 def frame(n):
  p=job/'frames'/f'frame-{n:06d}.png'
  if p.is_symlink() or not p.is_file() or digest(p)!=rows[n][1]:raise ValueError('QC sampled frame changed')
  with Image.open(p) as im:return im.convert('RGB').resize((90,160))
 scenes=json.loads((job/shots['artifact']).read_text());reports=[]
 for i,s in enumerate(scenes):
  a=max(0,min(prod['frames']-1,math.ceil(s['start']*prod['fps'])));b=max(a,min(prod['frames']-1,math.ceil(s['end']*prod['fps'])-1))
  img=frame(a);end=frame(b);mean=ImageStat.Stat(img).mean;movement=sum(ImageStat.Stat(ImageChops.difference(img,end)).mean)/3
  reports.append({'scene':i+1,'sample_frames':[a,b],'mean_rgb':mean,'mean_pixel_difference':round(movement,3),'motion_check':'WARN_LOW_SAMPLE_DIFFERENCE' if movement<1 else 'OBSERVED_DIFFERENCE','note':'pixel differences include camera, text and lighting; not proof of object animation or semantic quality'})
 wav=job/state['stages']['voice']['artifact']
 with wave.open(str(wav),'rb') as w:
  if w.getsampwidth()!=2:raise ValueError('unsupported voice format for QC')
  import array
  samples=array.array('h',w.readframes(w.getnframes()));
  if not samples:raise ValueError('empty voice')
  rms=math.sqrt(sum(v*v for v in samples)/len(samples))/32768
 srt=(job/state['stages']['whisper']['artifact']).read_text(encoding='utf8');cues=len(re.findall(r'\d\d:\d\d:\d\d,\d{3}\s+-->\s+\d\d:\d\d:\d\d,\d{3}',srt))
 report={'schema':'v97-technical-qc/1','status':'PARTIAL','production_sha256':prod['sha256'],'scenes':reports,'audio':{'rms':round(rms,6),'check':'WARN_LOW_LEVEL' if rms<.001 else 'NON_SILENT_ONLY'},'subtitles':{'timestamped_cues':cues,'check':'PRESENT_ONLY' if cues else 'MISSING'},'unverified':['factual authenticity','semantic scene-to-script correspondence','reference similarity','visual professionalism and composition','edit quality and transitions','subtitle timing and legibility','audio quality and intelligibility','full frame-by-frame motion'], 'repair':'Identify affected scene/sample ranges; automatic targeted repair is not implemented; preserve originals and review before rerender.'}
 put(out,report);state['stages']['quality']={'status':'PARTIAL','artifact':'quality.json','sha256':digest(out),'production_sha256':prod['sha256']};save()
 return {'quality':'CREATED','status':'PARTIAL','warnings':sum(1 for x in reports if x['motion_check'].startswith('WARN'))}
