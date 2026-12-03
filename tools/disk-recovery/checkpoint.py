import os,sys,json,hashlib,stat,shutil
from pathlib import Path
h=Path('/home/codespace');uid=h.stat().st_uid;gid=h.stat().st_gid;run=sys.argv[1];assert run.isdigit();os.umask(0o077)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
report={'mode':'read-only-archive-checkpoint','archives':[],'remaining_diagnostic_files':[],'free_bytes':shutil.disk_usage(h).free}
state=h/'.local/state/opencode-file-archives'
for journal in sorted(state.glob('*/journal.json')):
 d=json.loads(journal.read_text());arc=journal.parent/'archive.tar.gz'
 report['archives'].append({'state':d['state'],'source':d['source'],'source_exists':Path(d['source']).exists(),'source_bytes':d['record']['size'],'archive_bytes':arc.stat().st_size if arc.exists() else None,'archive_sha256_matches':sha(arc)==d.get('archive_sha256') if arc.exists() else False,'archive_sha256':d.get('archive_sha256')})
reference=h/'.local/state/opencode-archive-diagnostics/47184318953'
audit=json.loads((reference/'report.json').read_text())
for entry in audit['sources']:
 root=Path(entry['path']);manifest=reference/(root.name+'.manifest.json');assert sha(manifest)==entry['manifest_sha256']
 records,links=json.loads(manifest.read_text())
 for rel,node in records.items():
  path=root/rel
  if node.get('kind')!='f' or node.get('size',0)<1024*1024 or not path.exists():continue
  s=path.lstat();row={'path':str(path),'bytes':s.st_size,'expected_sha256':node['sha256'],'nlink':s.st_nlink}
  if stat.S_ISREG(s.st_mode) and path.resolve()==path:
   row['matches_audited_bytes']=sha(path)==node['sha256']
   with path.open('rb') as f:row['sqlite_header']=f.read(16)==b'SQLite format 3\0'
  report['remaining_diagnostic_files'].append(row)
output=h/'.local/state/opencode-archive-diagnostics'/run;output.mkdir(mode=0o700);os.chown(output,uid,gid)
p=output/'report.json';p.write_text(json.dumps(report));p.chmod(0o600);os.chown(p,uid,gid)
print(json.dumps({'status':'checkpoint-saved','archives':len(report['archives']),'free_bytes':report['free_bytes']}))
