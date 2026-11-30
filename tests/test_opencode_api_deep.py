import base64,http.server,json,os,subprocess,threading,unittest
from pathlib import Path
SCRIPT=Path(__file__).resolve().parents[1]/'scripts/check-api.sh'
class Handler(http.server.BaseHTTPRequestHandler):
 created=0
 def answer(self,method):
  auth='Basic '+base64.b64encode(b'opencode:te"st\\pass').decode()
  if self.headers.get('Authorization')!=auth:self.send_response(401);self.end_headers();return
  path=self.path.split('?')[0];status=200;ct='application/json'
  if path=='/global/health':data=b'{"healthy":true}'
  elif path=='/event':ct='text/event-stream';data=b'data: {"type":"server.connected"}\n\n'
  elif path=='/session' and method=='POST':type(self).created+=1;data=b'{"id":"ses_test123"}'
  elif path=='/session':data=b'[]'
  elif path=='/session/status':data=b'{}'
  elif path=='/session/ses_test123':data=b'{"id":"ses_test123"}'
  elif path.endswith('/session/ses_test123'):ct='text/html';data=b'<html></html>'
  else:status=404;data=b'{}'
  self.send_response(status);self.send_header('Content-Type',ct);self.end_headers();self.wfile.write(data)
 def do_GET(self):self.answer('GET')
 def do_POST(self):self.answer('POST')
 def log_message(self,*args):pass
class APITests(unittest.TestCase):
 def test_real_http_no_llm_and_quoted_password(self):
  srv=http.server.HTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start();Handler.created=0
  try:
   p=subprocess.run(['bash',str(SCRIPT),f'http://127.0.0.1:{srv.server_port}','local','--deep'],env={**os.environ,'OPENCODE_SERVER_PASSWORD':'te"st\\pass'},capture_output=True,text=True,timeout=20)
   self.assertEqual(p.returncode,0,p.stdout+p.stderr);self.assertIn('sse=PASS',p.stdout);self.assertIn('web_session_route=PASS',p.stdout);self.assertEqual(Handler.created,1);self.assertNotIn('te"st',p.stdout+p.stderr)
  finally:srv.shutdown();srv.server_close();thread.join()
 def test_deep_refuses_external_password_destination(self):
  p=subprocess.run(['bash',str(SCRIPT),'https://example.com','external','--deep'],env={**os.environ,'OPENCODE_SERVER_PASSWORD':'secret'},capture_output=True,text=True,timeout=10)
  self.assertNotEqual(p.returncode,0)
if __name__=='__main__':unittest.main()
