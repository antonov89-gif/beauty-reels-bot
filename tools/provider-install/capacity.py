"""Bounded read-only capacity audit. Never cleans caches, archives or files."""
import hashlib,json,os,shutil,stat,subprocess,sys,time
from pathlib import Path
assert os.geteuid()==0
h=Path('/home/codespace');uid=h.stat().st_uid;gid=h.stat().st_gid;run=sys.argv[1];assert run.isdigit();os.umask(0o077)
folder=h/'.local/state/opencode-archive-diagnostics'/run;folder.mkdir(mode=0o700);os.chown(folder,uid,gid)
target=h/'.local/share/opencode-managed/opencode'
out={'mode':'read-only-install-capacity','changes_performed':False,'free_bytes':shutil.disk_usage(h).free,'managed_bytes':target.stat().st_size,
     'filesystem':subprocess.check_output(['stat','-f','-c','%T',str(h)],text=True).strip(),'usage':{},'large_files':[]}
out['minimum_binary_gate_bytes']=3*out['managed_bytes']
scopes=[Path('/var/tmp'),Path('/tmp'),h/'.npm/_cacache',h/'.cache',Path('/var/cache/apt/archives'),
        h/'.local/state/opencode-bootstrap-inputs',h/'.local/state/opencode-rollout',h/'.local/state/opencode-cold-validation']
for root in scopes:
 if not root.is_dir():continue
 try:
  cp=subprocess.run(['du','-x','-B1','--max-depth=2',str(root)],capture_output=True,text=True,timeout=45)
  rows=[]
  for line in cp.stdout.splitlines():
   size,name=line.split('\t',1)
   if int(size)>=8*1024**2:rows.append({'path':name,'allocated':int(size)})
  out['usage'][str(root)]={'exit_code':cp.returncode,'largest':sorted(rows,key=lambda x:x['allocated'],reverse=True)[:18]}
 except subprocess.TimeoutExpired:out['usage'][str(root)]={'bounded_scan_timeout':True}
 # Only metadata, bounded depth and item count; no project/media content read.
 visited=0
 for parent,dirs,files in os.walk(root):
  relative=Path(parent).relative_to(root)
  if len(relative.parts)>=3:dirs[:]=[]
  for name in files:
   visited+=1
   if visited>50000:dirs[:]=[];break
   p=Path(parent)/name
   try:
    s=p.lstat()
    if stat.S_ISREG(s.st_mode) and s.st_size>=32*1024**2:
     out['large_files'].append({'path':str(p),'size':s.st_size,'allocated':s.st_blocks*512,'nlink':s.st_nlink,'uid':s.st_uid,'mtime_ns':s.st_mtime_ns})
   except OSError:pass
  if visited>50000:break
receipt=h/'.local/state/opencode-archive-diagnostics/47220976429/report.json'
if receipt.exists():
 v=json.loads(receipt.read_text());out['previous_archival']={k:v.get(k) for k in ('status','free_before','free_after','archives')}
out['time_ns']=time.time_ns();p=folder/'report.json';p.write_text(json.dumps(out));p.chmod(0o600);os.chown(p,uid,gid)
print(json.dumps({'status':'read-only-capacity-recorded','free_bytes':out['free_bytes'],'minimum_binary_gate_bytes':out['minimum_binary_gate_bytes'],
    'report_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'changes_performed':False}))
