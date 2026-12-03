"""Read-only preservation proof after a refused managed transition."""
import importlib.util,json,os,sys
from pathlib import Path
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
r=mod('opencode-codespace-rollout');a=mod('opencode-state-audit');transport=mod('opencode-orphan-transport')
def main(run):
 os.umask(0o077);server=r.Server.discover();server.health();home=Path(server.env['HOME']);folder=r.state_root()/'47105817490'
 j=json.loads((folder/'journal.json').read_text());paths={k:[Path(p) for p in v] for k,v in j['paths'].items()}
 managed=home/'.local/share/opencode-managed/opencode';source=Path(j['server']['executable'])
 _,skills=server.get('/skill',{'directory':str(server.cwd)})
 value={'status':'post-rollback-read-only','server':{'pid':server.pid,'path':str(server.executable),'sha256':r.digest(server.executable)},
        'source':{'sha256':r.digest(source),'nlink':source.stat().st_nlink},'managed':{'exists':managed.exists(),'sha256':r.digest(managed) if managed.exists() else None,'nlink':managed.stat().st_nlink if managed.exists() else None,'active':server.executable==managed},
        'session_database_matches_pre_migration_backup':a.database_snapshot(server.database(),None)==j['database'],
        'protected_files_match_pre_migration_backup':r.files_state(a,paths)==j['files'],
        'session_count':a.database_snapshot(server.database(),None)['session']['count'],
        'guardian_sha256':r.digest(home/'.local/bin/opencode-guardian.sh'),'skills_available':len(skills),'builtin_available':any(v['name']=='customize-opencode' for v in skills),
        'committed':j['committed'],'recovery':json.loads((folder/'recovery.json').read_text()) if (folder/'recovery.json').exists() else None,
        'result':json.loads((folder/'result.json').read_text()),'backup_checksums':json.loads((folder/'backup-checksums.json').read_text())}
 root=home/'.local/state/opencode-archive-diagnostics'/run;root.mkdir(mode=0o700);transport.private_save(root/'report.json',value)
 print(json.dumps({k:v for k,v in value.items() if k not in ('recovery','result','backup_checksums')}))
if __name__=='__main__':main(sys.argv[1])
