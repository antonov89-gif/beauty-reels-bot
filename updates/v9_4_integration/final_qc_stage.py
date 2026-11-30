"""Optional offline final MP4 QC for a trusted hash-verified Scene Director job.

This is not a sandbox for untrusted media, nor an editorial quality judgment.
"""
import hashlib,importlib.metadata,json,os,subprocess,sys,tempfile
from pathlib import Path
from sequence_assembly import inside,sha

def run(job,state,save,ffmpeg,ffprobe):
 record=state.get('stages',{}).get('scene_final')
 if not isinstance(record,dict):raise ValueError('verified final scene video required')
 source=inside(job,record.get('artifact'))
 if sha(source)!=record.get('sha256'):raise ValueError('final scene video changed')
 binaries=[]
 for item in (ffmpeg,ffprobe):
  p=Path(item)
  if not p.is_absolute() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError('trusted executable required')
  binaries.append(p.resolve())
 script=Path(__file__).with_name('final_video_qc.py')
 if script.is_symlink() or not script.is_file():raise ValueError('QC source missing')
 try:pillow=importlib.metadata.version('Pillow')
 except importlib.metadata.PackageNotFoundError:pillow='MISSING'
 identity=hashlib.sha256(json.dumps({'source':record['sha256'],'qc':sha(script),'stage':sha(Path(__file__)),'ffmpeg':sha(binaries[0]),'ffprobe':sha(binaries[1]),'python':sys.version,'python_binary':sha(Path(sys.executable)),'pillow':pillow},sort_keys=True).encode()).hexdigest()
 out=job/'final_qc';report=out/'report.json';old=state['stages'].get('final_qc')
 if old:
  if old.get('fingerprint')!=identity or inside(job,old.get('artifact'))!=report.resolve() or sha(report)!=old.get('sha256'):raise ValueError('QC report differs')
  sheet=old.get('contact_sheet')
  if sheet and sha(inside(job,sheet['artifact']))!=sheet['sha256']:raise ValueError('QC contact sheet differs')
  return {'final_qc':'REUSED','technical_status':old['technical_status'],'editorial_status':'NOT_REVIEWED'}
 if out.exists() or out.is_symlink():raise ValueError('untracked QC directory exists')
 with tempfile.TemporaryDirectory(prefix='v94-qc-bins-') as tmp:
  os.symlink(str(binaries[0]),Path(tmp)/'ffmpeg');os.symlink(str(binaries[1]),Path(tmp)/'ffprobe')
  env={'PATH':tmp+':/usr/bin:/bin','HOME':tmp,'LANG':'C.UTF-8'}
  result=subprocess.run(['unshare','-Urn',sys.executable,'-I',str(script),str(source),str(out)],env=env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=1800)
 if result.returncode not in (0,2) or report.is_symlink() or not report.is_file():raise ValueError('final QC execution failed; inspect retained output')
 data=json.loads(report.read_text());status=data.get('technical_status')
 if data.get('source_sha256')!=record['sha256'] or sha(source)!=record['sha256'] or status not in ('PASS','REVIEW_REQUIRED','FAIL') or data.get('editorial_status')!='NOT_REVIEWED':raise ValueError('invalid or changed QC result')
 if (status=='FAIL') != (result.returncode==2):raise ValueError('inconsistent QC exit status')
 entry={'status':'PARTIAL','artifact':'final_qc/report.json','sha256':sha(report),'fingerprint':identity,'technical_status':status,'editorial_status':'NOT_REVIEWED'}
 if data.get('contact_sheet'):
  sheet=inside(job,'final_qc/contact_sheet.jpg');entry['contact_sheet']={'artifact':'final_qc/contact_sheet.jpg','sha256':sha(sheet)}
 state['stages']['final_qc']=entry;save()
 return {'final_qc':'CREATED','technical_status':status,'editorial_status':'NOT_REVIEWED'}
