#!/usr/bin/env python3
"""Unified Memory: Graphify (graph of links) + Memory Engine (state/decisions/tasks/lessons)
+ ASSETS.json (SHA-256 reuse). Split: global / channel / project. No competing systems.
Kimi factory files (scripts/memory_engine.py etc.) are NOT accessible from Arena (403) —
this module implements the same interface so merge is mechanical when access returns.
Usage: memory_unified.py init | add-asset <file> | verify-assets | scope <global|channel|project>"""
import argparse, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MEM = ROOT / "memory"
ASSETS = ROOT / "ASSETS.json"

def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def init() -> dict:
    for sub in ["global", "channels", "projects"]:
        (MEM / sub).mkdir(parents=True, exist_ok=True)
    for name, default in [("MEMORY.md", "# MEMORY (global)\n"), ("DECISIONS.md", "# DECISIONS\n"),
                          ("LESSONS.md", "# LESSONS\n"), ("STYLE_LOCK.md", "# STYLE LOCK\n"),
                          ("SESSION_STATE.md", "# SESSION STATE\n"), ("TASKS.json", "[]\n")]:
        p = MEM / "global" / name
        if not p.exists():
            p.write_text(default, encoding="utf-8")
    if not ASSETS.exists():
        ASSETS.write_text(json.dumps({"version": "8.0.0", "assets": []}, indent=2), encoding="utf-8")
    return {"verdict": "PASS", "memory_dir": str(MEM.relative_to(ROOT))}

def add_asset(path: str) -> dict:
    p = Path(path)
    if not p.exists():
        return {"verdict": "FAIL", "reason": f"not found: {path}"}
    data = json.loads(ASSETS.read_text(encoding="utf-8")) if ASSETS.exists() else {"version": "8.0.0", "assets": []}
    entry = {"path": str(p), "sha256": sha256(p), "bytes": p.stat().st_size}
    data["assets"] = [a for a in data["assets"] if a["path"] != entry["path"]] + [entry]
    ASSETS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"verdict": "PASS", **entry}

def verify_assets() -> dict:
    data = json.loads(ASSETS.read_text(encoding="utf-8")) if ASSETS.exists() else {"assets": []}
    results = []
    for a in data.get("assets", []):
        p = Path(a["path"])
        ok = p.exists() and sha256(p) == a["sha256"]
        results.append({"path": a["path"], "ok": ok})
    return {"verdict": "PASS" if all(r["ok"] for r in results) else "FAIL", "assets": results}

def main() -> int:
    ap = argparse.ArgumentParser(description="Unified memory (Graphify + Memory Engine + ASSETS)")
    ap.add_argument("cmd", choices=["init", "add-asset", "verify-assets", "scope"])
    ap.add_argument("value", nargs="?")
    args = ap.parse_args()
    if args.cmd == "init":
        print(json.dumps(init(), ensure_ascii=False, indent=2))
    elif args.cmd == "add-asset":
        print(json.dumps(add_asset(args.value or ""), ensure_ascii=False, indent=2))
    elif args.cmd == "verify-assets":
        print(json.dumps(verify_assets(), ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"scope": args.value, "dir": f"memory/{args.value}/",
                          "graph": "graph.json (Graphify)", "assets": "ASSETS.json"}, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
