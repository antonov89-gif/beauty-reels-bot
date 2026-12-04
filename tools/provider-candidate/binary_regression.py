"""Actual control/candidate ELF comparison on synthetic local data, no inference.
Must be executed through offline.py (loopback-only network namespace).
"""
import base64,concurrent.futures,hashlib,http.client,importlib.util,json,os,shutil,signal,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
from urllib.parse import urlencode

if len(sys.argv)>1 and sys.argv[1]=='--mcp':
    for line in sys.stdin:
        msg=json.loads(line)
        if 'id' not in msg:continue
        method=msg.get('method')
        if method=='initialize':value={'protocolVersion':msg['params']['protocolVersion'],'capabilities':{'tools':{},'prompts':{}},'serverInfo':{'name':'isolated-echo','version':'1'}}
        elif method=='tools/list':value={'tools':[{'name':'echo','description':'Offline fixture echo','inputSchema':{'type':'object','properties':{'text':{'type':'string'}}}}]}
        elif method=='prompts/list':value={'prompts':[]}
        elif method=='tools/call':value={'content':[{'type':'text','text':msg.get('params',{}).get('arguments',{}).get('text','')}]}
        else:value={}
        print(json.dumps({'jsonrpc':'2.0','id':msg['id'],'result':value}),flush=True)
    sys.exit(0)

control,candidate,baseline,extra,reports=map(lambda x:Path(x).resolve(),sys.argv[1:6])
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);value=importlib.util.module_from_spec(spec);sys.modules[name]=value;spec.loader.exec_module(value);return value
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert sha(control)=='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
out={'kind':'isolated-actual-ELF-regression','production_access':False,'model_inference_requests':0,'checks':[]}
def passed(name):out['checks'].append(name);print('PASS '+name,flush=True)
with tempfile.TemporaryDirectory(prefix='provider-candidate-fixture-') as temporary:
    root=Path(temporary);home=root/'home';home.mkdir();helpers=root/'helpers';helpers.mkdir()
    for name in ('opencode-codespace-rollout.py','opencode-state-audit.py'):shutil.copyfile(baseline/'scripts'/name,helpers/name)
    shutil.copyfile(extra/'tools/final-validation/e2e.py',helpers/'e2e.py')
    r=load('opencode-codespace-rollout',helpers/'opencode-codespace-rollout.py');a=load('opencode-state-audit',helpers/'opencode-state-audit.py');e=load('e2e',helpers/'e2e.py')
    contexts=[root/f'project-{i}' for i in range(3)]
    for p in contexts:p.mkdir()
    config=home/'.config/opencode';config.mkdir(parents=True)
    for i in range(17):
        p=config/'skills'/f'fixture-{i:02d}';p.mkdir(parents=True)
        (p/'SKILL.md').write_text(f'---\nname: fixture-{i:02d}\ndescription: Synthetic preservation fixture\n---\n\nRead only.\n')
    memory=root/'synthetic-shared-memory';(memory/'snapshots').mkdir(parents=True)
    for i in range(7):
        p=memory/'snapshots'/f'snapshot-{i}';p.mkdir();(p/'memory.json').write_text(json.dumps({'fixture':i,'content':'preserved'}))
    (memory/'ACTIVE.json').write_text('{"snapshot":"snapshot-6"}')
    catalog=root/'catalog.json'
    def model(identifier='model',price=0):return {'id':identifier,'name':identifier,'release_date':'2026-01-01','attachment':False,'reasoning':False,'temperature':True,'tool_call':True,'limit':{'context':16000,'output':1000},'cost':{'input':price,'output':price*5}}
    def provider(models):return {'fixture':{'id':'fixture','name':'Offline fixture','env':[],'npm':'@ai-sdk/openai-compatible','api':'http://127.0.0.1:1/v1','models':models}}
    catalog.write_text(json.dumps(provider({'model':model()})))
    settings={'autoupdate':False,'enabled_providers':['fixture'],'model':'fixture/model','mcp':{'fixture':{'type':'local','command':[sys.executable,str(Path(__file__).resolve()),'--mcp'],'timeout':8000}}}
    (config/'opencode.json').write_text(json.dumps(settings))
    env={'HOME':str(home),'PATH':os.environ['PATH'],'CI':'1','OPENCODE_SERVER_PASSWORD':'isolated-only-candidate-password',
         'OPENCODE_DISABLE_AUTOUPDATE':'1','OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_DEFAULT_PLUGINS':'1',
         'OPENCODE_DISABLE_EXTERNAL_SKILLS':'1','OPENCODE_DISABLE_LSP_DOWNLOAD':'1','OPENCODE_MODELS_PATH':str(catalog)}
    for category,path in (('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')):env['XDG_'+category+'_HOME']=str(home/path)
    process=None;log=(root/'server.log').open('ab');query={'directory':str(contexts[0])}
    def start(binary):
        global process
        process=subprocess.Popen(['opencode','serve','--hostname','127.0.0.1','--port','4096'],executable=str(binary),cwd=contexts[0],env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        deadline=time.monotonic()+45
        while time.monotonic()<deadline:
            if process.poll() is not None:raise AssertionError('Fixture server exited')
            try:
                server=r.Server.discover();server.health();assert server.pid==process.pid;return server
            except (OSError,r.Gate):time.sleep(.1)
        raise AssertionError('Fixture readiness deadline')
    def stop():
        global process
        if process and process.poll() is None:
            process.send_signal(signal.SIGTERM)
            try:process.wait(timeout=20)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait();raise AssertionError('Graceful shutdown failed')
        process=None
    def named(values):
        assert len(values)==len({v['name'] for v in values})
        return {v['name']:v for v in values}
    def agent(item):
        # Existing approved normalization: only consecutive external-dir allows
        # commute; every rule, field and deny boundary is retained.
        value=dict(item);rules=value.get('permission');run=[];normalized=[]
        if not isinstance(rules,list):return value
        def flush():normalized.extend(sorted(run,key=lambda x:x['pattern']));run.clear()
        for rule in rules:
            if isinstance(rule,dict) and set(rule)=={'permission','pattern','action'} and rule['permission']=='external_directory' and rule['action']=='allow' and isinstance(rule['pattern'],str):run.append(rule)
            else:flush();normalized.append(rule)
        flush();value['permission']=normalized;return value
    def capture(server):
        rows={}
        for p in contexts:
            q={'directory':str(p),'limit':1000};row={}
            for route in ('/session','/skill','/agent','/mcp','/config','/provider','/command'):
                value=server.get(route,q)[1]
                if route=='/session':value=sorted(value,key=lambda x:x['id'])
                if route in ('/skill','/command'):value=named(value)
                if route=='/agent':value={k:agent(v) for k,v in named(value).items()}
                row[route]=value
            assert row['/mcp']['fixture']['status']=='connected'
            rows[str(p)]=row
        return rows
    try:
        server=start(control);sessions=[]
        for i in range(135):
            q={'directory':str(contexts[i%3])}
            code,value=e.request(server,'POST','/session',q,{'title':f'Synthetic history {i}'})
            assert code==200;sessions.append(value['id'])
        for i in range(2):
            q={'directory':str(contexts[i])}
            _,value=e.request(server,'POST','/session/'+sessions[i]+'/shell',q,{'agent':'build','model':{'providerID':'fixture','modelID':'model'},'command':'printf baseline-tool-output'})
            assert value['parts'][0]['state']['status']=='completed' and value['info']['cost']==0
        before_api=capture(server);before_db=a.database_snapshot(server.database(),root/'database-online-backup.db')
        files={'protected':a.inspect_paths([memory,config])};out['fixture_sessions']=before_db['session']['count'];assert out['fixture_sessions']==135
        passed('control fixture: 135 sessions, completed native tool history, 17 physical Skills, seven memory snapshots and connected MCP')
        stop();server=start(candidate)
        after_api=capture(server);after_db=a.database_snapshot(server.database(),None)
        (reports/'state-before.json').write_text(json.dumps(before_api));(reports/'state-after.json').write_text(json.dumps(after_api))
        assert before_api==after_api,'Complete fixture API state differs'
        assert before_db==after_db,'Fixture session/tool table hashes differ'
        assert files=={'protected':a.inspect_paths([memory,config])},'Protected fixture files differ'
        out['before_tables']=before_db;out['after_tables']=after_db
        passed('complete control-to-candidate preservation: provider models/prices/metadata, config, sessions/tools, Skills, agents, MCP, memory and SQLite integrity')
        assert server.get('/global/health',anonymous=True,accepted=(401,))[0]==401
        assert e.request(server,'GET','/global/health',{},headers={'Authorization':'Basic '+base64.b64encode(b'opencode:wrong').decode()},accepted=(401,))[0]==401
        passed('correct and incorrect Basic auth retain 200/401 behavior')
        ui=(Path.cwd()/'packages/app/dist/index.html').read_bytes()
        connection=http.client.HTTPConnection('127.0.0.1',4096,timeout=8)
        connection.request('GET','/',headers={'Authorization':'Basic '+base64.b64encode(('opencode:'+env['OPENCODE_SERVER_PASSWORD']).encode()).decode()})
        response=connection.getresponse();body=response.read();connection.close()
        assert response.status==200 and 'text/html' in response.getheader('Content-Type','') and body==ui
        out['built_ui_index_sha256']=hashlib.sha256(ui).hexdigest()
        passed('compiled authenticated Web UI exactly matches the actual built index.html offline')
        nonce=os.urandom(8).hex();sid=sessions[0];started=time.monotonic();results=[]
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(e.request,server,'POST','/session/'+sid+'/shell',query,{'agent':'build','model':{'providerID':'fixture','modelID':'model'},'command':"printf 'READY_%s\\n' '"+nonce+"'; sleep 12; printf 'DONE_%s\\n' '"+nonce+"'"},None,45)
            deadline=time.monotonic()+8
            while server.get('/session/status',query)[1].get(sid,{}).get('type')!='busy':
                assert time.monotonic()<deadline;time.sleep(.05)
            for i in range(10):
                tick=time.monotonic();code,value=server.get('/command',query)
                assert code==200 and isinstance(value,list) and not future.done();results.append(round(time.monotonic()-tick,4))
            assert e.sse(server,query)['data_received'];assert e.sse(server,query)['data_received']
            _,reply=future.result(timeout=45)
            assert 'DONE_'+nonce in reply['parts'][0]['state']['output'] and reply['parts'][0]['state']['status']=='completed'
        out['command_seconds_during_tool']=results;out['native_shell_seconds']=round(time.monotonic()-started,3)
        passed('one accepted native shell request completes across SSE reconnect; ten concurrent command lookups stay 200; no tool replay')
        title='isolated-websocket-regression';_,pty=e.request(server,'POST','/pty',query,{'command':'/bin/sh','args':['-c',"printf 'WS_%s_%s\\n' 'READY' '"+nonce+"'; sleep 45"],'cwd':str(contexts[0]),'title':title})
        route='/pty/'+pty['id']
        def token():return e.request(server,'POST',route+'/connect-token',query,headers={'x-opencode-ticket':'1','Origin':'http://127.0.0.1:4096'})[1]['ticket']
        assert e.request(server,'POST',route+'/connect-token',query,headers={'x-opencode-ticket':'1','Origin':'http://invalid.example'},accepted=(403,))[0]==403
        first=token();assert e.websocket(route+'/connect?'+urlencode({**query,'ticket':first,'cursor':'0'}),'WS_READY_'+nonce)=={'status':101,'marker':True}
        second=token();assert e.websocket(route+'/connect?'+urlencode({**query,'ticket':second,'cursor':'0'}),'WS_READY_'+nonce)=={'status':101,'marker':True}
        assert e.websocket(route+'/connect?'+urlencode({**query,'ticket':first,'cursor':'0'}),'WS_READY_'+nonce)['status']==403
        assert e.request(server,'GET',route,query)[1]['pid']==pty['pid'];e.request(server,'DELETE',route,query)
        passed('real PTY stdout/reconnect with same PID; one-use tickets and cross-origin denial')
        for p in contexts:assert server.get('/pty',{'directory':str(p)})[1]==[]
        stop()
        base=model('example',2);base['experimental']={'modes':{'fast':{'provider':{'body':{'service_tier':'priority'}}}}}
        explicit=model('example-fast',1);explicit['limit']['context']=8000
        complete=[]
        for ordered in ({'example-fast':explicit,'example':base},{'example':base,'example-fast':explicit}):
            catalog.write_text(json.dumps(provider(ordered)));server=start(candidate)
            value=server.get('/provider',query)[1];complete.append(value)
            fast=next(p for p in value['all'] if p['id']=='fixture')['models']['example-fast']
            assert fast['api']['id']=='example-fast' and fast['cost']=={'input':1,'output':5,'cache':{'read':0,'write':0}} and fast['limit']['context']==8000
            stop()
        assert complete[0]==complete[1]
        changed=json.loads(catalog.read_text());changed['fixture']['models']['example-fast']['cost']['input']=3;catalog.write_text(json.dumps(changed));server=start(candidate)
        value=server.get('/provider',query)[1]
        assert value!=complete[0] and next(p for p in value['all'] if p['id']=='fixture')['models']['example-fast']['cost']['input']==3
        passed('compiled provider catalog is fully stable across alias insertion orders; real literal price changes remain visible')
        out['status']='passed';out['candidate_sha256']=sha(candidate)
    except Exception:
        log.flush();print((root/'server.log').read_text(errors='replace')[-6000:],file=sys.stderr);raise
    finally:
        stop();log.close();(reports/'binary-regression.json').write_text(json.dumps(out,indent=2))
print(json.dumps({'status':out['status'],'checks':len(out['checks']),'fixture_sessions':out['fixture_sessions'],'production_access':False,'model_inference_requests':0}))
