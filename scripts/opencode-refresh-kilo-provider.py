#!/usr/bin/env python3
"""Activate a pre-backed-up provider through OpenCode's official config API."""
import base64, http.client, json, os, time, urllib.parse, sys
P='kilo-anon-nvidia';M='nvidia/nemotron-3.5-super-vl:free'
def call(method,path,body=None):
    password=os.environ.get('OPENCODE_SERVER_PASSWORD','')
    if not password:raise RuntimeError('no_auth')
    conn=http.client.HTTPConnection('127.0.0.1',4096,timeout=15)
    headers={'Authorization':'Basic '+base64.b64encode(('opencode:'+password).encode()).decode()}
    data=None
    if body is not None:headers['Content-Type']='application/json';data=json.dumps(body)
    conn.request(method,path,data,headers);r=conn.getresponse();data=r.read(8000001);status=r.status;conn.close()
    if status!=200 or len(data)>8000000:raise RuntimeError('http_failure')
    return json.loads(data)
def main():
    before=call('GET','/config'); providers=before.get('provider',{})
    if not isinstance(providers,dict) or P in providers:raise RuntimeError('unexpected_config')
    all_sessions=call('GET','/session?limit=10000')
    if not isinstance(all_sessions,list) or len(all_sessions)>=10000:raise RuntimeError('incomplete_session_list')
    dirs={os.path.expanduser('~'),'/workspaces/codespaces-blank'}
    for item in all_sessions:
        d=item.get('directory') if isinstance(item,dict) else None
        if not isinstance(d,str) or not os.path.isabs(d):raise RuntimeError('unknown_directory')
        dirs.add(d)
    if len(dirs)>50:raise RuntimeError('too_many_directories')
    for d in dirs:
        statuses=call('GET','/session/status?directory='+urllib.parse.quote(d,safe=''))
        if not isinstance(statuses,dict) or any(not isinstance(v,dict) or v.get('type')!='idle' for v in statuses.values()):raise RuntimeError('active_session')
    print('known_directories_checked='+str(len(dirs)),flush=True)
    frag={'npm':'@ai-sdk/openai-compatible','name':'Kilo anonymous - NVIDIA free','options':{'baseURL':'https://ai-gateway.kilo.ai/api/v1'},'models':{M:{'name':'Nemotron 3.5 Super VL free','tool_call':True,'limit':{'context':131072,'output':4096}}}}
    # Official API deep-merges a narrow patch and refreshes global cache/instances.
    call('PATCH','/global/config',{'provider':{P:frag}})
    print('global_patch_applied=True',flush=True)
    time.sleep(2)
    after=call('GET','/config?directory='+urllib.parse.quote('/workspaces/codespaces-blank',safe=''))
    afterp=after.get('provider',{})
    print('server_sees_target_provider='+str(isinstance(afterp,dict) and P in afterp),flush=True)
    print('other_provider_configs_preserved='+str(isinstance(afterp,dict) and all(afterp.get(k)==v for k,v in providers.items() if k!=P)),flush=True)
    registry=call('GET','/provider?directory='+urllib.parse.quote('/workspaces/codespaces-blank',safe=''))
    rows=registry.get('all',[]) if isinstance(registry,dict) else []
    row=next((r for r in rows if isinstance(r,dict) and r.get('id')==P),None)
    print('provider_registry_lists_target='+str(bool(row)),flush=True)
    print('provider_registry_lists_model='+str(bool(row) and M in row.get('models',{})),flush=True)
if __name__=='__main__':
    try:main()
    except Exception as e:print('refresh_complete=False');print('error_type='+type(e).__name__); print('error_condition='+str(e) if str(e) in {'no_auth','http_failure','unexpected_config','incomplete_session_list','unknown_directory','too_many_directories','active_session'} else 'error_condition=other');sys.exit(1)
