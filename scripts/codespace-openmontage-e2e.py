#!/usr/bin/env python3
"""Test original OpenMontage video trimmer on temporary synthetic media, offline."""
import os,re,subprocess,shutil,tempfile,json
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
root=Path('/home/codespace/youtube-factory');found=[];stack=[(root,0)];visited=0
while stack and visited<12000:
 p,d=stack.pop();visited+=1
 try:es=list(os.scandir(p))
 except OSError:continue
 if any(e.name=='.git' for e in es):
  try:
   r=subprocess.run(['git','-C',str(p),'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=3)
   if re.search(r'github\.com[:/]OpenMontageInc/OpenMontage(?:\.git)?$',r.stdout.strip(),re.I):found.append(p)
  except Exception:pass
 for e in es:
  try:
   if d<6 and e.is_dir(follow_symlinks=False) and e.name not in {'.git','node_modules','.cache','.venv','venv','__pycache__'} and not e.name.startswith('.'):stack.append((Path(e.path),d+1))
  except OSError:pass
emit('verified_origins',len(found))
if len(found)!=1 or not all(shutil.which(x) for x in ('ffmpeg','ffprobe')):raise SystemExit(0)
repo=found[0];module=repo/'tools/video/video_trimmer.py';emit('trimmer_module_present',module.is_file() and not module.is_symlink())
if not module.is_file() or module.is_symlink():raise SystemExit(0)
with tempfile.TemporaryDirectory(prefix='arena-openmontage-e2e-') as d:
 p=Path(d);env={'HOME':d,'PATH':os.environ.get('PATH',''),'LANG':'C.UTF-8','PYTHONPATH':str(repo),'HTTP_PROXY':'http://127.0.0.1:9','HTTPS_PROXY':'http://127.0.0.1:9','ALL_PROXY':'http://127.0.0.1:9','NO_PROXY':''}
 try:
  r=subprocess.run(['ffmpeg','-v','error','-nostdin','-y','-f','lavfi','-i','testsrc=size=160x284:rate=12:duration=2','-c:v','libx264','-pix_fmt','yuv420p',str(p/'source.mp4')],capture_output=True,env=env,timeout=40);emit('fixture_create_exit',r.returncode)
  if r.returncode:raise RuntimeError('fixture')
  code='''from tools.video.video_trimmer import VideoTrimmer\nimport sys\nr=VideoTrimmer().execute({"operation":"cut","input_path":sys.argv[1],"output_path":sys.argv[2],"start_seconds":0.5,"end_seconds":1.5})\nprint("tool_success="+str(bool(r.success)))\n'''
  r=subprocess.run(['python3','-c',code,str(p/'source.mp4'),str(p/'cut.mp4')],cwd=d,capture_output=True,text=True,env=env,timeout=60)
  emit('trimmer_exit',r.returncode);emit('trimmer_reported_success','tool_success=True' in r.stdout);emit('cut_file_exists',(p/'cut.mp4').is_file())
  if (p/'cut.mp4').is_file():
   z=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(p/'cut.mp4')],capture_output=True,text=True,env=env,timeout=10)
   sec=float(json.loads(z.stdout)['format']['duration']);emit('cut_duration_in_tolerance',0.85<=sec<=1.15)
 except Exception as e:emit('openmontage_test_error',type(e).__name__)
