#!/usr/bin/env python3
"""Exercise guardian restart with an isolated real OpenCode on loopback only.
Never signals, changes, or inspects the existing server or its configuration.
"""
import base64,contextlib,importlib.util,io,os,signal,socket,subprocess,sys,tempfile,time
from pathlib import Path
def emit(k,v):print(k+'='+str(v),flush=True)
binary=__import__('shutil').which('opencode') or str(Path.home()/'.opencode/bin/opencode')
if not os.path.isfile(binary):emit('isolated_binary_found',False);raise SystemExit(0)
emit('isolated_binary_found',True)
if len(sys.argv)!=2:emit('isolated_test_error','missing_guardian');raise SystemExit(0)
guardian=base64.b64decode(sys.argv[1],validate=True)
with tempfile.TemporaryDirectory(prefix='arena-isolated-recovery-') as d:
 root=Path(d);(root/'.config').mkdir();(root/'.config/opencode-server.env').write_text('OPENCODE_SERVER_PASSWORD=local_test_password_7912\nOPENCODE_PROJECT_DIR='+d+'\nOPENCODE_PORT=4096\n');os.chmod(root/'.config/opencode-server.env',0o600)
 (root/'.config/opencode').mkdir();(root/'.config/opencode/opencode.json').write_text('{"autoupdate":false,"enabled_providers":[],"share":"disabled"}')
 module=root/'guardian.py';module.write_bytes(guardian);spec=importlib.util.spec_from_file_location('safe_guardian',module);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 m.H=root;m.ENV=root/'.config/opencode-server.env'
 sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();m.PORT=port
 os.environ.clear();os.environ.update({'HOME':d,'PATH':os.path.dirname(binary)+':/usr/local/bin:/usr/bin:/bin','LANG':'C.UTF-8','TERM':'dumb','XDG_CONFIG_HOME':d+'/.config','XDG_DATA_HOME':d+'/.local/share','XDG_CACHE_HOME':d+'/.cache','OPENCODE_DISABLE_AUTOUPDATE':'true','OPENCODE_DISABLE_LSP_DOWNLOAD':'true'})
 # Guard's parser insists on 4096; only override the return value of this isolated
 # fixture after the real strict env parser runs, without touching production.
 orig_read=m.read_env
 def local_env():
  values=orig_read();values['OPENCODE_PORT']=str(port);return values
 m.read_env=local_env
 created=[];orig_popen=subprocess.Popen;orig_which=m.shutil.which
 def popen_loopback(args,**kwargs):
  if not isinstance(args,list) or len(args)<6 or args[1:3]!=['serve','--hostname'] or args[3]!='0.0.0.0' or args[-1]!=str(port):raise RuntimeError('unexpected_command')
  args=list(args);args[0]=binary;args[3]='127.0.0.1';p=orig_popen(args,**kwargs);created.append(p);return p
 m.subprocess.Popen=popen_loopback;m.shutil.which=lambda name:binary if name=='opencode' else orig_which(name)
 try:
  with contextlib.redirect_stdout(io.StringIO()):m.tick()
  emit('isolated_initial_start_verified',len(created)==1 and m.health('local_test_password_7912') and m.health('local_test_password_7912',False))
  with contextlib.redirect_stdout(io.StringIO()):m.tick()
  emit('isolated_healthy_not_restarted',len(created)==1)
  first=created[0];os.killpg(first.pid,signal.SIGTERM);first.wait(timeout=10)
  for _ in range(40):
   if m.port_free():break
   time.sleep(.1)
  with contextlib.redirect_stdout(io.StringIO()):m.tick()
  emit('isolated_crash_recovery_verified',len(created)==2 and created[1].pid!=first.pid and m.health('local_test_password_7912') and m.health('local_test_password_7912',False))
  emit('loopback_only',True)
 except Exception as e:emit('isolated_test_error',type(e).__name__)
 finally:
  for proc in created:
   if proc.poll() is None:
    try:os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=5)
    except Exception:
     try:os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
     except Exception:pass
