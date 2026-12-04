#!/usr/bin/env python3
"""Start ONE isolated gateway (browser form + mobile Basic). Never touches OpenCode.

Why this version exists: the gateway used to be started inside the `gh codespace ssh`
session. In a systemd-based Codespace every SSH session owns a transient scope, and when
that session ends the scope is stopped with KillMode=control-group - which kills even
`setsid` children. Result: `LOCAL_GATEWAY_PASS` (tests run inside the session), then the
process is gone, port 4097 never appears in the tunnel, and CI reports
"Gateway forwarding not confirmed".

Fix: run the gateway as a *systemd user service* (same proven approach as
scripts/codespace-apply.sh for the OpenCode guardian) so it lives outside any SSH
session scope. `setsid` is kept only as a fallback when `systemctl --user` is unusable.

Testability: SYSTEMCTL_BIN / LOGINCTL_BIN can be overridden (tests inject stubs).
"""
import argparse, base64, http.client, json, os, pathlib, shutil, socket, subprocess, sys, time
from urllib.parse import urlencode

CS = os.environ.get("CODESPACE_NAME", "special-halibut-777qqxv64w662xqgv")
ORIGIN = os.environ.get("GATEWAY_ORIGIN") or f"https://{CS}-4097.app.github.dev"
ROOT = pathlib.Path(__file__).resolve().parent
UNIT = "opencode-browser-gateway.service"
HOME = pathlib.Path.home()
SECRETS = HOME / ".config" / "opencode-browser-gateway.env"
SYSTEMCTL = os.environ.get("SYSTEMCTL_BIN", "systemctl")
LOGINCTL = os.environ.get("LOGINCTL_BIN", "loginctl")


def request(port, path, method="GET", headers=None, body=None, timeout=8):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), r.read(65536)
    finally:
        c.close()


def sse_probe(port, path, headers, timeout=5):
    """Check first SSE event with limited wait; do NOT read infinite stream to EOF."""
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        hdrs = dict((k.lower(), v) for k, v in r.getheaders())
        status = r.status
        if status != 200 or "text/event-stream" not in hdrs.get("content-type", ""):
            return status, hdrs, b""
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


def run(cmd, **kw):
    kw.setdefault("timeout", 20)
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def systemd_available():
    if not shutil.which(SYSTEMCTL):
        return False
    try:
        return run([SYSTEMCTL, "--user", "show-environment"]).returncode == 0
    except OSError:
        return False


def unit_state():
    if not systemd_available():
        return ""
    r = run([SYSTEMCTL, "--user", "is-active", UNIT])
    return (r.stdout or "").strip()


def unit_pid():
    if not systemd_available():
        return None
    r = run([SYSTEMCTL, "--user", "show", "-p", "MainPID", "--value", UNIT])
    val = (r.stdout or "").strip()
    return int(val) if val.isdigit() and int(val) > 1 else None


NODE_NAMES = {"node", "nodejs", "node.exe"}
GATEWAY_NAME = "opencode-browser-gateway.js"


def scan_pid():
    """Find OUR gateway process by exact executable + exact script path + owner.

    Round 7: no substring/endswith matching on the command line. A process qualifies only
    if it belongs to this uid, runs a Node.js binary, and has an absolute argument whose
    basename is exactly `opencode-browser-gateway.js`, which exists, is a regular file,
    is owned by this uid and lives under $HOME.
    """
    uid, me = os.getuid(), os.getpid()
    home = os.path.realpath(str(HOME))
    for p in pathlib.Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        pid = int(p.name)
        if pid == me:
            continue
        try:
            if p.stat().st_uid != uid:
                continue
            exe = os.path.realpath(os.readlink(p / "exe"))
            if os.path.basename(exe) not in NODE_NAMES:
                continue
            argv = [a.decode("utf-8", "replace") for a in (p / "cmdline").read_bytes().split(b"\0") if a]
        except OSError:
            continue
        if not argv:
            continue
        if os.path.isabs(argv[0]) and os.path.realpath(argv[0]) != exe:
            continue
        for arg in argv[1:]:
            if not arg.startswith("/") or os.path.basename(arg) != GATEWAY_NAME:
                continue
            script = os.path.realpath(arg)
            try:
                st = os.stat(script)
            except OSError:
                break
            if not os.path.isfile(script) or st.st_uid != uid:
                break
            if not script.startswith(home.rstrip("/") + "/"):
                break
            return pid
    return None


def gateway_healthy(expect_pid=None):
    try:
        s, _, b = request(4097, "/__oc_gateway_health", timeout=5)
        if s != 200:
            return False
        j = json.loads(b)
        if j.get("gateway") is not True:
            return False
        return expect_pid is None or j.get("pid") == expect_pid
    except Exception:
        return False


def stop_gateway():
    """Stop only our gateway (systemd unit first, then cmdline kill). Never OpenCode."""
    if systemd_available():
        run([SYSTEMCTL, "--user", "stop", UNIT])
        run([SYSTEMCTL, "--user", "disable", UNIT])
    pid = scan_pid()
    if pid:
        try:
            os.kill(pid, 15)
        except OSError:
            pass
    for _ in range(20):
        if not gateway_healthy() and scan_pid() is None:
            break
        time.sleep(0.25)


def write_secrets(env):
    SECRETS.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for k, v in env.items():
        lines.append(f"{k}='{str(v).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'")
    SECRETS.write_text("\n".join(lines) + "\n")
    SECRETS.chmod(0o600)


def launch_systemd(env, node):
    """Install a systemd user unit; it is outside the SSH session scope, so it survives."""
    write_secrets(env)
    udir = HOME / ".config" / "systemd" / "user"
    udir.mkdir(parents=True, exist_ok=True)
    unit = "\n".join([
        "[Unit]",
        "Description=OpenCode browser/mobile gateway (127.0.0.1 OpenCode -> 0.0.0.0:4097)",
        "After=network.target",
        "StartLimitIntervalSec=60",
        "StartLimitBurst=3",
        "",
        "[Service]",
        "Type=simple",
        f"EnvironmentFile={SECRETS}",
        f"WorkingDirectory={ROOT}",
        f"ExecStart={node} {ROOT / 'opencode-browser-gateway.js'}",
        "Restart=on-failure",
        "RestartSec=3",
        f"StandardOutput=append:{ROOT / 'gateway.log'}",
        f"StandardError=append:{ROOT / 'gateway.log'}",
        "",
        "[Install]",
        "WantedBy=default.target",
        "",
    ])
    (udir / UNIT).write_text(unit)
    for args in (["daemon-reload"], ["start", UNIT]):
        if run([SYSTEMCTL, "--user", *args]).returncode != 0:
            raise ValueError("gateway systemd launch failed")
    # Keep the user manager alive between SSH sessions; best effort (may need polkit).
    try:
        run([LOGINCTL, "enable-linger", os.environ.get("USER") or "codespace"], timeout=15)
    except Exception:
        pass
    return "systemd"


def launch_setsid(env, node):
    """Fallback: detached process in its own session (works only if no session-scope kill)."""
    e = {"HOME": str(HOME), "PATH": os.environ["PATH"], **env}
    with (ROOT / "gateway.log").open("ab") as log:
        subprocess.Popen([node, str(ROOT / "opencode-browser-gateway.js")], env=e,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         start_new_session=True, cwd=ROOT)
    return "setsid"


def wait_listen(timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        if gateway_healthy():
            return True
        time.sleep(0.5)
    return False


def check_opencode():
    """Read the OpenCode password from the running process environ (never from disk)."""
    candidates = []
    for p in pathlib.Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            if (p / "comm").read_text().strip() != "opencode":
                continue
            if not any(x in (b"serve", b"web") for x in (p / "cmdline").read_bytes().split(b"\0")):
                continue
            e = dict(x.split(b"=", 1) for x in (p / "environ").read_bytes().split(b"\0") if b"=" in x)
            pw = e.get(b"OPENCODE_SERVER_PASSWORD") or e.get(b"OPENCODE_PASSWORD")
            if pw:
                candidates.append((e.get(b"OPENCODE_SERVER_USERNAME", b"opencode"), pw))
        except (OSError, ValueError):
            continue
    if len(candidates) != 1:
        raise ValueError("expected one authenticated OpenCode")
    return candidates[0]


def local_tests(user: bytes, pw: bytes):
    """Full in-place verification; returns the summary dict or raises."""
    auth = "Basic " + base64.b64encode(user + b":" + pw).decode()
    # 4097 uses the front door when configured; 4096 always uses the OpenCode password.
    front = (os.environ.get("GATEWAY_PASSWORD") or "").strip() or pw.decode()
    front_auth = "Basic " + base64.b64encode(user + b":" + front.encode()).decode()
    s, _, b = request(4096, "/global/health", headers={"Authorization": auth})
    if s != 200 or json.loads(b).get("healthy") is not True:
        raise ValueError("OpenCode health not confirmed")
    s, h, b = request(4097, "/", headers={"Accept": "text/html"})
    if s != 200 or b"__oc_login" not in b:
        raise ValueError("login page failed")
    if h.get("referrer-policy", "").lower() != "same-origin":
        raise ValueError("LOGIN_REFERRER_POLICY_INVALID")
    import re
    def form_challenge():
        code, hdr, body = request(4097, "/__oc_login", headers={"Accept": "text/html"})
        match = re.search(rb'name="csrf" value="([0-9a-f]{64})"', body)
        if code != 200 or not match or not hdr.get("set-cookie", "").startswith("__Host-oc_login="):
            raise ValueError("LOGIN_CHALLENGE_MISSING")
        return match.group(1).decode(), hdr["set-cookie"].split(";")[0]
    def submit_form(nonce, challenge_cookie, browser_origin=None, site=None):
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Cookie": challenge_cookie}
        if browser_origin is not None: headers["Origin"] = browser_origin
        if site is not None: headers["Sec-Fetch-Site"] = site
        return request(4097, "/__oc_login", "POST", headers,
                       urlencode({"csrf": nonce, "password": front}))
    nonce, challenge_cookie = form_challenge()
    for bad_origin, bad_site in (("https://invalid.example", None), (None, "cross-site")):
        if submit_form(nonce, challenge_cookie, bad_origin, bad_site)[0] != 403:
            raise ValueError("LOGIN_ORIGIN_GUARD_FAILED")
    if submit_form(nonce, "", "null")[0] != 403:
        raise ValueError("LOGIN_COOKIE_GUARD_FAILED")
    if submit_form("0" * 64, challenge_cookie, ORIGIN)[0] != 403:
        raise ValueError("LOGIN_TOKEN_GUARD_FAILED")
    if request(4097, "/global/health")[0] != 401:
        raise ValueError("unauthenticated API not denied")
    # Client errors must not be able to lock the owner out of the mobile path:
    # wrong Basic -> 401 challenge (not login page, not 429 for a fresh IP).
    s, h, b = request(4097, "/global/health",
                      headers={"Authorization": "Basic " + base64.b64encode(b"opencode:wrong").decode()})
    if s not in (401, 429):
        raise ValueError("wrong Basic not rejected")
    if s == 401 and "basic" not in h.get("www-authenticate", "").lower():
        raise ValueError("wrong Basic lacks challenge")
    # Mobile app: valid Basic, no cookie.
    s, h, b = request(4097, "/global/health", headers={"Authorization": front_auth})
    if s != 200 or json.loads(b).get("healthy") is not True:
        raise ValueError("mobile Basic health failed")
    if request(4097, "/session", headers={"Authorization": front_auth})[0] != 200:
        raise ValueError("mobile Basic session failed")
    s, h, first = sse_probe(4097, "/event", {"Authorization": front_auth, "Accept": "text/event-stream"})
    if s != 200 or "text/event-stream" not in h.get("content-type", "") or b"data:" not in first:
        raise ValueError("mobile SSE failed")
    # Browser-native Basic entry point (no POST or Origin required).
    code, hdr, _ = request(4097, "/__oc_browser_login")
    if code != 401 or "basic" not in hdr.get("www-authenticate", "").lower():
        raise ValueError("BROWSER_BASIC_CHALLENGE_FAILED")
    if request(4097, "/__oc_browser_login", headers={"Authorization": front_auth, "Sec-Fetch-Site": "cross-site"})[0] != 403:
        raise ValueError("BROWSER_BASIC_CROSS_SITE_FAILED")
    code, hdr, _ = request(4097, "/__oc_browser_login", headers={"Authorization": front_auth})
    if code != 303 or hdr.get("location") != "/" or not hdr.get("set-cookie", "").startswith("__Host-oc_browser="):
        raise ValueError("BROWSER_BASIC_LOGIN_FAILED")
    browser_cookie = hdr["set-cookie"].split(";")[0]
    if request(4097, "/global/health", headers={"Cookie": browser_cookie})[0] != 200:
        raise ValueError("BROWSER_BASIC_COOKIE_FAILED")
    # Browser form path: exact, missing and opaque Origin.
    for browser_origin in (ORIGIN, None, "null"):
        nonce, challenge_cookie = form_challenge()
        s, h, b = submit_form(nonce, challenge_cookie, browser_origin)
        if s != 303 or not h.get("set-cookie", "").startswith("__Host-oc_browser="):
            raise ValueError("LOGIN_FORM_FAILED")
        cookie = h["set-cookie"].split(";")[0]
        if submit_form(nonce, challenge_cookie, browser_origin)[0] != 403:
            raise ValueError("LOGIN_REPLAY_GUARD_FAILED")
        if request(4097, "/global/health", headers={"Cookie": cookie})[0] != 200:
            raise ValueError("LOGIN_COOKIE_AUTH_FAILED")
    s, h, b = request(4097, "/global/health", headers={"Cookie": cookie})
    if s != 200 or json.loads(b).get("healthy") is not True:
        raise ValueError("proxied health failed")
    s, h, b = request(4097, "/", headers={"Cookie": cookie})
    if s != 200 or not h.get("content-type", "").startswith("text/html") or not b:
        raise ValueError("proxied UI failed")
    # Read-only routing regression: this deliberately nonexistent POST route does not
    # create a session, send a prompt or invoke any model. Compare against upstream.
    route = "/__oc_readonly_diagnostic_nonexistent_20261202"
    baseline, _, _ = request(4096, route, "POST", {"Authorization": auth, "Content-Type": "application/json"}, "{}")
    for seen_origin in (ORIGIN, None, "https://rewritten.invalid"):
        headers = {"Cookie": cookie, "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin"}
        if seen_origin is not None: headers["Origin"] = seen_origin
        status, response_headers, _ = request(4097, route, "POST", headers, "{}")
        if status != baseline or response_headers.get("x-oc-upstream-response") != "1":
            raise ValueError("BROWSER_POST_ROUTING_FAILED")
    for site in ("cross-site", "same-site", None):
        headers = {"Cookie": cookie, "Content-Type": "application/json", "Origin": "https://foreign.invalid"}
        if site: headers["Sec-Fetch-Site"] = site
        if request(4097, route, "POST", headers, "{}")[0] != 403:
            raise ValueError("BROWSER_POST_CSRF_GUARD_FAILED")
    if request(4097, route, "POST", {"Cookie": cookie, "Content-Type": "application/json"}, "{}")[0] != 403:
        raise ValueError("BROWSER_POST_MISSING_PROOF_FAILED")
    s, h, first = sse_probe(4097, "/event", {"Cookie": cookie, "Accept": "text/event-stream"})
    if s != 200 or "text/event-stream" not in h.get("content-type", "") or b"data:" not in first:
        raise ValueError("browser SSE failed")
    return {
        "login_page": 200, "unauthenticated_api": 401, "wrong_basic_challenge": 401,
        "mobile_health": 200, "mobile_session": 200, "mobile_sse": 200,
        "proxied_health": 200, "proxied_ui": 200, "browser_sse": 200,
    }


def safe_stale_config():
    """Only recognize our own abandoned unit; never read or print old credentials."""
    import stat, re
    unit = HOME / ".config" / "systemd" / "user" / UNIT
    if not unit.exists() and not SECRETS.exists():
        return
    for f in (unit, SECRETS):
        s = f.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) != 0o600:
            raise ValueError("FOREIGN_CONFIG")
    text = unit.read_text()
    if ("Description=OpenCode browser/mobile gateway" not in text or
        f"EnvironmentFile={SECRETS}\n" not in text or
        not re.search(r"^ExecStart=[^\n]+ /home/codespace/\.local/share/opencode-browser-gateway\.[A-Za-z0-9]{8}/scripts/opencode-browser-gateway\.js$", text, re.M)):
        raise ValueError("FOREIGN_UNIT")
    if unit_state() in ("active","activating","reloading","deactivating"):
        raise ValueError("UNIT_BUSY")
    # Leave these original files alone. A new private test uses its own transient unit.
    print("Recognized inactive configuration; retained unchanged", file=sys.stderr)


def main():
    global UNIT, SECRETS
    user, pw = check_opencode()
    node = shutil.which("node")
    if not node: raise ValueError("NODE_MISSING")
    auth = "Basic " + base64.b64encode(user+b":"+pw).decode()
    s, _, body = request(4096,"/global/health",headers={"Authorization":auth})
    if s!=200 or json.loads(body).get("healthy") is not True:
        raise ValueError("UPSTREAM_UNHEALTHY")
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(("127.0.0.1",4097))==0:
            raise ValueError("PORT_OCCUPIED")
    if scan_pid() is not None:
        raise ValueError("GATEWAY_EXISTS")
    safe_stale_config()
    # A public window that is already over must not block a private start. The marker is
    # only removed when the deadline has passed, so an active window stays enforced.
    expiry = HOME / ".config" / "opencode-browser-gateway" / "public_until"
    try:
        if expiry.exists():
            raw = expiry.read_text().strip().split("=")[-1]
            if raw.isdigit() and int(raw) <= int(time.time()):
                expiry.unlink()
                print("expired public window marker removed (window already finished)", file=sys.stderr)
    except OSError:
        pass
    # Dedicated unit and credentials for this invocation, no stale-file replacement.
    import re
    tag=ROOT.parent.name
    if not re.fullmatch(r"opencode-browser-gateway\.[A-Za-z0-9]{8}",tag):
        raise ValueError("INVALID_RUN_DIRECTORY")
    UNIT=tag+".service"
    SECRETS=ROOT/"gateway.env"
    env={"GATEWAY_PORT":"4097","GATEWAY_ORIGIN":ORIGIN,
         "OPENCODE_SERVER_USERNAME":user.decode(),"OPENCODE_SERVER_PASSWORD":pw.decode(),
         "GATEWAY_EXPIRY_FILE":str(HOME/".config"/"opencode-browser-gateway"/"public_until")}
    # Optional front door: phones authenticate with GATEWAY_PASSWORD, never with the
    # OpenCode password. Passed in via the remote shell env (not argv, not logs).
    front_pw=os.environ.get("GATEWAY_PASSWORD","").strip()
    if front_pw:
        if front_pw==pw.decode(): raise ValueError("GATEWAY_PASSWORD_EQUALS_UPSTREAM")
        if len(front_pw)<24: raise ValueError("GATEWAY_PASSWORD_TOO_SHORT")
        env["GATEWAY_PASSWORD"]=front_pw
    # X-Forwarded-For is NOT trusted by default; the operator may opt in explicitly.
    if os.environ.get("GATEWAY_TRUST_XFF") in ("0","1"):
        env["GATEWAY_TRUST_XFF"]=os.environ["GATEWAY_TRUST_XFF"]
    launcher="setsid"
    systemd_result="UNAVAILABLE"
    child=None
    unit_created=False
    def cleanup_unit():
        nonlocal unit_created
        if unit_created:
            r=run([SYSTEMCTL,"--user","stop",UNIT])
            if r.returncode!=0 or gateway_healthy():
                raise ValueError("UNIT_STOP_NOT_CONFIRMED")
            unit_created=False
    try:
        if systemd_available():
            unit_created=True
            try:
                launch_systemd(env,node)
                # A successful command alone is insufficient: require real process/HTTP.
                if wait_listen(8.0):
                    pid=unit_pid()
                    if pid and gateway_healthy(expect_pid=pid):
                        launcher="systemd"
                        systemd_result="LISTENING"
                    else:
                        systemd_result="PID_NOT_CONFIRMED"
                else:
                    systemd_result="NO_LISTENER"
            except (OSError,ValueError,subprocess.TimeoutExpired):
                systemd_result="START_FAILED"
            if launcher!="systemd":
                cleanup_unit()
        if launcher=="setsid":
            # Use the same detached launch pattern as the existing OpenCode guardian.
            nohup=shutil.which("nohup")
            if not nohup: raise ValueError("NOHUP_MISSING")
            if gateway_healthy() or scan_pid() is not None:
                raise ValueError("PORT_NOT_FREE_AFTER_UNIT")
            with (ROOT/"gateway.log").open("ab") as log:
                child=subprocess.Popen([nohup,node,str(ROOT/"opencode-browser-gateway.js")],
                     env={"HOME":str(HOME),"PATH":os.environ["PATH"],**env},
                     stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                     start_new_session=True,cwd=ROOT)
            pid=child.pid
            if not wait_listen(12.0) or not gateway_healthy(expect_pid=pid):
                raise ValueError("DETACHED_LAUNCH_FAILED")
        summary=local_tests(user,pw)
        summary.update({"status":"LOCAL_GATEWAY_PASS","gateway_pid":pid,"port":4097,
                         "launcher":launcher,"unit":UNIT if launcher=="systemd" else "",
                         "systemd_result":systemd_result,
                         "front_door":"gateway_password" if front_pw else "opencode_password"})
        print(json.dumps(summary))
    except BaseException:
        if child is not None and child.poll() is None:
            child.terminate()
            try: child.wait(timeout=5)
            except subprocess.TimeoutExpired: child.kill(); child.wait()
        if unit_created: cleanup_unit()
        raise


if __name__=="__main__":
    try: main()
    except Exception as e:
        import re
        code=str(e)
        print(json.dumps({"status":"BLOCKED","error_type":type(e).__name__,
                          "reason":code if re.fullmatch(r"[A-Z_]{3,60}",code) else "CHECK_FAILED"}))
        raise SystemExit(2)
