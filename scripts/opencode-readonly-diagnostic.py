#!/usr/bin/env python3
"""No mutations or model calls. Emit only bounded, non-sensitive diagnostics."""
import base64, http.client, json, os, re, shutil, subprocess
from html.parser import HTMLParser
from urllib.parse import urlsplit, quote

def emit(k,v):
    v = str(v) or 'none'
    print(k + '=' + (v if re.fullmatch(r'[A-Za-z0-9_.+:/, -]{1,200}', v) else 'redacted'), flush=True)

p = shutil.which('opencode') or os.path.expanduser('~/.opencode/bin/opencode')
try:
    x = subprocess.run([p, '--version'], capture_output=True, text=True, timeout=8)
    version=x.stdout.strip()
    emit('installed_version', version if re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.]+)?', version) else 'unknown')
except Exception: emit('installed_version','unavailable')
emit('default_factory_dir_exists', os.path.isdir('/workspaces/youtube-content-factory'))
for dirname in ('beauty-reels-bot','youtube-content-factory','codespaces-blank'):
    path=os.path.join('/workspaces',dirname)
    emit('workspace_'+dirname.replace('-','_'),os.path.isdir(path))
emit('env_project_dir_exists',bool(os.environ.get('OPENCODE_PROJECT_DIR')) and os.path.isdir(os.environ.get('OPENCODE_PROJECT_DIR','')))
for pid in os.listdir('/proc'):
    if not pid.isdigit(): continue
    try:
        args=open('/proc/'+pid+'/cmdline','rb').read().split(b'\0')
        if any(b'opencode' in os.path.basename(a).lower() for a in args[:1]) and b'serve' in args[1:]:
            cwd=os.readlink('/proc/'+pid+'/cwd')
            emit('serve_cwd_is_default_factory',cwd == '/workspaces/youtube-content-factory')
            emit('serve_cwd_is_home',cwd == os.path.expanduser('~'))
            emit('serve_cwd_is_workspace',cwd.startswith('/workspaces/'))
            break
    except (OSError,PermissionError):pass
emit('gemini_secret_present', bool(os.environ.get('GEMINI_API_KEY','').strip()))
for path in ('/workspaces/codespaces-blank/vendor/freellmapi','/workspaces/codespaces-blank/AGENTS.md','/workspaces/codespaces-blank/memory','/workspaces/codespaces-blank/.git'):
    emit('blank_'+os.path.basename(path).replace('.','_').replace('-','_')+'_exists',os.path.exists(path))
password=os.environ.get('OPENCODE_SERVER_PASSWORD','')
auth='Basic '+base64.b64encode(('opencode:'+password).encode()).decode() if password else ''
def req(port,path,authorized=True,method='GET',body=None):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
    try:
        headers={'Authorization':auth} if authorized and auth else {}
        if body is not None: headers['Content-Type']='application/json'
        c.request(method,path,body=body,headers=headers)
        r=c.getresponse();data=r.read(16_000_001);return r.status,r.getheader('Content-Type',''),r.getheader('Content-Disposition',''),data[:16_000_000]
    finally:c.close()
class Scripts(HTMLParser):
    def __init__(self): super().__init__();self.src=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=='script' and d.get('src'):self.src.append(d['src'])
try:
    emit('auth_config_present',bool(password))
    status,ct,cd,data=req(4096,'/')
    emit('root_status',status);emit('root_content_type',ct.split(';')[0]);emit('root_disposition',cd.split(';')[0] or 'none')
    parser=Scripts();parser.feed(data.decode('utf8','replace'))
    emit('root_html_signature',bool(re.search(br'<(?:!doctype\s+html|html|head|body)\b',data,re.I)))
    emit('root_script_count',len(parser.src))
    safe=[]
    for src in parser.src:
        u=urlsplit(src)
        if not u.scheme and not u.netloc and u.path.startswith('/') and not u.query and not u.fragment: safe.append(u.path)
    emit('local_script_candidates',len(safe))
    if safe:
        s,t,d,b=req(4096,safe[0]);emit('script_status',s);emit('script_content_type',t.split(';')[0]);emit('script_disposition',d.split(';')[0] or 'none');emit('script_nonempty',bool(b));emit('script_prompt_async_reference',b'prompt_async' in b)
    s,ct,cd,b=req(4096,'/global/health');emit('health_status',s)
    try:
        h=json.loads(b); v=h.get('version',''); emit('server_version',v if isinstance(v,str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.]+)?',v) else 'unknown')
    except Exception:emit('server_version','unknown')
    for name in ('opencode.json','opencode.jsonc','config.json'):
        emit('global_'+name.replace('.','_')+'_exists',os.path.exists(os.path.expanduser('~/.config/opencode/'+name)))
    s,ct,cd,b=req(4096,'/config');emit('config_status',s)
    try:
        cfg=json.loads(b); enabled=cfg.get('enabled_providers'); disabled=cfg.get('disabled_providers')
        emit('provider_allowlist_present',isinstance(enabled,list));emit('provider_allowlist_includes_target',isinstance(enabled,list) and 'kilo-anon-nvidia' in enabled)
        emit('provider_denylist_includes_target',isinstance(disabled,list) and 'kilo-anon-nvidia' in disabled)
        emit('target_provider_exists',isinstance(cfg.get('provider'),dict) and 'kilo-anon-nvidia' in cfg['provider'])
        cprovider=cfg.get('provider',{}).get('kilo-anon-nvidia',{}) if isinstance(cfg.get('provider'),dict) else {}
        emit('target_exact_endpoint',cprovider.get('options',{}).get('baseURL')=='https://ai-gateway.kilo.ai/api/v1')
        emit('target_config_has_no_api_key','apiKey' not in cprovider.get('options',{}))
        emit('target_exact_model_list',set(cprovider.get('models',{}))=={'nvidia/nemotron-3.5-super-vl:free'})
        emit('configured_plugin_count',len(cfg.get('plugin',[])) if isinstance(cfg.get('plugin',[]),list) else 'unknown')
        configured_model=cfg.get('model','')
        emit('default_model_is_lightning',isinstance(configured_model,str) and configured_model.endswith('/nvidia/nemotron-3.5-lightning:free'))
        emit('default_model_is_supervl',isinstance(configured_model,str) and configured_model.endswith('/nvidia/nemotron-3.5-super-vl:free'))
        emit('default_model_is_kilo_anonymous',isinstance(configured_model,str) and configured_model.startswith('kilo-anon-nvidia/'))

        pspec=' '.join(x.lower() for x in cfg.get('plugin',[]) if isinstance(x,str)) if isinstance(cfg.get('plugin',[]),list) else ''
        for label in ('antigravity','auth','kilo','kimi','freellm','oh-my-opencode','dcp','superpowers','plugin'):
            emit('plugin_mentions_'+label.replace('-','_'),label in pspec)
        ps,pct,_,pb=req(4096,'/provider?directory='+quote('/workspaces/codespaces-blank',safe=''))
        emit('provider_response_status',ps);emit('provider_response_type',pct.split(';')[0]);emit('provider_response_bytes',len(pb))
        try:
            registry=json.loads(pb);emit('provider_http_status',ps);emit('provider_result_is_dict',isinstance(registry,dict));emit('provider_result_is_list',isinstance(registry,list))
            rows=registry.get('all',[]) if isinstance(registry,dict) else registry
            emit('provider_all_is_list',isinstance(rows,list));emit('provider_all_is_dict',isinstance(rows,dict))
            found=next((x for x in rows if isinstance(x,dict) and x.get('id')=='kilo-anon-nvidia'),None) if isinstance(rows,list) else (rows.get('kilo-anon-nvidia') if isinstance(rows,dict) else None)
            emit('provider_registered',bool(found));emit('provider_model_registered',isinstance(found,dict) and 'nvidia/nemotron-3.5-super-vl:free' in found.get('models',{}));emit('provider_connected',isinstance(registry,dict) and 'kilo-anon-nvidia' in registry.get('connected',[]))
        except (ValueError,AttributeError,TypeError):emit('provider_registry_parse','unavailable')
        bs,_,_,bb=req(4096,'/config?directory='+quote('/workspaces/codespaces-blank',safe=''))
        try:
            bcfg=json.loads(bb);emit('blank_config_status',bs);emit('blank_config_sees_target_provider','kilo-anon-nvidia' in bcfg.get('provider',{}))
        except (ValueError,AttributeError):emit('blank_config_parse','unavailable')
        ss,_,_,sb=req(4096,'/session/status?directory='+quote('/workspaces/codespaces-blank',safe=''))
        try:
            statuses=json.loads(sb);emit('blank_session_status_http',ss);emit('blank_non_idle_count',sum(1 for x in statuses.values() if isinstance(x,dict) and x.get('type')!='idle'))
        except (ValueError,AttributeError):emit('blank_session_status_parse','unavailable')
    except (ValueError,AttributeError):emit('config_parse','unavailable')
    s,ct,cd,b=req(4096,'/session');emit('session_list_status',s);emit('session_content_type',ct.split(';')[0])
    try:
        sessions=json.loads(b);emit('session_count',len(sessions) if isinstance(sessions,list) else 'unknown')
        if isinstance(sessions,list):
            counts={'lightning':0,'supervl':0,'ultra':0,'other':0};checked=0
            for item in sessions[:12]:
                if not isinstance(item,dict):continue
                sid=item.get('id','');directory=item.get('directory','')
                if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',sid) or not isinstance(directory,str) or not directory.startswith('/'):continue
                try:
                    code,_,_,raw=req(4096,'/session/'+sid+'/message?limit=20&directory='+quote(directory,safe=''))
                    if code!=200:continue
                    messages=json.loads(raw);checked+=1
                    for entry in messages if isinstance(messages,list) else []:
                        info=entry.get('info',{}) if isinstance(entry,dict) else {};model=info.get('model',{});mid=info.get('modelID','') or (model.get('modelID','') if isinstance(model,dict) else '')
                        if not mid:continue
                        label='lightning' if mid=='nvidia/nemotron-3.5-lightning:free' else 'supervl' if mid=='nvidia/nemotron-3.5-super-vl:free' else 'ultra' if mid=='nvidia/nemotron-3-ultra-550b-a55b:free' else 'other';counts[label]+=1
                except Exception:continue
            emit('session_model_directories_checked',checked)
            for label,count in counts.items():emit('session_messages_model_'+label,count)

        if isinstance(sessions,list) and sessions and re.fullmatch(r'[A-Za-z0-9_-]+',sessions[0].get('id','')):
            ss,sct,scd,_=req(4096,'/session/'+sessions[0]['id']);emit('existing_session_get_status',ss);emit('existing_session_content_type',sct.split(';')[0]);emit('existing_session_disposition',scd.split(';')[0] or 'none')
            directory=sessions[0].get('directory','')
            if isinstance(directory,str) and directory.startswith('/workspaces/'):
                encoded=base64.urlsafe_b64encode(directory.encode()).decode().rstrip('=')
                us,uct,ucd,ub=req(4096,'/'+encoded+'/session/'+sessions[0]['id'])
                emit('session_web_route_status',us);emit('session_web_route_content_type',uct.split(';')[0]);emit('session_web_route_disposition',ucd.split(';')[0] or 'none')
            directory=sessions[0].get('directory','');emit('session_directory_exists',bool(directory) and os.path.isdir(directory));emit('session_directory_is_home',directory == os.path.expanduser('~'));emit('session_directory_is_workspace',directory.startswith('/workspaces/'));emit('session_directory_is_blank_root',directory == '/workspaces/codespaces-blank');emit('session_directory_has_agents',os.path.isfile(os.path.join(directory,'AGENTS.md')));emit('session_directory_has_memory',os.path.isdir(os.path.join(directory,'memory')));emit('session_directory_has_git',os.path.exists(os.path.join(directory,'.git')))
            ms,_,_,_=req(4096,'/session/'+sessions[0]['id']+'/prompt_async',method='POST',body=b'{');emit('invalid_prompt_route_status',ms)
    except Exception:emit('session_parse','unavailable')
    for path in ['/doc','/openapi.json']:
        s,ct,cd,b=req(4096,path)
        try:
            obj=json.loads(b);paths=obj.get('paths',{});emit('openapi_status',s);emit('prompt_async_documented',any(re.search(r'/session/\{[^}]+\}/prompt_async$',p) and 'post' in v for p,v in paths.items() if isinstance(v,dict)));break
        except Exception:pass
    else:emit('openapi_status','unavailable')
except Exception as e:emit('opencode_error',type(e).__name__)
try:
    s,ct,cd,b=req(3001,'/v1/models',False);emit('freellmapi_models_status',s);emit('freellmapi_content_type',ct.split(';')[0])
except Exception as e:emit('freellmapi_error',type(e).__name__)
