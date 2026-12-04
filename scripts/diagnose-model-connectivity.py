#!/usr/bin/env python3
"""Read-only health checks. No inference, no session creation, no provider credentials in output."""
import base64, http.client, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

PROBE = "/__oc_readonly_diagnostic_nonexistent_20261202"
SERVICES = {4096: "OpenCode", 4097: "Gateway", 3001: "FreeLLMAPI", 20128: "OmniRoute"}
PROJECT = urlencode({"directory": "/home/codespace/youtube-factory"})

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

def command_probe(label, base, endpoint, auth):
    u = urlsplit(base)
    cls = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    connection = cls(u.hostname, u.port, timeout=35)
    path = f"{endpoint}?{PROJECT}" if endpoint in {"/command", "/session/status"} else endpoint
    stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    start = time.monotonic()
    try:
        connection.request("GET", path, headers={"Authorization": auth})
        response = connection.getresponse()
        header_ms = (time.monotonic() - start) * 1000
        route = "upstream" if response.getheader("X-Oc-Upstream-Response") == "1" else "no-upstream-marker"
        data = response.read(2 * 1024 * 1024)
        content_type = (response.getheader("Content-Type") or "").split(";")[0]
        detail = ""
        if response.status == 200 and content_type == "application/json":
            payload = json.loads(data)
            if endpoint == "/session/status" and isinstance(payload, dict):
                types = [v.get("type") for v in payload.values() if isinstance(v, dict)]
                detail = f" busy={types.count('busy')} retry={types.count('retry')}"
            elif endpoint == "/global/health" and isinstance(payload, dict):
                version = str(payload.get("version", ""))
                if re.fullmatch(r"[\w.+-]{1,60}", version):
                    detail = f" version={version}"
            elif endpoint == "/command":
                detail = f" array={isinstance(payload, list)}"
        print(f"{stamp} {label} {endpoint}: HTTP {response.status} {route}, {header_ms:.0f} ms to headers, "
              f"{len(data)} bytes, {(time.monotonic() - start) * 1000:.0f} ms total{detail}")
    except (OSError, ValueError, http.client.HTTPException) as error:
        print(f"{stamp} {label} {endpoint}: {type(error).__name__} after {(time.monotonic() - start) * 1000:.0f} ms")
    finally:
        connection.close()

def command_samples(targets):
    with ThreadPoolExecutor(max_workers=6) as pool:
        for attempt in range(2):
            pending = [
                pool.submit(command_probe, label, base, endpoint, auth)
                for label, base, auth in targets
                for endpoint in ("/command", "/global/health", "/session/status")
            ]
            for check in pending:
                check.result()
            if attempt == 0:
                time.sleep(1)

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

def process_usage():
    if not shutil.which("ss"):
        print("Listener resource sampling unavailable: ss missing")
        return
    owners = {port: set() for port in SERVICES}
    sockets = subprocess.run(["ss", "-Hltnp"], capture_output=True, text=True, timeout=5, check=True)
    for row in sockets.stdout.splitlines():
        cols = row.split(maxsplit=5)
        if len(cols) < 5:
            continue
        port = cols[3].rsplit(":", 1)[-1]
        if port.isdecimal() and int(port) in owners:
            owners[int(port)].update(int(pid) for pid in re.findall(r"\bpid=(\d+)", cols[5] if len(cols) == 6 else ""))

    def sample(pid):
        try:
            fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            return int(fields[11]) + int(fields[12]), int(fields[19]), int(fields[21]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            return None

    def guard_count():
        names = {"opencode-guardian.sh", "freellmapi-guardian.sh", "omniroute-guardian.sh"}
        counts = dict.fromkeys(sorted(names), 0)
        for proc in Path("/proc").glob("[0-9]*/cmdline"):
            try:
                if proc.stat().st_uid != os.getuid():
                    continue
                args = proc.read_bytes().split(b"\0")
                script = args[1] if len(args) > 1 and os.path.basename(args[0]) in (b"bash", b"sh") else args[0]
                name = os.fsdecode(os.path.basename(script))
                if name in counts:
                    counts[name] += 1
            except OSError:
                continue
        print("Guardian processes at sample: " + ", ".join(f"{name}={count}" for name, count in counts.items()))

    first = {pid: sample(pid) for pid in set().union(*owners.values())}
    started = time.monotonic()
    if first:
        time.sleep(1)
    interval = max(0.001, time.monotonic() - started)
    for port, pids in owners.items():
        print(f"{SERVICES[port]} :{port}: {len(pids)} visible listener PID(s)")
        for pid in sorted(pids):
            previous, current = first[pid], sample(pid)
            if previous is None or current is None or previous[1] != current[1]:
                continue
            cpu = (current[0] - previous[0]) * 100 / (os.sysconf("SC_CLK_TCK") * interval)
            print(f"  PID {pid}: RSS {current[2] / 1024**2:.1f} MiB, CPU {cpu:.1f}% of one core (1 s)")
    guard_count()
    print("PID 1: " + Path("/proc/1/comm").read_text().strip())
    group = Path("/sys/fs/cgroup")
    for name in ("memory.current", "memory.max", "memory.events"):
        metric = group / name
        if metric.is_file():
            value = ", ".join(metric.read_text().splitlines())
            print(f"cgroup {name}: {value}")
    if shutil.which("systemctl"):
        units = subprocess.run(
            ["systemctl", "--user", "list-unit-files", "--type=service",
             "--no-legend", "opencode*", "*freellm*", "*omniroute*"],
            capture_output=True, text=True, timeout=5,
        )
        if units.returncode == 0:
            for row in units.stdout.splitlines()[:30]:
                fields = row.split()
                if len(fields) >= 2 and re.fullmatch(r"[\w@.-]+\.service", fields[0]):
                    print(f"User service {fields[0]}: {fields[1]}")
    home = Path.home()
    for exe in ("omniroute", "docker", "rtk", "graphify"):
        print(f"{exe} in PATH: {bool(shutil.which(exe))}")
    for candidate in (home / ".local/bin/omniroute-guardian.sh",
                      home / ".config/systemd/user/omniroute.service",
                      home / ".local/bin/freellmapi-guardian.sh"):
        print(f"{candidate.name} exists: {candidate.is_file() and not candidate.is_symlink()}")
    for disk in (home, Path("/workspaces")):
        if disk.is_dir():
            usage = shutil.disk_usage(disk)
            print(f"Filesystem {disk}: {usage.free / 1024**3:.1f} GiB free of {usage.total / 1024**3:.1f} GiB")
    for label, files in {
        "OpenCode": [home / ".opencode-serve.log", home / ".local/share/opencode/opencode.db"],
        "Gateway": list((home / ".local/share").glob("opencode-browser-gateway.*/scripts/gateway.log")),
        "FreeLLMAPI": list(home.glob("*freellmapi*.log")),
        "OmniRoute": list(home.glob("*omniroute*.log")),
    }.items():
        sizes = [f.stat().st_size for f in files if f.is_file() and not f.is_symlink()]
        if sizes:
            print(f"{label} known logs/database: {sum(sizes) / 1024**2:.1f} MiB across {len(sizes)} file(s)")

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
    elif st == 401:
        print("FreeLLMAPI listener responds; authenticated catalog and inference are unverified.")
    probe("OmniRoute local model catalog", "http://127.0.0.1:20128", "/v1/models")
    try:
        process_usage()
    except (OSError, subprocess.SubprocessError):
        print("Listener resource sampling did not complete.")
    print("No inference or session creation attempted.")

def external():
    base = os.environ["GATEWAY_ORIGIN"].rstrip("/")
    pw = os.environ.get("GATEWAY_PASSWORD")
    if not pw:
        print("Gateway credential unavailable")
        return
    auth = {"Authorization":basic(pw)}
    command_samples([("Tunnel", base, auth["Authorization"])])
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
    if len(sys.argv) > 1 and sys.argv[1] == "local":
        targets = []
        for label, port, name in (("OpenCode", 4096, "OPENCODE_SERVER_PASSWORD"),
                                  ("Local gateway", 4097, "GATEWAY_PASSWORD")):
            password = os.environ.get(name)
            if password:
                targets.append((label, f"http://127.0.0.1:{port}", basic(password)))
        command_samples(targets)
        local()
    else:
        external()
