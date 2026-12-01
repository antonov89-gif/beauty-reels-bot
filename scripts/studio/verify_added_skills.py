#!/usr/bin/env python3
"""Offline acceptance checks for four canonical skills and the existing router."""
import json
import re
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASKS = {
    "find-skills": "найди навык для Blender",
    "ponytail": "оптимизация кода",
    "unslop": "дизайн интерфейса",
    "agent-reach": "исследование конкурентов",
}
LICENSE_MARKERS = {
    "find-skills": "MIT License",
    "ponytail": "MIT License",
    "unslop": "Attribution 4.0 International",
    "agent-reach": "MIT License",
}


def main() -> int:
    registry = json.loads((ROOT / "GLOBAL_SKILL_REGISTRY.json").read_text(encoding="utf-8"))
    results = {}
    for name, task in TASKS.items():
        canonical = ROOT / ".agents/skills" / name / "SKILL.md"
        entries = [item for item in registry["skills"] if item["name"] == name]
        assert len(entries) == 1 and entries[0]["path"] == canonical.relative_to(ROOT).as_posix(), name
        license_file = canonical.parent / "LICENSE"
        assert canonical.is_file() and license_file.is_file(), name
        assert LICENSE_MARKERS[name] in license_file.read_text(encoding="utf-8"), name
        text = canonical.read_text(encoding="utf-8")
        assert re.search(r"^name: " + re.escape(name) + r"$", text, re.M), name
        adapter = (ROOT / ".claude/skills" / name / "SKILL.md").read_text(encoding="utf-8")
        assert str(canonical.relative_to(ROOT)) in adapter, f"adapter does not point to canonical {name}"
        completed = subprocess.run(
            [sys.executable, "scripts/studio/router.py", "--task", task, "--json"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        routed = json.loads(completed.stdout)
        assert name in routed["skills"], f"{name} not routed for {task!r}: {routed}"
        assert str(canonical.relative_to(ROOT)) in routed["paths"], f"wrong canonical path: {routed}"
        assert all(path.startswith(".agents/") or path.startswith(".claude/") for path in routed["paths"]), routed
        assert len(routed["skills"]) <= int(json.loads((ROOT / "SKILL_ROUTER.json").read_text())["max_skills_per_task"])
        source_metadata = " ".join((ROOT / "GLOBAL_SKILL_REGISTRY.json").read_text(encoding="utf-8").splitlines())
        assert name in source_metadata
        # Check all relative Markdown links in the skill and its referenced docs/assets.
        for markdown in canonical.parent.rglob("*.md"):
            for target in re.findall(r"\[[^]]*\]\(([^)]+)\)", markdown.read_text(encoding="utf-8")):
                target = target.split("#", 1)[0]
                if target and not re.match(r"(?:https?://|mailto:)", target):
                    assert (markdown.parent / target).exists(), f"broken local link: {markdown}: {target}"
        results[name] = {"routing": "PASS", "canonical_file_and_license": "PASS", "adapter": "PASS"}

    # Exercise the existing Graphify builder in memory; do not generate graph.json.
    graph = runpy.run_path(str(ROOT / "scripts/studio/graph.py"))["build"]()
    graph_skills = {node["id"] for node in graph["nodes"] if node["kind"] == "skill"}
    assert {f"skill:{name}" for name in TASKS} <= graph_skills
    graph_edges = {(edge["from"], edge["to"]) for edge in graph["edges"]}
    assert all(("registry:SKILL_ROUTER.json", f"skill:{name}") in graph_edges for name in TASKS)

    for script in (ROOT / ".agents/skills/unslop/scripts").glob("*.mjs"):
        subprocess.run(["node", "--check", str(script)], cwd=ROOT, check=True)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
