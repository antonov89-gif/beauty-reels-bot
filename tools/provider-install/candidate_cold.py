"""Private COW literal-control and approved-candidate captures; no host mutation."""
import copy,hashlib,importlib.util,json,os,shutil,signal,sqlite3,subprocess,sys,time
from pathlib import Path
import storage
def load(name):
 spec=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(spec);sys.modules[name]=v;spec.loader.exec_module(v);return v
ns=load('opencode-state-diff-isolated');c=load('opencode-catalog-consistency')
def capture(folder):
 cfg=json.loads((folder/'input.json').read_text());source=ns.m.stored_server(cfg['server']);database=source.database()
 _,cache,_=c.paths(source.env);raw=cache.read_bytes();assert hashlib.sha256(raw).hexdigest()==cfg['catalog_sha256']
 derived=json.loads(raw)
 for provider in derived.values():
  for model in provider.get('models',{}).values():
   if 'experimental' in model and isinstance(model['experimental'],dict):model['experimental'].pop('modes',None)
 result={'catalog_sha256':cfg['catalog_sha256'],'candidate_sha256':cfg['candidate_sha256']}
 seed=storage.seed_path(folder);baseline=ns.m.audit.database_snapshot(seed,None)
 for name in ('literal','candidate'):
  database.unlink()
  for suffix in ('-wal','-shm'):Path(str(database)+suffix).unlink(missing_ok=True)
  shutil.copyfile(seed,database)
  with sqlite3.connect(database) as db:db.execute('pragma journal_mode=DELETE');db.execute('pragma journal_mode=WAL')
  if name=='literal':cache.write_text(json.dumps(derived))
  else:
   cache.write_bytes(raw)
   if c.digest(cfg['candidate'])!=cfg['candidate_sha256']:raise ValueError('Incoming candidate changed')
   target=source.executable;temporary=target.with_name('.'+target.name+'.private-cold')
   shutil.copyfile(cfg['candidate'],temporary);temporary.chmod(0o755);os.replace(temporary,target)
   assert c.digest(target)==cfg['candidate_sha256']
  with (folder/(name+'-server.log')).open('ab') as log:
   process=subprocess.Popen(source.argv,executable=source.executable,cwd=source.cwd,env=source.env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
   try:
    deadline=time.monotonic()+40
    while True:
     if process.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Private cold readiness deadline')
     try:current=ns.r.Server.discover();current.health();break
     except (OSError,ns.r.Gate):time.sleep(.2)
    if current.pid!=process.pid:raise RuntimeError('Unexpected private listener')
    result[name],_=ns.m.project_state(current,cfg['contexts'])
    if ns.m.audit.database_snapshot(current.database(),None)!=baseline:raise RuntimeError('Cold capture changed session/tool state')
   finally:
    if process.poll() is None:
     process.send_signal(signal.SIGTERM)
     try:process.wait(timeout=15)
     except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait();raise RuntimeError('Private server did not stop cleanly')
 cache.write_bytes(raw);assert c.digest(cache)==cfg['catalog_sha256']
 storage.packed(folder/'candidate-cold-result.json',result,ns.d.private_save)
if __name__=='__main__':
 ns.collect=capture;ns.namespace(Path(sys.argv[1]))
