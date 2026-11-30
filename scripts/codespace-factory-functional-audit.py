#!/usr/bin/env python3
"""Bounded safe offline CLI checks and media measurements, no provider calls."""
import os,re,shutil,subprocess,sys
from pathlib import Path
F=Path('/home/codespace/youtube-factory');R=Path('/workspaces/codespaces-blank');V=R/'state/shorts_test.mp4'
def emit(k,v):print(k+'='+str(v),flush=True)
for name,args in {'ffmpeg':['ffmpeg','-version'],'ffprobe':['ffprobe','-version'],'blender':['blender','--version'],'node':['node','--version'],'graphify':['graphify','--version'],'agy':['agy','--version'],'gemini':['gemini','--version']}.items():
 if not shutil.which(args[0]):emit(name+'_installed',False);continue
 emit(name+'_installed',True)
 try:
  p=subprocess.run(args,capture_output=True,text=True,timeout=15,env={**os.environ,'NO_COLOR':'1'});emit(name+'_version_exit',p.returncode);out=p.stdout.splitlines()[0] if p.stdout else '';m=re.search(r'\b\d+\.\d+(?:\.\d+)?\b',out)
  if m:emit(name+'_version',m.group())
 except Exception:emit(name+'_version_error',True)
for name,path in {'agy_config':Path.home()/'.gemini/antigravity-cli','gemini_dir':Path.home()/'.gemini','antigravity_config':Path.home()/'.config/Antigravity','three_direct':F/'node_modules/three/package.json','remotion_direct':F/'node_modules/remotion/package.json','hyperframes_direct':F/'node_modules/hyperframes/package.json'}.items():emit(name+'_present',path.exists())
if V.is_file() and not V.is_symlink() and shutil.which('ffmpeg'):
 try:
  p=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-v','error','-i',str(V),'-vf','fps=1,scale=80:142','-pix_fmt','gray','-f','rawvideo','-'],capture_output=True,timeout=90)
  emit('video_downsample_decode_exit',p.returncode);size=80*142;frames=[p.stdout[i:i+size] for i in range(0,len(p.stdout),size) if len(p.stdout[i:i+size])==size];emit('sampled_frames',len(frames))
  if len(frames)>1:
   means=[sum(abs(a-b) for a,b in zip(x,y))/size for x,y in zip(frames,frames[1:])];emit('frame_change_mean',round(sum(means)/len(means),2));emit('near_static_adjacent_samples',sum(n<1 for n in means));emit('very_dark_samples',sum(sum(f)/size<8 for f in frames))
 except Exception:emit('frame_audit_error',True)
 try:
  p=subprocess.run(['ffmpeg','-hide_banner','-nostdin','-i',str(V),'-vn','-af','volumedetect','-f','null','-'],capture_output=True,text=True,timeout=90);emit('audio_analysis_exit',p.returncode)
  for label in ('mean_volume','max_volume'):
   m=re.search(label+r':\s*(-?[0-9.]+) dB',p.stderr)
   if m:emit('audio_'+label+'_db',m.group(1))
 except Exception:emit('audio_audit_error',True)
