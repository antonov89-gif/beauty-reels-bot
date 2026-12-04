"""One additive native-shell/PTY test. No model generation, no SQL writes/retries."""
import base64, concurrent.futures, hashlib, http.client, importlib.util, json, os
import secrets, socket, sqlite3, struct, subprocess, sys, time
from pathlib import Path
from urllib.parse import urlencode

def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);sys.modules[name]=value;spec.loader.exec_module(value);return value
r=load('opencode-codespace-rollout');a=load('opencode-state-audit')
EXPECTED='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'

def save(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2));tmp.chmod(0o600)
    with tmp.open('rb') as f:os.fsync(f.fileno())
    os.replace(tmp,path)
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def request(server,method,route,query,body=None,headers=None,timeout=20,accepted=(200,)):
    auth=base64.b64encode((server.env.get('OPENCODE_SERVER_USERNAME','opencode')+':'+server.env['OPENCODE_SERVER_PASSWORD']).encode()).decode()
    hdr={'Authorization':'Basic '+auth,'Connection':'close',**(headers or {})}
    if body is not None:body=json.dumps(body).encode();hdr['Content-Type']='application/json'
    c=http.client.HTTPConnection('127.0.0.1',4096,timeout=timeout)
    try:
        c.request(method,route+'?'+urlencode(query),body,headers=hdr);res=c.getresponse();data=res.read(32*1024*1024)
        if res.status not in accepted:raise RuntimeError('HTTP '+str(res.status)+' at '+route)
        return res.status,json.loads(data) if data else None
    finally:c.close()

def original_rows(database,ids):
    answer={}
    with sqlite3.connect(database.as_uri()+'?mode=ro',uri=True) as db:
        db.execute('BEGIN');assert db.execute('pragma quick_check').fetchall()==[('ok',)]
        for table in a.SESSION_TABLES:
            cols=[x[1] for x in db.execute('pragma table_info("'+table+'")')]
            key='id' if table=='session' else 'session_id' if 'session_id' in cols else None
            if key is None:continue
            rows=sorted(row for row in db.execute('select * from "'+table+'"') if row[cols.index(key)] in ids)
            digest=hashlib.sha256()
            for row in rows:digest.update(repr(row).encode()+b'\n')
            answer[table]={'count':len(rows),'sha256':digest.hexdigest()}
    return answer

def idle(server):
    for context in r.inventory(server):
        query=r.query_for(context)
        assert server.get('/pty',query)[1]==[], 'Existing PTY; test postponed'
        statuses=server.get('/session/status',query)[1]
        assert all(v.get('type')=='idle' for v in statuses.values()), 'Active session; test postponed'
    with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
        assert db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchone()[0]==0

def sse(server,query):
    auth=base64.b64encode((server.env.get('OPENCODE_SERVER_USERNAME','opencode')+':'+server.env['OPENCODE_SERVER_PASSWORD']).encode()).decode()
    c=http.client.HTTPConnection('127.0.0.1',4096,timeout=8)
    try:
        c.request('GET','/event?'+urlencode(query),headers={'Authorization':'Basic '+auth,'Connection':'close'})
        res=c.getresponse();assert res.status==200 and 'text/event-stream' in res.getheader('Content-Type','')
        for _ in range(100):
            line=res.readline(8192)
            if line.startswith(b'data:'):return {'status':200,'data_received':True}
            if not line:break
        raise RuntimeError('No SSE event')
    finally:c.close()

def ws_frame(s,opcode,payload=b''):
    mask=secrets.token_bytes(4);assert len(payload)<126
    s.sendall(bytes([0x80|opcode,0x80|len(payload)])+mask+bytes(v^mask[i%4] for i,v in enumerate(payload)))

def websocket(route,marker):
    s=socket.create_connection(('127.0.0.1',4096),8);s.settimeout(8)
    key=base64.b64encode(secrets.token_bytes(16)).decode();buffer=b''
    try:
        s.sendall(('GET '+route+' HTTP/1.1\r\nHost: 127.0.0.1:4096\r\nOrigin: http://127.0.0.1:4096\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: '+key+'\r\n\r\n').encode())
        while b'\r\n\r\n' not in buffer:
            data=s.recv(8192)
            if not data:raise RuntimeError('WebSocket closed before upgrade')
            buffer+=data;assert len(buffer)<65536
        head,buffer=buffer.split(b'\r\n\r\n',1);status=int(head.split(b' ',2)[1])
        if status!=101:return {'status':status,'marker':False}
        accept=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        fields={p.split(b':',1)[0].strip().lower():p.split(b':',1)[1].strip() for p in head.split(b'\r\n')[1:]}
        assert fields.get(b'sec-websocket-accept')==accept
        def read(n):
            nonlocal buffer
            while len(buffer)<n:
                data=s.recv(65536)
                if not data:raise RuntimeError('Unexpected WebSocket EOF')
                buffer+=data
            out,buffer=buffer[:n],buffer[n:];return out
        total=b''
        for _ in range(64):
            first,second=read(2);opcode=first&15;length=second&127
            if length==126:length=struct.unpack('!H',read(2))[0]
            elif length==127:length=struct.unpack('!Q',read(8))[0]
            assert length<4*1024*1024
            mask=read(4) if second&128 else None;data=read(length)
            if mask:data=bytes(v^mask[i%4] for i,v in enumerate(data))
            if opcode==9:ws_frame(s,10,data);continue
            if opcode==8:break
            if opcode in (0,1,2):total+=data
            if marker.encode() in total:ws_frame(s,8);return {'status':101,'marker':True}
        raise RuntimeError('PTY marker absent')
    finally:s.close()

def gateway_audit():
    """Only metadata/private tails; never starts a service or changes a window."""
    home=Path.home();rows=[]
    for base in (home/'.config',home/'.local/bin',home/'.local/share',home/'.config/systemd/user'):
        if not base.is_dir():continue
        for p in sorted(base.glob('*gateway*')):
            st=p.lstat();row={'path':str(p),'mode':oct(st.st_mode&0o777),'uid':st.st_uid,'symlink':p.is_symlink()}
            if p.is_file() and not p.is_symlink():row.update(bytes=st.st_size,sha256=r.digest(p))
            if p.is_dir() and not p.is_symlink():
                row['children']=[{'name':x.name,'mode':oct(x.lstat().st_mode&0o777),'bytes':x.lstat().st_size} for x in sorted(p.iterdir())][:100]
            rows.append(row)
    until=home/'.config/opencode-browser-gateway/public_until'
    window={'present':until.exists(),'extended':False}
    if until.is_file():
        raw=until.read_text().strip()
        if raw.startswith('EXPIRY=') and raw[7:].isdigit():window.update(expiry=int(raw[7:]),valid=int(raw[7:])>time.time())
    processes=[]
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid!=os.getuid():continue
            args=(p/'cmdline').read_bytes().split(b'\0')
            names=[os.fsdecode(x) for x in args if x and ('gateway' in os.fsdecode(x) or 'guardian' in os.fsdecode(x)) and not b' ' in x]
            if names:processes.append({'pid':int(p.name),'programs':names})
        except OSError:pass
    return {'files':rows,'public_window':window,'processes':processes}

def main(run):
    assert run.isdigit();os.umask(0o077)
    folder=Path.home()/'.local/state/opencode-archive-diagnostics'/run
    folder.mkdir(mode=0o700,exist_ok=True);journal=folder/'e2e-journal.json';report=folder/'report.json'
    if journal.exists():raise RuntimeError('Existing test journal; read back only, never replay accepted POST')
    out={'mode':'native-shell-and-websocket','paid_api_requests':0,'original_history_modified':False,'started_ns':time.time_ns()}
    save(report,out);own_pty=None;server=None;query=None
    try:
        server=r.Server.discover();server.health();assert r.digest(Path('/proc')/str(server.pid)/'exe')==EXPECTED
        idle(server)
        baseline=Path.home()/'.local/state/opencode-rollout/47222285305'
        approved=json.loads((baseline/'journal.json').read_text());sums=json.loads((baseline/'backup-checksums.json').read_text())
        assert set(sums)=={'opencode.db','private-files.tar','private-files-index.json'}
        assert all(r.digest(baseline/name)==value for name,value in sums.items())
        assert a.database_snapshot(server.database(),None)==approved['database'], 'New user state since backup; fresh backup required'
        out['fresh_install_backup_verified']=True
        with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:ids={x[0] for x in db.execute('select id from session')}
        before=original_rows(server.database(),ids);out['original_sessions']=len(ids);out['original_tables']=before
        query={'directory':'/home/codespace/youtube-factory'};assert Path(query['directory']).is_dir()
        nonce=secrets.token_hex(8);state={'phase':'before-create','nonce':nonce,'title':'OpenCode native stability verification '+run}
        save(journal,state)
        _,session=request(server,'POST','/session',query,{'title':state['title']})
        sid=session['id'];state.update(session_id=sid,phase='created');save(journal,state);out['test_session_id']=sid
        _,providers=server.get('/provider',query);default=providers.get('default',{})
        assert default, 'No existing model metadata available for native shell'
        provider,model=next(iter(sorted(default.items())))
        cmd="printf 'BEGIN_%s\\n' '"+nonce+"'; sleep 15; printf 'END_%s\\n' '"+nonce+"'; for x in rtk bun graphify specify agy ffmpeg; do command -v \"$x\" || true; done"
        state.update(phase='before-shell',command_sha256=hashlib.sha256(cmd.encode()).hexdigest());save(journal,state)
        results=[];sse_results=[];busy=False;start=time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(request,server,'POST','/session/'+sid+'/shell',query,{'agent':'build','model':{'providerID':provider,'modelID':model},'command':cmd},None,60)
            for index in range(10):
                time.sleep(.5)
                _,statuses=server.get('/session/status',query);busy=busy or statuses.get(sid,{}).get('type') not in (None,'idle')
                tick=time.monotonic();code,value=server.get('/command',query);results.append({'status':code,'seconds':round(time.monotonic()-tick,4),'valid_list':isinstance(value,list),'shell_pending':not future.done()})
                if index in (1,5):sse_results.append(sse(server,query))
                if index==3:
                    # Cancel a read only. The accepted shell POST is never replayed/cancelled.
                    c=http.client.HTTPConnection('127.0.0.1',4096,timeout=1)
                    auth=base64.b64encode((server.env.get('OPENCODE_SERVER_USERNAME','opencode')+':'+server.env['OPENCODE_SERVER_PASSWORD']).encode()).decode()
                    c.request('GET','/command?'+urlencode(query),headers={'Authorization':'Basic '+auth});c.close()
            try:_,reply=future.result(timeout=60)
            except Exception:
                state['phase']='shell-response-unknown-readback-required';save(journal,state)
                out['shell_readback']=request(server,'GET','/session/'+sid+'/message',query)[1]
                raise
        out['shell_seconds']=round(time.monotonic()-start,3);out['shell_response']=reply
        part=reply['parts'][0];info=reply['info'];output=part['state'].get('output','')
        assert len(reply['parts'])==1 and part['type']=='tool' and part['state']['status']=='completed'
        assert 'BEGIN_'+nonce in output and 'END_'+nonce in output and info['cost']==0
        assert all(v==0 for k,v in info['tokens'].items() if k!='cache') and all(v==0 for v in info['tokens']['cache'].values())
        assert busy and any(x['shell_pending'] for x in results)
        assert all(x['status']==200 and x['valid_list'] for x in results)
        out.update(command_during_tool=results,sse_during_tool=sse_results,busy_observed=busy)
        state.update(phase='shell-completed',message_id=info['id'],tool_call_id=part['callID']);save(journal,state)
        title='stability-websocket-'+run
        state.update(phase='before-pty',pty_title=title);save(journal,state)
        _,pty=request(server,'POST','/pty',query,{'command':'/bin/sh','args':['-c',"printf 'WS_%s_%s\\n' 'READY' '"+nonce+"'; sleep 60"],'cwd':query['directory'],'title':title})
        own_pty=pty;state.update(phase='pty-created',pty=pty);save(journal,state)
        def token():return request(server,'POST','/pty/'+pty['id']+'/connect-token',query,headers={'x-opencode-ticket':'1','Origin':'http://127.0.0.1:4096'})[1]['ticket']
        ticket1=token();route='/pty/'+pty['id']+'/connect'
        first=websocket(route+'?'+urlencode({**query,'ticket':ticket1,'cursor':'0'}),'WS_READY_'+nonce)
        ticket2=token();second=websocket(route+'?'+urlencode({**query,'ticket':ticket2,'cursor':'0'}),'WS_READY_'+nonce)
        replay=websocket(route+'?'+urlencode({**query,'ticket':ticket1,'cursor':'0'}),'WS_READY_'+nonce)
        _,current=request(server,'GET','/pty/'+pty['id'],query)
        out['websocket']={'first':first,'reconnect':second,'reused_ticket':replay,'same_pid':current['pid']==pty['pid']}
        assert first==second=={'status':101,'marker':True} and replay['status']==403 and current['pid']==pty['pid']
        assert current['title']==title
        request(server,'DELETE','/pty/'+pty['id'],query);own_pty=None
        status,_=request(server,'GET','/pty/'+pty['id'],query,accepted=(404,));out['own_pty_removed']=status==404
        state.update(phase='completed');save(journal,state)
        after=original_rows(server.database(),ids);out['original_tables_after']=after
        assert before==after,'Original session history changed; preserve evidence and stop'
        idle(server);out['original_session_history_preserved']=True;out['session_count_after']=len(ids)+1
        out['status']='passed'
    except Exception as error:
        out.update(status='stopped',error_class=type(error).__name__,private_error=str(error))
    finally:
        if own_pty and server and query:
            try:
                code,value=request(server,'GET','/pty/'+own_pty['id'],query,accepted=(200,404))
                if code==200 and value['pid']==own_pty['pid'] and value['title']=='stability-websocket-'+run:
                    request(server,'DELETE','/pty/'+own_pty['id'],query)
                    out['cleanup_pty_removed']=request(server,'GET','/pty/'+own_pty['id'],query,accepted=(404,))[0]==404
            except Exception as error:out['cleanup_error_class']=type(error).__name__
        out['gateway_audit']=gateway_audit();out['finished_ns']=time.time_ns();save(report,out)
        print(json.dumps({'status':out.get('status'),'report_sha256':r.digest(report),'original_sessions':out.get('original_sessions')}))
    return 0 if out.get('status')=='passed' else 1

if __name__=='__main__':sys.exit(main(sys.argv[1]))
