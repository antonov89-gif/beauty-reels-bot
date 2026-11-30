import os,shutil,subprocess,tempfile,unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/'scripts/codespace-control.sh'
GH='''#!/usr/bin/env python3
import os,sys,time
from pathlib import Path
state=Path(os.environ['MOCK_STATE']);args=sys.argv[1:]
if args[:2]==['codespace','ports'] and args[2]=='forward':
 state.write_text(os.environ.get('FORWARD_VIS','private'));time.sleep(20)
elif args[:2]==['codespace','ports'] and args[2]=='visibility':
 state.write_text(args[3].split(':')[1])
elif args[:2]==['codespace','ports']:
 if os.environ.get('FAIL_LIST')=='1':sys.exit(1)
 v=state.read_text();print('[]' if v=='absent' else '[{"sourcePort":4096,"visibility":"'+v+'"}]')
else:sys.exit(2)
'''
@unittest.skipUnless(shutil.which('jq'),'jq required')
class PortRecoveryTests(unittest.TestCase):
 def run_case(self,initial,**extra):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);binary=p/'gh';binary.write_text(GH);binary.chmod(0o755);state=p/'state';state.write_text(initial)
   env={**os.environ,'PATH':d+':'+os.environ['PATH'],'MOCK_STATE':str(state),'CODESPACE_NAME':'test','RETRY_ATTEMPTS':'1',**extra}
   r=subprocess.run(['bash',str(SCRIPT),'port-recover-private','4096'],env=env,capture_output=True,text=True,timeout=12)
   return r,state.read_text()
 def test_absent_port_registers_private(self):
  r,v=self.run_case('absent');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(v,'private');self.assertIn('server was not restarted',r.stderr)
 def test_existing_public_restricted(self):
  r,v=self.run_case('public');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(v,'private')
 def test_unknown_is_not_absent(self):
  r,v=self.run_case('absent',FAIL_LIST='1');self.assertNotEqual(r.returncode,0);self.assertEqual(v,'absent')
 def test_forward_visibility_corrected_and_rechecked(self):
  r,v=self.run_case('absent',FORWARD_VIS='public');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(v,'private');self.assertIn('server was not restarted',r.stderr)
if __name__=='__main__':unittest.main()
