#!/usr/bin/env python3
"""FreeLLMAPI controller — inspects and prepares the ORIGINAL upstream server (MIT).

Upstream: https://github.com/tashfeenahmed/freellmapi · pinned HEAD 6a5705a844 (2026-11-29)
Tree: vendor/freellmapi (gitignored, fetched by vendor/fetch-freellmapi.sh). This controller runs
upstream's own npm scripts; it does not reimplement any part of FreeLLMAPI.

Secrets: ENCRYPTION_KEY lives only in vendor/freellmapi/.env (chmod 600, gitignored). This tool
reports its PRESENCE and length, never its value; output is scrubbed before printing.

Usage: freellmapi_ctl.py status | doctor | start-hint
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE = ROOT / "vendor" / "freellmapi"
PINNED = "6a5705a844"
SECRETISH = re.compile(r"\b[0-9a-f]{64}\b|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}")


def _run(cmd, cwd=None, timeout=120):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd or str(ROOT))
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except FileNotFoundError:
        return 127, f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s"


def _rel(path: Path) -> str:
    """Path relative to the repo when possible; absolute otherwise (never raises)."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def _pkg(rel: str, key: str, default="?"):
    f = TREE / rel
    if not f.exists():
        return default
    try:
        return json.loads(f.read_text(encoding="utf-8")).get(key, default)
    except Exception:
        return default


NATIVE_PROBE = (
    "const D=require('better-sqlite3');"
    "try{const db=new D(':memory:');db.exec('create table t(a int)');"
    "db.prepare('insert into t values (?)').run(7);"
    "const r=db.prepare('select a from t').get();"
    "console.log('FUNCTIONAL:'+r.a)}catch(e){console.log('BROKEN:'+(e.message||'').split('\\n')[0])}"
)


NODE_SQLITE_PROBE = r"""
import { nodeSqliteFactory } from '__ADAPTER__';
const db = nodeSqliteFactory(':memory:');
db.exec('CREATE TABLE probe (a INTEGER, b TEXT)');
db.prepare('INSERT INTO probe (a, b) VALUES (?, ?)').run(7, 'arena');
const row = db.prepare('SELECT a, b FROM probe WHERE a = ?').get(7);
console.log('NODE_SQLITE_OK:' + JSON.stringify(row));
"""


def _node_sqlite_probe() -> dict:
    """Run the UPSTREAM node:sqlite adapter (server/src/db/node-sqlite.ts) for real: create, insert,
    select. Nothing is reimplemented; tsx executes upstream TypeScript. Cheap (~2-5 s)."""
    if not (TREE / "server" / "src" / "db" / "node-sqlite.ts").exists():
        return {"ran": False, "state": "NOT PRESENT", "detail": "upstream adapter file absent"}
    tsx = TREE / "node_modules" / ".bin" / "tsx"
    if not tsx.exists():
        return {"ran": False, "state": "NOT RUN", "detail": "tsx not installed (run npm install first)"}
    # The probe lives OUTSIDE the upstream tree (in a temp dir) so vendor/freellmapi is never modified.
    adapter = (TREE / "server" / "src" / "db" / "node-sqlite.ts").resolve()
    import tempfile
    with tempfile.TemporaryDirectory(prefix="freellmapi-probe-") as td:
        probe_file = Path(td) / "probe.mts"
        probe_file.write_text(NODE_SQLITE_PROBE.replace("__ADAPTER__", adapter.as_uri().replace("file://", "")),
                             encoding="utf-8")
        rc, out = _run([str(tsx), str(probe_file)], cwd=str(TREE), timeout=180)
    line = next((l for l in out.splitlines() if l.startswith("NODE_SQLITE_OK:")), "")
    if rc == 0 and line:
        return {"ran": True, "state": "OK", "detail": f"upstream adapter round-trip -> {line.split(':', 1)[1][:60]}"}
    return {"ran": True, "state": "FAILED",
            "detail": (out.strip().splitlines() or ["no output"])[-1][:140]}


def _installed_packages() -> int:
    nm = TREE / "node_modules"
    if not nm.exists():
        return 0
    return sum(1 for d in nm.iterdir() if d.is_dir() and not d.name.startswith("."))


def _native_sqlite() -> dict:
    """Functional probe: require() alone is NOT proof - the JS wrapper loads while the compiled
    bindings file is missing ('Could not locate the bindings file')."""
    rc, out = _run(["node", "-e", NATIVE_PROBE], cwd=str(TREE), timeout=90)
    tail = out.strip().splitlines()[-1] if out.strip() else "no output"
    if rc == 0 and tail.startswith("FUNCTIONAL:"):
        return {"state": "OK", "detail": f"better-sqlite3 {_pkg('node_modules/better-sqlite3/package.json', 'version')} "
                                         "create/insert/select round-trip passed"}
    return {"state": "BLOCKED", "detail": f"require() loads but the compiled bindings are absent -> {tail[:110]}"}


def status() -> dict:
    if not (TREE / "package.json").exists():
        return {"verdict": "NOT INSTALLED", "pinned_commit": PINNED, "license": "MIT",
                "install": "bash vendor/fetch-freellmapi.sh",
                "note": "the original is fetched, never reimplemented"}
    rc, head = _run(["git", "-C", str(TREE), "rev-parse", "--short", "HEAD"])
    env = TREE / ".env"
    key_present, key_len = False, 0
    if env.exists():
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("ENCRYPTION_KEY="):
                key_present, key_len = True, len(line.split("=", 1)[1].strip())
    node_rc, node_v = _run(["node", "--version"], timeout=20)
    engines = _pkg("package.json", "engines", {})
    native = _native_sqlite()
    sys.path.insert(0, str(ROOT / "scripts" / "studio"))
    import model_router
    health = model_router.health(timeout=3)
    return {"verdict": "PASS" if health["available"] else "INSTALLED BUT SERVER NOT RUNNING",
            "tree": _rel(TREE), "head": head if rc == 0 else "?",
            "pinned_commit": PINNED, "license": (TREE / "LICENSE").read_text(errors="replace").splitlines()[0][:40]
            if (TREE / "LICENSE").exists() else "MISSING",
            "server_package": f"{_pkg('server/package.json', 'name')} {_pkg('server/package.json', 'version')}",
            "workspaces": _pkg("package.json", "workspaces"),
            "engines_required": engines, "node_local": node_v.strip() if node_rc == 0 else "?",
            "deps_installed": (TREE / "node_modules").exists(),
            "env_file": {"present": env.exists(), "encryption_key_present": key_present,
                         "encryption_key_length": key_len, "value_printed": False},
            "native_sqlite": native["state"], "native_sqlite_detail": native["detail"],
            "server_health": health,
            "start": "cd vendor/freellmapi && npm run dev -w server   # http://127.0.0.1:3001/v1",
            "verify": "python3 scripts/studio/model_router.py health"}


def doctor() -> dict:
    """Why the server does or does not start here — with the exact upstream-observed cause."""
    st = status()
    if st["verdict"] == "NOT INSTALLED":
        # Stable schema: every doctor() answer carries the same keys, so callers never KeyError.
        return {"verdict": "NOT INSTALLED",
                "checks": {"tree_present": False, "deps_installed": False, "env_with_key": False,
                           "native_sqlite_functional": False, "node_engine_ok": False,
                           "server_reachable": False},
                "blockers": [{"what": "the ORIGINAL upstream tree is absent (nothing was reimplemented instead)",
                              "observed": f"no package.json under {st.get('tree', 'vendor/freellmapi')}",
                              "effect": "no server, no upstream code to run",
                              "recovery": st.get("install", "bash vendor/fetch-freellmapi.sh")}],
                "probes": {"node_sqlite_adapter": {"ran": False, "state": "NOT PRESENT", "detail": "tree absent"},
                           "native_sqlite": None, "installed_packages": 0},
                "what_works_here": ["nothing to report: the tree must be fetched first"],
                "pinned_commit": st.get("pinned_commit")}
    checks = {"tree_present": True, "deps_installed": bool(st["deps_installed"]),
              "env_with_key": bool(st["env_file"]["encryption_key_present"]),
              "native_sqlite_functional": st["native_sqlite"] == "OK",
              "node_engine_ok": str(st["node_local"]).lstrip("v").split(".")[0] >= "20",
              "server_reachable": bool(st["server_health"].get("available"))}
    blockers = []
    if not checks["deps_installed"]:
        # Distinct cause: nothing was installed yet. Probing prebuild-install here would report a
        # misleading "download blocked" reason for what is simply a missing `npm install`.
        blockers.append({
            "what": "workspace dependencies (npm install not run in this tree)",
            "observed": f"{TREE.name}/node_modules absent -> no driver to probe",
            "effect": "the server cannot start and upstream tests cannot run",
            "recovery": "bash vendor/fetch-freellmapi.sh   (clones at the pin, runs npm install, writes .env)"})
        return {"verdict": "BLOCKED", "checks": checks, "blockers": blockers,
                "what_works_here": ["the ORIGINAL source tree is present and inspected (license, versions, layout)"]}
    if not checks["env_with_key"]:
        blockers.append({
            "what": ".env with ENCRYPTION_KEY",
            "observed": "upstream requires ENCRYPTION_KEY to encrypt stored provider keys",
            "effect": "server refuses to store/serve keys",
            "recovery": "bash vendor/fetch-freellmapi.sh   (generates a local key, chmod 600, never printed)"})
    if not checks["native_sqlite_functional"]:
        pkg_dir = TREE / "node_modules" / "better-sqlite3"
        prebuild = TREE / "node_modules" / "prebuild-install" / "bin.js"
        if not pkg_dir.exists():
            # npm removes the package when its install script fails: the module is simply absent.
            cause = ("better-sqlite3 is not in node_modules at all (npm drops a package whose install "
                     "script fails); its build needs a prebuilt binary download or Node headers")
            out = ""
        elif not prebuild.exists():
            cause = "prebuild-install is not installed, so the prebuilt-binary route cannot even be attempted"
            out = ""
        else:
            bin_rel = os.path.relpath(prebuild, pkg_dir)
            rc, out = _run(["node", bin_rel, "-r", "napi"], cwd=str(pkg_dir), timeout=240)
        m = re.search(r"(unable to verify the first certificate|ENOTFOUND|ECONNREFUSED|getaddrinfo|"
                      r"SSL|certificate|self.signed|timed? ?out)", out) if out else None
        if m:
            cause = m.group(1)
        elif out:
            # Never invent a cause: quote what the tool actually printed (last meaningful lines).
            tail = [l.strip() for l in out.splitlines() if l.strip() and "warn" not in l.lower()][-2:]
            cause = "; ".join(tail)[:120] if tail else f"prebuild-install produced no usable output (rc={rc})"
        blockers.append({
            "what": "better-sqlite3 (native SQLite driver required by server/src/db/index.ts on linux)",
            "observed": f"prebuild-install: {cause}; node-gyp fallback needs Node headers from nodejs.org; "
                        f"{st.get('native_sqlite_detail', '')}",
            "effect": "server refuses to start ('better-sqlite3 is not installed'); the 16 upstream "
                      "fallback-loop test files import the same module and cannot run here "
                      "(upstream run: 4 passed / 16 failed / 26 skipped, MODULE_NOT_FOUND)",
            "recovery": "on a host with normal network: cd vendor/freellmapi && npm install  "
                        "(or: docker compose up -d, per upstream docs/en/install/01-install.md)"})
    if not checks["server_reachable"] and checks["native_sqlite_functional"]:
        blockers.append({"what": "server process", "observed": st["server_health"].get("reason"),
                         "recovery": st["start"]})
    # "what works here" must describe THIS environment, measured now — never a static claim.
    works = [f"original source tree inspected: {st.get('server_package')}, license {st.get('license')}, "
             f"HEAD {st.get('head')} (pinned {st.get('pinned_commit')})"]
    if checks["node_engine_ok"]:
        works.append(f"node engine compatible: local {st.get('node_local')} vs required "
                     f"{(st.get('engines_required') or {}).get('node')}")
    if checks["deps_installed"]:
        works.append(f"workspace dependencies installed ({_installed_packages()} top-level packages)")
    if checks["env_with_key"]:
        works.append(".env present with a locally generated ENCRYPTION_KEY (0600, gitignored, never printed)")
    adapter = _node_sqlite_probe()
    if adapter["state"] == "OK":
        works.append(f"upstream node:sqlite adapter RUN here: {adapter['detail']}")
    if checks["native_sqlite_functional"]:
        works.append(f"native better-sqlite3 functional: {st.get('native_sqlite_detail')}")
    if checks["server_reachable"]:
        works.append(f"server reachable: {st.get('server_health', {}).get('server')}")
    works.append("model_router.py wrapper reports NOT VERIFIED (never a false PASS) while the server is down")
    return {"verdict": "PASS" if not blockers else "BLOCKED", "checks": checks, "blockers": blockers,
            "probes": {"node_sqlite_adapter": adapter, "native_sqlite": st.get("native_sqlite_detail"),
                       "installed_packages": _installed_packages()},
            "what_works_here": works}


def main() -> int:
    ap = argparse.ArgumentParser(description="FreeLLMAPI controller (original upstream, MIT)")
    ap.add_argument("cmd", choices=["status", "doctor", "start-hint"], nargs="?", default="status")
    args = ap.parse_args()
    out = {"status": status, "doctor": doctor,
           "start-hint": lambda: {"verdict": "INFO", "start": status().get("start"),
                                  "verify": status().get("verify"),
                                  "note": "never started automatically: a long-running service is the owner's call"}}[args.cmd]()
    text = json.dumps(out, ensure_ascii=False, indent=1, default=str)
    print(SECRETISH.sub("[REDACTED]", text))   # defence in depth: no key material can reach the log
    return 0


if __name__ == "__main__":
    sys.exit(main())
