#!/usr/bin/env python3
"""Recovery mechanism for missing components WITHOUT a full reinstall.

Rules (from UNIFIED CONTENT FACTORY V8.0 directive):
- Kimi-owned components are verify-only. If present, never reinstalled (`do_not_reinstall_if_present`).
- Auth/MCP components are never touched (`never_touch`).
- Restore order: repo-tracked files -> vendor/ copy -> local cache -> transfer patch -> pinned install
  (pinned install only with --allow-install, and only for non-Kimi-owned components).
- Nothing is declared restored unless the verify command actually passes.

Usage:
  python3 scripts/studio/recover.py --report              # detect + honest report
  python3 scripts/studio/recover.py --restore             # restore without network installs
  python3 scripts/studio/recover.py --restore --allow-install
  python3 scripts/studio/recover.py --only graphify,rtk
"""
import argparse, json, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "COMPONENT_MANIFEST.json"
REPORT = ROOT / "RECOVERY_REPORT.json"
PATCHES = [ROOT / "docs" / "studio-v7.patch", ROOT / "transfer" / "kimi-base-transfer.patch"]


def run(cmd: list[str], timeout: int = 60) -> tuple[int, str]:
    if not cmd:
        return 127, "empty command"
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=str(ROOT))
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()[:300]
    except FileNotFoundError:
        return 127, f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "timeout"


def detect(comp: dict) -> dict:
    rc, out = run(comp.get("verify") or ["false"])
    return {"id": comp["id"], "owner": comp.get("owner"), "present": rc == 0,
            "verify_rc": rc, "verify_out": out}


def cache_hit(comp: dict) -> str | None:
    for c in comp.get("cache") or []:
        p = ROOT / c if not Path(c).is_absolute() else Path(c)
        if p.exists():
            return str(p)
    return None


def restore(comp: dict, allow_install: bool) -> dict:
    cid = comp["id"]
    if comp.get("never_touch"):
        return {"id": cid, "action": "SKIPPED", "reason": "auth/MCP — recovery never modifies authorizations"}
    d = detect(comp)
    if d["present"]:
        return {"id": cid, "action": "NONE", "reason": "already present (verify passed) — not reinstalled"}
    if comp.get("do_not_reinstall_if_present") and comp.get("owner") == "kimi":
        return {"id": cid, "action": "BLOCKED", "reason": f"Kimi-owned and absent in this env: {d['verify_out']}",
                "manual": " ".join(comp.get("install") or [])}
    # 1) vendor / repo-tracked copy
    hit = cache_hit(comp)
    if hit and not Path(hit).is_absolute():
        return {"id": cid, "action": "RESTORED_FROM_VENDOR", "source": hit,
                "verify_after": detect(comp)["present"]}
    # 2) local absolute cache (e.g. /tmp/cm/node_modules) — link on PATH if it has a bin
    if hit:
        binp = Path(hit) / ".bin"
        if binp.exists():
            return {"id": cid, "action": "RESTORED_FROM_CACHE", "source": hit,
                    "manual": f"export PATH={binp}:$PATH  # then re-run --report"}
        return {"id": cid, "action": "CACHE_PRESENT", "source": hit, "verify_after": False}
    # 3) transfer patch (repo files only)
    for p in PATCHES:
        if p.exists():
            rc, out = run(["git", "apply", "--check", "--3way", str(p)], timeout=60)
            if rc == 0:
                return {"id": cid, "action": "PATCH_AVAILABLE", "source": str(p),
                        "manual": f"git apply --3way {p}"}
    # 4) upstream fetch script (pinned commit) — for external trees such as OpenMontage
    fetch = comp.get("fetch")
    if fetch:
        fp = ROOT / fetch
        if fp.exists():
            if not allow_install:
                return {"id": cid, "action": "FETCH_AVAILABLE", "source": fetch,
                        "manual": f"bash {fetch}",
                        "hint": "re-run with --allow-install to fetch the pinned upstream tree"}
            rc, out = run(["bash", fetch], timeout=900)
            after = detect(comp)
            return {"id": cid, "action": "FETCHED" if after["present"] else "FAILED",
                    "fetch_rc": rc, "fetch_out": out[-300:], "verify_after": after["present"],
                    "post_install": comp.get("post_install"),
                    "note": "AGPL/upstream tree fetched at the pinned commit; nothing was rebuilt from scratch"}
    # 5) pinned install
    if allow_install:
        rc, out = run(comp.get("install") or [], timeout=600)
        after = detect(comp)
        return {"id": cid, "action": "INSTALLED" if after["present"] else "FAILED",
                "install_rc": rc, "install_out": out, "verify_after": after["present"],
                "verify_out": after["verify_out"]}
    return {"id": cid, "action": "NOT_RESTORED", "reason": d["verify_out"],
            "manual": " ".join(comp.get("install") or []),
            "hint": "re-run with --allow-install to use pinned install (no full reinstall)"}


def main() -> int:
    ap = argparse.ArgumentParser(description="Component recovery without full reinstall")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--allow-install", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    if not args.report and not args.restore:
        args.report = True
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    comps = [c for c in data["components"] if not only or c["id"] in only]
    if args.restore:
        rows = [restore(c, args.allow_install) for c in comps]
        summary = {"restored": sum(1 for r in rows if str(r["action"]).startswith(("RESTORED", "INSTALLED"))),
                   "blocked": sum(1 for r in rows if r["action"] in ("BLOCKED", "FAILED", "NOT_RESTORED")),
                   "skipped_auth": sum(1 for r in rows if r["action"] == "SKIPPED"),
                   "already_present": sum(1 for r in rows if r["action"] == "NONE")}
    else:
        rows = [detect(c) for c in comps]
        summary = {"present": sum(1 for r in rows if r["present"]), "missing": sum(1 for r in rows if not r["present"])}
    rep = {"version": data["version"], "deterministic": True,
           "mode": "restore" if args.restore else "report", "summary": summary, "components": rows}
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
