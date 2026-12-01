#!/usr/bin/env python3
"""Start one isolated, browser-only gateway; do not modify OpenCode."""
import base64, http.client, json, os, pathlib, shutil, socket, subprocess, time
from urllib.parse import urlencode

ORIGIN = "https://special-halibut-777qqxv64w662xqgv-4097.app.github.dev"
ROOT = pathlib.Path(__file__).resolve().parent
def request(port, path, method="GET", headers=None, body=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        return r.status, dict((k.lower(),v) for k,v in r.getheaders()), r.read(65536)
    finally:
        c.close()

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
    with (ROOT/"gateway.log").open("xb") as log:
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
        s,h,b=request(4097,"/__oc_login","POST",{"Origin":ORIGIN,"Content-Type":"application/x-www-form-urlencoded"},urlencode({"password":pw.decode()}))
        if s!=303 or "set-cookie" not in h: raise ValueError("login failed")
        cookie=h["set-cookie"].split(";")[0]
        s,h,b=request(4097,"/global/health",headers={"Cookie":cookie})
        if s!=200 or json.loads(b).get("healthy") is not True: raise ValueError("proxied health failed")
        s,h,b=request(4097,"/",headers={"Cookie":cookie})
        if s!=200 or not h.get("content-type","").startswith("text/html") or not b: raise ValueError("proxied UI failed")
        print(json.dumps({"status":"LOCAL_GATEWAY_PASS","gateway_pid":child.pid,"port":4097,"login_page":200,"unauthenticated_api":401,"proxied_health":200,"proxied_ui":200}))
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
