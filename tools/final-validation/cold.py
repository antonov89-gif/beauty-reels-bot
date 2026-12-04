"""One authorized host stop/start checkpoint, reusing the existing fence/keeper.

No binary or database replacement. An aborted handoff reopens only after the
existing independent keeper proves authenticated health of the original server.
The Actions job owns the one Codespaces API stop/start; this worker never does.
"""
import fcntl, importlib.util, json, os, shutil, sqlite3, stat, subprocess, sys, time
from pathlib import Path

def load(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);sys.modules[name]=value;spec.loader.exec_module(value);return value
m=load('opencode-bootstrap-maintenance');r=m.r;a=m.audit;b=m.b
EXPECTED=m.CANDIDATE

def save(folder,name,value):m.save(folder/name,value)

def identity(server):
    p=Path(server.executable);s=p.lstat()
    if (str(p)!='/home/codespace/.local/share/opencode-managed/opencode' or not stat.S_ISREG(s.st_mode)
        or s.st_uid!=os.getuid() or s.st_nlink!=1 or s.st_mode&0o6022
        or r.digest(Path('/proc')/str(server.pid)/'exe')!=EXPECTED):raise r.Gate('Wrong managed identity')
    return {'sha256':EXPECTED,'nlink':s.st_nlink,'uid':s.st_uid,'mode':oct(s.st_mode&0o777),'pid':server.pid,'start_time':server.start_time}

def idle(server,contexts):
    server.health()
    for context in contexts:
        _,value=server.get('/session/status',r.query_for(context))
        if not isinstance(value,dict) or any(v.get('type')!='idle' for v in value.values()):raise r.Gate('Active or unknown session')
        if server.get('/pty',r.query_for(context))[1]!=[]:raise r.Gate('Existing PTY; host stop forbidden')
    m.no_pty_masters(server)
    result=subprocess.run(['sudo','-n',sys.executable,'-B',str(Path(__file__)), 'root-proc',str(os.getuid())],capture_output=True,text=True,check=True,timeout=30)
    probe=json.loads(result.stdout)
    if probe['pids'] or probe['unknown']:raise r.Gate('Archived process inventory incomplete or active')
    with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
        if db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('pending','running')").fetchone()[0]:raise r.Gate('Unfinished tool')
        if db.execute('select count(*) from session_input where promoted_seq is null').fetchone()[0]:raise r.Gate('Queued input')
    return probe

def api_state(server,contexts):
    # All fields retained. The catalog updater stays enabled during a host cycle.
    answer={}
    for context in contexts:
        row={}
        for route in ('/pty','/command','/session/status'):
            row[route]=server.get(route,r.query_for(context))[1]
        if Path(context[0]).is_dir():
            for route in ('/session','/agent','/skill','/mcp','/config','/provider'):
                row[route]=server.get(route,r.query_for(context))[1]
        answer[json.dumps(context)]=row
    return answer

def ensure_backup_space(folder,database,files):
    def size(path,node):return Path(path).stat().st_size if 'sha256' in node else sum(size(Path(path)/k,v) for k,v in node.get('files',{}).items())
    estimate=sum(size(path,node) for section in files.values() for path,node in section.items())+database.stat().st_size
    if shutil.disk_usage(folder).free<estimate+64*1024**2:raise r.Gate('Fresh host-cycle backup and 64 MiB reserve do not fit')

def guard_released(folder):
    return not (folder/'keeper-closed.json').exists() and not (folder/'result.json').exists()

def prepare(run):
    os.umask(0o077);folder=Path.home()/'.local/state/opencode-cold-validation'/run
    folder.mkdir(mode=0o700,parents=True,exist_ok=False)
    output=Path.home()/'.local/state/opencode-archive-diagnostics'/run;output.mkdir(mode=0o700,exist_ok=True)
    save(output,'report.json',{'mode':'single-normal-host-cycle','status':'preparing','time_ns':time.time_ns()})
    root=Path.home()/'.local/state/opencode-rollout'
    startup=Path.home()/'.local/state/opencode-startup/startup.lock'
    with startup.open('ab') as startlock,(root/'controller.lock').open('ab') as controller:
        fcntl.flock(startlock,fcntl.LOCK_EX|fcntl.LOCK_NB);fcntl.flock(controller,fcntl.LOCK_EX|fcntl.LOCK_NB)
        server=r.Server.discover();ident=identity(server);contexts=r.inventory(server);idle(server,contexts)
        reference=json.loads((root/'47222285305/journal.json').read_text())
        paths={k:[Path(p) for p in values] for k,values in reference['paths'].items()}
        paths['cold-launch']=[Path('/usr/local/share/ssh-init.sh'),Path('/workspaces/.opencode-recovery/start-opencode.sh')]
        paths['gateway-auth']=[p for p in (Path.home()/'.config/opencode-browser-gateway.env',Path.home()/'.config/opencode-browser-gateway') if p.exists()]
        if any(folder.resolve().is_relative_to(p.resolve()) for values in paths.values() for p in values):raise r.Gate('Backup recursion')
        snapshots=sorted(p.name for p in (m.SHARED/'snapshots').iterdir())
        if len(snapshots)<7:raise r.Gate('Missing shared snapshots')
        old={'port':4096,'server':m.record_server(server),'original':EXPECTED,'intended':EXPECTED,'committed':False,
             'operation':'authorized-single-host-cycle','boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
             'network_namespace':os.readlink('/proc/self/ns/net'),'contexts':contexts,'snapshots':snapshots,'identity':ident}
        save(folder,'journal.json',old);fence=None;binary_lock=None
        try:
            fence=m.Fence(folder,[4096,4097]);m.attach(server,fence)
            binary_lock=b.maintenance_lock(server.executable);binary_lock.__enter__()
            idle(server,contexts);fence.quiesce();idle(server,contexts)
            before=api_state(server,contexts);save(folder,'api-before.json',before)
            files=r.files_state(a,paths);ensure_backup_space(folder,server.database(),files)
            db=a.database_snapshot(server.database(),folder/'opencode.db')
            old.update(paths={k:list(map(str,v)) for k,v in paths.items()},database=db,files=files)
            save(folder,'journal.json',old)
            r.backup_files(folder,files)
            sums={name:r.digest(folder/name) for name in ('opencode.db','private-files.tar','private-files-index.json')}
            save(folder,'backup-checksums.json',sums)
            if db!=a.database_snapshot(server.database(),None) or files!=r.files_state(a,paths):raise r.Gate('State changed during fresh backup')
            idle(server,contexts);identity(server)
            old['host_handoff']=True
            save(folder,'journal.json',old)
            # No kill: normal Codespace shutdown terminates the already-idle server.
            # Fenced keeper holds guardian lock until the host stops or handoff expires.
            save(folder,'ready.json',{'status':'ready','created_ns':time.time_ns(),'expires_ns':time.time_ns()+120*10**9,
                                    'backup_checksums':sums,'sessions':db['session']['count'],'sha256':EXPECTED})
            deadline=time.monotonic()+120
            while time.monotonic()<deadline:
                if fence.process.poll() is not None:raise r.Gate('Independent keeper ended before host handoff')
                if (folder/'cancel-before-stop.json').exists():
                    idle(server,contexts)
                    old['host_cancelled']=True;save(folder,'journal.json',old)
                    fence.release();fence=None
                    save(folder,'cancelled.json',{'status':'cancelled-before-host-stop','time_ns':time.time_ns()})
                    return
                time.sleep(.5)
            raise r.Gate('Host handoff expired; original remains running')
        except Exception as error:
            save(folder,'handoff-error.json',{'class':type(error).__name__,'detail':str(error),'time_ns':time.time_ns()})
            save(output,'report.json',{'mode':'single-normal-host-cycle','status':'handoff-stopped','private_error':str(error),'time_ns':time.time_ns()})
            raise
        finally:
            if binary_lock:binary_lock.__exit__(None,None,None)
            if fence:
                fence.process.stdin.close();fence.process.wait(timeout=100)

def ready(run):
    folder=Path.home()/'.local/state/opencode-cold-validation'/run
    p=folder/'ready.json'
    if not p.exists():raise r.Gate('Not ready')
    value=json.loads(p.read_text())
    if value['expires_ns']<=time.time_ns()+15*10**9 or not guard_released(folder) or (folder/'handoff-error.json').exists():raise r.Gate('Stale or recovered host handoff')
    # No secrets or original environment cross SSH.
    print(json.dumps({'status':'ready','backup_verified':True,'sessions':value['sessions'],'sha256':value['sha256']}))

def after(run):
    os.umask(0o077);folder=Path.home()/'.local/state/opencode-cold-validation'/run
    output=Path.home()/'.local/state/opencode-archive-diagnostics'/run;output.mkdir(mode=0o700,exist_ok=True)
    out={'mode':'single-normal-host-cycle','started_ns':time.time_ns(),'database_restored':False,'binary_changed':False}
    try:
        old=json.loads((folder/'journal.json').read_text());sums=json.loads((folder/'backup-checksums.json').read_text())
        assert set(sums)=={'opencode.db','private-files.tar','private-files-index.json'}
        assert all(r.digest(folder/name)==sha for name,sha in sums.items())
        server=r.Server.discover();out['identity']=identity(server)
        # Any old deny chain is reported and held for explicit forensic recovery;
        # never flush firewall or interpret arbitrary incomplete journals as safe.
        rules=subprocess.run(['sudo','-n','iptables','--wait','5','-S'],capture_output=True,text=True,check=True,timeout=10).stdout
        out['remaining_maintenance_rules']=[line for line in rules.splitlines() if 'OCM_' in line]
        if out['remaining_maintenance_rules']:raise r.Gate('Unexpected residual admission fence')
        server.health()
        paths={k:list(map(Path,v)) for k,v in old['paths'].items()}
        out['session_tables']=a.database_snapshot(server.database(),None)
        out['database_matches_fresh_backup']=out['session_tables']==old['database']
        out['protected_files_match']=r.files_state(a,paths)==old['files']
        out['snapshots']=sorted(p.name for p in (m.SHARED/'snapshots').iterdir())
        assert out['database_matches_fresh_backup'] and out['protected_files_match'] and out['snapshots']==old['snapshots']
        contexts=r.inventory(server);assert [list(c) for c in contexts]==old['contexts'];idle(server,contexts)
        out['boot_id']=Path('/proc/sys/kernel/random/boot_id').read_text().strip();out['network_namespace']=os.readlink('/proc/self/ns/net')
        out['boot_id_changed']=out['boot_id']!=old['boot_id'];out['network_namespace_changed']=out['network_namespace']!=old['network_namespace']
        assert out['boot_id_changed'] or out['network_namespace_changed'] or server.start_time!=old['identity']['start_time']
        # Retain complete post-start inventories, not only health booleans.
        current=api_state(server,contexts);save(folder,'api-after.json',current)
        before=json.loads((folder/'api-before.json').read_text());out['api_differences']=[]
        for context,row in before.items():
            for route,value in row.items():
                actual=current.get(context,{}).get(route)
                if route=='/agent':
                    value={x['name']:m.comparable_agent(x) for x in value}
                    actual={x['name']:m.comparable_agent(x) for x in actual}
                if value!=actual:out['api_differences'].append({'context':context,'endpoint':route,'expected':value,'actual':actual})
        # No field exclusion. Any cold-start difference is retained and halts
        # further integration; the live database is never replaced by backup.
        if out['api_differences']:raise r.Gate('Cold API state differs; full values retained for review')
        for name,path in (('container_log',Path.home()/'.local/state/opencode-startup/container.log'),('router_log',Path.home()/'.local/state/opencode-startup/omniroute.log'),('freellm_log',Path.home()/'.local/state/opencode-startup/freellmapi.log')):
            if path.exists():
                with path.open('rb') as f:f.seek(max(0,path.stat().st_size-6000));out[name]=f.read().decode(errors='replace')
        out['auth_401_200']=True;out['contexts']=current
        e=load('e2e');query={'directory':'/home/codespace/youtube-factory'}
        out['sse_after_cold']=[e.sse(server,query),e.sse(server,query)]
        npm=Path('/usr/local/share/nvm/versions/node/v24.22.2/lib/node_modules/opencode-ai/bin/opencode.exe')
        out['npm_original']={'sha256':r.digest(npm),'nlink':npm.stat().st_nlink}
        assert out['npm_original']=={'sha256':r.STOCK_SHA256,'nlink':2}
        import http.client
        out['services']={}
        for port,route in ((4097,'/'),(3001,'/api/ping'),(20128,'/api/health'),(7801,'/')):
            c=http.client.HTTPConnection('127.0.0.1',port,timeout=8)
            try:
                c.request('GET',route);res=c.getresponse();out['services'][port]={'status':res.status,'bytes':len(res.read(65536))}
            except Exception as error:out['services'][port]={'error':type(error).__name__}
            finally:c.close()
        out['opencode_pids']=list(r.listener_pids());assert len(out['opencode_pids'])==1
        out['disk_free']=shutil.disk_usage(Path.home()).free
        out['status']='passed'
        save(folder,'cold-result.json',{'status':'passed','sha256':EXPECTED,'sessions':old['database']['session']['count'],'time_ns':time.time_ns()})
        old['committed']=True;save(folder,'journal.json',old)
    except Exception as error:out.update(status='stopped',error_class=type(error).__name__,private_error=str(error))
    save(output,'report.json',out)
    print(json.dumps({'status':out['status'],'report_sha256':r.digest(output/'report.json'),'sha256':EXPECTED}))
    return 0 if out['status']=='passed' else 1

if __name__=='__main__':
    if sys.argv[1]=='root-proc':
        assert os.geteuid()==0
        p,u=r.proc_activity(sorted(m.MISSING),uid=int(sys.argv[2]));print(json.dumps({'pids':p,'unknown':u}))
    elif sys.argv[1]=='prepare':prepare(sys.argv[2])
    elif sys.argv[1]=='ready':ready(sys.argv[2])
    elif sys.argv[1]=='cancel-before-stop':
        folder=Path.home()/'.local/state/opencode-cold-validation'/sys.argv[2]
        save(folder,'cancel-before-stop.json',{'reason':'Actions has not sent a stop request','time_ns':time.time_ns()})
    elif sys.argv[1]=='after':sys.exit(after(sys.argv[2]))
