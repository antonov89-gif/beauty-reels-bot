#!/usr/bin/env python3
"""Read-only health checks. No inference, no session creation, no provider credentials in output."""
import base64, http.client, json, os, sys
from urllib.parse import urlsplit

PROBE = "/__oc_readonly_diagnostic_nonexistent_20261202"
def req(base, path, method="GET", headers=None, body=None):
    u = urlsplit(base)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    c = cls(u.hostname, u.port, timeout=8)
    try:
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        raw = r.read(2 * 1024 * 1024)
        return r.status, r.getheaders(), raw
    finally:
        c.close()

def basic(pw):
    return "Basic " + base64.b64encode(("opencode:" + pw).encode()).decode()

def probe(label, base, path, method="GET", headers=None, body=None):
    try:
        status, _, raw = req(base, path, method, headers, body)
        msg = raw[:200].decode(errors="replace").strip()
        reasons = {"Invalid request origin", "Cross-site request refused", "Gateway login required", "OpenCode unavailable"}
        print(label + ": HTTP " + str(status) + (" (" + msg + ")" if msg in reasons else ""))
        return status, raw
    except Exception as e:
        print(label + ": " + type(e).__name__)
        return 0, b""

def model_count(raw):
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict) and isinstance(obj.get("data"), list):
            return len(obj["data"])
    except Exception:
        pass
    return "unknown"

def local():
    base = "http://127.0.0.1:4096"
    pw = os.environ.get("OPENCODE_SERVER_PASSWORD")
    if pw:
        auth = {"Authorization": basic(pw)}
        probe("OpenCode local health", base, "/global/health", headers=auth)
        st, raw = probe("OpenCode provider catalog", base, "/provider", headers=auth)
        if st == 200:
            try:
                o = json.loads(raw)
                providers = o.get("all", []) if isinstance(o, dict) else []
                matching = [p for p in providers if isinstance(p, dict) and "freellm" in str(p.get("id", "")).lower()]
                connected = o.get("connected", []) if isinstance(o, dict) else []
                print("FreeLLMAPI provider in OpenCode catalog:", bool(matching))
                print("FreeLLMAPI connected:", any("freellm" in str(x).lower() for x in connected))
                print("FreeLLMAPI catalog model count:", sum(len(p.get("models", {})) for p in matching))
            except Exception:
                print("Provider catalog shape unavailable")
        probe("Local POST routing baseline (nonexistent path)", base, PROBE, "POST", {**auth,"Content-Type":"application/json"}, "{}")
    else:
        print("Saved OpenCode credentials unavailable")
    st, raw = probe("FreeLLMAPI local model catalog", "http://127.0.0.1:3001", "/v1/models")
    if st == 200:
        print("FreeLLMAPI returned model count:", model_count(raw))
    print("No inference or session creation attempted.")

def external():
    base = os.environ["GATEWAY_ORIGIN"].rstrip("/")
    pw = os.environ.get("GATEWAY_PASSWORD")
    if not pw:
        print("Gateway credential unavailable")
        return
    auth = {"Authorization":basic(pw)}
    probe("Public authenticated health", base, "/global/health", headers=auth)
    try:
        status, headers, _ = req(base, "/__oc_browser_login", headers=auth)
        cookie = next((v.split(";")[0] for k,v in headers if k.lower()=="set-cookie" and v.startswith("__Host-oc_browser=")), None)
    except Exception as e:
        print("Browser login probe:", type(e).__name__)
        return
    print("Browser login status:", status)
    if not cookie or status != 303:
        return
    probe("Browser cookie health", base, "/global/health", headers={"Cookie":cookie})
    for label, origin in [("expected Origin",base),("missing Origin",None),("null Origin","null")]:
        h = {"Cookie":cookie, "Content-Type":"application/json", "Sec-Fetch-Site":"same-origin"}
        if origin is not None:
            h["Origin"]=origin
        probe("Browser POST "+label+" (nonexistent path)",base,PROBE,"POST",h,"{}")
    probe("Native Basic POST (nonexistent path)",base,PROBE,"POST",{**auth,"Content-Type":"application/json"},"{}")
    print("Only authenticated health and nonexistent POST routes were tested; no inference.")

if __name__=="__main__":
    local() if len(sys.argv)>1 and sys.argv[1]=="local" else external()
