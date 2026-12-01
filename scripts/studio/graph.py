#!/usr/bin/env python3
"""GRAPH-FIRST memory graph (Graphify reimplementation, stdlib, deterministic).
Builds graph.json from skills/agents/registries/locks. Excludes secrets & large files."""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SECRET_RE = re.compile(r"(api[_-]?key|token|password|secret|bearer)", re.I)
SKIP_SUFFIXES = {".mp4", ".m4a", ".mp3", ".jpg", ".jpeg", ".png", ".mov", ".wav", ".db"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", "build", "dist"}

def is_secret_path(p: Path) -> bool:
    return bool(SECRET_RE.search(p.name)) or p.suffix.lower() in SKIP_SUFFIXES

def build() -> dict:
    nodes, edges = [], []
    def add(nid, kind, label, path=""):
        nodes.append({"id": nid, "kind": kind, "label": label, "path": path})
    for d in sorted((ROOT / ".agents" / "skills").iterdir()) if (ROOT / ".agents" / "skills").exists() else []:
        if d.is_dir():
            add(f"skill:{d.name}", "skill", d.name, f".agents/skills/{d.name}/SKILL.md")
    for f in sorted((ROOT / ".claude" / "agents").glob("*.md")) if (ROOT / ".claude" / "agents").exists() else []:
        add(f"agent:{f.stem}", "agent", f.stem, f".claude/agents/{f.name}")
    for name in ["GLOBAL_SKILL_REGISTRY.json","TOOL_REGISTRY.json","MCP_REGISTRY.json","AGENT_REGISTRY.json",
                 "SKILL_ROUTER.json","CAPABILITY_MATRIX.json","SESSION_STATE.json","STYLE_DNA.json",
                 "BRAND_LOCK.json","FACE_LOCK.json","VOICE_LOCK.json","COLOR_LOCK.json"]:
        if (ROOT / name).exists():
            add(f"registry:{name}", "registry", name, name)
    for name in ["AGENTS.md","GLOBAL_MEMORY.md","LEARNED_RULES.md","BEST_PRACTICES.md","FAILED_APPROACHES.md"]:
        if (ROOT / name).exists():
            add(f"doc:{name}", "doc", name, name)
    # edges: router -> skills, orchestrator -> all loop agents
    try:
        router = json.loads((ROOT / "SKILL_ROUTER.json").read_text(encoding="utf-8"))
        for r in router.get("routes", []):
            for s in r["skills"]:
                edges.append({"from": "registry:SKILL_ROUTER.json", "to": f"skill:{s}", "why": "routes keyword"})
    except Exception:
        pass
    for a in ["producer","inspector","critic","improver","learning-agent"]:
        edges.append({"from": "agent:orchestrator", "to": f"agent:{a}", "why": "self-improvement loop"})
    # secret exclusion proof: scan for secret-like filenames (excluding .git)
    excluded = []
    for p in ROOT.rglob("*"):
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        if p.is_file() and is_secret_path(p):
            excluded.append(str(p.relative_to(ROOT)))
    return {"version": "6.0.0", "nodes": nodes, "edges": edges, "excluded_secret_or_media": excluded[:50]}

def query(keyword: str, graph: dict) -> list[dict]:
    k = keyword.lower()
    return [n for n in graph["nodes"] if k in n["label"].lower() or k in n["id"].lower()]

def main() -> int:
    ap = argparse.ArgumentParser(description="GRAPH-FIRST graph builder")
    ap.add_argument("cmd", choices=["build", "query"])
    ap.add_argument("keyword", nargs="?")
    args = ap.parse_args()
    if args.cmd == "build":
        g = build()
        (ROOT / "graph.json").write_text(json.dumps(g, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"graph.json: {len(g['nodes'])} nodes, {len(g['edges'])} edges, {len(g['excluded_secret_or_media'])} excluded")
    else:
        g = json.loads((ROOT / "graph.json").read_text(encoding="utf-8")) if (ROOT / "graph.json").exists() else build()
        print(json.dumps(query(args.keyword or "", g), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
