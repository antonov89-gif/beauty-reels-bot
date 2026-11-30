#!/usr/bin/env python3
"""Unified Memory: Graphify (graph of links) + Memory Engine (state/decisions/tasks/lessons)
+ ASSETS.json (SHA-256 reuse). Split: global / channel / project. No competing systems.
Kimi factory files (scripts/memory_engine.py etc.) are NOT accessible from Arena (403) —
this module implements the same interface so merge is mechanical when access returns.
Usage: memory_unified.py init | add-asset <file> | verify-assets | scope <global|channel|project>"""
import argparse, hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Regenerated at session start / by tests -> hash pinning would produce false MISMATCH.
VOLATILE = {"AUTOACTIVATE.json", "SESSION_START.md", "RECOVERY_REPORT.json", "SKILL_UNION.json",
            "ASSETS.arena.json", "graph.json", "INTEGRATION_REPORT.json", "SYSTEM_CHECK.json"}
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

def resolve(path: str) -> Path:
    """Relative paths are repo-relative (never CWD-relative), so the tool works from any directory
    and on any base (Arena branch or the Kimi factory)."""
    q = Path(path)
    return q if q.is_absolute() else ROOT / q


def add_asset(path: str) -> dict:
    p = resolve(path)
    if not p.exists():
        return {"verdict": "FAIL", "reason": f"not found: {path}"}
    data = json.loads(ASSETS.read_text(encoding="utf-8")) if ASSETS.exists() else {}
    data.setdefault("version", "8.0.0")
    assets = data.setdefault("assets", [])  # keeps every other key the factory put here
    entry = {"path": path if not Path(path).is_absolute() else str(p),
             "sha256": sha256(p), "bytes": p.stat().st_size}
    if p.name in VOLATILE:
        entry["volatile"] = True
    data["assets"] = [a for a in assets if a.get("path") != entry["path"]] + [entry]
    ASSETS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"verdict": "PASS", **entry, "foreign_keys_preserved": sorted(k for k in data if k not in ("version", "assets"))}

def verify_assets(strict: bool = False) -> dict:
    """Verify SHA-256 of registered assets.

    Non-strict (default, safe on a foreign base such as the Kimi factory): verdict reflects only
    assets this studio registered; foreign entries are listed under `attention` and never silently
    rewritten. Strict: any mismatch or missing file fails the whole registry.
    """
    data = json.loads(ASSETS.read_text(encoding="utf-8")) if ASSETS.exists() else {"assets": []}
    own = {a.get("path") for a in _own_entries()} | {str(resolve(a.get("path", ""))) for a in _own_entries()}
    results, attention = [], []
    for a in data.get("assets", []):
        path = a.get("path", "")
        p = resolve(path)
        volatile = bool(a.get("volatile")) or p.name in VOLATILE
        if not p.exists():
            status = "MISSING"
        elif volatile:
            status = "OK"  # volatile artifact: presence is the contract, content is regenerated
        elif sha256(p) == a.get("sha256"):
            status = "OK"
        else:
            status = "MISMATCH"
        row = {"path": path, "status": status, "owner": "arena" if path in own else "foreign",
               "volatile": bool(a.get("volatile")) or Path(path).name in VOLATILE}
        results.append(row)
        if status != "OK" and row["owner"] == "foreign":
            attention.append(row)
    bad_own = [r for r in results if r["status"] != "OK" and r["owner"] == "arena"]
    bad_any = [r for r in results if r["status"] != "OK"]
    verdict = "PASS" if not (bad_any if strict else bad_own) else "FAIL"
    return {"verdict": verdict, "strict": strict, "assets": results,
            "attention_foreign": attention,
            "note": "foreign entries are never modified by this tool"}


def _own_entries() -> list[dict]:
    p = ROOT / "ASSETS.arena.json"
    return json.loads(p.read_text(encoding="utf-8")).get("assets", []) if p.exists() else []

STUDIO_DIR = "scripts/studio"
REGISTRY_FILES = [
    "AGENTS.md", ".gitignore",
    "COMPONENT_MANIFEST.json", "TOOL_INTEGRATION.json", "SKILL_UNION.json", "AUTOACTIVATE.json",
    "transfer/apply.sh", "transfer/verify.sh", "transfer/bootstrap-in-factory.sh",
    "vendor/fetch-openmontage.sh", "vendor/fetch-freellmapi.sh", "vendor/fetch-rtk.sh",
]


def default_paths() -> list[str]:
    """Every studio module + the registries that recovery depends on.

    Derived, not hardcoded: a new controller (e.g. freellmapi_ctl.py) is covered the moment it is
    added, so the permanent-memory index cannot silently drift behind the code.
    """
    mods = sorted(str(f.relative_to(ROOT)) for f in (ROOT / STUDIO_DIR).glob("*.py"))
    seen, out = set(), []
    for rel in mods + REGISTRY_FILES:
        if rel not in seen and (ROOT / rel).exists():
            seen.add(rel); out.append(rel)
    return out


def register_all(paths: list[str]) -> dict:
    """Register studio-owned files (SHA-256) so recovery can verify them without reinstall."""
    own = ROOT / "ASSETS.arena.json"
    data = {"version": "8.2.0", "assets": [], "selection": "derived: all scripts/studio/*.py + registries"}
    for rel in paths:
        p = ROOT / rel
        if p.exists():
            e = {"path": rel, "sha256": sha256(p), "bytes": p.stat().st_size}
            if p.name in VOLATILE:
                e["volatile"] = True
            data["assets"].append(e)
    own.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for a in data["assets"]:
        add_asset(a["path"])
    return {"verdict": "PASS", "registered": len(data["assets"]), "index": str(own.name)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Unified memory (Graphify + Memory Engine + ASSETS)")
    ap.add_argument("cmd", choices=["init", "add-asset", "verify-assets", "scope", "register-all"])
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--paths", default="")
    ap.add_argument("value", nargs="?")
    args = ap.parse_args()
    if args.cmd == "init":
        print(json.dumps(init(), ensure_ascii=False, indent=2))
    elif args.cmd == "add-asset":
        print(json.dumps(add_asset(args.value or ""), ensure_ascii=False, indent=2))
    elif args.cmd == "verify-assets":
        print(json.dumps(verify_assets(args.strict), ensure_ascii=False, indent=2))
    elif args.cmd == "register-all":
        pats = [x for x in args.paths.split(",") if x.strip()] or default_paths()
        print(json.dumps(register_all(pats), ensure_ascii=False, indent=2))
    else:
        print(json.dumps({"scope": args.value, "dir": f"memory/{args.value}/",
                          "graph": "graph.json (Graphify)", "assets": "ASSETS.json"}, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
