import io,json,sqlite3,sys,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
import direct_probe as p
class FakeResponse:
 status=200
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self,n):return json.dumps({'candidates':[{'content':{'parts':[{'text':'OK'}]}}]}).encode()
class FakeOpener:
 def open(self,req,timeout):self.req=req;return FakeResponse()
class Tests(unittest.TestCase):
 def setUp(self):self.db=sqlite3.connect(':memory:')
 def tearDown(self):self.db.close()
 def test_allowlist_and_no_redirect(self):
  for model in ('kimi','gemini-4-argon','gemini-decision-1','antigravity-preview-09-2026'):
   with self.assertRaises(ValueError):p.run(model,'x',self.db,FakeOpener())
  self.assertIsNone(p.NoRedirect().redirect_request(None,None,302,'',{},'https://elsewhere.invalid'))
 def test_local_window_and_reservations(self):
  now=1796000000
  for _ in range(5):p.reserve(self.db,'gemini-4-hydrogen',now)
  with self.assertRaises(ValueError):p.reserve(self.db,'gemini-4-hydrogen',now+1)
  for i in range(15):p.reserve(self.db,'gemini-4-hydrogen',now+61+(i//5)*61)
  with self.assertRaises(ValueError):p.reserve(self.db,'gemini-4-hydrogen',now+500)
  p.reserve(self.db,'gemini-3.8-flash',now+500)
 def test_mock_transport_not_real_inference(self):
  o=FakeOpener();out=p.run('gemini-3.8-flash','local-test-secret',self.db,o)
  self.assertEqual(out['status'],'PASS');self.assertNotIn('local-test-secret',json.dumps(out));self.assertTrue(o.req.full_url.startswith(p.ENDPOINT))
  self.assertEqual(self.db.execute('SELECT count(*) FROM calls').fetchone()[0],1)
 def test_codespace_secret_only_with_codespaces_marker(self):
  with patch.dict('os.environ',{'FREE_PROJECT_CONFIRMED':'yes','CODESPACES':'false','GEMINI_API_KEY':'do-not-print'},clear=True),patch.object(sys,'argv',['probe','--model','gemini-3.8-flash','--codespaces-secret']):
   with self.assertRaises(ValueError):p.main()
 def test_missing_codespaces_secret_does_not_create_state(self):
  with tempfile.TemporaryDirectory() as home,patch.dict('os.environ',{'HOME':home,'FREE_PROJECT_CONFIRMED':'yes','CODESPACES':'true'},clear=True),patch.object(sys,'argv',['probe','--model','gemini-4-hydrogen','--codespaces-secret']):
   with self.assertRaises(ValueError):p.main()
   self.assertFalse((Path(home)/'.local').exists())
 def test_failure_counted(self):
  class Fail:
   def open(self,*a,**k):raise urllib.error.URLError('offline')
  self.assertEqual(p.run('gemini-3.8-flash','x',self.db,Fail())['status'],'BLOCKED')
  self.assertEqual(self.db.execute('SELECT count(*) FROM calls').fetchone()[0],1)
if __name__=='__main__':unittest.main()
