#!/usr/bin/env python3
"""External verification of the PUBLIC gateway exactly as the mobile app sees it.

Runs on the Actions runner (or locally against 127.0.0.1). Checks, in order:
  1. Basic auth (mobile path)          -> 200 + {"healthy":true}
  2. unauthenticated request           -> 401 from the gateway (NOT 302 GitHub wall)
  3. SSE /event with Basic             -> 200 text/event-stream + first event/keep-alive
  4. brute force (6 wrong passwords)   -> 429 (throttled)
  5. owner password after the 429      -> 200 (protection cannot lock the owner out)

Usage:
  verify-public.py --url https://<cs>-4097.app.github.dev   # password from GATEWAY_PASSWORD
  verify-public.py --url http://127.0.0.1:4097 --password test-password-123
Exit code 0 only if every check passes.
"""
import argparse, base64, http.client, json, os, socket, ssl, sys, time


def split_url(url):
    scheme, rest = url.split("://", 1)
    host_part, _, path = rest.partition("/")
    host, _, port = host_part.partition(":")
    insecure = scheme == "http"
    return host, int(port) if port else (443 if not insecure else 80), "/" + path if path else "", insecure


def connect(host, port, insecure, timeout=20):
    if insecure:
        return http.client.HTTPConnection(host, port, timeout=timeout)
    ctx = ssl.create_default_context()
    return http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)


def basic(user, pw):
    return "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()


def get(url, path, headers=None, timeout=20, method="GET", body=None):
    host, port, base_path, insecure = split_url(url)
    c = connect(host, port, insecure, timeout)
    try:
        c.request(method, base_path.rstrip("/") + path, body=body, headers=headers or {})
        r = c.getresponse()
        body = r.read(65536)
        headers_out = {k.lower(): v for k, v in r.getheaders()}
        headers_out["all-set-cookie"] = [v for k, v in r.getheaders() if k.lower() == "set-cookie"]
        return r.status, headers_out, body
    finally:
        try:
            c.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--user", default="opencode")
    ap.add_argument("--password")
    ap.add_argument("--password-file")
    ap.add_argument("--sse-timeout", dest="sse_timeout", type=int, default=30)
    args = ap.parse_args()

    pw = args.password or os.environ.get("GATEWAY_PASSWORD") or os.environ.get("OPENCODE_SERVER_PASSWORD")
    if not pw and args.password_file:
        pw = open(args.password_file, "r", encoding="utf-8").read().strip()
    if not pw:
        print("[FAIL] no password supplied")
        return 2

    auth = basic(args.user, pw)
    # A newly opened Codespaces tunnel can return temporary empty 404 responses
    # while its public routing propagates. Do not weaken the mandatory tests:
    # require three consecutive authenticated upstream health responses AND
    # gateway Basic challenges before running the complete verification suite.
    if args.url.startswith("https://"):
        deadline = time.monotonic() + 360  # bounded propagation grace after a cold Codespace start
        consecutive = 0
        while time.monotonic() < deadline:
            try:
                s, h, b = get(args.url, "/global/health", {"Authorization": auth}, timeout=8)
                u, uh, _ = get(args.url, "/global/health", timeout=8)
                ready = (s == 200 and h.get("x-oc-upstream-response") == "1"
                         and json.loads(b).get("healthy") is True
                         and u == 401 and "location" not in uh
                         and uh.get("www-authenticate", "").lower().startswith("basic "))
                consecutive = consecutive + 1 if ready else 0
                print(f"[READINESS] authenticated={s} unauthenticated={u} consecutive={consecutive}/3", flush=True)
            except Exception as e:
                consecutive = 0
                print(f"[READINESS] {type(e).__name__}; retrying", flush=True)
            if consecutive >= 3:
                break
            time.sleep(5)
        if consecutive < 3:
            print("[FAIL] Public tunnel readiness not confirmed; rollback required")
            print("PUBLIC_VERIFY_FAIL")
            return 1
    results = []

    # 1. Mobile path: Basic auth must be proxied.
    try:
        s, h, b = get(args.url, "/global/health", {"Authorization": auth})
        healthy = s == 200 and json.loads(b).get("healthy") is True
    except Exception as e:
        s, h, b, healthy = 0, {}, b"", False
        print(f"  health error: {type(e).__name__}: {e}")
    results.append(("1 Basic health 200", healthy, f"status={s}"))

    # 2. Unauthenticated must be the gateway's 401, not a GitHub redirect (0 KB symptom).
    try:
        s, h, b = get(args.url, "/global/health")
        denied = s == 401 and "location" not in h
        detail = f"status={s} location={h.get('location', '')[:60]!r} www={h.get('www-authenticate', '')[:40]!r}"
    except Exception as e:
        denied, detail = False, f"error {type(e).__name__}"
    results.append(("2 unauthenticated -> 401 (no GitHub wall)", denied, detail))

    # 3. SSE must stream for the app.
    sse_ok, sse_detail = False, "not attempted"
    try:
        host, port, base_path, insecure = split_url(args.url)
        c = connect(host, port, insecure, timeout=args.sse_timeout)
        c.request("GET", base_path.rstrip("/") + "/event",
                  headers={"Authorization": auth, "Accept": "text/event-stream"})
        r = c.getresponse()
        ct = (r.getheader("Content-Type") or "")
        seen = b""
        if r.status == 200 and "text/event-stream" in ct:
            t0 = time.time()
            while time.time() - t0 < args.sse_timeout:
                try:
                    line = r.readline(4096)
                except (TimeoutError, socket.timeout):
                    break
                if not line:
                    break
                seen += line
                if b"data:" in line or b": oc-keepalive" in line:
                    break
        sse_ok = r.status == 200 and "text/event-stream" in ct and (b"data:" in seen or b": oc-keepalive" in seen)
        sse_detail = f"status={r.status} ct={ct} first_event_present={sse_ok}"
        c.close()
    except Exception as e:
        sse_detail = f"error {type(e).__name__}: {e}"
    results.append(("3 SSE /event streams", sse_ok, sse_detail))

    # 4. Brute force must be throttled.
    last = 0
    for i in range(6):
        try:
            s, h, b = get(args.url, "/global/health", {"Authorization": basic(args.user, f"wrong-{i}-{time.time()}")}, timeout=15)
            last = s
        except Exception:
            last = 0
    results.append(("4 brute force throttled (429)", last == 429, f"last_status={last}"))

    # 5. The owner must still get in right after the lockout (no self-DoS).
    try:
        s, h, b = get(args.url, "/global/health", {"Authorization": auth})
        owner_ok = s == 200
    except Exception:
        s, owner_ok = 0, False
    results.append(("5 owner access under lockout", owner_ok, f"status={s}"))

    # Required browser-native Basic entry point, including session cookie.
    try:
        st, hdr, _ = get(args.url, "/__oc_browser_login")
        challenge = st == 401 and "basic" in hdr.get("www-authenticate", "").lower()
        results.append(("6 browser Basic challenge", challenge, f"status={st}"))
        st, hdr, _ = get(args.url, "/__oc_browser_login", {"Authorization": auth})
        sc = next((c.split(";")[0] for c in hdr.get("all-set-cookie", []) if c.startswith("__Host-oc_browser=")), None)
        login_ok = st == 303 and hdr.get("location") == "/" and bool(sc)
        cookie_ok = False
        if login_ok:
            hs, _, hb = get(args.url, "/global/health", {"Cookie": sc})
            ui, uh, ub = get(args.url, "/", {"Cookie": sc, "Accept": "text/html"})
            cookie_ok = hs == 200 and json.loads(hb).get("healthy") is True and ui == 200 and "text/html" in uh.get("content-type", "") and bool(ub) and b"__oc_browser_login" not in ub
        results.append(("7 browser Basic login and UI", login_ok and cookie_ok, f"login_status={st} cookie_ui={cookie_ok}"))
        if login_ok and cookie_ok:
            route = "/__oc_readonly_diagnostic_nonexistent_20261202"
            # Local launcher already compares the route with the actual upstream.
            # Public Basic POST without fetch metadata is not an upstream baseline:
            # tunnel origin rewriting can reject it before forwarding.
            baseline, bh, _ = get(args.url, route, {"Authorization":auth,"Content-Type":"application/json"}, method="POST", body="{}")
            print(f"[DIAGNOSTIC] native Basic POST: status={baseline} upstream={bh.get('x-oc-upstream-response') == '1'}")
            for label, oo in (("expected",args.url.rstrip("/")), ("missing",None)):
                hh = {"Cookie":sc,"Content-Type":"application/json","Sec-Fetch-Site":"same-origin"}
                if oo is not None: hh["Origin"] = oo
                code, ph, _ = get(args.url, route, hh, method="POST", body="{}")
                forwarded = ph.get("x-oc-upstream-response") == "1"
                results.append(("9 browser POST "+label, code == 200 and forwarded, f"status={code} upstream={forwarded}"))
            hh = {"Cookie":sc,"Content-Type":"application/json","Sec-Fetch-Site":"cross-site","Origin":"https://foreign.invalid"}
            code, ch, _ = get(args.url, route, hh, method="POST", body="{}")
            # Codespaces may reject cross-origin requests before they reach our
            # gateway (401), while the gateway itself returns 403. In either
            # case the request must not reach OpenCode. Local CSRF tests still
            # require the gateway's own explicit 403.
            forwarded = ch.get("x-oc-upstream-response") == "1"
            results.append(("10 browser cross-site POST denied", code in (401, 403) and not forwarded, f"status={code} upstream={forwarded}"))
    except Exception as e:
        results.append(("7 browser Basic login and UI", False, f"error={type(e).__name__}"))

    # Browser form POST and session-cookie round trip over the public tunnel.
    import re
    from urllib.parse import urlencode
    for browser_origin in (None, "null"):
        form_ok, detail = False, "not attempted"
        try:
            status, hdr, body = get(args.url, "/__oc_login")
            nonce = re.search(rb'name="csrf" value="([0-9a-f]{64})"', body)
            csrf_cookie = next((c.split(";")[0] for c in hdr.get("all-set-cookie", []) if c.startswith("__Host-oc_login=")), None)
            if status != 200 or not nonce or not csrf_cookie:
                raise ValueError("form challenge unavailable")
            headers = {"Content-Type": "application/x-www-form-urlencoded", "Cookie": csrf_cookie}
            if browser_origin is not None: headers["Origin"] = browser_origin
            status, hdr, _ = get(args.url, "/__oc_login", headers, method="POST",
                                 body=urlencode({"csrf": nonce.group(1).decode(), "password": pw}))
            session_cookie = next((c.split(";")[0] for c in hdr.get("all-set-cookie", []) if c.startswith("__Host-oc_browser=")), None)
            if status == 303 and session_cookie:
                hs, _, hb = get(args.url, "/global/health", {"Cookie": session_cookie})
                form_ok = hs == 200 and json.loads(hb).get("healthy") is True
            detail = f"form_status={status} cookie_auth={form_ok}"
        except Exception as e:
            detail = f"error={type(e).__name__}"
        # HTML form is not the supported iPhone entry point. Both variants remain
        # visible diagnostics; the Basic login, cookie UI, browser POST and CSRF
        # denial above are mandatory. Do not claim an unsuccessful form works.
        print(f"[DIAGNOSTIC] legacy form {'missing' if browser_origin is None else 'null'} Origin: {'PASS' if form_ok else 'NOT SUPPORTED'} {detail}")

    ok = True
    for name, passed, detail in results:
        print(f"[{'PASS' if passed else 'FAIL'}] {name} {detail}")
        ok = ok and passed
    print("PUBLIC_VERIFY_" + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
