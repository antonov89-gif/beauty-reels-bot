#!/usr/bin/env python3
"""Discover skills/agents on disk and validate against registries. Stdlib only."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def discover() -> dict:
    agents_skills = sorted(p.name for p in (ROOT / ".agents" / "skills").iterdir() if p.is_dir()) if (ROOT / ".agents" / "skills").exists() else []
    claude_skills = sorted(p.name for p in (ROOT / ".claude" / "skills").iterdir() if p.is_dir()) if (ROOT / ".claude" / "skills").exists() else []
    agents = sorted(p.stem for p in (ROOT / ".claude" / "agents").glob("*.md")) if (ROOT / ".claude" / "agents").exists() else []
    reg = json.loads((ROOT / "GLOBAL_SKILL_REGISTRY.json").read_text(encoding="utf-8"))
    reg_names = sorted(s["name"] for s in reg.get("skills", []))
    missing = [n for n in reg_names if n not in agents_skills and n not in claude_skills and n != "authenticity-check"]
    return {"agents_skills": agents_skills, "claude_skills": claude_skills, "agents": agents,
            "registry": reg_names, "missing_on_disk": missing}

if __name__ == "__main__":
    d = discover()
    print(json.dumps(d, ensure_ascii=False, indent=2))
    sys.exit(1 if d["missing_on_disk"] else 0)
