#!/usr/bin/env python3
"""Bounded, read-only inventory; emits allowlisted metadata only."""
import os,re,shutil,socket,sqlite3,subprocess,json
from pathlib import Path
F=Path('/home/codespace/youtube-factory');R=Path('/workspaces/codespaces-blank');H=Path('/home/codespace')
def emit(k,v):print(k+'='+str(v),flush=True)
def git(*a):return subprocess.run(['git','-C',str(R),*a],capture_output=True,timeout=15)
paths={'factory_state_video':F/'state/shorts_test.mp4','repo_state_video':R/'state/shorts_test.mp4','factory_video':F/'shorts_test.mp4','repo_video':R/'shorts_test.mp4','factory_git':F/'.git','factory_config':F/'config','factory_scripts':F/'scripts','repo_state':R/'state','factory_env':F/'.env','repo_env':R/'.env'}
for label,p in paths.items():emit(label+'_exists',p.exists());emit(label+'_symlink',p.is_symlink())
for label,p in paths.items():
 if label.endswith('video') and p.is_file() and not p.is_symlink():
  emit(label+'_bytes',p.stat().st_size)
  try:
   r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,width,height,avg_frame_rate','-of','json',str(p)],capture_output=True,text=True,timeout=30);emit(label+'_ffprobe_exit',r.returncode)
   if r.returncode==0:
    a=json.loads(r.stdout);ss=a.get('streams',[]);emit(label+'_video_streams',sum(x.get('codec_type')=='video' for x in ss));emit(label+'_audio_streams',sum(x.get('codec_type')=='audio' for x in ss));emit(label+'_subtitle_streams',sum(x.get('codec_type')=='subtitle' for x in ss));emit(label+'_duration',round(float(a.get('format',{}).get('duration',0)),2))
    for s in ss:
     if s.get('codec_type')=='video':emit(label+'_width',s.get('width',0));emit(label+'_height',s.get('height',0));break
  except Exception:emit(label+'_probe_error',True)
try:
 files=[x for x in git('ls-tree','-r','--name-only','-z','HEAD').stdout.split(b'\0') if x];emit('git_tracked_files',len(files));emit('git_sensitive_named_files',sum(bool(re.search(rb'(?i)(^|/)(\.env(?:\.|$)|.*(?:secret|credential|token|private.?key|auth\.json))',x)) for x in files));emit('git_media_named_files',sum(bool(re.search(rb'(?i)\.(mp4|mov|wav|mp3|png|jpg|webm)$',x)) for x in files));emit('git_large_objects',sum(1 for x in files if len(x)>500))
 for label,needle in {'state':b'state/project_state.json','video':b'state/shorts_test.mp4','agents':b'AGENTS.md','readme':b'README.md','gitignore':b'.gitignore'}.items():emit('git_tracks_'+label,needle in files)
 r=git('config','--get','remote.origin.url');v=r.stdout.decode(errors='replace');emit('origin_exists',r.returncode==0);emit('origin_codespaces_template',bool(re.search(r'github\.com[:/]github/codespaces-blank(?:\.git)?\s*$',v,re.I)))
except Exception:emit('git_detail_error',True)
# Exact-name scan, skip dependency caches, symlinks, hidden directories (except .agents/.opencode).
needles={'reverse_video':('reverse-engineer-video','reverse_video','reverse-video'),'code_mode':('codemode','code-mode','code_mode'),'spec_kit':('spec-kit','spec_kit','speckit'),'graphify':('graphify',),'openmontage':('openmontage',),'hyperframes':('hyperframes',),'remotion':('remotion',),'threejs':('three','three.js','threejs'),'blender':('blender',),'agents':('agents',),'skills':('skills',),'mcp':('mcp',),'freeapi':('freellmapi','freeapi','free-llm-api')}
for root,label in ((F,'factory'),(R,'repo')):
 counts={k:0 for k in needles};seen=0;stack=[(root,0)];truncated=False
 while stack:
  p,d=stack.pop();seen+=1
  if seen>20000:truncated=True;break
  try:entries=list(os.scandir(p))
  except OSError:continue
  for e in entries:
   n=e.name.lower()
   for k,items in needles.items():
    if any(n==x or n.startswith(x+'-') or n.startswith(x+'.') for x in items):counts[k]+=1
   try:
    if d<6 and e.is_dir(follow_symlinks=False) and e.name not in {'node_modules','.git','.cache','.venv','venv','__pycache__'} and (not n.startswith('.') or n in {'.agents','.opencode','.claude'}):stack.append((Path(e.path),d+1))
   except OSError:pass
 for k,v in counts.items():emit(label+'_marker_'+k,v)
 emit(label+'_scan_dirs',seen);emit(label+'_scan_truncated',truncated)
# Inspect process bound to TCP port 3001 without printing arguments or absolute paths.
inodes=set()
for file in ('/proc/net/tcp','/proc/net/tcp6'):
 try:
  for line in Path(file).read_text().splitlines()[1:]:
   cols=line.split()
   if cols[1].split(':')[-1].upper()=='0BB9' and cols[3]=='0A':inodes.add(cols[9])
 except OSError:pass
count=0
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if any(os.readlink(f).startswith('socket:[') and os.readlink(f)[8:-1] in inodes for f in (p/'fd').iterdir()):
   count+=1;cwd=os.readlink(p/'cwd');args=(p/'cmdline').read_bytes().lower();emit('port3001_process_cwd_factory',cwd.startswith(str(F)));emit('port3001_process_cwd_repo',cwd.startswith(str(R)));emit('port3001_process_cmd_mentions_freeapi',b'freeapi' in args or b'freellmapi' in args);emit('port3001_process_is_node',(p/'comm').read_text().strip() in ('node','nodejs'))
 except (OSError,PermissionError):pass
emit('port3001_process_owners_found',count)
# DB snapshots: counts only, query-only, no keys or identities.
for base,label in ((H/'freellmapi/server/data','home'),(F/'server/data','factory'),(R/'server/data','repo')):
 db=base/'freeapi.db'
 emit(label+'_db_exists',db.is_file())
 if db.is_file() and not db.is_symlink():
  try:
   conn=sqlite3.connect('file:'+str(db)+'?mode=ro',uri=True,timeout=3);conn.execute('PRAGMA query_only=ON')
   for n,q in {'models':'select count(*) from models where enabled=1','keys':'select count(*) from api_keys where enabled=1','fallback':'select count(*) from fallback_config where enabled=1','kimi':'select count(*) from models where enabled=1 and lower(model_id) like "%kimi%"'}.items():
    try:emit(label+'_db_enabled_'+n,conn.execute(q).fetchone()[0])
    except sqlite3.Error:emit(label+'_db_enabled_'+n,'Unknown')
   conn.close()
  except Exception:emit(label+'_db_read_error',True)
# Classify the 3001 listener's interpreter and source location; never print arbitrary command-line strings.
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if not any(os.readlink(f).startswith('socket:[') and os.readlink(f)[8:-1] in inodes for f in (p/'fd').iterdir()):continue
  args=(p/'cmdline').read_bytes().split(b'\0');comm=(p/'comm').read_text().strip().lower()
  for name in ('python','node','bun','deno','tsx'):emit('listener_comm_'+name,comm.startswith(name))
  for word in (b'proxy',b'router',b'server',b'freeapi',b'freellmapi',b'kilo',b'guard'):
   emit('listener_cmd_mentions_'+word.decode(),any(word in a.lower() for a in args))
  cwd=Path(os.readlink(p/'cwd'));emit('listener_cwd_exact_factory',cwd==F)
  candidates=[]
  for a in args[1:]:
   x=a.decode(errors='replace')
   if x.endswith(('.py','.js','.mjs','.cjs','.ts')) and not x.startswith('-'):
    path=Path(x) if os.path.isabs(x) else cwd/x
    try:
     if path.is_file() and path.stat().st_size<2_000_000:candidates.append(path)
    except OSError:pass
  emit('listener_source_files_found',len(candidates))
  for path in candidates[:1]:
   try:
    text=path.read_text(errors='replace').lower()
    for name in ('kimi','fallback','allowlist','whitelist','pricing','free','kilo','openrouter','gemini','anthropic','chat/completions','uvicorn','fastapi','flask','express'):
     emit('listener_source_mentions_'+name.replace('/','_').replace('-','_'),name in text)
    emit('listener_source_under_factory',str(path.resolve()).startswith(str(F)+'/'))
   except OSError:pass
 except (OSError,PermissionError):pass
# Detect potential secrets in local commit without printing file content.
try:
 entries=git('ls-tree','-r','-z','HEAD').stdout.split(b'\0');sensitive=0;text_files=0;media=0;total=0
 patterns=[rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',rb'gh[pousr]_[A-Za-z0-9_]{20,}',rb'github_pat_[A-Za-z0-9_]{20,}',rb'AIza[0-9A-Za-z_-]{30,}',rb'sk-[A-Za-z0-9_-]{20,}']
 for e in entries:
  if not e:continue
  meta,_,filename=e.partition(b'\t');oid=meta.split()[-1];size=git('cat-file','-s',oid.decode()).stdout
  try:n=int(size)
  except ValueError:continue
  total+=n
  if re.search(rb'(?i)\.(mp4|mov|mp3|wav|jpg|png|webm)$',filename):media+=1;continue
  if n>2_000_000:continue
  data=git('cat-file','blob',oid.decode()).stdout
  if b'\0' not in data:
   text_files+=1;sensitive+=sum(1 for pat in patterns if re.search(pat,data))
 emit('commit_nonmedia_text_files_scanned',text_files);emit('commit_media_files',media);emit('commit_common_credential_pattern_matches',sensitive);emit('commit_total_bytes',total)
except Exception:emit('commit_scan_error',True)
try:
 files=[x.decode('utf8') for x in git('ls-tree','-r','--name-only','-z','HEAD').stdout.split(b'\0') if x]
 for i,name in enumerate(files):
  if re.fullmatch(r'[A-Za-z0-9_./-]{1,120}',name) and not re.search(r'(?i)(secret|token|credential|password|private|\.env)',name):emit('commit_file_'+str(i),name.replace('/','_'))
 a=F/'state/project_state.json';b=R/'state/project_state.json'
 emit('factory_repo_state_both_exist',a.is_file() and b.is_file())
 if a.is_file() and b.is_file():emit('factory_repo_state_byte_equal',a.read_bytes()==b.read_bytes());emit('factory_repo_state_json_equal',json.loads(a.read_text())==json.loads(b.read_text()));emit('repo_state_symlink',b.is_symlink())
except Exception:emit('state_compare_error',True)
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if not any(os.readlink(f).startswith('socket:[') and os.readlink(f)[8:-1] in inodes for f in (p/'fd').iterdir()):continue
  args=(p/'cmdline').read_bytes().split(b'\0');cwd=Path(os.readlink(p/'cwd'))
  for a in args[1:]:
   x=a.decode(errors='replace');path=Path(x) if os.path.isabs(x) else cwd/x
   if x.endswith(('.py','.js','.mjs','.cjs','.ts')) and path.is_file():
    rel=str(path.resolve().relative_to(F))
    if re.fullmatch(r'[A-Za-z0-9_./-]{1,120}',rel) and not re.search(r'(?i)(secret|token|credential|password|private|\.env)',rel):emit('listener_source_relative',rel.replace('/','_'))
    break
 except Exception:pass
