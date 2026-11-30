#!/usr/bin/env python3
"""Non-destructive JSON merge for shared registries / MCP config / memory locks.
- Unions dicts and lists; NEVER removes or overwrites an existing key of the target.
- Conflicting scalars are kept from the target and reported (Kimi base wins).
- Backs up the target before writing; --dry-run writes nothing.
Usage: merge_json.py --target .mcp.json --source transfer/shared-merge/mcp.arena.json [--dry-run]"""
import argparse, json, shutil, sys, time
from pathlib import Path

def deep_union(target, source, path="", conflicts=None):
    if conflicts is None:
        conflicts = []
    if isinstance(target, dict) and isinstance(source, dict):
        for k, v in source.items():
            p = f"{path}.{k}" if path else k
            if k not in target:
                target[k] = v
            else:
                deep_union(target[k], v, p, conflicts)
    elif isinstance(target, list) and isinstance(source, list):
        for item in source:
            key = json.dumps(item, sort_keys=True, ensure_ascii=False)
            if key not in {json.dumps(t, sort_keys=True, ensure_ascii=False) for t in target}:
                target.append(item)
    else:
        if target != source:
            conflicts.append({"path": path, "kept": target, "proposed": source})
    return target, conflicts

def main() -> int:
    ap = argparse.ArgumentParser(description="Non-destructive JSON union merge")
    ap.add_argument("--target", required=True); ap.add_argument("--source", required=True)
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--out", default="")
    args = ap.parse_args()
    t = Path(args.target); s = Path(args.source)
    data = json.loads(t.read_text(encoding="utf-8")) if t.exists() else {}
    src = json.loads(s.read_text(encoding="utf-8"))
    merged, conflicts = deep_union(json.loads(json.dumps(data)), src)
    res = {"verdict": "PASS", "target": args.target, "source": args.source,
           "added_keys": len(json.dumps(merged)) - len(json.dumps(data)),
           "conflicts_kept_from_target": conflicts, "dry_run": args.dry_run}
    if not args.dry_run:
        out = Path(args.out) if args.out else t
        if t.exists():
            shutil.copy2(t, t.with_suffix(t.suffix + f".bak-{int(time.time())}"))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        res["written"] = str(out)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
