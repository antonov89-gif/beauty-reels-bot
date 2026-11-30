import base64,http.server,os,socket,subprocess,tempfile,threading,unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/'scripts/opencode-guardian.sh'
class Server(http.server.BaseHTTPRequestHandler):
 def do_GET(self):
  status=200 if self.headers.get('Authorization')=='Basic '+base64.b64encode(b'opencode:testpass').decode() else 401
  self.send_response(status);self.end_headers();self.wfile.write(b'{"healthy":true}' if status==200 else b'{"error":"unauthorized"}')
 def log_message(self,*args):pass
class ShellGuardTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);(self.home/'.config').mkdir();(self.home/'.config/opencode-server.env').write_text("OPENCODE_SERVER_PASSWORD='testpass'\nOPENCODE_PROJECT_DIR='"+str(self.home)+"'\n");self.bin=self.home/'bin';self.bin.mkdir();p=self.bin/'opencode';p.write_text('#!/bin/sh\necho started >> "$HOME/invoked"\n');p.chmod(0o755)
 def tearDown(self):self.tmp.cleanup()
 def run_guard(self,port,*args):
  return subprocess.run(['bash',str(SCRIPT),*args],env={**os.environ,'HOME':str(self.home),'OPENCODE_PORT':str(port),'PATH':str(self.bin)+':'+os.environ['PATH']},capture_output=True,text=True,timeout=16)
 def test_healthy_remains_running_and_config_unchanged(self):
  srv=http.server.HTTPServer(('127.0.0.1',0),Server);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();f=self.home/'.config/opencode-server.env';before=f.read_bytes()
  try:
   r=self.run_guard(srv.server_port);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(f.read_bytes(),before);self.assertFalse((self.home/'invoked').exists())
  finally:srv.shutdown();srv.server_close();th.join()
 def test_concurrent_guardian_is_refused(self):
  import fcntl
  with (self.home/'.config/opencode-guardian.lock').open('a') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
   r=self.run_guard(4096)
   self.assertNotEqual(r.returncode,0);self.assertIn('already running',r.stderr);self.assertFalse((self.home/'invoked').exists())
 def test_busy_non_opencode_never_killed_or_replaced(self):
  s=socket.socket();s.bind(('127.0.0.1',0));s.listen();port=s.getsockname()[1]
  try:
   r=self.run_guard(port);self.assertNotEqual(r.returncode,0);self.assertFalse((self.home/'invoked').exists())
  finally:s.close()
 def test_password_change_refused_while_server_running(self):
  srv=http.server.HTTPServer(('127.0.0.1',0),Server);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();pw=self.home/'pw';pw.write_text('different\n');env=self.home/'.config/opencode-server.env';before=env.read_bytes()
  try:
   r=self.run_guard(srv.server_port,'--password-file',str(pw));self.assertNotEqual(r.returncode,0);self.assertEqual(env.read_bytes(),before);self.assertFalse((self.home/'invoked').exists())
  finally:srv.shutdown();srv.server_close();th.join()
if __name__=='__main__':unittest.main()
