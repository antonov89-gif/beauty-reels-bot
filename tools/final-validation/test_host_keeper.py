"""Subprocess tests for the new EOF contract; fake rule commands, real HTTP auth."""
import base64, http.server, json, os, shutil, subprocess, sys, tempfile, threading, unittest
from pathlib import Path
class Health(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok=self.headers.get('Authorization')=='Basic '+base64.b64encode(b'opencode:test-only').decode()
        body=b'{"healthy":true}' if ok else b'{}';self.send_response(200 if ok else 401);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def log_message(self,*args):pass
@unittest.skipUnless(os.geteuid()==0,'privileged keeper process')
class KeeperEOF(unittest.TestCase):
    def case(self,armed=False,cancelled=False,committed=False):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'home';state=home/'.local/state';state.mkdir(parents=True,mode=0o700)
            folder=root/'transaction';folder.mkdir(mode=0o700)
            code=root/'scripts';code.mkdir();shutil.copyfile(Path(__file__).with_name('opencode-admission-fence.py'),code/'opencode-admission-fence.py')
            (code/'opencode-bootstrap-maintenance.py').write_text('from pathlib import Path\nimport os\nPath(os.environ["OC_TEST_RECOVER"]).write_text("called")\n')
            bins=root/'bin';bins.mkdir();log=root/'rules';called=root/'recovered'
            for name in ('iptables','ip6tables'):
                p=bins/name;p.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$OC_TEST_RULES"\n');p.chmod(0o755)
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Health);threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                port=server.server_port
                journal={'server':{'env':{'HOME':str(home),'OPENCODE_SERVER_PASSWORD':'test-only'},'executable':str(home/'fake')},'original':'same','intended':'same','committed':committed,
                         'operation':'authorized-single-host-cycle','host_handoff':armed,'host_cancelled':cancelled}
                (folder/'journal.json').write_text(json.dumps(journal))
                config={'folder':str(folder),'uid':0,'gid':0,'ports':[port,port+1],'mark':12345}
                result=subprocess.run([sys.executable,'-B',str(code/'opencode-admission-fence.py')],input=json.dumps(config)+'\n',text=True,capture_output=True,timeout=10,
                    env={**os.environ,'PATH':str(bins)+':'+os.defpath,'OC_TEST_RULES':str(log),'OC_TEST_RECOVER':str(called)})
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertTrue(json.loads(result.stdout.splitlines()[0])['ready'])
                commands=log.read_text().splitlines()
                return called.exists(),any(' -D INPUT ' in (' '+line+' ') for line in commands),(folder/'result.json').exists()
            finally:server.shutdown();server.server_close()
    def test_original_eof_recovers_authenticated_server_and_releases(self):self.assertEqual(self.case(),(True,True,True))
    def test_armed_handoff_eof_never_reopens_admission(self):self.assertEqual(self.case(armed=True),(False,False,False))
    def test_confirmed_cancel_before_stop_uses_original_recovery(self):self.assertEqual(self.case(armed=True,cancelled=True),(True,True,True))
    def test_committed_handoff_uses_original_authenticated_closure(self):self.assertEqual(self.case(armed=True,committed=True),(True,True,True))
if __name__=='__main__':unittest.main()
