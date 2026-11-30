#!/usr/bin/env python3
"""Non-invasive inspection of live FreeLLMAPI implementation and routing database."""
import os,re,sqlite3,subprocess
from pathlib import Path
T=Path('/home/codespace/youtube-factory/vendor/freellmapi');D=T/'server/data/freeapi.db'
def emit(k,v):print(k+'='+str(v),flush=True)
def run(*a):return subprocess.run(a,capture_output=True,text=True,timeout=12)
emit('tree_exists',T.is_dir());emit('db_exists',D.is_file());emit('source_entry_exists',(T/'server/src/index.ts').is_file());emit('compiled_entry_exists',(T/'server/dist/index.js').is_file())
try:
 h=run('git','-C',str(T),'rev-parse','HEAD');sha=h.stdout.strip();emit('git_sha',sha if re.fullmatch('[a-f0-9]{40}',sha) else 'unknown')
 o=run('git','-C',str(T),'config','--get','remote.origin.url');emit('original_remote_matches',bool(re.search(r'github\.com[:/]tashfeenahmed/freellmapi(?:\.git)?\s*$',o.stdout,re.I)))
 for mode in ([],['--cached']):
  r=run('git','-C',str(T),'diff',*mode,'--name-only');emit('git_'+('staged' if mode else 'unstaged')+'_tracked_files',len(r.stdout.splitlines()))
 r=run('git','-C',str(T),'status','--porcelain=v1','--untracked-files=all');emit('tree_status_entries',len(r.stdout.splitlines()))
except Exception:emit('git_error',True)
for name,path in {'source_index':T/'server/src/index.ts','dist_index':T/'server/dist/index.js','source_proxy':T/'server/src/routes/proxy.ts','source_models':T/'server/src/routes/models.ts','source_app':T/'server/src/app.ts'}.items():
 try:
  text=path.read_text(errors='replace').lower()
  for word in ('allowlist','fallback','kimi','starthealthchecker','startcatalogsync','startcustommodelsync','startbuiltinmodeldiscovery','startcooldownprobe','startmodelprobe','checkallkeys') if name=='dist_index' else ():
   emit(name+'_mentions_'+word.replace('-','_').replace('/','_'),word in text)
 except OSError:emit(name+'_readable',False)
if D.is_file() and not D.is_symlink():
 try:
  c=sqlite3.connect('file:'+str(D)+'?mode=ro',uri=True,timeout=5);c.execute('PRAGMA query_only=ON')
  for table in ('models','api_keys','fallback_config'):
   try:
    columns={x[1] for x in c.execute('PRAGMA table_info('+table+')')};emit('db_'+table+'_exists',bool(columns))
    for col in ():emit('db_'+table+'_has_'+col,col in columns)
    if 'enabled' in columns:emit('db_'+table+'_enabled',c.execute('select count(*) from '+table+' where enabled=1').fetchone()[0])
   except sqlite3.Error:emit('db_'+table+'_error',True)
  for n,q in {
   'models_kimi':"select count(*) from models where enabled=1 and lower(model_id) like '%kimi%'",
   'models_free_suffix':"select count(*) from models where enabled=1 and lower(model_id) like '%:free'",
   'models_not_free_suffix':"select count(*) from models where enabled=1 and lower(model_id) not like '%:free'",
   'models_kilo':"select count(*) from models where enabled=1 and platform='kilo'",
   'keys_kilo':"select count(*) from api_keys where enabled=1 and platform='kilo'",
   'keys_not_kilo':"select count(*) from api_keys where enabled=1 and platform!='kilo'",
   'models_aihorde':"select count(*) from models where enabled=1 and platform='aihorde'",
   'keys_aihorde':"select count(*) from api_keys where enabled=1 and platform='aihorde'",
  }.items():
   try:emit('db_'+n,c.execute(q).fetchone()[0])
   except sqlite3.Error:emit('db_'+n,'Unknown')
  c.close()
 except Exception:emit('db_read_error',True)

try:
 for part in run('git','-C',str(T),'diff','--name-only').stdout.splitlines():
  if re.fullmatch(r'[A-Za-z0-9_./-]{1,120}',part) and not re.search(r'(?i)(secret|token|credential|password|private|\.env)',part):emit('changed_tracked_path',part.replace('/','_'))
except Exception:pass
try:
 patch=run('git','-C',str(T),'diff','--','server/src/routes/proxy.ts').stdout
 added='\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+') and not line.startswith('+++')).lower()
 emit('patch_added_lines',len(added.splitlines()))
 for word in ('kimi','allowlist','whitelist','free','fallback','nvidia','api_key','process.env','provider'):
  emit('proxy_patch_adds_'+word.replace('.','_'),word in added)
 dist=(T/'server/dist/routes/proxy.js').read_text(errors='replace').lower()
 for word in ('kilo-anon-nvidia','nvidia/nemotron-3.5-lightning:free','nvidia/nemotron-3.5-super-vl:free'):
  emit('dist_proxy_contains_'+('provider_marker' if word=='kilo-anon-nvidia' else 'lightning' if 'lightning' in word else 'supervl'),word in dist)
except Exception:emit('patch_inspection_error',True)
try:
 patch=run('git','-C',str(T),'diff','--','server/src/routes/proxy.ts').stdout
 added='\n'.join(line[1:] for line in patch.splitlines() if line.startswith('+') and not line.startswith('+++')).lower()
 removed='\n'.join(line[1:] for line in patch.splitlines() if line.startswith('-') and not line.startswith('---')).lower()
 for name,pattern in {'router_use':r'\b(?:proxyrouter|router)\.use\s*\(', 'router_post':r'\b(?:proxyrouter|router)\.post\s*\(', 'middleware':r'\bnext\s*\(', 'body_model':r'req\.body.*model', 'filter':r'\.filter\s*\(', 'forbidden_403':r'(?:status\s*\(\s*403|\b403\b)', 'bad_request_400':r'(?:status\s*\(\s*400|\b400\b)', 'free_suffix':r':free', 'auto':r'\bauto\b', 'disabled':r'\bdisabled\b', 'upstream':r'\bupstream\b', 'fallback':r'\bfallback\b', 'keyless':r'keyless'}.items():emit('patch_pattern_'+name,bool(re.search(pattern,added)))
 emit('proxy_patch_removed_lines',len(removed.splitlines()))
except Exception:emit('patch_pattern_error',True)
try:
 src=(T/'server/src/routes/proxy.ts').read_text(errors='replace');base=run('git','-C',str(T),'show','HEAD:server/src/routes/proxy.ts').stdout
 added='\n'.join(line[1:] for line in run('git','-C',str(T),'diff','--','server/src/routes/proxy.ts').stdout.splitlines() if line.startswith('+') and not line.startswith('+++'))
 # Literal text is never printed; check whether unique added strings appear in compiled route.
 literal=re.compile(r'''["'`]([^"'`\n]{12,180})["'`]''')
 unique={x for x in literal.findall(added) if x not in base and '${' not in x}
 compiled=(T/'server/dist/routes/proxy.js').read_text(errors='replace')
 emit('added_unique_message_count',len(unique));emit('added_unique_messages_in_compiled',sum(x in compiled for x in unique))
 for label,pat in {'requested_model':r'requestedModel','is_auto':r'isAutoModel','model_database':r'getDb\(|SELECT|model_db','explicit_deny':r'403|forbidden','return':r'\breturn\b','request_body':r'req\.body','chat_completions':r'chat/completions','default_model':r'defaultModel','pricing':r'pric','free':r'free','kimi':r'kimi'}.items():emit('added_flow_'+label,bool(re.search(pat,added,re.I)))
except Exception:emit('compiled_patch_compare_error',True)
try:
 inodes=set()
 for f in ('/proc/net/tcp','/proc/net/tcp6'):
  try:
   for line in Path(f).read_text().splitlines()[1:]:
    a=line.split()
    if a[1].split(':')[-1].upper()=='0BB9' and a[3]=='0A':inodes.add(a[9])
  except OSError:pass
 owners=[]
 for p in Path('/proc').iterdir():
  if not p.name.isdigit():continue
  try:
   if any(os.readlink(fd).startswith('socket:[') and os.readlink(fd)[8:-1] in inodes for fd in (p/'fd').iterdir()):owners.append(p)
  except OSError:pass
 emit('listener_owner_count',len(owners))
 if len(owners)==1:
  p=owners[0];cwd=Path(os.readlink(p/'cwd')).resolve();args=(p/'cmdline').read_bytes().split(b'\0');env=(p/'environ').read_bytes().split(b'\0')
  emit('listener_cwd_tree',cwd==T.resolve());emit('listener_cwd_server',cwd==(T/'server').resolve());emit('listener_cwd_factory',cwd==T.parent.parent.resolve())
  emit('listener_arg_server_dist_index',any(b'server/dist/index.js' in a for a in args));emit('listener_arg_dist_index',any(b'dist/index.js' in a for a in args));emit('listener_arg_index_js',any(a.endswith(b'/index.js') or a==b'index.js' for a in args))
  emit('listener_nonempty_db_override',any(x.startswith(b'FREEAPI_DB_PATH=') and bool(x.partition(b'=')[2].strip()) for x in env))
except Exception:emit('listener_detail_error',True)
