#!/usr/bin/env python3
"""Offline structural graph of safe tracked source, with secret-pattern exclusion."""
import argparse,hashlib,json,os,re,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
ALLOWED={'.py','.js','.cjs','.mjs','.ts','.tsx','.jsx'}
SENSITIVE=re.compile(rb'(?:sk-[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:api[_-]?key|token|password)\s*[=:]\s*["\'][A-Za-z0-9_\-]{24,})',re.I)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--graphify',required=True);p.add_argument('--output',required=True);p.add_argument('--metadata',required=True);a=p.parse_args()
 out=Path(a.output).absolute();meta=Path(a.metadata).absolute()
 if out.exists() or out.is_symlink() or meta.exists() or meta.is_symlink():p.error('outputs already exist')
 tracked=subprocess.check_output(['git','-C',str(ROOT),'ls-files','-z']).decode().split('\0')
 new=[str(x.relative_to(ROOT)) for x in (ROOT/'updates/v9_4_integration').rglob('*') if x.is_file()]
 files=sorted(set(tracked+new));hashes={};skipped=[]
 with tempfile.TemporaryDirectory(prefix='v94-graph-') as td:
  target=Path(td)
  for rel in files:
   if not rel:continue
   path=Path(rel)
   if path.suffix not in ALLOWED or any(s in path.parts for s in ('node_modules','__pycache__','backups','.git')):continue
   src=ROOT/path
   if src.is_symlink() or not src.is_file():skipped.append(rel);continue
   data=src.read_bytes()
   if len(data)>1_000_000 or SENSITIVE.search(data):skipped.append(rel);continue
   dst=target/path;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(data);hashes[rel]=hashlib.sha256(data).hexdigest()
  run=subprocess.run(['unshare','-Urn',str(Path(a.graphify).resolve()),'update','.','--no-cluster'],cwd=td,env={'PATH':str(Path(a.graphify).resolve().parent)+':/usr/bin:/bin','HOME':td},capture_output=True,text=True,timeout=300)
  if run.returncode:raise SystemExit('BLOCKED: Graphify offline update failed')
  data=(target/'graphify-out/graph.json').read_bytes()
  if SENSITIVE.search(data):raise SystemExit('BLOCKED: graph contains secret-like content')
  graph=json.loads(data)
  with out.open('xb') as f:f.write(data)
  with meta.open('x',encoding='utf8') as f:json.dump({'schema':'v94-graph/1','scope':'tracked code + V9.4 code only; docs/media/dependencies excluded; heuristic secret filter is not a guarantee','file_sha256':hashes,'skipped':skipped,'nodes':len(graph['nodes']),'edges':len(graph.get('links',graph.get('edges',[]))),'graph_sha256':hashlib.sha256(data).hexdigest()},f,indent=2);f.write('\n')
  print(json.dumps({'status':'PARTIAL','files':len(hashes),'skipped':len(skipped),'nodes':len(graph['nodes'])}))
if __name__=='__main__':main()
