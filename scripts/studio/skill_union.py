#!/usr/bin/env python3
"""Skill Union: merge Arena V7/V8 skills with the king branch's original 33 skills by FUNCTION,
duplicates excluded. Kimi factory skills are reserved placeholders (factory is 403 from Arena) and
are filled by the same script when run inside youtube-content-factory.
Usage: skill_union.py [--write SKILL_UNION.json]"""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARENA = ROOT / ".agents" / "skills"
KING = ROOT / "transfer" / "king-export" / ".claude" / "skills"

# functional domain -> canonical owner + merged duplicates (name -> source)
DOMAINS = {
    "orchestration":   {"canonical": ("master-orchestrator", "arena"), "merged": [("using-agent-skills", "king"), ("skill-router", "arena")]},
    "quality-gate":    {"canonical": ("authenticity-check", "king"), "merged": [("authenticity-check", "arena"), ("pipeline-gate", "arena"), ("constraint-driven-development", "king")]},
    "video-analysis":  {"canonical": ("video-dna-analyzer", "king"), "merged": [("youtube-cinematic-dna", "king"), ("channel-style-dna", "king"), ("reverse-video", "arena"), ("cinematic-youtube", "king")]},
    "video-production":{"canonical": ("claude-youtube", "king"), "merged": [("studio-2d", "arena"), ("studio-3d", "arena"), ("image-video-generation", "arena"), ("editing-sound", "arena")]},
    "voice":           {"canonical": ("voice-lipsync", "arena"), "merged": []},
    "script-idea":     {"canonical": ("script-director", "arena"), "merged": [("idea-refine", "king"), ("planning-and-task-breakdown", "king")]},
    "growth":          {"canonical": ("youtube-growth-engine", "king"), "merged": [("youtube-growth", "arena")]},
    "context-memory":  {"canonical": ("context-engineering", "king"), "merged": [("context-engineering", "arena"), ("unified-memory", "arena"), ("graphify-memory", "arena"), ("token-economy", "arena")]},
    "model-economy":   {"canonical": ("model-routing", "arena"), "merged": []},
    "execution":       {"canonical": ("code-mode", "arena"), "merged": [("claude-automation-recommender", "king")]},
    "self-improvement":{"canonical": ("self-improvement", "arena"), "merged": [("debugging-and-error-recovery", "king"), ("doubt-driven-development", "king")]},
    "color-grade":     {"canonical": ("color-grading", "arena"), "merged": []},
    "spec-sdd":        {"canonical": ("spec-driven-development", "king"), "merged": [("source-driven-development", "king"), ("documentation-and-adrs", "king")]},
    "production-engine": {"canonical": ("video-production-system", "arena"), "merged": []},
    "tool-integration": {"canonical": ("tool-integration", "arena"), "merged": []},
    "engineering":     {"canonical": ("incremental-implementation", "king"),
                        "merged": [("test-driven-development", "king"), ("code-review-and-quality", "king"), ("code-simplification", "king"),
                                   ("api-and-interface-design", "king"), ("performance-optimization", "king"), ("observability-and-instrumentation", "king"),
                                   ("security-and-hardening", "king"), ("frontend-ui-engineering", "king"), ("browser-testing-with-devtools", "king"),
                                   ("ci-cd-and-automation", "king"), ("git-workflow-and-versioning", "king"), ("deprecation-and-migration", "king"),
                                   ("shipping-and-launch", "king")]},
    "skill-discovery": {"canonical": ("find-skills", "external"), "merged": []},
    "minimal-engineering": {"canonical": ("ponytail", "external"), "merged": []},
    "interface-refinement": {"canonical": ("unslop", "external"), "merged": []},
    "public-research": {"canonical": ("agent-reach", "external"), "merged": [("agent-reach", "king")]},
}

def desc(path: Path) -> str:
    if not path.exists():
        return ""
    t = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"^---\n(.*?)\n---", t, re.S)
    if not m:
        return ""
    d = re.search(r"^description:\s*(.+?)$", m.group(1), re.M)
    return (d.group(1).strip() if d else "")[:200]

def skill_path(name: str, source: str) -> str:
    if source == "king":
        p = KING / name / "SKILL.md"
        return f"transfer/king-export/.claude/skills/{name}/SKILL.md" if p.exists() else ""
    if source == "kimi":
        return f".agents/skills/{name}/SKILL.md"  # filled inside factory
    p = ARENA / name / "SKILL.md"
    return f".agents/skills/{name}/SKILL.md" if p.exists() else ""

def build() -> dict:
    domains, missing, kimi_reserved = {}, [], []
    for dom, spec in DOMAINS.items():
        cname, csrc = spec["canonical"]
        entry = {"canonical": {"name": cname, "source": csrc, "path": skill_path(cname, csrc),
                               "description": desc(ROOT / skill_path(cname, csrc)) if skill_path(cname, csrc) else ""},
                 "merged_duplicates": []}
        if not entry["canonical"]["path"] and csrc != "kimi":
            missing.append(cname)
        for mname, msrc in spec["merged"]:
            mp = skill_path(mname, msrc)
            entry["merged_duplicates"].append({"name": mname, "source": msrc, "path": mp,
                                               "action": "merged-into-canonical (no duplicate registry entry)"})
            if not mp and msrc != "kimi":
                missing.append(mname)
        domains[dom] = entry
    # Kimi factory skills: reserved, verified only inside the factory repo
    for name in ["hyperframes", "factory-2d-lib", "factory-3d-lib", "memory-engine", "rtk", "context-mode", "graphify"]:
        kimi_reserved.append({"name": name, "source": "kimi", "status": "RESERVED — factory 403 from Arena; verify inside youtube-content-factory"})
    all_dirs = sorted(p.name for p in ARENA.iterdir() if (p / "SKILL.md").exists()) if ARENA.exists() else []
    king_all = sorted(p.name for p in KING.iterdir() if (p / "SKILL.md").exists()) if KING.exists() else []
    covered = {d["canonical"]["name"] for d in domains.values()} | {m["name"] for d in domains.values() for m in d["merged_duplicates"]}

    def arena_authored(name: str) -> bool:
        """Arena-layer skills carry the implementation marker; another base's skills (Kimi) do not.
        Foreign skills are preserved untouched and reported separately — they are not 'uncovered'."""
        f = ARENA / name / "SKILL.md"
        return f.exists() and "V7.0 real implementation" in f.read_text(encoding="utf-8", errors="replace")

    external_names = {d["canonical"]["name"] for d in domains.values() if d["canonical"]["source"] == "external"}
    external = sorted(set(all_dirs) & external_names)
    arena_all = [n for n in all_dirs if n not in external_names and (arena_authored(n) or n in covered)]
    foreign = sorted(n for n in all_dirs if n not in arena_all and n not in covered)
    uncovered = sorted(n for n in arena_all if n not in covered) + \
        sorted(n for n in king_all if n not in covered)
    return {"version": "8.2.0", "generated_by": "scripts/studio/skill_union.py",
            "counts": {"domains": len(domains), "arena_skills": len(arena_all), "king_skills": len(king_all),
                       "foreign_base_skills": len(foreign), "external_skills": len(external),
                       "unique_in_union": len(covered & set(arena_all + king_all + external))},
            "foreign_base_skills": foreign, "external_skills": external,
            "uncovered": uncovered,
            "missing_paths": sorted(set(missing)), "domains": domains,
            "kimi_reserved": kimi_reserved,
            "principle": "merge by function, keep ONE canonical per function, duplicates are pointers not copies"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Skill union by function")
    ap.add_argument("--write", default="SKILL_UNION.json")
    args = ap.parse_args()
    u = build()
    Path(args.write).write_text(json.dumps(u, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: u[k] for k in ("version", "counts", "uncovered", "missing_paths")}, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
