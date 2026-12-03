"""Read-only checkpoint after the managed-transition backup-overlap gate."""
import importlib.util,json,os,sys,stat
from pathlib import Path
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
t=mod('opencode-managed-transition');m=t.m;r=m.r
def main(run):
 os.umask(0o077);server=r.Server.discover();server.health();contexts=r.inventory(server);projects,skills=m.project_state(server,contexts)
 home=Path(server.env['HOME']);guardian=home/'.local/bin/opencode-guardian.sh';paths=t.fields(server,contexts,skills,guardian,False)
 folder=home/'.local/state/opencode-rollout/47101179110'
 overlap=[{'scope':scope,'path':str(p),'resolved':str(p.resolve())} for scope,entries in paths.items() for p in entries if folder.resolve().is_relative_to(p.resolve())]
 import sqlite3
 with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
  count=db.execute('select count(*) from session').fetchone()[0];unfinished=db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('running','pending')").fetchone()[0]
  repaired=db.execute("select count(*) from part where json_extract(data,'$.state.metadata.orphan_recovery.schema')=2 and json_extract(data,'$.state.metadata.orphan_recovery.evidence.forensic_report_sha256')='64e32705b037862a8dc89689f3b37ba5d579521d5c425f43468382a81d67adfa' and json_extract(data,'$.state.status')='error'").fetchone()[0]
  integrity=db.execute('pragma quick_check').fetchall()
 info=server.executable.stat()
 out={'server':{'pid':server.pid,'sha256':r.digest(server.executable),'path':str(server.executable),'nlink':info.st_nlink,'mode':oct(stat.S_IMODE(info.st_mode))},
      'managed_exists':(home/'.local/share/opencode-managed/opencode').exists(),'guardian_sha256':r.digest(guardian),
      'sessions':count,'unfinished_tools':unfinished,'schema2_records':repaired,'integrity':integrity,'overlap':overlap,
      'transaction_files':sorted(p.name for p in folder.iterdir()),'repair_result':json.loads((folder.parent/'47100603575/repair-result.json').read_text()),
      'matching_skills':[{'name':name,'location':v.get('location')} for pr in projects.values() for name,v in pr.get('/skill',{}).items() if v.get('location') and any(Path(v['location']).parent.resolve()==Path(x['resolved']) for x in overlap)]}
 root=home/'.local/state/opencode-archive-diagnostics'/run;root.mkdir(mode=0o700)
 from importlib.machinery import SourceFileLoader
 transport=SourceFileLoader('transport',str(Path(__file__).with_name('opencode-orphan-transport.py'))).load_module()
 transport.private_save(root/'report.json',out)
 print(json.dumps({'status':'read-only-overlap-evidence','sessions':count,'unfinished_tools':unfinished,'schema2_records':repaired,'source_nlink':info.st_nlink,'managed_exists':out['managed_exists'],'overlap_count':len(overlap),'report_sha256':r.digest(root/'report.json')}))
if __name__=='__main__':main(sys.argv[1])
