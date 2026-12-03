#!/usr/bin/env python3
"""Read-only work/lifecycle metadata; private report, never prompts or tool arguments."""
import hashlib, importlib.util, json, os, re, sqlite3, stat, sys, time
from pathlib import Path

def module(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);sys.modules[name]=value;spec.loader.exec_module(value);return value

r=module('opencode-codespace-rollout')

def meta(path):
    s=path.lstat()
    value={'path':str(path),'uid':s.st_uid,'mode':oct(stat.S_IMODE(s.st_mode)),
           'device':s.st_dev,'inode':s.st_ino,'nlink':s.st_nlink,'size':s.st_size}
    if stat.S_ISREG(s.st_mode):value['sha256']=r.digest(path)
    return value

def collect():
    server=r.Server.discover();server.health();contexts=r.inventory(server)
    result={'captured_at':time.time(),'server':meta(server.executable),'server_pid':server.pid,
            'server_start':server.start_time,'contexts':[]}
    for context in contexts:
        code,states=server.get('/session/status',r.query_for(context))
        result['contexts'].append({'directory':context[0],'status_http':code,'states':states})
    with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        db.execute('BEGIN')
        result['sqlite_quick_check']=[row[0] for row in db.execute('PRAGMA quick_check')]
        result['sessions']=db.execute('SELECT count(*) FROM session').fetchone()[0]
        result['queued_inputs']=db.execute('SELECT count(*) FROM session_input WHERE promoted_seq IS NULL').fetchone()[0]
        # Deliberately omit tool input/output, session titles, prompts, messages and auth.
        result['unfinished_tools']=[dict(row) for row in db.execute('''
          SELECT p.id,p.session_id,p.message_id,p.time_created,p.time_updated,
                 json_extract(p.data,'$.tool') AS tool,
                 json_extract(p.data,'$.state.status') AS status,
                 json_extract(p.data,'$.state.time.start') AS tool_started,
                 s.directory,s.time_updated AS session_updated,
                 json_extract(m.data,'$.time.completed') AS message_completed,
                 json_extract(m.data,'$.finish') AS message_finish,
                 json_extract(m.data,'$.error.name') AS message_error_class
          FROM part p JOIN session s ON s.id=p.session_id
          LEFT JOIN message m ON m.id=p.message_id
          WHERE json_extract(p.data,'$.type')='tool'
            AND json_extract(p.data,'$.state.status') IN ('pending','running')
          ORDER BY p.time_created,p.id''')]
    result['processes']=[]
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid!=os.getuid():continue
            argv=[os.fsdecode(a) for a in (p/'cmdline').read_bytes().split(b'\0') if a]
            exe=os.readlink(p/'exe')
            if not argv:continue
            result['processes'].append({'pid':int(p.name),'executable':exe,
                  'cwd':os.readlink(p/'cwd'),'start':r.pid_start(int(p.name)),
                  'gateway':any(Path(a).name=='opencode-browser-gateway.js' for a in argv),
                  'opencode_server':any(a in ('serve','web') for a in argv) and 'opencode' in Path(exe).name})
        except (FileNotFoundError,ProcessLookupError):continue
        except PermissionError:result.setdefault('unreadable_processes',[]).append(int(p.name))
    home=Path(server.env['HOME']);state=home/'.local/state'
    locks=[state/'opencode-guardian.lock',state/'opencode-startup/startup.lock',
           state/'opencode-rollout/controller.lock',home/'.local/share/opencode-managed/.opencode.maintenance.lock']
    locks.extend(state.glob('**/engine.lock'));locks.extend(state.glob('**/maintenance.lock'))
    raw_locks=Path('/proc/locks').read_text().splitlines()
    result['locks']=[]
    for path in sorted(set(locks)):
        if not path.exists():continue
        entry=meta(path);info=path.stat();identity=f'{os.major(info.st_dev):02x}:{os.minor(info.st_dev):02x}:{info.st_ino}'
        entry['kernel_locks']=[line for line in raw_locks if identity in line.split()]
        result['locks'].append(entry)
    root=state/'opencode-rollout';result['transactions']=[]
    for directory in sorted(root.glob('[0-9]*')):
        entry={'run':directory.name,'files':sorted(p.name for p in directory.iterdir())}
        for name in ('journal','result','recovery'):
            p=directory/(name+'.json')
            if not p.exists():continue
            obj=json.loads(p.read_text())
            if name=='journal':
                entry[name]={k:obj[k] for k in ('committed','original','intended','candidate_pid','candidate_start','guardian_before','guardian_after') if k in obj}
                prior=obj.get('server',{})
                entry[name]['original_pid']=prior.get('pid')
                entry[name]['original_start']=prior.get('start_time')
            else:entry[name]=obj
        result['transactions'].append(entry)
    result['gateway_files']=[]
    for directory in home.glob('.local/share/opencode-browser-gateway.*'):
        for tail in ('scripts/start-browser-gateway.py','scripts/opencode-browser-gateway.js','scripts/gateway.env','scripts/gateway.log'):
            p=directory/tail
            if p.is_file():result['gateway_files'].append(meta(p))
    for p in (home/'.config/opencode-browser-gateway.env',home/'.config/opencode-browser-gateway/public_until'):
        if p.is_file():result['gateway_files'].append(meta(p))
    result['managed_exists']=(home/'.local/share/opencode-managed/opencode').exists()
    result['shared_snapshots']=len(list(Path('/workspaces/.arena-shared-memory/snapshots').iterdir()))
    return result

if __name__=='__main__':
    os.umask(0o077)
    run=sys.argv[1]
    if not re.fullmatch('[0-9]{1,20}',run):raise SystemExit('Invalid diagnostic ID')
    out=collect();root=Path.home()/'.local/state/opencode-archive-diagnostics'/run;root.mkdir(mode=0o700)
    payload=json.dumps(out,sort_keys=True).encode()
    with (root/'report.json').open('xb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
    print(json.dumps({'status':'read-only-metadata-collected','sessions':out['sessions'],
          'unfinished_tools':len(out['unfinished_tools']),'queued_inputs':out['queued_inputs'],
          'managed_exists':out['managed_exists'],'snapshots':out['shared_snapshots'],
          'sha256':hashlib.sha256(payload).hexdigest()}))
