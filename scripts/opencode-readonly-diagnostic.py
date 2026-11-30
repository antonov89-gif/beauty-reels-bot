#!/usr/bin/env python3
"""No mutations or model calls. Emit only bounded, non-sensitive diagnostics."""
import base64, http.client, json, os, re, shutil, subprocess
from html.parser import HTMLParser
from urllib.parse import urlsplit

def emit(k,v):
    v = str(v) or 'none'
    print(k + '=' + (v if re.fullmatch(r'[A-Za-z0-9_.+:/, -]{1,200}', v) else 'redacted'), flush=True)

p = shutil.which('opencode') or os.path.expanduser('~/.opencode/bin/opencode')
try:
    x = subprocess.run([p, '--version'], capture_output=True, text=True, timeout=8)
    version=x.stdout.strip()
    emit('installed_version', version if re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.]+)?', version) else 'unknown')
except Exception: emit('installed_version','unavailable')
emit('default_factory_dir_exists', os.path.isdir('/workspaces/youtube-content-factory'))
emit('gemini_secret_present', bool(os.environ.get('GEMINI_API_KEY','').strip()))
password=os.environ.get('OPENCODE_SERVER_PASSWORD','')
auth='Basic '+base64.b64encode(('opencode:'+password).encode()).decode() if password else ''
def req(port,path,authorized=True):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
    try:
        c.request('GET',path,headers={'Authorization':auth} if authorized and auth else {})
        r=c.getresponse();data=r.read(2_000_001);return r.status,r.getheader('Content-Type',''),r.getheader('Content-Disposition',''),data[:2_000_000]
    finally:c.close()
class Scripts(HTMLParser):
    def __init__(self): super().__init__();self.src=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=='script' and d.get('src'):self.src.append(d['src'])
try:
    emit('auth_config_present',bool(password))
    status,ct,cd,data=req(4096,'/')
    emit('root_status',status);emit('root_content_type',ct.split(';')[0]);emit('root_disposition',cd.split(';')[0] or 'none')
    parser=Scripts();parser.feed(data.decode('utf8','replace'))
    emit('root_html_signature',bool(re.search(br'<(?:!doctype\s+html|html|head|body)\b',data,re.I)))
    emit('root_script_count',len(parser.src))
    safe=[]
    for src in parser.src:
        u=urlsplit(src)
        if not u.scheme and not u.netloc and u.path.startswith('/') and not u.query and not u.fragment: safe.append(u.path)
    emit('local_script_candidates',len(safe))
    if safe:
        s,t,d,b=req(4096,safe[0]);emit('script_status',s);emit('script_content_type',t.split(';')[0]);emit('script_disposition',d.split(';')[0] or 'none');emit('script_nonempty',bool(b))
    s,ct,cd,b=req(4096,'/global/health');emit('health_status',s)
    try:
        h=json.loads(b); v=h.get('version',''); emit('server_version',v if isinstance(v,str) and re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.]+)?',v) else 'unknown')
    except Exception:emit('server_version','unknown')
    s,ct,cd,b=req(4096,'/session');emit('session_list_status',s);emit('session_content_type',ct.split(';')[0])
    for path in ['/doc','/openapi.json']:
        s,ct,cd,b=req(4096,path)
        try:
            obj=json.loads(b);paths=obj.get('paths',{});emit('openapi_status',s);emit('prompt_async_documented',any(re.search(r'/session/\{[^}]+\}/prompt_async$',p) and 'post' in v for p,v in paths.items() if isinstance(v,dict)));break
        except Exception:pass
    else:emit('openapi_status','unavailable')
except Exception as e:emit('opencode_error',type(e).__name__)
try:
    s,ct,cd,b=req(3001,'/v1/models',False);emit('freellmapi_models_status',s);emit('freellmapi_content_type',ct.split(';')[0])
except Exception as e:emit('freellmapi_error',type(e).__name__)
