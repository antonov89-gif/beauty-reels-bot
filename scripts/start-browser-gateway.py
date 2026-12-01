#!/usr/bin/env python3
"""Start one isolated gateway (browser form + mobile Basic); do not modify OpenCode."""
import base64, http.client, json, os, pathlib, shutil, socket, subprocess, time
from urllib.parse import urlencode

ORIGIN = "https://special-halibut-777qqxv64w662xqgv-4097.app.github.dev"
ROOT = pathlib.Path(__file__).resolve().parent
def request(port, path, method="GET", headers=None, body=None, timeout=8):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        return r.status, dict((k.lower(),v) for k,v in r.getheaders()), r.read(65536)
    finally:
        c.close()

def sse_probe(port, path, headers, timeout=5):
    """Check first SSE event with limited wait; do NOT read infinite stream to EOF.
    Returns (status, headers_dict, first_event_bytes). Closes promptly."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        hdrs = dict((k.lower(), v) for k, v in r.getheaders())
        status = r.status
        if status != 200 or "text/event-stream" not in hdrs.get("content-type", ""):
            return status, hdrs, b""
        # Read lines until first data:/event: (skip keep-alive comments), max 10 lines.
        # readline() returns on newline; socket timeout bounds the wait.
        got = b""
        for _ in range(10):
            try:
                line = r.readline(4096)
            except (TimeoutError, socket.timeout):
                break
            except Exception:
                break
            if not line:
                break
            got += line
            if b"data:" in line or b"event:" in line:
                break
            if len(got) > 8192:
                break
        return status, hdrs, got
    finally:
        try:
            c.close()
        except Exception:
            pass

def main():
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1",4097)) == 0:
            raise ValueError("gateway port occupied")
    candidates=[]
    for p in pathlib.Path("/proc").iterdir():
        if not p.name.isdigit(): continue
        try:
            if (p/"comm").read_text().strip()!="opencode": continue
            if not any(x in (b"serve",b"web") for x in (p/"cmdline").read_bytes().split(b"\0")): continue
            e=dict(x.split(b"=",1) for x in (p/"environ").read_bytes().split(b"\0") if b"=" in x)
            pw=e.get(b"OPENCODE_SERVER_PASSWORD") or e.get(b"OPENCODE_PASSWORD")
            if pw: candidates.append((e.get(b"OPENCODE_SERVER_USERNAME",b"opencode"),pw))
        except (OSError,ValueError): continue
    if len(candidates)!=1: raise ValueError("expected one authenticated OpenCode")
    user,pw=candidates[0]
    auth="Basic "+base64.b64encode(user+b":"+pw).decode()
    status,_,body=request(4096,"/global/health",headers={"Authorization":auth})
    if status!=200 or json.loads(body).get("healthy") is not True: raise ValueError("OpenCode health not confirmed")
    node=shutil.which("node")
    if not node: raise ValueError("Node missing")
    env={"HOME":str(pathlib.Path.home()),"PATH":os.environ["PATH"],"GATEWAY_PORT":"4097","GATEWAY_ORIGIN":ORIGIN,
         "OPENCODE_SERVER_USERNAME":user.decode(),"OPENCODE_SERVER_PASSWORD":pw.decode()}
    # "ab" (append) instead of "xb": workflow uses fresh mktemp dir, but append is
    # safe if start is retried in same dir; "xb" would fail on retry with FileExistsError.
    with (ROOT/"gateway.log").open("ab") as log:
        child=subprocess.Popen([node,str(ROOT/"opencode-browser-gateway.js")],env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True,cwd=ROOT)
    try:
        for _ in range(20):
            if child.poll() is not None: raise ValueError("gateway exited")
            try:
                if request(4097,"/__oc_gateway_health")[0]==200: break
            except OSError: pass
            time.sleep(.5)
        else: raise ValueError("gateway unavailable")
        s,h,b=request(4097,"/",headers={"Accept":"text/html"})
        if s!=200 or b"__oc_login" not in b: raise ValueError("login page failed")
        if request(4097,"/global/health")[0]!=401: raise ValueError("unauthenticated API not denied")
        # Wrong Basic must be 401 with WWW-Authenticate (mobile app prompt), not login page
        s,h,b=request(4097,"/global/health",headers={"Authorization":"Basic "+base64.b64encode(b"opencode:wrong").decode()})
        if s!=401 or "basic" not in h.get("www-authenticate","").lower(): raise ValueError("wrong Basic not challenged")
        # Mobile app: valid Basic without cookie must proxy (no form login needed)
        s,h,b=request(4097,"/global/health",headers={"Authorization":auth})
        if s!=200 or json.loads(b).get("healthy") is not True: raise ValueError("mobile Basic health failed")
        s,h,b=request(4097,"/session",headers={"Authorization":auth})
        if s!=200: raise ValueError("mobile Basic session failed")
        # SSE: probe first event only (infinite stream must not be read to EOF)
        s,h,first=sse_probe(4097,"/event",{"Authorization":auth,"Accept":"text/event-stream"})
        if s!=200 or "text/event-stream" not in h.get("content-type","") or b"data:" not in first: raise ValueError("mobile SSE failed")
        s,h,b=request(4097,"/__oc_login","POST",{"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"},urlencode({"password":pw.decode()}))
        if s!=303 or "set-cookie" not in h: raise ValueError("login failed")
        cookie=h["set-cookie"].split(";")[0]
        s,h,b=request(4097,"/global/health",headers={"Cookie":cookie})
        if s!=200 or json.loads(b).get("healthy") is not True: raise ValueError("proxied health failed")
        s,h,b=request(4097,"/",headers={"Cookie":cookie})
        if s!=200 or not h.get("content-type","").startswith("text/html") or not b: raise ValueError("proxied UI failed")
        s,h,first=sse_probe(4097,"/event",{"Cookie":cookie,"Accept":"text/event-stream"})
        if s!=200 or "text/event-stream" not in h.get("content-type","") or b"data:" not in first: raise ValueError("browser SSE failed")
        print(json.dumps({"status":"LOCAL_GATEWAY_PASS","gateway_pid":child.pid,"port":4097,"login_page":200,"unauthenticated_api":401,"wrong_basic_challenge":401,"mobile_health":200,"mobile_session":200,"mobile_sse":200,"proxied_health":200,"proxied_ui":200,"browser_sse":200}))
    except BaseException:
        child.terminate()
        try: child.wait(timeout=5)
        except subprocess.TimeoutExpired: child.kill(); child.wait()
        raise

if __name__=="__main__":
    try: main()
    except Exception as e:
        print(json.dumps({"status":"BLOCKED","error_type":type(e).__name__}))
        raise SystemExit(2)
