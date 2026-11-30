#!/usr/bin/env python3
"""Add one anonymous provider via a new global config file, never overwrite existing files."""
import base64, http.client, json, os, pathlib, shutil, tempfile, sys
os.umask(0o077)
PROVIDER='kilo-anon-nvidia'; MODEL='nvidia/nemotron-3.5-super-vl:free'
def config():
    pwd=os.environ.get('OPENCODE_SERVER_PASSWORD','')
    if not pwd:raise RuntimeError('missing_server_auth')
    conn=http.client.HTTPConnection('127.0.0.1',4096,timeout=8)
    conn.request('GET','/config',headers={'Authorization':'Basic '+base64.b64encode(('opencode:'+pwd).encode()).decode()})
    res=conn.getresponse(); data=res.read(2000000);conn.close()
    if res.status!=200:raise RuntimeError('server_config_unavailable')
    parsed=json.loads(data)
    if not isinstance(parsed,dict):raise RuntimeError('invalid_server_config')
    return parsed

def main():
    home=pathlib.Path.home(); cfgdir=home/'.config'/'opencode'; out=cfgdir/'opencode.json'; old=cfgdir/'opencode.jsonc'; auth=home/'.local/share/opencode/auth.json'
    if cfgdir.is_symlink() or out.exists() or out.is_symlink():raise RuntimeError('config_target_exists')
    if not cfgdir.is_dir() or old.is_symlink() or not old.is_file():raise RuntimeError('source_config_missing')
    current=config(); providers=current.get('provider',{}); allowed=current.get('enabled_providers');denied=current.get('disabled_providers',[])
    if not isinstance(providers,dict) or PROVIDER in providers or (isinstance(allowed,list) and PROVIDER not in allowed) or (isinstance(denied,list) and PROVIDER in denied):raise RuntimeError('provider_conflict')
    if auth.exists():
        if auth.is_symlink():raise RuntimeError('auth_symlink')
        a=json.loads(auth.read_text(encoding='utf8'))
        if not isinstance(a,dict) or PROVIDER in a:raise RuntimeError('auth_conflict')
    root=pathlib.Path('/workspaces')
    if root.is_symlink() or not root.is_dir():raise RuntimeError('workspace_missing')
    backup=pathlib.Path(tempfile.mkdtemp(prefix='.opencode-provider-backup-',dir=root))
    for name,src in [('opencode.jsonc',old),('auth.json',auth)]:
        if src.is_file():
            with src.open('rb') as r,(backup/name).open('xb') as w:shutil.copyfileobj(r,w)
            os.chmod(backup/name,0o600)
    fragment={'provider':{PROVIDER:{'npm':'@ai-sdk/openai-compatible','name':'Kilo anonymous - NVIDIA free',
       'options':{'baseURL':'https://ai-gateway.kilo.ai/api/v1'},
       'models':{MODEL:{'name':'Nemotron 3.5 Super VL free','tool_call':True,'limit':{'context':131072,'output':4096}}}}}}
    # Exclusive creation; an existing configuration is never rewritten.
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0),0o600)
    with os.fdopen(fd,'w',encoding='utf8') as f:json.dump(fragment,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
    emit={'config_added':True,'provider_has_no_credentials':True,'other_config_files_unchanged':True,'backup_created':True,'restart_attempted':False}
    try:
        after=config();emit['server_config_sees_provider']=PROVIDER in after.get('provider',{})
    except Exception:emit['server_config_sees_provider']='unknown'
    for k,v in emit.items():print(k+'='+str(v))
if __name__=='__main__':
    try:main()
    except Exception as e:print('config_added=False');print('error_type='+type(e).__name__);sys.exit(1)
