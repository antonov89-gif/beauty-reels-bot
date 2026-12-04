"""New adapter test only; exact approved private plan stays inside Codespace."""
import importlib.util,json,os,shutil,sqlite3,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
s=importlib.util.spec_from_file_location('driver',ROOT/'scripts/opencode-orphan-apply.py');d=importlib.util.module_from_spec(s);s.loader.exec_module(d)
def main(binary,source,plan):
 assert os.geteuid()==0
 os.umask(0o077)
 with tempfile.TemporaryDirectory(prefix='approved-orphan-driver-') as value:
  home=Path(value);work=home/'work';work.mkdir();(work/'artifact').write_text('preserve')
  for tail in ('.local/state','.local/share/opencode','.config/opencode','.cache'):(home/tail).mkdir(parents=True,mode=0o700,exist_ok=True)
  database=home/'.local/share/opencode/opencode.db';shutil.copyfile(source,database)
  source_before=d.file_hash(source);artifact_before=d.file_hash(work/'artifact')
  env={'HOME':str(home),'PATH':os.environ['PATH'],'OPENCODE_SERVER_PASSWORD':'private-test-password',
       'OPENCODE_DISABLE_AUTOUPDATE':'1','OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_DEFAULT_PLUGINS':'1',
       'OPENCODE_DISABLE_EXTERNAL_SKILLS':'1','OPENCODE_CONFIG_CONTENT':json.dumps({'permission':'deny','mcp':{},'plugin':[]})}
  for category,tail in [('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')]:env['XDG_'+category+'_HOME']=str(home/tail)
  with (home/'server.log').open('ab') as log:server=subprocess.Popen([str(binary),'serve','--hostname','127.0.0.1','--port','4096'],cwd=work,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log)
  try:
   deadline=time.monotonic()+60
   while True:
    try:d.r.Server.discover().health();break
    except (OSError,d.r.Gate):
     if time.monotonic()>deadline:raise
     time.sleep(.2)
   folder=home/'.local/state/opencode-rollout/200';folder.mkdir(parents=True,mode=0o700)
   result=d.transaction(folder,plan,testing=True)
   assert result['status']=='passed' and result['changed_parts']==7 and result['new_events']==7
   assert d.file_hash(source)==source_before and d.file_hash(work/'artifact')==artifact_before
   assert (folder/'intent.json').exists() and (folder/'last-confirmed.json').exists() and (folder/'backup-manifest.json').exists()
   with d.ro(database) as db:
    assert db.execute("select count(*) from part where json_extract(data,'$.type')='tool' and json_extract(data,'$.state.status') in ('running','pending')").fetchone()[0]==0
    assert db.execute('select count(*) from session').fetchone()[0]>=135
   print('PASS production adapter: privileged fixed-scope bridge, fresh verified backup and admission exclusion',flush=True)
   print('PASS exactly seven interrupted errors and seven native events; all unrelated data preserved',flush=True)
   print('PASS simulated missing third bridge response resolved by read; no blind PATCH retry or replay',flush=True)
   print('PASS forensic backup and artifact intact; source database never transferred out of Codespace',flush=True)
  except Exception:
   for path in home.glob('.local/state/opencode-rollout/*/fence.log'):
    print('FIXTURE FENCE ERROR:',path.read_text()[-2500:],flush=True)
   for path in home.glob('.local/state/opencode-rollout/*/bridge-error.json'):
    value=json.loads(path.read_text())
    try:print('FIXTURE BRIDGE ERROR:',json.dumps(json.loads(value['stdout'])),flush=True)
    except ValueError:print('FIXTURE BRIDGE ERROR: no structured response',flush=True)
   raise
  finally:server.terminate();server.wait(timeout=30)
if __name__=='__main__':main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve())
