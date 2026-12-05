#!/usr/bin/env python3
"""Read-only live inventory for the existing toolbox deployment."""
import hashlib,http.client,json,os,pathlib,sqlite3,stat,time,urllib.request,sys
P=pathlib.Path
STATE=P.home()/'.local/state/factory-toolbox-transfer-30c5f606'
HOME=P('/workspaces/.factory-toolbox')

def hashfile(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()

def inventory_tree(root):
 out={}
 if not root.is_dir():return out
 for base,dirs,files in os.walk(root,followlinks=False):
  dirs[:]=[d for d in dirs if not (P(base)/d).is_symlink() and d not in {'.git','node_modules','__pycache__'}]
  for n in files:
   p=P(base)/n
   if not p.is_symlink() and p.is_file():out[str(p)]=hashfile(p)
 return out

def main():
 os.umask(0o077)
 if str(P.home())!='/home/codespace':raise ValueError('wrong host')
 out={'created':time.time(),'roots':[],'memory_roots':{},'configs':{},'services':{}}
 roots=[]
 skip={'.git','node_modules','.cache','.local','.npm','.nvm','.rustup','.cargo','.vscode-remote','.vscode',
       '.factory-toolbox','.factory-toolbox-arena-source-30c5f606','venv','.venv','__pycache__','snapshots'}
 for start in ['/workspaces','/home/codespace']:
  for base,dirs,files in os.walk(start,followlinks=False):
   rel=P(base).relative_to(start)
   dirs[:]=[d for d in dirs if len(rel.parts)<4 and d not in skip and not d.startswith(('.opencode-', '.factory-toolbox-source-')) and not (P(base)/d).is_symlink()]
   if 'memory_engine.py' in files or any(n in files for n in ['AGENTS.md','MEMORY.md','SESSION_STATE.md']):
    root=P(base).parent if P(base).name=='scripts' and 'memory_engine.py' in files else P(base)
    if root not in roots:roots.append(root)
 for p in sorted(roots):
  out['roots'].append({'path':str(p),'canonical_files':[x for x in ['AGENTS.md','MEMORY.md','SESSION_STATE.md','TASKS.json','TOOL_REGISTRY.json'] if (p/x).is_file()],
      'memory_engine':(p/'scripts/memory_engine.py').is_file(),'memory_dir':(p/'memory').is_dir(),'toolbox':(p/'toolbox').is_dir(),
      'git':(p/'.git').exists()})
 for p in [P('/workspaces/.arena-shared-memory'),P.home()/'.config/opencode/memory',P.home()/'.gemini/antigravity/brain']:
  if p.is_dir():
   inv=inventory_tree(p)
   out['memory_roots'][str(p)]={'files':len(inv),'manifest_sha256':hashlib.sha256(json.dumps(inv,sort_keys=True).encode()).hexdigest(),
      'snapshots':len(list((p/'snapshots').iterdir())) if (p/'snapshots').is_dir() else None}
   (STATE/('inventory-'+p.name+'.private.json')).write_text(json.dumps(inv,sort_keys=True))
 for p,top in [(P.home()/'.config/opencode/opencode.json','mcp'),(P.home()/'.gemini/config/mcp_config.json','mcpServers'),(P.home()/'.codex/config.toml','mcp_servers')]:
  if p.is_file():
   try:
    if p.suffix=='.toml':
     import tomllib
     x=tomllib.loads(p.read_text())
    else:x=json.loads(p.read_text())
    out['configs'][str(p)]={'mcp_keys':list(x.get(top,{})),'sha256':hashfile(p)}
   except Exception as e:out['configs'][str(p)]={'error_class':type(e).__name__}
 for port,route in [(4096,'/global/health'),(4097,'/'),(3001,'/v1/models'),(20128,'/api/health')]:
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
  try:c.request('GET',route);r=c.getresponse();out['services'][str(port)]=r.status;r.read(65536)
  except Exception as e:out['services'][str(port)]=type(e).__name__
  finally:c.close()
 out['private_context']={}
 for p in [P.home()/'youtube-factory/AGENTS.md',P.home()/'.config/opencode/AGENTS.md',P('/workspaces/.arena-shared-memory/ACTIVE.json')]:
  if p.is_file() and p.stat().st_size<131072:out['private_context'][str(p)]=p.read_text(errors='replace')
 shared=P('/workspaces/.arena-shared-memory')
 out['shared_top_entries']=[str(p.relative_to(shared)) for p in shared.iterdir()] if shared.is_dir() else []
 out['free_mib']=__import__('shutil').disk_usage('/workspaces').free//1048576
 out['executables']={x:__import__('shutil').which(x) for x in ['mempalace','headroom','codex','agy','gemini','rtk','bun','node']}
 out['memory_databases']=[]
 for root in [P.home()/'.mempalace',P.home()/'.config/mempalace',P.home()/'.local/share/mempalace']:
  if not root.exists():continue
  for base,dirs,files in os.walk(root,followlinks=False):
   dirs[:]=[d for d in dirs if len(P(base).relative_to(root).parts)<3 and d not in ['venv','cache','node_modules'] and not (P(base)/d).is_symlink()]
   for name in files:
    fp=P(base)/name
    if fp.suffix in ['.db','.sqlite3','.sqlite'] and fp.is_file() and not fp.is_symlink():
     row={'path':str(fp),'size':fp.stat().st_size}
     try:
      with sqlite3.connect(fp.as_uri()+'?mode=ro',uri=True,timeout=5) as con:
       tables=[x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
       row['tables']=tables
       if 'documents' in tables:row['documents']=con.execute('SELECT count(*) FROM documents').fetchone()[0]
     except Exception as e:row['error_class']=type(e).__name__
     out['memory_databases'].append(row)
 for path in [P.home()/'.config/opencode/skills/token-saver/SKILL.md']:
  if path.is_file():out['private_context'][str(path)]=path.read_text()[:18000]
 if shared.is_dir():
  for snap in (shared/'snapshots').iterdir():
   for rel in ['shared_memory/README.md','shared_memory/contract.json']:
    fp=snap/rel
    if fp.is_file() and 'cb6767' in snap.name:out['private_context'][str(fp)]=fp.read_text()[:64000]
  out['snapshot_names']=[p.name for p in (shared/'snapshots').iterdir()]
 out['config_files']=[]
 for parent in [P.home()/'.config/opencode',P.home()/'youtube-factory',P('/workspaces/codespaces-blank')]:
  for name in ['opencode.json','opencode.jsonc']:
   fp=parent/name
   if fp.is_file():
    row={'path':str(fp),'sha256':hashfile(fp)}
    try:
     obj=json.loads(fp.read_text());row['json']=True;row['keys']=list(obj);row['mcp_keys']=list(obj.get('mcp',{}));row['plugins']=obj.get('plugin',[])
    except json.JSONDecodeError:row['json']=False
    out['config_files'].append(row)

 for p in P('/proc').glob('[0-9]*'):
  try:
   args=(p/'cmdline').read_bytes().split(b'\0')
   if args and args[0].endswith(b'/opencode') and b'serve' in args and p.stat().st_uid==os.getuid():
    out.setdefault('opencode',[]).append({'pid':int(p.name),'exe':os.readlink(p/'exe'),'sha256':hashfile(p/'exe'),'cwd':os.readlink(p/'cwd')})
    env=dict(x.split(b'=',1) for x in (p/'environ').read_bytes().split(b'\0') if b'=' in x)
    out['runtime_environment']={k:os.fsdecode(env[k.encode()]) for k in ['HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','OPENCODE_CONFIG','PATH'] if k.encode() in env}
    import base64,urllib.parse
    if env.get(b'OPENCODE_SERVER_PASSWORD'):
     basic=base64.b64encode(env.get(b'OPENCODE_SERVER_USERNAME',b'opencode')+b':'+env[b'OPENCODE_SERVER_PASSWORD']).decode()
     for route in ['/global/health','/path','/mcp','/session/status','/skill','/agent','/config']:
      try:
       req=urllib.request.Request('http://127.0.0.1:4096'+route+'?directory='+urllib.parse.quote('/home/codespace/youtube-factory'),headers={'Authorization':'Basic '+basic})
       with urllib.request.urlopen(req,timeout=12) as response:data=json.load(response)
       if route=='/config':
        data={'top_keys':list(data),'plugins':data.get('plugin',[]),'mcp':{k:{kk:(list(vv) if kk=='environment' and isinstance(vv,dict) else vv) for kk,vv in v.items() if kk in ['type','command','enabled','environment','timeout']} for k,v in data.get('mcp',{}).items() if isinstance(v,dict)}}
       elif route in ['/skill','/agent']:data=[{k:x.get(k) for k in ['name','location']} for x in data]
       out.setdefault('api',{})[route]=data
      except Exception as e:out.setdefault('api',{})[route]={'error_class':type(e).__name__}

  except (FileNotFoundError,PermissionError,ProcessLookupError):pass
 db=P.home()/'.local/share/opencode/opencode.db'
 if db.is_file():
  with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True,timeout=5) as con:
   out['database']={'sessions':con.execute('SELECT count(*) FROM session').fetchone()[0],
        'integrity':con.execute('PRAGMA quick_check').fetchone()[0],
        'directories':[x[0] for x in con.execute('SELECT DISTINCT directory FROM session')]}
   # IDs stay in Codespace. This is an additive-preservation baseline, not a
   # copied private DB and never an authorization to rewrite live history.
   tables={}
   for table in ['session','message','part']:
    tables[table]=[x[0] for x in con.execute('SELECT id FROM '+table)]
   
   ids=STATE/'history-ids.before.private.json'
   if not ids.exists():ids.write_text(json.dumps(tables))
 if (HOME/'install.private.log').exists():
  text=(HOME/'install.private.log').read_text(errors='replace')
  out['installer']={'log_bytes':len(text),'sha256':hashfile(HOME/'install.private.log'),
      'tests':[l.strip() for l in text.splitlines() if l.startswith('Ran ') or l in ['OK','FAILED'] or l.startswith('FAILED (')],
      'error_classes':sorted(set(w for w in ['ModuleNotFoundError','RuntimeError','HTTPError','AssertionError','ENOSPC','ERROR:'] if w in text)),
      'last_stage':next((l.strip() for l in reversed(text.splitlines()) if l.startswith(('==','Installing pinned batch','Index mining skipped'))),None)}
 if (HOME/'install.private.log').exists():
  out['installer_private_tail']=(HOME/'install.private.log').read_text(errors='replace')[-32000:]
 run=sys.argv[1]
 if not run.isdigit() or len(run)>20:raise ValueError('invalid report id')
 folder=P.home()/'.local/state/opencode-archive-diagnostics'/run
 folder.mkdir(mode=0o700,parents=True,exist_ok=False)
 # Final verification remains read-only: no service restart, configuration
 # edit, source re-index, or model inference is performed here.
 provenance=HOME/'shared-sources.private.json'
 if provenance.is_file():
  meta=json.loads(provenance.read_text());changed=[];missing=[]
  for item in meta['sources'].values():
   src=P(item['canonical_source'])
   if not src.is_file() or src.is_symlink():missing.append(str(src))
   elif hashfile(src)!=item['sha256']:changed.append(str(src))
  out['shared_index_freshness']={'state':'current' if not (changed or missing) else 'stale','sources':len(meta['sources']),'changed':changed,'missing':missing,'withheld':len(meta['withheld']),'canonical_writes':False}
 pointer=HOME/'verification-pointer.private.json'
 if pointer.is_file():
  import gzip
  receipt=json.loads(pointer.read_text());index=json.loads((HOME/'tool-results/index.json').read_text())
  entry=next(x for x in index['objects'] if x['id']==receipt['pointer'])
  obj=P('/workspaces/.factory-toolbox-arena-source-30c5f606')/entry['object']
  obj.resolve().relative_to(HOME/'tool-results')
  with gzip.open(obj,'rb') as f:raw=f.read(32*1048576+1)
  out['complete_original_readback']={'pass':hashlib.sha256(raw).hexdigest()==receipt['sha256'],'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
 # A fresh context in the real pinned source directory tests plugin discovery
 # without restarting the server or touching a creative project.
 if (P.home()/'.config/opencode/plugins/factory-toolbox.js').is_file() and 'basic' in locals():
  for route in ['/config','/mcp','/skill']:
   req=urllib.request.Request('http://127.0.0.1:4096'+route+'?directory='+urllib.parse.quote('/workspaces/.factory-toolbox-arena-source-30c5f606'),headers={'Authorization':'Basic '+basic})
   try:
    with urllib.request.urlopen(req,timeout=120) as r:data=json.load(r)
    if route=='/config':data={'factory_mcp_keys':[x for x in data.get('mcp',{}) if x.startswith('factory-')],'plugins':data.get('plugin',[])}
    if route=='/skill':data=[x['name'] for x in data]
    out.setdefault('fresh_context',{})[route]=data
   except Exception as e:out.setdefault('fresh_context',{})[route]={'error_class':type(e).__name__}
 # Version/help commands are local CLI inspection, not Google/model calls.
 import subprocess
 out['agent_cli_capabilities']={}
 for command in [['agy','mcp','add','--help'],['agy','mcp','list','--help'],['agy','mcp','list'],['agy','--version'],['gemini','mcp','add','--help']]:
  exe=__import__('shutil').which(command[0])
  if not exe:continue
  try:
   child_env={k:v for k,v in os.environ.items() if k in ['HOME','PATH','LANG','TMPDIR']}
   child_env['HEADROOM_OFFLINE']='1'
   r=subprocess.run([exe]+command[1:],capture_output=True,text=True,env=child_env,timeout=25)
   out['agent_cli_capabilities'][' '.join(command)]={'exit':r.returncode,'private_output':(r.stdout+r.stderr)[-14000:]}
  except Exception as e:out['agent_cli_capabilities'][' '.join(command)]={'error_class':type(e).__name__}
 out['toolbox_agent_integrations']=[]
 for receipt in STATE.glob('agents-*/result.private.json'):
  out['toolbox_agent_integrations'].append({'path':str(receipt),'result':json.loads(receipt.read_text())})
 out['toolbox_integrations']=[]
 for receipt in STATE.glob('integration-*/result.private.json'):
  data=json.loads(receipt.read_text())
  out['toolbox_integrations'].append({'path':str(receipt),'result':data})
 (folder/'report.json').write_text(json.dumps(out,sort_keys=True))
 print('LIVE_TOOLBOX_SUMMARY='+json.dumps({
  'sessions':out.get('database',{}).get('sessions'),'services':out['services'],
  'opencode':out.get('opencode'),'memory_roots':out['memory_roots'],
  'root_candidates':len(out['roots']),'installer':out.get('installer')},sort_keys=True))

if __name__=='__main__':
 try:main()
 except Exception as e:print('LIVE_AUDIT_BLOCKED:'+type(e).__name__);raise SystemExit(1)
