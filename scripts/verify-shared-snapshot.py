#!/usr/bin/env python3
"""Read-only hash, original-state, and OpenCode file API checks."""
import base64,hashlib,http.client,json,os,re,shlex,urllib.parse
from pathlib import Path
W=Path('/workspaces');root=W/'.arena-shared-memory';F=Path('/home/codespace/youtube-factory');R=W/'codespaces-blank';backup=W/'.arena-shared-before-fo5bk1xl'
def emit(k,v):print(k+'='+str(v),flush=True)
try:
 active=json.loads((root/'ACTIVE.json').read_text());rev=active.get('revision','')
 if not re.fullmatch('[a-f0-9]{40}',rev):raise ValueError('bad_revision')
 snap=root/'snapshots'/rev;raw=(snap/'SNAPSHOT.json').read_bytes();meta=json.loads(raw)
 emit('active_manifest_hash_matches',hashlib.sha256(raw).hexdigest()==active.get('snapshot_manifest_sha256'))
 files=meta.get('files',{});errors=0
 for rel,digest in files.items():
  path=snap/rel
  if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:errors+=1
 emit('snapshot_files_verified',len(files)-errors);emit('snapshot_hash_errors',errors)
 for label,path in {'factory':F/'state/project_state.json','checkout':R/'state/project_state.json'}.items():
  bp=backup/('factory-state.json' if label=='factory' else 'checkout-state.json');emit(label+'_state_still_matches_preinstall',path.read_bytes()==bp.read_bytes())
 for label,path in {'factory':F/'AGENTS.md','checkout':R/'AGENTS.md'}.items():emit(label+'_instructions_present',path.is_file() and not path.is_symlink() and '/workspaces/.arena-shared-memory/ACTIVE.json' in path.read_text())
 # OpenCode file API reads the actual project instructions; no model call or session mutation.
 vals=[]
 for line in (Path.home()/'.config/opencode-server.env').read_text().splitlines():
  if line.startswith('OPENCODE_SERVER_PASSWORD='):vals.append(shlex.split(line.partition('=')[2]))
 if len(vals)!=1 or len(vals[0])!=1:raise ValueError('auth_unavailable')
 auth='Basic '+base64.b64encode(('opencode:'+vals[0][0]).encode()).decode()
 c=http.client.HTTPConnection('127.0.0.1',4096,timeout=10)
 query=urllib.parse.urlencode({'directory':str(R),'path':'AGENTS.md'});c.request('GET','/file/content?'+query,headers={'Authorization':auth});res=c.getresponse();body=res.read(1_000_000);c.close();emit('opencode_file_api_status',res.status)
 obj=json.loads(body);emit('opencode_file_api_reads_shared_instructions',res.status==200 and obj.get('type')=='text' and '/workspaces/.arena-shared-memory/ACTIVE.json' in obj.get('content',''))
except Exception as e:emit('verification_error',type(e).__name__)
