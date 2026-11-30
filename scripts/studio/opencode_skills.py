#!/usr/bin/env python3
"""OpenCode + skills CLI controller — verifies the official skill-install route for real.

The owner's documented command is:
    npx skills add dotslashsimran/simcraft --skill reverse-engineer-video -g -a opencode
This tool checks OpenCode and the `skills` CLI (both npm, MIT), lists what is actually installed
globally, installs a skill ONLY when absent (never re-installs), and cross-checks the installed
copy against the studio's vendored copy so drift is visible instead of assumed.

Usage: opencode_skills.py status | list | ensure | drift
"""
import argparse, json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR_SIMCRAFT = ROOT / ".agents" / "skills" / "reverse-video" / "vendor" / "simcraft"
GLOBAL_SKILLS = Path.home() / ".agents" / "skills"
OFFICIAL = {"package": "dotslashsimran/simcraft", "skill": "reverse-engineer-video",
            "cmd": ["npx", "--yes", "skills@1.9.1", "add", "dotslashsimran/simcraft",
                    "--skill", "reverse-engineer-video", "-g", "-a", "opencode", "-y"]}


def _run(cmd, timeout=300, cwd=None):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd or str(ROOT))
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except FileNotFoundError:
        return 127, f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s"


def status() -> dict:
    have_oc = bool(shutil.which("opencode"))
    oc_rc, oc_v = _run(["opencode", "--version"], timeout=60) if have_oc else (127, "opencode not on PATH")
    npx = bool(shutil.which("npx"))
    sk_rc, sk_out = _run(["npx", "--yes", "skills@1.9.1", "ls", "-g"], timeout=300) if npx else (127, "npx absent")
    installed = sorted(p.name for p in GLOBAL_SKILLS.iterdir() if (p / "SKILL.md").exists()) if GLOBAL_SKILLS.exists() else []
    return {"verdict": "PASS" if (have_oc and oc_rc == 0 and sk_rc == 0) else "PARTIAL",
            "opencode": {"present": have_oc, "version": oc_v.splitlines()[0][:30] if oc_rc == 0 else None,
                         "source": "npm opencode-ai (MIT)", "license": "MIT"},
            "skills_cli": {"present": sk_rc == 0, "package": "npm skills 1.9.1 (MIT)",
                           "official_command": " ".join(OFFICIAL["cmd"]),
                           "list_rc": sk_rc, "list_tail": sk_out[-220:] if sk_out else ""},
            "global_skills_dir": str(GLOBAL_SKILLS), "installed_skills": installed,
            "vendored_simcraft": VENDOR_SIMCRAFT.exists()}


def ensure() -> dict:
    """Install the official skill ONLY if absent — never re-install a working copy."""
    target = GLOBAL_SKILLS / OFFICIAL["skill"]
    if (target / "SKILL.md").exists():
        return {"verdict": "PASS", "action": "NONE", "reason": "already installed — not re-installed",
                "path": str(target)}
    if not shutil.which("npx"):
        return {"verdict": "NOT VERIFIED", "reason": "npx/npm unavailable", "manual": " ".join(OFFICIAL["cmd"])}
    rc, out = _run(OFFICIAL["cmd"], timeout=600)
    ok = (target / "SKILL.md").exists()
    return {"verdict": "PASS" if ok else "FAIL", "action": "INSTALLED" if ok else "ATTEMPTED",
            "rc": rc, "tail": out[-300:], "path": str(target),
            "note": "skills run with full agent permissions — review before use (upstream warning)"}


def drift() -> dict:
    """Compare the officially installed copy with the studio vendor copy, file by file."""
    target = GLOBAL_SKILLS / OFFICIAL["skill"]
    if not (target / "SKILL.md").exists():
        return {"verdict": "NOT VERIFIED", "reason": f"skill not installed at {target}"}
    if not VENDOR_SIMCRAFT.exists():
        return {"verdict": "NOT VERIFIED", "reason": "studio vendor copy absent"}
    rows, identical, differs = [], 0, []
    for f in sorted(target.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(target)
        v = VENDOR_SIMCRAFT / rel
        if not v.exists():
            rows.append({"file": str(rel), "state": "only-in-installed"}); differs.append(str(rel)); continue
        same = f.read_bytes() == v.read_bytes()
        rows.append({"file": str(rel), "state": "identical" if same else "differs"})
        identical += same
        if not same:
            differs.append(str(rel))
    return {"verdict": "PASS", "files": len(rows), "identical": identical, "differing": differs,
            "expected_difference": "scripts/analyze.py carries the documented ARENA_PATCH.diff "
                                   "(static FFmpeg has no drawtext filter)",
            "rows": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="OpenCode + skills CLI controller")
    ap.add_argument("cmd", choices=["status", "list", "ensure", "drift"], nargs="?", default="status")
    args = ap.parse_args()
    out = {"status": status, "list": lambda: status()["installed_skills"],
           "ensure": ensure, "drift": drift}[args.cmd]()
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
