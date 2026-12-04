#!/usr/bin/env python3
"""Prepare schema 2 privately; no production PATCH entrypoint."""
import importlib.util,json,os,sys
from pathlib import Path
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
r=mod('opencode-codespace-rollout');p=mod('opencode-orphan-plan');t=mod('opencode-orphan-transport')
OLD='19f2b5f5c5cd253cdac509456f5f3595d5d14ffd869f77045fec3b9567a6faf9'
def main(run):
 os.umask(0o077)
 if not run.isdigit():raise ValueError('Invalid review ID')
 home=Path.home();oldpath=home/'.local/state/opencode-archive-diagnostics/47088314552/recovery-plan.json'
 if r.digest(oldpath)!=OLD:raise ValueError('Original plan changed')
 old=json.loads(oldpath.read_text());server=r.Server.discover();server.health()
 import sqlite3
 before=applied=unknown=0
 with sqlite3.connect(server.database().as_uri()+'?mode=ro',uri=True) as db:
  db.row_factory=sqlite3.Row;db.execute('BEGIN')
  for x in old:
   row=db.execute('select * from part where id=?',(x['id'],)).fetchone();value=p.sha(p.wire(dict(row))) if row else None
   before+=value==x['before_sha256'];applied+=value==x['after_sha256'];unknown+=value not in (x['before_sha256'],x['after_sha256'])
  sessions=db.execute('select count(*) from session').fetchone()[0]
 if before!=7 or applied or unknown:raise ValueError('Live rows changed or schema 1 already applied; require a separate corrective review')
 new=[p.entry(x['before'],x['after']['state']['metadata']['orphan_recovery']['evidence'],x['after']['state']['time']['end']) for x in old]
 p.validate(new)
 if any(x['before_sha256']!=y['before_sha256'] or x['before']!=y['before'] for x,y in zip(old,new)):raise ValueError('Original identities/states changed')
 root=oldpath.parent.parent/run;root.mkdir(mode=0o700)
 t.private_save(root/'recovery-plan-v2.json',new)
 summary={'status':'schema-2-prepared-production-unchanged','live_before_images':before,'live_schema1_applied':applied,'live_unknown':unknown,'sessions':sessions,
          'schema1_sha256':OLD,'schema2_sha256':r.digest(root/'recovery-plan-v2.json'),'schema':2,
          'affected_projection_records':sum(isinstance(x['before']['state'].get('metadata',{}).get('output'),str) for x in new),
          'partial_outputs_preserved':all(x['after']['state']['metadata']['orphan_recovery']['partial_output']==x['before']['state'].get('metadata',{}).get('output') for x in new),
          'arena_source':'9ed1eaf79e47830c25065c9edb6cb96cd278e867','plan_path':str(root/'recovery-plan-v2.json')}
 t.private_save(root/'report.json',summary);print(json.dumps(summary))
if __name__=='__main__':main(sys.argv[1])
