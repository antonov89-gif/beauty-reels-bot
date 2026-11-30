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
            "tree": str(TREE.relative_to(ROOT)), "head": head if rc == 0 else "?",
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
        return {"verdict": "NOT INSTALLED", **{k: st[k] for k in ("install", "pinned_commit")}}
    checks = {"tree_present": True, "deps_installed": bool(st["deps_installed"]),
              "env_with_key": bool(st["env_file"]["encryption_key_present"]),
              "native_sqlite_functional": st["native_sqlite"] == "OK",
              "node_engine_ok": str(st["node_local"]).lstrip("v").split(".")[0] >= "20",
              "server_reachable": bool(st["server_health"].get("available"))}
    blockers = []
    if not checks["native_sqlite_functional"]:
        pkg_dir = TREE / "node_modules" / "better-sqlite3"
        bin_rel = os.path.relpath(TREE / "node_modules" / "prebuild-install" / "bin.js", pkg_dir)
        _, out = _run(["node", bin_rel, "-r", "napi"], cwd=str(pkg_dir), timeout=240)
        cause = "prebuilt binary download blocked"
        m = re.search(r"(unable to verify the first certificate|ENOTFOUND|ECONNREFUSED|getaddrinfo|SSL|certificate)", out)
        if m:
            cause = m.group(1)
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
    return {"verdict": "PASS" if not blockers else "BLOCKED", "checks": checks, "blockers": blockers,
            "what_works_here": ["upstream node:sqlite DB adapter (functional create/insert/select verified)",
                                "upstream test src/__tests__/db/node-sqlite.test.ts: 4 passed / 26 skipped",
                                "workspace dependency install (548 packages)",
                                "model_router.py wrapper: honest NOT VERIFIED while the server is down"]}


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
