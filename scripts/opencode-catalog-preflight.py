"""One cold capture in the previously audited private COW namespace."""
import importlib.util,json,os,shutil,signal,sqlite3,subprocess,sys,time
from pathlib import Path
def load(name):
 s=importlib.util.spec_from_file_location(name,Path(__file__).with_name(name+'.py'));v=importlib.util.module_from_spec(s);sys.modules[name]=v;s.loader.exec_module(v);return v
ns=load('opencode-state-diff-isolated');c=load('opencode-catalog-consistency')
def cold(folder):
 cfg=json.loads((folder/'input.json').read_text());server=ns.m.stored_server(cfg['server']);c.preflight_scope(server,cfg['contexts']);database=server.database();database.unlink()
 for suffix in ('-wal','-shm'):Path(str(database)+suffix).unlink(missing_ok=True)
 shutil.copyfile(folder/'seed.db',database)
 with sqlite3.connect(database) as db:db.execute('PRAGMA journal_mode=DELETE');db.execute('PRAGMA journal_mode=WAL')
 with (folder/'cold-server.log').open('ab') as log:
  p=subprocess.Popen(server.argv,executable=server.executable,cwd=server.cwd,env=server.env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
  try:
   deadline=time.monotonic()+30
   while True:
    if p.poll() is not None or time.monotonic()>deadline:raise RuntimeError('Cold original not healthy')
    try:current=ns.r.Server.discover();current.health();break
    except Exception:time.sleep(.2)
   if current.pid!=p.pid:raise RuntimeError('Unexpected private listener')
   projects,_=ns.m.project_state(current,cfg['contexts']);_,cache,_=c.paths(server.env)
   ns.d.private_save(folder/'cold-result.json',{'projects':projects,'cache_sha256':c.digest(cache)})
  finally:
   if p.poll() is None:
    p.send_signal(signal.SIGTERM)
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()
if __name__=='__main__':
 ns.collect=cold;ns.namespace(Path(sys.argv[1]))
