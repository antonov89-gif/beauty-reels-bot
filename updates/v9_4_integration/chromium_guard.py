#!/usr/bin/python3
"""For isolated local Remotion jobs only: enforce browser security switches at exec."""
import hashlib,json,os,sys
from pathlib import Path
binary=os.environ.get('V94_CHROMIUM')
if not binary or not Path(binary).is_file():raise SystemExit('BLOCKED: V94_CHROMIUM must point to the locally verified browser')
expected=os.environ.get('V94_CHROMIUM_SHA256','')
h=hashlib.sha256()
with open(binary,'rb') as f:
    for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
if len(expected)!=64 or h.hexdigest()!=expected:raise SystemExit('BLOCKED: Chromium hash mismatch')
parent=os.environ.get('V94_PARENT_NETNS','')
if not parent or os.readlink('/proc/self/ns/net')==parent:raise SystemExit('BLOCKED: isolated network namespace required')
strip={'--allow-running-insecure-content','--disable-web-security','--disable-site-isolation-trials','--ignore-certificate-errors','--enable-unsafe-webgpu'}
args=[];removed=[]
for arg in sys.argv[1:]:
    key=arg.split('=',1)[0]
    if key in strip or key=='--disable-features':removed.append(key)
    else:args.append(arg)
if any(x.split('=',1)[0] in strip for x in args):raise SystemExit('blocked dangerous browser flags')
# Audit only switch names; no URLs, user data or secrets.
audit=os.environ.get('V94_CHROME_AUDIT')
if audit:
    fd=os.open(audit,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
    os.write(fd,(json.dumps({'removed':removed,'tls_errors_ignored':False,'web_security_disabled':False,'chromium_os_sandbox_disabled':'--no-sandbox' in args})+'\n').encode());os.close(fd)
os.execv(binary,[binary,*args])
