#!/usr/bin/env python3
"""Use an existing private gh port forward; never emit credentials or session data."""
import base64,http.client,json,os,re,socket,time
from html.parser import HTMLParser
from urllib.parse import urlsplit
P=14096;pw=os.environ.get('OPENCODE_SERVER_PASSWORD','')
def emit(k,v):print(k+'='+str(v),flush=True)
def req(method,path,body=None,authorized=True):
 c=http.client.HTTPConnection('127.0.0.1',P,timeout=12)
 h={'Authorization':'Basic '+base64.b64encode(('opencode:'+pw).encode()).decode()} if authorized else {}
 if body is not None:h['Content-Type']='application/json'
 c.request(method,path,body=body,headers=h);r=c.getresponse();data=r.read(2000000);s=r.status;t=r.getheader('Content-Type','').split(';')[0];d=r.getheader('Content-Disposition','').split(';')[0] or 'none';c.close();return s,t,d,data
class Page(HTMLParser):
 def __init__(self):super().__init__();self.scripts=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if tag=='script' and d.get('src'):self.scripts.append(d['src'])
def main():
 if not pw:raise RuntimeError('no_auth')
 for _ in range(45):
  try:
   with socket.create_connection(('127.0.0.1',P),timeout=1):break
  except OSError:time.sleep(1)
 else:raise RuntimeError('tunnel_timeout')
 s,t,d,b=req('GET','/',authorized=False);emit('noauth_root_status',s)
 s,t,d,b=req('GET','/');emit('forwarded_root_status',s);emit('forwarded_root_type',t or 'none');emit('forwarded_root_disposition',d)
 parser=Page();parser.feed(b.decode('utf8','replace'))
 scripts=[urlsplit(x).path for x in parser.scripts if not urlsplit(x).scheme and not urlsplit(x).netloc and urlsplit(x).path.startswith('/') and not urlsplit(x).query]
 if scripts:
  s,t,d,b=req('GET',scripts[0]);emit('forwarded_js_status',s);emit('forwarded_js_type',t or 'none');emit('forwarded_js_disposition',d)
 s,t,d,b=req('GET','/session');emit('forwarded_sessions_status',s)
 sessions=json.loads(b)
 if not isinstance(sessions,list) or not sessions:return
 item=sessions[0];sid=item.get('id','');directory=item.get('directory','')
 if not isinstance(sid,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',sid):return
 s,t,d,_=req('GET','/session/'+sid);emit('forwarded_api_session_status',s);emit('forwarded_api_session_type',t or 'none');emit('forwarded_api_session_disposition',d)
 if isinstance(directory,str) and directory.startswith('/workspaces/'):
  encoded=base64.urlsafe_b64encode(directory.encode()).decode().rstrip('=')
  s,t,d,_=req('GET','/'+encoded+'/session/'+sid);emit('forwarded_ui_session_status',s);emit('forwarded_ui_session_type',t or 'none');emit('forwarded_ui_session_disposition',d)
 s,t,d,_=req('POST','/session/'+sid+'/prompt_async',body=b'{');emit('forwarded_malformed_prompt_status',s)
if __name__=='__main__':
 try:main()
 except Exception as e:emit('forwarded_probe_error',type(e).__name__)
