"""Lossless archival of two proven duplicate historic OpenCode package copies.
No factory paths, models, SQLite, rollback journals or live binaries are changed.
Keep one byte-identical raw copy of each old binary and all latest rollout files.
"""
import os,sys,stat,shutil,hashlib,fcntl,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import file_pack as p

HOME=Path('/home/codespace')
STATE=HOME/'.local/state'
LIVE=HOME/'.local/share/opencode-managed/opencode'
CURRENT='f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf'
ORIGINAL='aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173'
PATCHED='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
RUNS={'47161220197','47222285305','47406879305'}
STATUSES={'passed','rolled-back','blocked-or-rolled-back'}

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def candidates():
    result=[]
    for name in ('opencode-rollout','opencode-bootstrap-inputs'):
        for run in sorted(RUNS):
            base=STATE/name/run
            status=STATE/'opencode-rollout'/run/'result.json'
            if not base.is_dir() or base.resolve()!=base or not status.is_file() or status.resolve()!=status: continue
            if status.stat().st_size>2*1048576 or json.loads(status.read_text()).get('status') not in STATUSES: continue
            for d,dirs,files in os.walk(base,followlinks=False):
                dirs[:]=[x for x in dirs if x not in ('workspace','workspaces','skills','memory','assets','projects','sessions') and not (Path(d)/x).is_symlink()]
                for n in files:
                    path=Path(d)/n
                    s=path.lstat()
                    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size<32*1048576 or path.resolve()!=path or os.listxattr(path,follow_symlinks=False): continue
                    with path.open('rb') as f:
                        if f.read(4)!=b'\x7fELF': continue
                        f.seek(0); h=hashlib.file_digest(f,'sha256').hexdigest()
                    if h in (ORIGINAL,PATCHED): result.append((run,path,h))
    return result

def choose(items):
    """Explicit older copy only; latest rollback and at least one raw peer retained."""
    chosen=[]
    for h,old,new in ((ORIGINAL,'47161220197','47222285305'),(PATCHED,'47222285305','47406879305')):
        a=[x for x in items if x[0]==old and x[2]==h]
        b=[x for x in items if x[0]==new and x[2]==h]
        if len(a)==1 and len(b)==1 and a[0][1]!=b[0][1]: chosen.append((a[0][1],b[0][1],h))
    return chosen

def main():
    assert os.geteuid()==0
    os.umask(0o077)
    assert LIVE.resolve()==LIVE and digest(LIVE)==CURRENT
    uid=HOME.stat().st_uid
    locks=[]
    for rel in ('opencode-startup/startup.lock','opencode-rollout/controller.lock','opencode-guardian.lock'):
        path=STATE/rel; s=path.lstat()
        assert stat.S_ISREG(s.st_mode) and path.resolve()==path and s.st_uid==uid and s.st_nlink==1 and stat.S_IMODE(s.st_mode)==0o600
        fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW);fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);locks.append(fd)
    store=STATE/'opencode-old-package-archives'
    store.mkdir(mode=0o700,exist_ok=True)
    s=store.lstat();assert store.resolve()==store and stat.S_ISDIR(s.st_mode) and s.st_uid==0 and s.st_mode&0o077==0
    # Block if an earlier operation left an unreviewed transaction.
    for journal in store.glob('*/journal.json'):
        assert json.loads(journal.read_text()).get('state')=='archived'
    before=shutil.disk_usage(HOME).free
    print('before_free_MiB:',before//1048576,flush=True)
    items=candidates()
    targets=choose(items)
    print('eligible_duplicate_pairs:',len(targets),flush=True)
    count=0
    for source,peer,h in targets:
        if shutil.disk_usage(HOME).free<165*1048576:
            print('BLOCKED: insufficient staging reserve',flush=True);break
        assert digest(LIVE)==CURRENT and digest(source)==h and digest(peer)==h
        assert source.stat().st_ino!=peer.stat().st_ino or source.stat().st_dev!=peer.stat().st_dev
        p.arena.check_mounts(source.parent)
        p.arena.check_processes(source.parent)
        ident=hashlib.sha256(str(source).encode()).hexdigest()[:20]
        folder=store/ident
        assert not folder.exists()
        original=p.record(source)
        try:
            result=p.supervise(source,folder,timeout=180,lock_fds=locks)
        except BaseException:
            # A failed archive may leave its own partial output. Only remove that
            # new output if recovery proved the original complete and unchanged.
            j=folder/'journal.json';archive=folder/'archive.tar.gz'
            if j.is_file():
                d=json.loads(j.read_text())
                if d.get('state')=='recovered_source_retained' and source.exists() and p.record(source)==original and archive.is_file() and not archive.is_symlink():
                    archive.unlink()
            raise
        assert result['state']=='archived' and not source.exists()
        p.verify(folder/'archive.tar.gz',source.name,({'':original},[]))
        assert digest(peer)==h and digest(LIVE)==CURRENT
        p.save(folder/'restore.json',{'source':str(source),'retained_raw_peer':str(peer),'original_sha256':h,'archive_sha256':result['archive_sha256'],'record':original,'restore_policy':'Require original path absent; verify complete archive; extract exact single file with owner/mode/mtime; never overwrite. Keep current live package unchanged.'})
        count+=1
        print('ARCHIVED old_run:',next(x for x in source.parts if x in RUNS),'sha:',h[:12],'archive_sha:',result['archive_sha256'],'free_MiB:',shutil.disk_usage(HOME).free//1048576,flush=True)
    print('archived_count:',count,'after_free_MiB:',shutil.disk_usage(HOME).free//1048576,flush=True)
    print('Current package and raw rollback peers retained; no factory, Kimi, Arena, models, live DB or service changes',flush=True)
    if count==0: raise SystemExit('No eligible duplicate archived')
if __name__=='__main__':
    try: main()
    except Exception as e:
        print('BLOCKED:',type(e).__name__,flush=True)
        raise SystemExit(1)
