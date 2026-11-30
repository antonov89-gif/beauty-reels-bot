#!/usr/bin/env python3
"""Bounded metadata-only search. No configuration, history, session, or secret content is printed."""
import os, re, shutil, time, subprocess, json, sqlite3, urllib.parse
from collections import Counter
from pathlib import Path
home=os.path.expanduser('~'); roots=[('/workspaces','workspace'),(home,'home'),('/opt','opt'),('/usr/local','local'),('/tmp','tmp'),('/mnt','mnt')]
exclude={'.git','.ssh','.gnupg','.aws','.azure','.kube','.npm','.cache','.local/share/Trash','proc','sys','dev','node_modules','.venv','venv','__pycache__'}
needles={'freellmapi':('freellmapi','free-llm-api'),'openmontage':('openmontage',),'hyperframes':('hyperframes',),'codemode':('code-mode','codemode'),'speckit':('spec-kit','speckit'),'graphify':('graphify',),'antigravity':('antigravity',),'skill':('skills','skill'),'agents':('agents','agent'),'mcp':('mcp',)}
counts=Counter(); free_trees=[]; git_trees=[]; seen=0; deadline=time.monotonic()+30; truncated=False
for root,label in roots:
    if not os.path.isdir(root):continue
    stack=[(root,0)]
    while stack:
        if seen>=100000 or time.monotonic()>deadline:truncated=True;break
        path,depth=stack.pop();seen+=1
        try:
            with os.scandir(path) as it: entries=list(it)
        except OSError:counts[label+'_denied']+=1;continue
        names={e.name for e in entries}
        if '.git' in names:
            counts[label+'_git_roots']+=1;git_trees.append(path)
        if {'AGENTS.md','GLOBAL_MEMORY.md'} <= names:counts[label+'_factory_signature']+=1
        if {'AGENTS.md','memory','scripts'} <= names:counts[label+'_factory_structure']+=1
        if {'package.json','server','client'} <= names and 'freellmapi' in path.lower():
            counts[label+'_freeapi_tree_signature']+=1;free_trees.append(path)
        for entry in entries:
            name=entry.name.lower()
            for key,values in needles.items():
                if any(v==name or name.startswith(v+'-') for v in values):counts[label+'_'+key+'_named']+=1
            try: isdir=entry.is_dir(follow_symlinks=False)
            except OSError:continue
            if not isdir or depth>=6 or entry.name in exclude:continue
            if entry.name.startswith('.') and entry.name not in {'.config','.local','.opencode','.claude','.agents','.github'}:continue
            stack.append((entry.path,depth+1))
for root,label in roots:
    for k in ('git_roots','factory_signature','factory_structure','freeapi_tree_signature','freellmapi_named','openmontage_named','hyperframes_named','codemode_named','speckit_named','graphify_named','antigravity_named','skill_named','agents_named','mcp_named','denied'):
        print(label+'_'+k+'='+str(counts[label+'_'+k]))
for name in ('opencode','antigravity','graphify','specify','hyperframes'):
    print('path_'+name+'='+str(bool(shutil.which(name))))
for name,path in {'opencode_config':'.config/opencode','opencode_data':'.local/share/opencode','opencode_sessions':'.local/share/opencode/storage/session','antigravity_config':'.config/Antigravity','antigravity_hidden':'.antigravity','home_agents':'.agents','home_claude':'.claude','bash_history':'.bash_history','zsh_history':'.zsh_history'}.items():
    print('exists_'+name+'='+str(os.path.exists(os.path.join(home,path))))
print('dirs_visited='+str(seen));print('scan_truncated='+str(truncated))

# Inspect only package metadata, git metadata and file presence. Never print arbitrary paths or content.
if len(free_trees)==1:
    p=free_trees[0]
    try:
        package=json.load(open(os.path.join(p,'package.json')))
        print('freeapi_package_parse=True')
    except Exception:print('freeapi_package_parse=False')
    for name,rel in {'deps':'node_modules','server_deps':'server/node_modules','env':'.env','server_src':'server/src','server_dist':'server/dist','git':'.git','tsx':'node_modules/.bin/tsx','server_db':'server/data'}.items():
        print('freeapi_'+name+'_present='+str(os.path.exists(os.path.join(p,rel))))
    try:
        r=subprocess.run(['git','-C',p,'rev-parse','HEAD'],capture_output=True,text=True,timeout=3)
        rev=r.stdout.strip();print('freeapi_git_pinned='+str(rev=='6a5705a844b689d7138c5ca7891d7233de1fdce6'))
    except Exception:print('freeapi_git_pinned=Unknown')
    for prefix,label in ((os.path.join(home,'.local'),'home_local'),(os.path.join(home,'projects'),'home_projects'),(os.path.join(home,'vendor'),'home_vendor'),('/workspaces','workspaces')):
        print('freeapi_under_'+label+'='+str(p.startswith(prefix+'/')))
for item in ('beauty-reels-bot','youtube-content-factory','codespaces-blank','freellmapi','openmontage','hyperframes','graphify','spec-kit'):
    matched=0
    for path in git_trees:
        try:
            r=subprocess.run(['git','-C',path,'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=2)
            if re.search(r'(^|[/:])'+re.escape(item)+r'(?:\.git)?$',r.stdout.strip(),re.I):matched+=1
        except Exception:pass
    print('git_origin_'+item.replace('-','_')+'='+str(matched))
for hist in ('.bash_history','.zsh_history'):
    try:
        with open(os.path.join(home,hist),encoding='utf8',errors='replace') as f: data=f.read(2000000).lower()
        for item in ('freellmapi','openmontage','hyperframes','antigravity'):
            print(hist[1:].replace('.','_')+'_'+item+'_mentioned='+str(item in data))
    except OSError:pass

if len(free_trees)==1:
    p=free_trees[0]
    for label,path in {'home_root':'freellmapi','home_apps':'apps/freellmapi','home_tmp':'tmp/freellmapi','home_opt':'opt/freellmapi','home_repos':'repos/freellmapi','home_services':'services/freellmapi'}.items():
        print('freeapi_at_'+label+'='+str(p == os.path.join(home,path)))
    data=os.path.join(p,'server','data')
    try:
        entries=os.listdir(data)
        print('freeapi_data_entries='+str(len(entries)))
        print('freeapi_sqlite_file_count='+str(sum(1 for x in entries if x.endswith(('.db','.sqlite','.sqlite3')))))
        print('freeapi_wal_count='+str(sum(1 for x in entries if x.endswith('-wal'))))
    except OSError:print('freeapi_data_readable=False')
for label,relative in {'json':'.config/opencode/opencode.json','jsonc':'.config/opencode/opencode.jsonc','mcp_json':'.mcp.json'}.items():
    path=os.path.join(home,relative)
    try:
        with open(path,encoding='utf8',errors='replace') as f: text=f.read(1000000).lower()
        for marker in ('antigravity','gemini','google','freellmapi'):
            print('config_'+label+'_'+marker+'_mentioned='+str(marker in text))
    except OSError:pass
try:
    r=subprocess.run(['crontab','-l'],capture_output=True,text=True,timeout=4)
    for marker in ('opencode-guardian','freellmapi'):
        print('cron_'+marker.replace('-','_')+'_mentioned='+str(marker in r.stdout.lower()))
except Exception:print('cron_check_available=False')

if len(free_trees)==1:
    p=free_trees[0]
    for category in ('.opencode','.config','.agents','tools','projects','src','code','apps','workspace','workspaces'):
        print('freeapi_home_'+category.replace('.','dot_')+'_tree='+str(p.startswith(os.path.join(home,category)+'/')))
    d=os.path.join(p,'server','data')
    try:
        dbs=[os.path.join(d,n) for n in os.listdir(d) if n.endswith(('.db','.sqlite','.sqlite3')) and os.path.isfile(os.path.join(d,n))]
        if len(dbs)==1:
            # Read-only connection: never retrieve keys, settings values, paths or model IDs.
            db=sqlite3.connect('file:'+urllib.parse.quote(dbs[0],safe='/')+'?mode=ro',uri=True,timeout=3)
            db.execute('PRAGMA query_only=ON')
            for label,query in {
              'enabled_model_count':'SELECT count(*) FROM models WHERE enabled=1',
              'enabled_key_count':'SELECT count(*) FROM api_keys WHERE enabled=1',
              'enabled_kimi_count':"SELECT count(*) FROM models WHERE enabled=1 AND lower(model_id) LIKE '%kimi%'",
              'enabled_fallback_count':'SELECT count(*) FROM fallback_config WHERE enabled=1',
              'enabled_openrouter_keys':"SELECT count(*) FROM api_keys WHERE enabled=1 AND platform='openrouter'",
              'enabled_openrouter_free_models':"SELECT count(*) FROM models WHERE enabled=1 AND platform='openrouter' AND model_id LIKE '%:free' AND lower(model_id) NOT LIKE '%kimi%'",
              'available_openrouter_free_models':"SELECT count(*) FROM models WHERE platform='openrouter' AND model_id LIKE '%:free' AND lower(model_id) NOT LIKE '%kimi%'",
              'openrouter_total_keys':"SELECT count(*) FROM api_keys WHERE platform='openrouter'",
              'google_total_keys':"SELECT count(*) FROM api_keys WHERE platform='google'",
              'kilo_total_keys':"SELECT count(*) FROM api_keys WHERE platform='kilo'",
              'kilo_tested_model_rows':"SELECT count(*) FROM models WHERE platform='kilo' AND model_id='nvidia/nemotron-3.5-super-vl:free'",
              'kilo_keys_without_base_override':"SELECT count(*) FROM api_keys WHERE platform='kilo' AND base_url IS NULL"
            }.items():
                try:print('freeapi_'+label+'='+str(db.execute(query).fetchone()[0]))
                except sqlite3.Error:print('freeapi_'+label+'=Unknown')
            db.close()
    except (OSError,sqlite3.Error):print('freeapi_db_inspection=Unavailable')
try:
    with open(os.path.join(home,'.local/share/opencode/auth.json'),encoding='utf8') as f: auth=json.load(f)
    print('opencode_auth_file_present=True')
    for name in ('google','antigravity'):
        print('opencode_auth_'+name+'_entry='+str(isinstance(auth,dict) and any(name in k.lower() for k in auth)))
except (OSError,ValueError):print('opencode_auth_file_readable=False')

if len(free_trees)==1:
    p=Path(free_trees[0])
    for label,path in {'root_env':p/'.env','server_env':p/'server'/'.env','encryption_key':p/'server'/'data'/'.encryption-key'}.items():
        print('freeapi_'+label+'_exists='+str(os.path.isfile(path)))
    for name in ('FREEAPI_DB_PATH','FREEAPI_ENV_PATH','FREEAPI_CONFIG_PATH','FREEAPI_CONFIG_JSON'):
        present=bool(os.environ.get(name))
        for path in (p/'.env',p/'server'/'.env'):
            try:
                with open(path,encoding='utf8',errors='replace') as f:
                    present=present or any(re.match(r'^\s*(?:export\s+)?'+name+r'\s*=',line) for line in f)
            except OSError:pass
        print('freeapi_'+name.lower()+'_set='+str(present))

for target,pattern in {'freellmapi':r'(?:github\.com[:/])tashfeenahmed/freellmapi(?:\.git)?$','openmontage':r'(?:github\.com[:/])OpenMontageInc/OpenMontage(?:\.git)?$','hyperframes':r'(?:github\.com[:/])heygen-com/hyperframes(?:\.git)?$','graphify':r'(?:github\.com[:/])[^/]+/graphify(?:\.git)?$','speckit':r'(?:github\.com[:/])github/spec-kit(?:\.git)?$'}.items():
    matches=[]
    for path in git_trees:
        try:
            r=subprocess.run(['git','-C',path,'config','--get','remote.origin.url'],capture_output=True,text=True,timeout=2)
            if re.search(pattern,r.stdout.strip(),re.I): matches.append(path)
        except Exception:pass
    print('provenance_'+target+'_origin_matches='+str(len(matches)))
    if len(matches)==1:
        try:
            a=subprocess.run(['git','-C',matches[0],'diff','--quiet'],timeout=5)
            b=subprocess.run(['git','-C',matches[0],'diff','--cached','--quiet'],timeout=5)
            print('provenance_'+target+'_tracked_tree_clean='+str(a.returncode==0 and b.returncode==0))
        except Exception:print('provenance_'+target+'_tracked_tree_clean=Unknown')
