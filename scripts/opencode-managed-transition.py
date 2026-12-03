#!/usr/bin/env python3
"""Owner-approved, fenced transition to an identical, singly-linked managed ELF.

The original npm executable is read-only throughout. The approved installer and
its link-count protection are imported unchanged, not relaxed.
"""
import copy,fcntl,hashlib,importlib.util,json,os,re,shutil,stat,subprocess,sys,time
from pathlib import Path

def mod(name):
    spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'))
    value=importlib.util.module_from_spec(spec);sys.modules[name]=value;spec.loader.exec_module(value);return value

m=mod('opencode-bootstrap-approved');r=m.r;b=m.b;a=m.audit
GUARDIAN_SHA='0128e0101c7199d5828bea7b41b24685298624b86f78e9e84b4c8563f3c9058d'
STOCK=r.STOCK_SHA256
CANDIDATE=m.CANDIDATE

def save(path,value):m.save(path,value)

def atomic(path,data,expected=None):
    path=Path(path)
    if path.is_symlink():raise r.Gate('Refusing a symlink at managed transition path')
    if expected is not None and r.digest(path)!=expected:raise r.Gate('Transition file changed outside controller')
    temporary=path.with_name('.'+path.name+'.transition')
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush()
            if path.exists():
                info=path.stat();os.fchown(f.fileno(),info.st_uid,info.st_gid);os.fchmod(f.fileno(),stat.S_IMODE(info.st_mode))
            os.fsync(f.fileno())
        os.replace(temporary,path);b.sync_dir(path.parent)
    finally:temporary.unlink(missing_ok=True)

def guardian_content(before):
    needle='find_opencode() {\n'
    if before.count(needle)!=1 or 'managed-ELF-selection' in before:raise r.Gate('Unexpected existing guardian source')
    block='''  # managed-ELF-selection: never fall back to npm once the managed directory exists.
  if [ -d "$HOME/.local/share/opencode-managed" ]; then
    python3 - "$HOME/.local/share/opencode-managed" <<'MANAGEDPY'
import hashlib,json,os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]);binary=root/"opencode";policy=root/"policy.json"
for path in (root,binary,policy):
 info=path.lstat()
 if stat.S_ISLNK(info.st_mode) or info.st_uid!=os.getuid():raise SystemExit("Unsafe managed executable ownership")
 if path==root and (not stat.S_ISDIR(info.st_mode) or info.st_mode&0o077):raise SystemExit("Unsafe managed directory")
 if path!=root and (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o6022):raise SystemExit("Unsafe managed file")
if stat.S_IMODE(policy.stat().st_mode)!=0o600:raise SystemExit("Unsafe managed policy")
data=json.loads(policy.read_text());allowed=data.get("allowed_sha256")
pinned={"aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173","938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478"}
if not isinstance(allowed,list) or not allowed or not set(allowed)<=pinned:raise SystemExit("Unknown managed policy")
with binary.open("rb") as f:digest=hashlib.file_digest(f,"sha256").hexdigest()
if digest not in allowed:raise SystemExit("Managed executable hash differs from reviewed policy; no npm fallback")
print(binary)
MANAGEDPY
    return $?
  fi
'''
    before=before.replace(needle,needle+block)
    lock_needle='mkdir -p "$HOME/.local/state"\n'
    if before.count(lock_needle)!=1:raise r.Gate('Unexpected guardian lock initialization')
    lock_block='''# Lock order: startup (caller), controller, guardian; children inherit neither lock.
controller_root="$HOME/.local/state/opencode-rollout"
mkdir -p "$controller_root"
python3 - "$controller_root" <<'CONTROLLERLOCKPY'
import os,stat,sys
from pathlib import Path
p=Path(sys.argv[1]);s=p.lstat()
if p.is_symlink() or not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
 raise SystemExit("Unsafe controller lock directory")
p=p/"controller.lock"
if p.exists() or p.is_symlink():
 s=p.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or stat.S_IMODE(s.st_mode)!=0o600:
  raise SystemExit("Unsafe controller lock")
CONTROLLERLOCKPY
exec 7>>"$controller_root/controller.lock"
flock -n 7 || exit 0
'''
    before=before.replace(lock_needle,lock_needle+lock_block)
    launch='< /dev/null 9>&- &'
    if before.count(launch)!=1:raise r.Gate('Unexpected guardian child descriptors')
    before=before.replace(launch,'< /dev/null 7>&- 9>&- &')
    idle_needle='# Never stop a live server or interfere with another project.\n'
    if before.count(idle_needle)!=1:raise r.Gate('Unexpected guardian launch guard')
    # This check runs only before a launch. A healthy existing process is retained.
    # It neither restores databases nor interprets every missing result as failure.
    journal_gate='''python3 - "$controller_root" <<'TRANSACTIONCHECKPY'
import hashlib,json,os,stat,sys
from pathlib import Path
root=Path(sys.argv[1]);latest={}
def read(path):
 s=path.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or s.st_mode&0o077:
  raise SystemExit("Unsafe private transaction evidence")
 return json.loads(path.read_text())
for folder in root.iterdir():
 if not folder.name.isdigit() or not folder.is_dir():continue
 s=folder.lstat()
 if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o077:
  raise SystemExit("Unsafe transaction directory")
 p=folder/"journal.json"
 if not p.exists():continue
 j=read(p);result=read(folder/"result.json") if (folder/"result.json").exists() else {}
 closed=read(folder/"keeper-closed.json") if (folder/"keeper-closed.json").exists() else {}
 if j.get("committed") is True:expected=j["intended"]
 elif result.get("status")=="rolled-back" and result.get("sha256")==j["original"]:expected=j["original"]
 elif closed.get("status")=="rolled-back" and closed.get("sha256")==j["original"] and closed.get("authenticated_health") is True:
  expected=j["original"]
 else:raise SystemExit("Unresolved maintenance journal; preserve data and complete reviewed recovery first")
 target=Path(j["server"]["executable"])
 if str(target) not in latest or int(folder.name)>latest[str(target)][0]:latest[str(target)]=(int(folder.name),expected)
for name,(_,expected) in latest.items():
 p=Path(name);s=p.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o6022:
  raise SystemExit("Transaction executable ownership or permissions changed")
 with p.open("rb") as f:actual=hashlib.file_digest(f,"sha256").hexdigest()
 if actual!=expected:raise SystemExit("Actual executable conflicts with the latest confirmed transaction")
TRANSACTIONCHECKPY
'''
    return before.replace(idle_needle,idle_needle+journal_gate)

def source_identity(path):
    s=path.stat()
    return {'path':str(path),'device':s.st_dev,'inode':s.st_ino,'nlink':s.st_nlink,
            'uid':s.st_uid,'gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode),'sha256':r.digest(path)}

def recover(folder):
    journal=json.loads((folder/'journal.json').read_text())
    if not journal.get('committed') and journal.get('guardian'):
        guardian=Path(journal['guardian']);current=r.digest(guardian)
        if current==journal['guardian_after']:
            atomic(guardian,(folder/'guardian.original').read_bytes(),current)
        elif current!=journal['guardian_before']:
            raise r.Gate('Guardian changed outside transaction; recovery remains fenced')
    # This only restarts the original package; no write to the multiply-linked ELF.
    m.recover(folder)

def fields(server,contexts,skills,guardian,testing):
    memory=[str(Path(server.env['HOME'])/'.local/share/shared-memory-fixture')] if testing else [str(m.SHARED)]
    memory.extend(str(p) for d,_ in contexts if Path(d).is_dir() for p in
                  (Path(d)/'state',Path(d)/'memory',Path(d)/'AGENTS.md') if p.exists())
    paths=r.file_roots(server,contexts,skills,{'memory_paths':memory})
    cfg={server.base('CONFIG')}
    cfg.update(Path(d)/'.opencode' for d,_ in contexts if (Path(d)/'.opencode').is_dir())
    if server.env.get('OPENCODE_CONFIG_DIR'):cfg.add(Path(server.env['OPENCODE_CONFIG_DIR']))
    paths['complete-config']=sorted(cfg)
    paths['launch']=[guardian]
    paths['previous-patches']=[p for p in (server.base('DATA')/'patches',server.base('STATE')/'patches',
                              Path(server.env['HOME'])/'youtube-factory/patches') if p.exists()]
    return paths

def transition(folder,testing=False,fail=None):
    server=r.Server.discover();server.health()
    source=b.executable(server.executable);identity=source_identity(source)
    if identity['sha256']!=STOCK or identity['uid']!=os.getuid() or identity['mode']&0o6022:
        raise r.Gate('The read-only original is not the reviewed original executable')
    if 'security.capability' in os.listxattr(source):raise r.Gate('Unexpected original executable capabilities')
    home=Path(server.env['HOME']);guardian=home/'.local/bin/opencode-guardian.sh'
    if r.digest(guardian)!=GUARDIAN_SHA or guardian.is_symlink() or guardian.stat().st_uid!=os.getuid():
        raise r.Gate('Existing guardian no longer matches the repaired reviewed source')
    contexts=r.inventory(server);missing=m.archive_scope(server,contexts,testing)
    count=m.idle(server,contexts,missing,True)
    if not testing and (count<135 or len(list((m.SHARED/'snapshots').iterdir()))<7):
        raise r.Gate('Session or shared snapshot set incomplete')
    projects,skills=m.project_state(server,contexts)
    paths=fields(server,contexts,skills,guardian,testing)
    if any(folder.resolve().is_relative_to(p.resolve()) for section in paths.values() for p in section):
        raise r.Gate('A backup source includes the controller folder')
    after_guard=guardian_content(guardian.read_text()).encode()
    subprocess.run(['/bin/bash','-n'],input=after_guard,capture_output=True,check=True)
    managed=home/'.local/share/opencode-managed';target=managed/'opencode';policy=managed/'policy.json'
    if managed.exists() and (managed.is_symlink() or managed.stat().st_uid!=os.getuid() or managed.stat().st_mode&0o077):
        raise r.Gate('Unsafe pre-existing managed directory')
    if target.exists() and (r.digest(target)!=STOCK or target.stat().st_nlink!=1 or target.is_symlink()):
        raise r.Gate('A different managed executable already exists')
    journal={'port':r.PORT,'server':m.record_server(server),'original':STOCK,'intended':STOCK,'committed':False,
             'source_identity':identity,'guardian':str(guardian),'guardian_before':GUARDIAN_SHA,
             'guardian_after':hashlib.sha256(after_guard).hexdigest()}
    shutil.copyfile(guardian,folder/'guardian.original');save(folder/'journal.json',journal)
    fence=None
    try:
        fence=m.Fence(folder,[r.PORT,r.PORT+1]);server=m.attach(server,fence)
        for _ in range(2):m.idle(server,contexts,missing,True);time.sleep(1)
        fence.quiesce();m.idle(server,contexts,missing,True)
        projects,skills=m.project_state(server,contexts)
        baseline={'database':a.database_snapshot(server.database(),folder/'opencode.db'),'files':r.files_state(a,paths),'projects':projects}
        def size(path,node):return path.stat().st_size if 'sha256' in node else sum(size(path/n,c) for n,c in node['files'].items())
        estimate=sum(size(Path(p),node) for section in baseline['files'].values() for p,node in section.items())
        if shutil.disk_usage(folder).free<estimate*2+3*source.stat().st_size:raise r.Gate('Insufficient free space; no data pruned')
        journal.update(database=baseline['database'],paths={k:list(map(str,v)) for k,v in paths.items()},files=baseline['files'])
        save(folder/'journal.json',journal);r.backup_files(folder,baseline['files'])
        save(folder/'backup-checksums.json',{n:r.digest(folder/n) for n in ['opencode.db','private-files.tar','private-files-index.json']})
        managed.mkdir(mode=0o700,exist_ok=True)
        if not target.exists():
            with source.open('rb') as src,target.open('xb') as dst:
                shutil.copyfileobj(src,dst);dst.flush();os.fchmod(dst.fileno(),0o755);os.fsync(dst.fileno())
            b.sync_dir(managed)
        if r.digest(target)!=STOCK:raise r.Gate('Managed copy hash mismatch')
        b.check_target(target)
        if source_identity(source)!=identity:raise r.Gate('Original package metadata changed')
        atomic(policy,json.dumps({'allowed_sha256':[STOCK,CANDIDATE],'package_run':'46990012307'}).encode(),r.digest(policy) if policy.exists() else None)
        atomic(guardian,after_guard,GUARDIAN_SHA)
        if fail=='after-guardian':raise r.Gate('Injected guardian transition failure')
        # All intended files must be unchanged except the explicit guardian selection.
        expected=copy.deepcopy(baseline['files']);expected['launch'][str(guardian)]['sha256']=journal['guardian_after']
        m.idle(server,contexts,missing,True)
        if a.database_snapshot(server.database(),None)!=baseline['database'] or r.files_state(a,paths)!=expected:
            raise r.Gate('Work changed before shutdown; migration cancelled')
        m.graceful_stop(server)
        if fail=='after-stop':raise r.Gate('Injected stopped transition failure')
        launch=m.stored_server(m.record_server(server));launch.executable=target;launch.argv=[str(target),*server.argv[1:]]
        current=m.healthy_start(launch,folder,fence,journal)
        if fail=='keeper-eof':os._exit(77)
        if fail=='after-start':raise r.Gate('Injected managed restart validation failure')
        m.idle(current,contexts,missing,True)
        actual,_=m.project_state(current,contexts)
        if actual!=projects or a.database_snapshot(current.database(),None)!=baseline['database'] or r.files_state(a,paths)!=expected:
            raise r.Gate('Managed copy does not preserve the complete session and tool state')
        if current.executable!=target or r.digest(current.executable)!=STOCK or source_identity(source)!=identity:
            raise r.Gate('Executable selection or original hard links changed')
        b.check_target(target)
        journal['committed']=True;save(folder/'journal.json',journal)
        fence.release();fence=None
        return {'status':'passed','sessions':count,'managed':str(target),'sha256':STOCK,'original_links':identity['nlink'],'guardian_sha256':journal['guardian_after']}
    except Exception:
        recover(folder)
        if fence:
            until=time.monotonic()+35
            while True:
                try:m.attach(r.Server.discover(),fence).health();break
                except (OSError,r.Gate):
                    if time.monotonic()>until:raise
                    time.sleep(.25)
            fence.release();fence=None
        raise
    finally:
        if fence:fence.process.stdin.close();fence.process.wait(timeout=100)

def main():
    os.umask(0o077)
    if sys.argv[1]=='recover':recover(Path(sys.argv[2]));return
    request=json.loads(Path(sys.argv[2]).read_text())
    if request.get('approval')!='I-APPROVE-OPENCODE-MANAGED-TRANSITION-46990012307':raise r.Gate('Owner transition authorization required')
    run=request['run_id']
    if not re.fullmatch('[0-9]{1,20}',run):raise r.Gate('Invalid operation ID')
    root=r.state_root();root.mkdir(mode=0o700,exist_ok=True)
    if root.is_symlink() or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:raise r.Gate('Unsafe transaction root')
    folder=root/run;folder.mkdir(mode=0o700)
    fd=os.open(root/'controller.lock',os.O_WRONLY|os.O_CREAT|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:result=transition(folder)
        except Exception as e:result={'status':'blocked-or-rolled-back','detail':str(e) if isinstance(e,r.Gate) else type(e).__name__}
        save(folder/'result.json',result)

if __name__=='__main__':main()
