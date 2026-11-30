#!/usr/bin/env python3
"""Read-only audit of explicit paths. Never print user content, arbitrary filenames, or credentials."""
import json,os,re,shutil,socket,sqlite3,subprocess
from pathlib import Path
H=Path('/home/codespace');F=H/'youtube-factory';R=Path('/workspaces/codespaces-blank')
def emit(k,v):print(k+'='+str(v),flush=True)
def git(*args):return subprocess.run(['git','-C',str(R),*args],capture_output=True,text=True,timeout=12)
for name,p in {'factory':F,'state':F/'state/project_state.json','video':F/'state/shorts_test.mp4','repo':R/'.git'}.items():
 emit(name+'_exists',p.exists());emit(name+'_is_symlink',p.is_symlink())
try:
 state=F/'state/project_state.json';obj=json.loads(state.read_text());emit('factory_state_json_object',isinstance(obj,dict));emit('factory_state_size_bytes',state.stat().st_size)
except Exception:emit('factory_state_json_object',False)
try:
 v=F/'state/shorts_test.mp4';st=v.stat();emit('video_size_bytes',st.st_size);emit('video_regular_file',v.is_file());emit('ffprobe_available',bool(shutil.which('ffprobe')))
 if shutil.which('ffprobe') and v.is_file() and not v.is_symlink():
  r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate','-of','json',str(v)],capture_output=True,text=True,timeout=20)
  emit('video_ffprobe_exit',r.returncode)
  if r.returncode==0:
   x=json.loads(r.stdout);streams=x.get('streams',[])
   emit('video_stream_count',sum(s.get('codec_type')=='video' for s in streams));emit('audio_stream_count',sum(s.get('codec_type')=='audio' for s in streams));emit('subtitle_stream_count',sum(s.get('codec_type')=='subtitle' for s in streams))
   for s in streams:
    if s.get('codec_type')=='video':
     for k in ('width','height'):emit('video_'+k,int(s.get(k,0)))
     rate=s.get('avg_frame_rate','');emit('video_framerate_valid',bool(re.fullmatch(r'\d+/\d+',rate)));break
   emit('duration_seconds',round(float(x.get('format',{}).get('duration',0)),2))
except Exception:emit('video_probe_error',True)
try:
 head=git('rev-parse','HEAD');v=head.stdout.strip();emit('repo_head',v if re.fullmatch('[a-f0-9]{40}',v) else 'unknown')
 claimed=git('rev-parse','--verify','c691ae8^{commit}');emit('claimed_commit_present',claimed.returncode==0)
 if claimed.returncode==0:
  c=claimed.stdout.strip();emit('claimed_commit',c if re.fullmatch('[a-f0-9]{40}',c) else 'unknown');emit('claimed_is_head',c==v);emit('claimed_ancestor_of_head',git('merge-base','--is-ancestor',c,'HEAD').returncode==0)
 remote=git('config','--get','remote.origin.url').stdout.strip();emit('repo_origin_matches',bool(re.search(r'github\.com[:/]antonov89-gif/beauty-reels-bot(?:\.git)?$',remote,re.I)))
 porcelain=git('status','--porcelain=v1','-z','--untracked-files=all');entries=porcelain.stdout.split('\x00');emit('repo_status_entries',sum(bool(x) for x in entries));emit('repo_tracked_changed',sum(x[:2]!='??' for x in entries if x));emit('repo_untracked_entries',sum(x.startswith('??') for x in entries))
 emit('repo_head_parent_count',max(0,len(git('rev-list','--parents','-n','1','HEAD').stdout.split())-1))
except Exception:emit('repo_inspection_error',True)
for port in (4096,3001):
 try:
  with socket.create_connection(('127.0.0.1',port),timeout=2):emit('port_'+str(port)+'_listening',True)
 except OSError:emit('port_'+str(port)+'_listening',False)
for name in ('ffmpeg','ffprobe','blender','node','npm','npx','graphify','specify','antigravity','opencode'):
 emit('tool_'+name+'_path_present',bool(shutil.which(name)))
for label,p in {'reverse_video':F/'reverse-video','state_dir':F/'state','agents_dir':F/'.agents','skills_dir':F/'.agents/skills','mcp_json':F/'.mcp.json','repo_mcp':R/'.mcp.json','repo_agents':R/'AGENTS.md','repo_memory':R/'GLOBAL_MEMORY.md'}.items():emit(label+'_exists',p.exists())
# Bounded count of process classifications only, without process arguments or values.
counts={'opencode_serve':0,'freeapi':0,'watchdog':0,'antigravity':0}
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  raw=(p/'cmdline').read_bytes().lower().split(b'\0');args=[os.path.basename(x.decode(errors='replace')) for x in raw[:5]]
  if any('opencode'==a for a in args) and b'serve' in raw:counts['opencode_serve']+=1
  if any('freellmapi' in a or 'freeapi' in a for a in args):counts['freeapi']+=1
  if any('opencode-safe-watchdog.py'==a for a in args):counts['watchdog']+=1
  if any('antigravity' in a for a in args):counts['antigravity']+=1
 except OSError:pass
for k,v in counts.items():emit('process_'+k+'_count',v)
