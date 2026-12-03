"""Bounded lease of OpenCode 1.19.6's existing models-dev Flock; no flag changes."""
import hashlib,importlib.util,json,os,shutil,socket,stat,subprocess,sys,tempfile,threading,time,uuid
from datetime import datetime,timezone
from pathlib import Path

def module(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
d=module('opencode-state-diff')
class CatalogError(RuntimeError):pass
def digest(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def regular(path):
 s=Path(path).lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_nlink!=1 or s.st_mode&0o022:
  raise CatalogError('Unsafe catalog file')
 return s
def paths(env):
 home=Path(env['HOME']);source=env.get('OPENCODE_MODELS_URL') or 'https://models.opencode.ai'
 def lexical(path):
  value=os.path.normpath(str(path))
  # Match Node path.join: normalize .. and repeated leading slashes, without realpath.
  if value.startswith('//'):value='/'+value.lstrip('/')
  return Path(value)
 cache=lexical(Path(env.get('XDG_CACHE_HOME') or home/'.cache')/'opencode')
 default=cache/('models.json' if source=='https://models.opencode.ai' else 'models-'+hashlib.sha1(source.encode()).hexdigest()+'.json')
 # A custom read path is not governed by the native cache writer's lease.
 # Unlike Global.Path.cache, this flag is passed straight to readJson. Do not
 # normalize a symlink/.. alias into apparent equality with the native target.
 if 'OPENCODE_MODELS_PATH' in env and env['OPENCODE_MODELS_PATH']!=str(default):
  raise CatalogError('Custom OPENCODE_MODELS_PATH requires a separately proven writer protocol; no transition')
 root=lexical(Path(env.get('XDG_STATE_HOME') or home/'.local/state')/'opencode/locks')
 return source,default,root/(hashlib.sha1(('models-dev:'+str(default)).encode()).hexdigest()+'.lock')

class Lease:
 def __init__(self,env,folder,seconds=480):
  if not 1<=seconds<=480:raise CatalogError('Unbounded catalog lease')
  self.env=dict(env);self.folder=Path(folder);self.source,self.cache,self.lock=paths(env)
  if not self.cache.is_absolute() or not self.lock.is_absolute():raise CatalogError('Catalog paths must be absolute')
  self.lock.parent.mkdir(parents=True,exist_ok=True)
  for p in (self.lock.parent,self.lock.parent.parent):
   s=p.lstat()
   if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o022:raise CatalogError('Unsafe native lock root')
  self.token=uuid.uuid4().hex;self.stop=threading.Event();self.until=time.monotonic()+seconds;self.failure=None;self.thread=None
  try:self.lock.mkdir(mode=0o700)
  except FileExistsError:raise CatalogError('Native catalog writer owns the lease; no stale takeover or live retry')
  try:
   (self.lock/'heartbeat').touch(mode=0o600,exist_ok=False)
   d.private_save(self.lock/'meta.json',{'token':self.token,'pid':os.getpid(),'hostname':socket.gethostname(),'createdAt':datetime.now(timezone.utc).isoformat()})
   self.thread=threading.Thread(target=self._heartbeat,daemon=True);self.thread.start()
   info=regular(self.cache);data=self.cache.read_bytes()
   def invalid_constant(_):raise CatalogError('Catalog contains a non-JSON numeric constant')
   try:parsed=json.loads(data.decode('utf-8'),parse_constant=invalid_constant)
   except (UnicodeError,json.JSONDecodeError) as error:raise CatalogError('Catalog is not strict UTF-8 JSON') from error
   if not isinstance(parsed,dict):raise CatalogError('Catalog is not a provider record; compiled fallback is not a captured snapshot')
   if self.cache.stat().st_ino!=info.st_ino:raise CatalogError('Catalog changed while acquiring native lease')
   self.sha=hashlib.sha256(data).hexdigest();self.snapshot=self.folder/'catalog-snapshot.json'
   fd=os.open(self.snapshot,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o400)
   with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
   self.manifest={'schema':1,'opencode_version':'1.19.6','catalog_version':'sha256:'+self.sha,'sha256':self.sha,
     'source_url':self.source,'source_path':str(self.cache),'source_mtime_ns':info.st_mtime_ns,'source_inode':info.st_ino,
     'upstream_revision':None,'origin':'existing cache; must match live memory through full cold preflight',
     'lease_protocol':'OpenCode 1.19.6 Flock SHA1(models-dev:absolute-cache-path)','token':self.token,
     'original_model_environment':{k:env.get(k) for k in ('OPENCODE_DISABLE_MODELS_FETCH','OPENCODE_MODELS_URL','OPENCODE_MODELS_PATH')},'phase':'acquired'}
   self.save();self.check()
  except BaseException:
   self.release();raise
 def _heartbeat(self):
  while not self.stop.wait(10):
   if time.monotonic()>=self.until:return
   try:
    self.owned();os.utime(self.lock/'heartbeat',None)
   except Exception as error:self.failure=type(error).__name__;return
 def owned(self):
  info=self.lock.lstat()
  if not stat.S_ISDIR(info.st_mode) or info.st_uid!=os.getuid():raise CatalogError('Native catalog lease directory changed')
  if json.loads((self.lock/'meta.json').read_text()).get('token')!=self.token:raise CatalogError('Native catalog lease token changed')
 def check(self):
  self.owned()
  if self.failure or time.monotonic()>=self.until:raise CatalogError('Catalog lease deadline or heartbeat failed')
  regular(self.cache)
  if digest(self.cache)!=self.sha or digest(self.snapshot)!=self.sha:raise CatalogError('Catalog bytes changed under lease')
 def save(self):d.private_save(self.folder/'catalog-manifest.json',self.manifest)
 def compare(self,warm,cold):
  self.check()
  d.private_save(self.folder/'catalog-preflight-diff.json',{'expected':warm,'actual':cold,'differences':list(d.differences(warm,cold))})
  self.manifest['preflight_equal']=warm==cold;self.save()
  if warm!=cold:raise CatalogError('Live in-memory catalog does not match the locked snapshot; original remains running')
  self.manifest['phase']='preflight-matched';self.save()
 def release(self):
  self.stop.set()
  if self.thread:self.thread.join(timeout=2)
  self.owned()
  if set(p.name for p in self.lock.iterdir())!={'heartbeat','meta.json'}:raise CatalogError('Unexpected native lease contents; no recursive cleanup')
  (self.lock/'heartbeat').unlink();(self.lock/'meta.json').unlink();self.lock.rmdir()
  if hasattr(self,'manifest'):
   self.manifest['phase']='released';self.manifest['flags_overridden']=False;self.save()

def provider_state(projects):return {k:v['/provider'] for k,v in projects.items()}

def preflight_scope(server,contexts):
 # The existing COW harness covers these persistent roots and private /tmp.
 # Resolve before launch: a custom DB/config symlink must never escape COW.
 roots=(Path('/home/codespace'),Path('/workspaces'))
 paths=[Path(server.env['HOME']),Path(server.cwd),server.database()]
 for key in ('CONFIG','DATA','STATE','CACHE'):
  raw=server.base(key);native=Path(os.path.normpath(str(raw)))
  if raw.resolve()!=native.resolve():raise CatalogError('Ambiguous symlink/.. in mutable XDG path; no transition')
  paths.extend((raw,native))
 for key in ('OPENCODE_CONFIG_DIR','OPENCODE_CONFIG'):
  if server.env.get(key):
   raw=Path(server.env[key]);native=Path(os.path.normpath(str(raw)))
   if raw.resolve()!=native.resolve():raise CatalogError('Ambiguous symlink/.. in configuration path; no transition')
   paths.extend((raw,native))
 paths.extend(Path(directory) for directory,_ in contexts if Path(directory).is_dir())
 for path in paths:
  resolved=path.resolve()
  if not any(resolved==root or resolved.is_relative_to(root) for root in roots):
   raise CatalogError('Mutable preflight path outside audited COW roots; no transition')

def preflight(lease,m,server,contexts,folder):
 """Cold original in the existing audited COW namespace; no host listener change."""
 preflight_scope(server,contexts)
 lease.check();warm,_=m.project_state(server,contexts);scratch=Path(tempfile.mkdtemp(prefix='catalog-preflight-',dir='/var/tmp'))
 for path in Path(__file__).parent.glob('*.py'):shutil.copyfile(path,scratch/path.name)
 d.private_save(scratch/'input.json',{'server':m.record_server(server),'contexts':contexts,'uid':os.getuid(),'gid':os.getgid(),'groups':os.getgroups()})
 m.audit.database_snapshot(server.database(),scratch/'seed.db')
 with (folder/'catalog-preflight.log').open('ab') as log:
  cp=subprocess.run(['sudo','-n','unshare','--mount','--net','--pid','--fork','--kill-child=KILL','--mount-proc',sys.executable,'-B',str(scratch/'opencode-catalog-preflight.py'),str(scratch)],stdout=log,stderr=log,timeout=100)
 if cp.returncode:raise CatalogError('Cold snapshot preflight failed; original remains running')
 result=json.loads((scratch/'cold-result.json').read_text())
 if result['cache_sha256']!=lease.sha:raise CatalogError('Cold preflight used a different catalog')
 lease.compare(provider_state(warm),provider_state(result['projects']))
 lease.manifest['preflight_folder']=str(scratch);lease.save()
