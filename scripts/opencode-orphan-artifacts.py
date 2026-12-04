#!/usr/bin/env python3
"""Second, narrowly targeted pass: pilot artifacts and non-synthetic task context."""
import importlib.util,json,os,shutil,sqlite3,sys,time,hashlib,subprocess
from pathlib import Path
def mod(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));m=importlib.util.module_from_spec(s);sys.modules[name]=m;s.loader.exec_module(m);return m
r=mod('opencode-codespace-rollout');a=mod('opencode-state-audit');p=mod('opencode-orphan-plan')
def save(path,v):
 with path.open('x') as f:json.dump(v,f);f.flush();os.fsync(f.fileno())
def main(run):
 os.umask(0o077);home=Path.home();old=home/'.local/state/opencode-archive-diagnostics/47086581974'
 if r.digest(old/'report.json')!='64e32705b037862a8dc89689f3b37ba5d579521d5c425f43468382a81d67adfa':raise ValueError('Prior evidence changed')
 previous=json.loads((old/'report.json').read_text());root=old.parent/run;root.mkdir(mode=0o700);backup=root/'artifact-backup';backup.mkdir(mode=0o700)
 pilot=home/'animation-pilot'
 paths=sorted(x for x in pilot.iterdir() if x.name not in ('node_modules','.git'))
 before=r.files_state(a,{'pilot-artifacts':paths})
 def size(path,node):return path.stat().st_size if 'sha256' in node else sum(size(path/n,v) for n,v in node.get('files',{}).items())
 estimate=sum(size(Path(n),v) for n,v in before['pilot-artifacts'].items())
 if shutil.disk_usage(backup).free<estimate*2:raise ValueError('Insufficient backup space; nothing pruned')
 r.backup_files(backup,before)
 manifest={'files':before,'archive_sha256':r.digest(backup/'private-files.tar'),'index_sha256':r.digest(backup/'private-files-index.json')};save(backup/'manifest.json',manifest)
 if r.files_state(a,{'pilot-artifacts':paths})!=before:raise ValueError('Artifacts changed during backup')
 out={'captured_at':time.time(),'source_forensic_run':'47086581974','source_report_sha256':r.digest(old/'report.json'),'artifact_backup':{'directory':str(backup),'manifest_sha256':r.digest(backup/'manifest.json'),'bytes':estimate},'calls':[],'ffprobe':None}
 if (pilot/'out/pilot.mp4').is_file() and shutil.which('ffprobe'):
  result=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration,size:stream=codec_name,width,height,nb_frames,r_frame_rate','-of','json',str(pilot/'out/pilot.mp4')],capture_output=True,text=True,timeout=25)
  out['ffprobe']={'exit':result.returncode,'metadata':json.loads(result.stdout) if result.returncode==0 else None}
 with sqlite3.connect((old/'backup/opencode.db').as_uri()+'?mode=ro',uri=True) as db:
  db.row_factory=sqlite3.Row;entries=[]
  for c in previous['calls']:
   row=dict(db.execute('select * from part where id=?',(c['row']['id'],)).fetchone());task=[]
   for message in db.execute("select id from message where session_id=? and time_created<=? and json_extract(data,'$.role')='user' order by time_created desc,id desc",(row['session_id'],c['parent_message']['time_created'])):
    text=[]
    for (raw,) in db.execute('select data from part where message_id=? order by id',(message['id'],)):
     v=json.loads(raw)
     if v.get('type')=='text' and not v.get('synthetic'):text.append(v.get('text','')[:9000])
    if text:task=text;break
   later=[]
   for x in db.execute("select id,time_created,data from part where session_id=? and time_created>? and json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status')='completed' and data like '%pilot.mp4%' order by time_created limit 5",(row['session_id'],row['time_created'])):
    data=json.loads(x['data']);later.append({'id':x['id'],'time_created':x['time_created'],'tool':data.get('tool'),'output':data.get('state',{}).get('output','')[:6000]})
   out['calls'].append({'part_id':row['id'],'task':task,'later_pilot_evidence':later})
   entries.append(p.entry(p.wire(row),{'forensic_report_sha256':out['source_report_sha256'],'database_backup_sha256':previous['backup']['opencode.db'],'artifact_manifest_sha256':out['artifact_backup']['manifest_sha256']},int(time.time()*1000)))
 p.validate(entries);save(root/'recovery-plan.json',entries)
 out['plan_sha256']=r.digest(root/'recovery-plan.json');out['plan_path']=str(root/'recovery-plan.json')
 # Resolve the one unreadable same-uid SSH process from the first sample safely:
 # all parent chains and argv live only in the private original report. Do not
 # interpret that unrelated transient PID as proof of an active historical tool.
 out['process_visibility_note']='First sample unreadable PID 459 was parent of collection SSH bash PID 460, collector PID 463; every sampled process started after all seven tool records.'
 save(root/'report.json',out)
 print(json.dumps({'status':'private-artifacts-and-plan-prepared','artifact_bytes':estimate,'artifact_manifest_sha256':out['artifact_backup']['manifest_sha256'],'plan_sha256':out['plan_sha256'],'report_sha256':r.digest(root/'report.json')}))
if __name__=='__main__':main(sys.argv[1])
