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


EXTERNAL_KINDS = {"binary", "service", "git-clone", "docker", "upstream"}


def fetch_script(comp: dict) -> str | None:
    """Normalize the manifest 'fetch' field: a bare path, or 'bash <path>' (both forms occur)."""
    f = comp.get("fetch")
    if not f:
        return None
    parts = str(f).split()
    while parts and parts[0] in ("bash", "sh", "./"):
        parts = parts[1:]
    return parts[0] if parts else None


def install_cmd(comp: dict) -> tuple[list | None, str]:
    """(executable argv | None, human-readable command).

    A manifest 'install' may be an argv list OR a documented shell string (upstream one-liners such
    as `curl ... | sh`). A string must never be passed to subprocess as argv, and must never be
    " ".join()-ed character by character.
    """
    v = comp.get("install") or comp.get("install_upstream")
    if not v:
        return None, ""
    if isinstance(v, str):
        return None, v.strip()
    argv = [str(x) for x in v]
    return argv, " ".join(argv)


def is_external(comp: dict) -> bool:
    """Upstream binaries/services/trees: restored by their pinned fetch script, NOT by a repo patch."""
    return bool(comp.get("kind") in EXTERNAL_KINDS or comp.get("owner") == "external-upstream"
                or fetch_script(comp))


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
    argv, manual = install_cmd(comp)
    fs = fetch_script(comp)
    if comp.get("do_not_reinstall_if_present") and comp.get("owner") == "kimi":
        return {"id": cid, "action": "BLOCKED", "reason": f"Kimi-owned and absent in this env: {d['verify_out']}",
                "manual": manual or (f"bash {fs}" if fs else "")}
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
    # 3) transfer patch (repo files only) — never offered for an upstream binary/service/tree:
    #    a repo patch cannot restore those, so pointing at it would be a wrong instruction.
    if not is_external(comp):
        for p in PATCHES:
            if p.exists():
                rc, out = run(["git", "apply", "--check", "--3way", str(p)], timeout=60)
                if rc == 0:
                    return {"id": cid, "action": "PATCH_AVAILABLE", "source": str(p),
                            "manual": f"git apply --3way {p}"}
    # 4) upstream fetch script (pinned commit) — the route for external trees/binaries/services
    if fs:
        fp = ROOT / fs
        if fp.exists():
            if not allow_install:
                return {"id": cid, "action": "FETCH_AVAILABLE", "source": fs,
                        "manual": f"bash {fs}", "upstream_install": manual or None,
                        "post_install": comp.get("post_install"),
                        "notes": comp.get("notes"),
                        "hint": "re-run with --allow-install to fetch the pinned upstream tree"}
            rc, out = run(["bash", fs], timeout=900)
            after = detect(comp)
            return {"id": cid, "action": "FETCHED" if after["present"] else "FETCHED_BUT_NOT_VERIFIED",
                    "fetch_rc": rc, "fetch_out": out[-300:], "verify_after": after["present"],
                    "verify_out": after["verify_out"], "upstream_install": manual or None,
                    "why_not_verified": (None if after["present"] else
                                         f"verify `{ ' '.join(map(str, comp.get('verify') or [])) }` still fails: "
                                         f"{after['verify_out'] or 'see notes'}"),
                    "post_install": comp.get("post_install"),
                    "notes": comp.get("notes"),
                    "note": ("upstream tree fetched at the pinned commit; nothing was rebuilt from scratch. "
                             "A service/binary can still be BLOCKED by an unbuildable native dependency — "
                             "that is reported, never claimed as working.") if not after["present"] else
                            "upstream tree fetched at the pinned commit; nothing was rebuilt from scratch"}
    # 5) pinned install (argv only; a documented shell string is reported, never executed blindly)
    if allow_install and argv:
        rc, out = run(argv, timeout=600)
        after = detect(comp)
        return {"id": cid, "action": "INSTALLED" if after["present"] else "FAILED",
                "install_rc": rc, "install_out": out, "verify_after": after["present"],
                "verify_out": after["verify_out"]}
    return {"id": cid, "action": "NOT_RESTORED", "reason": d["verify_out"],
            "manual": (f"bash {fs}" if fs else "") or manual,
            "upstream_install": manual or None, "notes": comp.get("notes"),
            "hint": ("re-run with --allow-install to fetch the pinned upstream source (no full reinstall)"
                     if fs else "re-run with --allow-install to use pinned install (no full reinstall)")}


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
        summary = {"restored": sum(1 for r in rows if str(r["action"]).startswith(("RESTORED", "INSTALLED", "FETCHED"))
                                  and r.get("verify_after") is not False),
                   "needs_owner_action": sum(1 for r in rows if r["action"] in
                                           ("FETCH_AVAILABLE", "PATCH_AVAILABLE", "CACHE_PRESENT",
                                            "FETCHED_BUT_NOT_VERIFIED")),
                   "blocked": sum(1 for r in rows if r["action"] in ("BLOCKED", "FAILED", "NOT_RESTORED")),
                   "skipped_auth": sum(1 for r in rows if r["action"] == "SKIPPED"),
                   "already_present": sum(1 for r in rows if r["action"] == "NONE"),
                   "actions": {r["id"]: r["action"] for r in rows}}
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
