#!/usr/bin/env python3
"""Spec Kit wrapper: checks specify CLI, inits/checks SDD workflow.
Workflow: constitution → specify → clarify → plan → tasks → analyze → implement.
Only for large changes; simple fixes skip specs. Stdlib only."""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

def check() -> dict:
    p = shutil.which("specify")
    ver = None
    if p:
        r = subprocess.run([p, "--version"], capture_output=True, text=True, timeout=15)
        ver = (r.stdout + r.stderr).splitlines()[0][:60] if (r.stdout + r.stderr) else None
    return {"installed": bool(p), "path": p, "version": ver,
            "workflow": ["constitution", "specify", "clarify", "plan", "tasks", "analyze", "implement"],
            "verdict": "PASS" if p else "NOT INSTALLED"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Spec Kit checker")
    ap.add_argument("cmd", choices=["check", "init"])
    ap.add_argument("project", nargs="?")
    args = ap.parse_args()
    if args.cmd == "check":
        print(json.dumps(check(), ensure_ascii=False, indent=2))
    else:
        if not shutil.which("specify"):
            print(json.dumps({"verdict": "NOT INSTALLED", "hint": "pip install specify-cli==1.4.5"}, indent=2))
        else:
            r = subprocess.run(["specify", "init", args.project or "demo", "--integration", "copilot", "--script", "sh"],
                               capture_output=True, text=True, timeout=120)
            print(json.dumps({"verdict": "PASS" if r.returncode == 0 else "FAIL",
                              "tail": (r.stdout + r.stderr)[-400:]}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
