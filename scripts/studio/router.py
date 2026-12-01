#!/usr/bin/env python3
"""Skill Router — maps task text to 1-4 skills (lazy loading). Stdlib only."""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def load_router():
    return json.loads((ROOT / "SKILL_ROUTER.json").read_text(encoding="utf-8"))

def skill_path(name: str) -> Path | None:
    for base in (ROOT / ".agents/skills", ROOT / ".claude/skills"):
        path = base / name / "SKILL.md"
        if path.is_file():
            return path
    return None


def route(task: str, router: dict) -> list[str]:
    t = task.lower()
    picked: list[str] = []
    for r in router.get("routes", []):
        if any(k in t for k in r["keywords"]):
            for s in r["skills"]:
                # The registry may contain skills from another checkout; never route a missing file.
                if s not in picked and skill_path(s):
                    picked.append(s)
    if not picked:
        picked = [s for s in router.get("default", ["master-orchestrator", "pipeline-gate"]) if skill_path(s)]
    return picked[: router.get("max_skills_per_task", 4)]

def main() -> int:
    ap = argparse.ArgumentParser(description="MASTER STUDIO skill router")
    ap.add_argument("--task", required=True, help="task text")
    ap.add_argument("--budget", type=int, default=0, help="token budget (0 = ignore)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    router = load_router()
    skills = route(args.task, router)
    paths = []
    for s in skills:
        p = ROOT / ".agents" / "skills" / s / "SKILL.md"
        if not p.exists():
            p = ROOT / ".claude" / "skills" / s / "SKILL.md"
        paths.append(str(p.relative_to(ROOT)) if p.exists() else f"MISSING:{s}")
    out = {"task": args.task, "skills": skills, "paths": paths, "lazy": True}
    if args.budget:
        out["budget_warning"] = "budget set; load only listed skills" if args.budget > 0 else "budget 0"
    print(json.dumps(out, ensure_ascii=False, indent=2) if args.json else "\n".join(paths))
    return 0

if __name__ == "__main__":
    sys.exit(main())
