"""Narrow extension of the reviewed bootstrap transaction, not a new controller."""
import contextlib,copy,fcntl,gzip,hashlib,importlib.util,json,os,shutil,stat,subprocess,sys,tempfile,time
from pathlib import Path
import storage
OLD='938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478'
NEW='f11ae45d77fb9f222b54a391f928dd1fd0743f8c571495f055fc5224566180cf'
STOCK='aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173'
GUARD='536b0a704c69f4d2be37fb10f6ef8e4be02ae9bc00e6bc4f281cb2942eb720f0'
POLICY='d8a84311c0cab97e80d627ab0ccf2186665715bcf8cfac63775a29d99f362b49'
def digest(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def atomic(m,path,data,expected):
 path=Path(path);s=path.lstat()
 if path.is_symlink() or s.st_uid!=os.getuid() or s.st_nlink!=1 or s.st_mode&0o6022 or digest(path)!=expected:raise m.r.Gate('Selection file changed or unsafe')
 tmp=path.with_name('.'+path.name+'.provider-install')
 fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 try:
  with os.fdopen(fd,'wb') as f:
   f.write(data);f.flush();os.fchown(f.fileno(),s.st_uid,s.st_gid);os.fchmod(f.fileno(),stat.S_IMODE(s.st_mode));os.fsync(f.fileno())
  if digest(path)!=expected:raise m.r.Gate('Selection changed before atomic replacement')
  os.replace(tmp,path);m.b.sync_dir(path.parent)
 finally:tmp.unlink(missing_ok=True)
@contextlib.contextmanager
def startup_lock(fixture_home=None):
 if len(sys.argv)>1 and sys.argv[1]=='recover':yield;return
 path=(Path(fixture_home) if fixture_home else Path.home())/'.local/state/opencode-startup/startup.lock';fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_CLOEXEC)
 try:
  s=os.fstat(fd)
  if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or stat.S_IMODE(s.st_mode)!=0o600:raise ValueError('Unsafe existing startup lock')
  fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);yield
 finally:os.close(fd)
def activate(m,folder):
 server=m.r.Server.discover();server.health()
 storage.activate(m.catalog_consistency.d,m.audit,folder,server.database())
 original=m.catalog_consistency.preflight
 def preflight(lease,module,current,contexts,tx):
  original(lease,module,current,contexts,tx)
  scratch=Path(lease.manifest['preflight_folder']);cfg=json.loads((scratch/'input.json').read_text())
  probe=Path(tempfile.mkdtemp(prefix='candidate-cold-',dir='/var/tmp'))
  for path in scratch.glob('*.py'):shutil.copyfile(path,probe/path.name)
  shutil.copyfile(scratch/'seed-reference.json',probe/'seed-reference.json')
  candidate=Path(sys.argv[2]).with_name('opencode');assert digest(candidate)==NEW
  cfg.update(candidate=str(candidate),candidate_sha256=NEW,catalog_sha256=lease.sha)
  m.catalog_consistency.d.private_save(probe/'input.json',cfg)
  lease.manifest['candidate_preflight_folder']=str(probe);lease.save()
  with (Path(tx)/'candidate-cold-preflight.log').open('ab') as log:
   cp=subprocess.run(['sudo','-n','unshare','--mount','--net','--pid','--fork','--kill-child=KILL','--mount-proc',sys.executable,'-B',str(probe/'candidate_cold.py'),str(probe)],stdout=log,stderr=log,timeout=150)
  if cp.returncode:raise m.r.Gate('Private candidate/literal preflight failed; working server remains running')
  cold=storage.read(probe/'candidate-cold-result.json');control=json.loads((scratch/'cold-result.json').read_text())['projects']
  warm,_=module.project_state(current,contexts);expected=copy.deepcopy(warm)
  raw=json.loads(lease.snapshot.read_text());collisions={}
  for provider in raw.values():
   models=provider.get('models',{});ids=set()
   for model in models.values():
    for mode in (model.get('experimental') or {}).get('modes',{}):
     identifier=str(model['id'])+'-'+mode
     if identifier in models:ids.add(identifier)
   if ids:collisions[provider['id']]=ids
  for context,row in expected.items():
   before=row['/provider'];literal=cold['literal'][context]['/provider'];observed=cold['candidate'][context]
   for endpoint,value in observed.items():
    if endpoint!='/provider' and value!=control[context][endpoint]:raise m.r.Gate('Private candidate changed non-provider state')
   for pid,ids in collisions.items():
    available={p['id']:p for p in before['all']};literal_all={p['id']:p for p in literal['all']}
    if pid not in available:continue
    if pid in before['connected']:raise m.r.Gate('Alias collision affects a connected provider; no automatic route/price change')
    for identifier in ids:
     if identifier not in available[pid]['models']:continue
     if identifier not in literal_all.get(pid,{}).get('models',{}):raise m.r.Gate('Literal collision model is absent; no removal or resurrection')
     available[pid]['models'][identifier]=literal_all[pid]['models'][identifier]
   if observed['/provider']!=before:raise m.r.Gate('Candidate full provider metadata/prices differ from exact literal-model projection')
  changes=m.catalog_consistency.d.project_diff(warm,expected)
  storage.packed(Path(tx)/'catalog-approved-expected.json',{'baseline_projects':warm,'expected_projects':expected,'changes':changes,
      'catalog_sha256':lease.sha,'candidate_sha256':NEW,'origin':'literal models independently converted by the unchanged signed control with only generated modes removed in private COW'},m.catalog_consistency.d.private_save)
  lease.check();lease.manifest.update(candidate_preflight_equal=True,approved_alias_field_changes=len(changes),projection='full literal-model metadata; no omitted price fields');lease.save()
 m.catalog_consistency.preflight=preflight
def extend_scope(m,server,paths):
 previous=Path(server.env['HOME'])/'.local/state/opencode-cold-validation/47229952449/journal.json'
 for kind,values in json.loads(previous.read_text())['paths'].items():
  paths[kind]=sorted(set(paths.get(kind,[]))|{Path(p) for p in values})
 home=Path(server.env['HOME']);paths['managed-selection']=[home/'.local/bin/opencode-guardian.sh',home/'.local/share/opencode-managed/policy.json']
 for entries in paths.values():
  for p in entries:
   if not p.exists():raise m.r.Gate('A previously protected path is unavailable; no silent scope removal')
 return paths
def prepare_selection(m,server,folder,journal):
 home=Path(server.env['HOME']);guardian=home/'.local/bin/opencode-guardian.sh';policy=home/'.local/share/opencode-managed/policy.json'
 if digest(guardian)!=GUARD or digest(policy)!=POLICY:raise m.r.Gate('Guardian or policy differs from the verified existing selection')
 old=guardian.read_bytes();needle=('pinned={"'+STOCK+'","'+OLD+'"}').encode();assert old.count(needle)==1
 new=old.replace(needle,needle[:-1]+(',"'+NEW+'"}').encode())
 subprocess.run(['/bin/bash','-n'],input=new,capture_output=True,check=True)
 value=json.loads(policy.read_text());assert value=={'allowed_sha256':[STOCK,OLD],'package_run':'46990012307'}
 value.update(allowed_sha256=[STOCK,OLD,NEW],package_run='47318627591',previous_package_run='46990012307')
 selection=[]
 for name,path,before,after in [('guardian',guardian,old,new),('policy',policy,policy.read_bytes(),(json.dumps(value,sort_keys=True)+'\n').encode())]:
  s=path.lstat();assert not path.is_symlink() and s.st_uid==os.getuid() and s.st_nlink==1 and s.st_mode&0o6022==0
  copy_path=Path(folder)/(name+'.original')
  with copy_path.open('xb') as f:f.write(before);f.flush();os.fsync(f.fileno())
  copy_path.chmod(0o600)
  selection.append({'path':str(path),'copy':str(copy_path),'before':hashlib.sha256(before).hexdigest(),'after':hashlib.sha256(after).hexdigest(),
                    'after_bytes_hex':after.hex(),'mode':stat.S_IMODE(s.st_mode),'uid':s.st_uid,'gid':s.st_gid})
 original=json.loads((home/'.local/state/opencode-rollout/47159877326/journal.json').read_text())['source_identity']
 npm=Path(original['path']);s=npm.stat()
 identity={'path':str(npm),'device':s.st_dev,'inode':s.st_ino,'nlink':s.st_nlink,'uid':s.st_uid,'gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode),'sha256':digest(npm)}
 # Device/inode identify a file within the current mount/boot, not across
 # a Codespace resume. Preserve the historical observation and compare the
 # complete current physical identity again after this same transaction.
 if any(identity[k]!=original[k] for k in ('path','nlink','uid','gid','mode','sha256')) or identity['sha256']!=STOCK or identity['nlink']!=2:raise m.r.Gate('Original npm ELF or its hard links changed')
 journal['managed_selection']=selection;journal['npm_original']=identity;journal['historical_npm_observation']=original;m.save(Path(folder)/'journal.json',journal)
def consume_attempt(m,folder,journal):
 root=Path(journal['server']['env']['HOME'])/'.local/state/opencode-provider-approvals'
 root.mkdir(mode=0o700,exist_ok=True);s=root.lstat()
 if root.is_symlink() or s.st_uid!=os.getuid() or s.st_mode&0o077:raise m.r.Gate('Unsafe one-attempt receipt directory')
 path=root/(NEW+'.json');fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,'w') as f:
  json.dump({'package_run':'47318627591','sha256':NEW,'transaction':str(folder),'authorization':'one installation explicitly approved by owner in the chat','time_ns':time.time_ns()},f)
  f.flush();os.fsync(f.fileno())
 m.b.sync_dir(root);journal['attempt_receipt']=str(path);m.save(Path(folder)/'journal.json',journal)
def switch_selection(m,folder,journal):
 for entry in journal['managed_selection']:
  atomic(m,entry['path'],bytes.fromhex(entry['after_bytes_hex']),entry['before'])
 journal['selection_switched']=True;m.save(Path(folder)/'journal.json',journal)
def restore_selection(m,folder,journal):
 entries=journal.get('managed_selection',[])
 for e in entries:
  if digest(e['copy'])!=e['before'] or digest(e['path']) not in (e['before'],e['after']):raise m.r.Gate('Selection recovery conflict; admission stays closed')
 for e in entries:
  if digest(e['path'])==e['after']:atomic(m,e['path'],Path(e['copy']).read_bytes(),e['after'])
def expected_projects(m,folder,original):
 value=storage.read(Path(folder)/'catalog-approved-expected.json')
 if value['baseline_projects']!=original or value['candidate_sha256']!=NEW:raise m.r.Gate('Baseline drifted after approved full cold preflight')
 return value['expected_projects']
def expected_files(original,journal):
 value=copy.deepcopy(original)
 for section in value.values():
  for entry in journal.get('managed_selection',[]):
   if entry['path'] in section:section[entry['path']]['sha256']=entry['after']
 return value
def verify_selection(m,current,journal):
 if str(current.executable)!=str(Path(current.env['HOME'])/'.local/share/opencode-managed/opencode') or digest(Path('/proc')/str(current.pid)/'exe')!=NEW:raise m.r.Gate('Running executable is not the signed managed candidate')
 m.b.check_target(current.executable)
 for e in journal['managed_selection']:
  p=Path(e['path']);s=p.lstat()
  if p.is_symlink() or s.st_nlink!=1 or (s.st_uid,s.st_gid,stat.S_IMODE(s.st_mode))!=(e['uid'],e['gid'],e['mode']) or digest(p)!=e['after']:raise m.r.Gate('Managed selection metadata changed')
 original=journal['npm_original'];p=Path(original['path']);s=p.stat()
 actual={'path':str(p),'device':s.st_dev,'inode':s.st_ino,'nlink':s.st_nlink,'uid':s.st_uid,'gid':s.st_gid,'mode':stat.S_IMODE(s.st_mode),'sha256':digest(p)}
 if actual!=original:raise m.r.Gate('Original npm package/hard links changed during installation')
