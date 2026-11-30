#!/usr/bin/env python3
"""Merge the SessionStart hook into .claude/settings.json WITHOUT touching authorizations.
- Backs up the target file first (settings.json.bak-<ts>).
- Adds only: hooks.SessionStart entry for session_start.py (idempotent).
- Never modifies permissions, enabledPlugins, extraKnownMarketplaces, env, or MCP auth.
- --dry-run shows the diff and writes nothing.
Usage: merge_settings.py [--target .claude/settings.json] [--dry-run]"""
import argparse, json, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOOK_CMD = "python3 .claude/hooks/session_start.py"

def merge(path: Path, dry: bool) -> dict:
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    before = json.dumps(data, sort_keys=True)
    hooks = data.setdefault("hooks", {})
    ss = hooks.setdefault("SessionStart", [])
    entry = {"hooks": [{"type": "command", "command": HOOK_CMD}]}
    present = any(HOOK_CMD in json.dumps(e) for e in ss)
    if not present:
        ss.append(entry)
    after = json.dumps(data, sort_keys=True)
    if before == after:
        return {"verdict": "PASS", "target": str(path), "changed": False, "note": "already merged"}
    if dry:
        return {"verdict": "PASS", "target": str(path), "changed": True, "dry_run": True,
                "added": "hooks.SessionStart -> session_start.py",
                "untouched": sorted(k for k in data if k != "hooks")}
    bak = path.with_suffix(f".json.bak-{int(time.time())}")
    if path.exists():
        shutil.copy2(path, bak)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"verdict": "PASS", "target": str(path), "changed": True, "backup": str(bak),
            "added": "hooks.SessionStart -> session_start.py",
            "untouched": sorted(k for k in data if k != "hooks")}

def main() -> int:
    ap = argparse.ArgumentParser(description="Merge SessionStart hook (auth untouched)")
    ap.add_argument("--target", default=str(ROOT / ".claude" / "settings.json"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    print(json.dumps(merge(Path(args.target), args.dry_run), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
