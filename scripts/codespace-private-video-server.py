#!/usr/bin/env python3
"""Short-lived loopback-only server for one existing file, protected by existing Basic auth."""
import base64,hmac,http.server,os,re,shlex,stat,time
from pathlib import Path
PORT=38765;PATH='/workspaces/codespaces-blank/state/shorts_test.mp4';END=time.monotonic()+3600
p=Path.home()/'.config/opencode-server.env'
if p.is_symlink() or not p.is_file() or p.stat().st_mode & 0o077:raise SystemExit(1)
values=[shlex.split(x.partition('=')[2]) for x in p.read_text().splitlines() if x.startswith('OPENCODE_SERVER_PASSWORD=')]
if len(values)!=1 or len(values[0])!=1 or not values[0][0]:raise SystemExit(1)
auth='Basic '+base64.b64encode(('opencode:'+values[0][0]).encode()).decode()
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def serve(self,head=False):
  if not hmac.compare_digest(self.headers.get('Authorization',''),auth):
   self.send_response(401);self.send_header('WWW-Authenticate','Basic realm="Private video"');self.send_header('Content-Length','0');self.end_headers();return
  if self.path!='/shorts_test.mp4':self.send_error(404);return
  try:
   fd=os.open(PATH,os.O_RDONLY|os.O_NOFOLLOW);f=os.fdopen(fd,'rb');s=os.fstat(fd)
   if not stat.S_ISREG(s.st_mode) or not 0<s.st_size<50000000:f.close();self.send_error(404);return
   with f:
    start,end=0,s.st_size-1;rangeval=self.headers.get('Range');partial=False
    if rangeval:
     m=re.fullmatch(r'bytes=(\d*)-(\d*)',rangeval.strip())
     if not m or not (m.group(1) or m.group(2)):self.send_error(416);return
     if m.group(1):start=int(m.group(1));end=int(m.group(2)) if m.group(2) else end
     else:start=max(0,s.st_size-int(m.group(2)))
     end=min(end,s.st_size-1)
     if start>end or start>=s.st_size:self.send_error(416);return
     partial=True
    self.send_response(206 if partial else 200);self.send_header('Content-Type','video/mp4');self.send_header('Accept-Ranges','bytes');self.send_header('Content-Length',str(end-start+1));self.send_header('Cache-Control','private, no-store');self.send_header('X-Content-Type-Options','nosniff')
    if partial:self.send_header('Content-Range',f'bytes {start}-{end}/{s.st_size}')
    self.end_headers()
    if not head:
     f.seek(start);remaining=end-start+1
     while remaining:
      data=f.read(min(65536,remaining))
      if not data:break
      self.wfile.write(data);remaining-=len(data)
  except (OSError,ConnectionError):return
 def do_GET(self):self.serve()
 def do_HEAD(self):self.serve(True)
http.server.ThreadingHTTPServer.daemon_threads=True
with http.server.ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as server:
 server.timeout=1
 while time.monotonic()<END:server.handle_request()
