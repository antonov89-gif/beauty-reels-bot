"""Exercise the patched existing launcher with a real verified executable."""
import base64,concurrent.futures,hashlib,http.client,importlib.util,json,os,pwd,re,shutil,signal,socket,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).parent
spec=importlib.util.spec_from_file_location('restore',ROOT/'opencode-startup-restore.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def port():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def pid(p):
 s=subprocess.check_output(['ss','-Hltnp','sport = :'+str(p)],text=True);ids=set(map(int,re.findall(r'pid=(\d+)',s)));assert len(ids)==1,s;return ids.pop()
def wait(check):
 end=time.monotonic()+40
 while time.monotonic()<end:
  try:
   if check():return
  except (OSError,ValueError,AssertionError):pass
  time.sleep(.2)
 raise AssertionError('Fixture condition timed out')
def health(p,secret):
 auth='Basic '+base64.b64encode(('opencode:'+secret).encode()).decode()
 return m.probe(p,'/global/health',auth)[0]==200 and m.probe(p,'/global/health')[0]==401
def main(binary):
 with tempfile.TemporaryDirectory(prefix='guardian-fixture-') as folder:
  home=Path(folder);(home/'.local/bin').mkdir(parents=True);(home/'.config').mkdir();(home/'nvm/current/bin').mkdir(parents=True)
  shutil.copy2(binary,home/'nvm/current/bin/opencode');(home/'nvm/current/bin/opencode').chmod(0o755)
  os.symlink(shutil.which('node'),home/'nvm/current/bin/node')
  g=home/'.local/bin/opencode-guardian.sh';shutil.copy2(ROOT/'opencode-guardian.fixed.sh',g);g.chmod(0o755)
  entry=home/'start-opencode.sh';shutil.copy2(ROOT/'start-opencode.fixed.sh',entry);entry.chmod(0o755)
  p=port();secret='private fixture password with quote " and $';envfile=home/'.config/opencode-server.env'
  envfile.write_text('OPENCODE_SERVER_PASSWORD='+"'"+secret+"'\nOPENCODE_PROJECT_DIR='"+str(home)+"'\nOPENCODE_PORT="+str(p)+'\n');envfile.chmod(0o600)
  initial=m.digest(envfile)
  env={**os.environ,'HOME':str(home),'OPENCODE_PORT':str(p),'OPENCODE_DISABLE_AUTOUPDATE':'1','OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_DEFAULT_PLUGINS':'1','OPENCODE_DISABLE_EXTERNAL_SKILLS':'1'}
  for kind,sub in [('CONFIG','.config'),('DATA','.local/share'),('STATE','.local/state'),('CACHE','.cache')]:env['XDG_'+kind+'_HOME']=str(home/sub)
  def launch():
   v=subprocess.run(['/bin/bash',str(g)],env=env,capture_output=True,text=True,timeout=90)
   assert secret not in v.stdout+v.stderr
   return v
  try:
   with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:results=list(pool.map(lambda _:launch(),range(6)))
   assert all(v.returncode==0 for v in results),[(v.returncode,v.stderr) for v in results]
   wait(lambda:health(p,secret));first=pid(p)
   assert m.digest(envfile)==initial
   assert launch().returncode==0 and pid(p)==first
   print('PASS parallel guardian invocations produce one server and preserve exact authorization bytes',flush=True)
   envfile.rename(envfile.with_suffix('.saved'))
   denied=launch();assert denied.returncode!=0 and not envfile.exists() and pid(p)==first
   envfile.with_suffix('.saved').rename(envfile)
   print('PASS missing configuration refused without generating a password or stopping work',flush=True)
   os.kill(first,signal.SIGTERM);wait(lambda:not subprocess.check_output(['ss','-Hltn','sport = :'+str(p)],text=True).strip())
   # Native startup hook invokes the same existing recovery entrypoint as a user.
   hook=m.native_hook(home,entry,pwd.getpwuid(os.getuid()).pw_name)
   subprocess.run(['/bin/bash','-c','sudoIf() { sudo -n "$@"; }\n'+hook],env=env,check=True,capture_output=True)
   wait(lambda:health(p,secret));second=pid(p);assert second!=first and m.digest(envfile)==initial
   print('PASS native hook starts the existing user guardian without interactive Bash or systemd',flush=True)
   text='keep\n'+''.join('# >>> '+n+' >>>\nobsolete\n# <<< '+n+' <<<\n' for n in ['opencode-guardian','freellmapi-guardian','omniroute-guardian'])+'tail\n'
   assert m.bashrc_content(text)=='keep\ntail\n'
   original='#!/bin/bash\necho preserve-ssh-start\nset +e\nexec "$@"\n'
   patched=m.init_content(original,hook);assert 'echo preserve-ssh-start' in patched and patched.endswith('set +e\nexec "$@"\n')
   assert 'ports visibility' not in entry.read_text() and 'pkill' not in g.read_text()
   print('PASS duplicate interactive hooks removed; no port publication or broad process killing',flush=True)
  finally:
   try:os.kill(pid(p),signal.SIGTERM)
   except (AssertionError,ProcessLookupError):pass
 print('SUMMARY: startup recovery tests OK',flush=True)
if __name__=='__main__':main(Path(sys.argv[1]).resolve())
