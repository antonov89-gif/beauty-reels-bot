#!/usr/bin/env python3
"""Acceptance checks for four project skills; never installs or calls an LLM."""
import argparse
import json
import re
import shutil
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

def run(args, timeout=45):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                          timeout=timeout, check=True).stdout

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opencode", action="store_true",
                        help="Run native OpenCode skill discovery; use only in an approved running workspace")
    args = parser.parse_args()
    registry = json.loads((ROOT / "GLOBAL_SKILL_REGISTRY.json").read_text())
    result = {}
    for name, task in TASKS.items():
        path = ROOT / ".agents" / "skills" / name / "SKILL.md"
        entry = [s for s in registry["skills"] if s["name"] == name]
        text = path.read_text(encoding="utf-8")
        assert re.search(r"^name: " + re.escape(name) + r"$", text, re.M)
        assert len(entry) == 1 and (ROOT / entry[0]["path"]) == path
        assert (path.parent / "LICENSE").is_file()
        routed = json.loads(run([sys.executable, "scripts/studio/router.py", "--task", task, "--json"]))
        assert name in routed["skills"] and str(path.relative_to(ROOT)) in routed["paths"]
        result[name] = {"registry_and_router": "PASS", "native_discovery": "NOT VERIFIED",
                        "real_task": "NOT VERIFIED"}
    for name in ("snapshot.mjs", "story-path.mjs", "story.mjs"):
        path = ROOT / ".agents/skills/unslop/scripts" / name
        assert path.is_file()
        if shutil.which("node"):
            run(["node", "--check", str(path)])
    if args.opencode:
        try:
            # Native discovery only, no prompt, model request or server restart.
            output = run(["opencode", "debug", "skill"], timeout=60)
            items = json.loads(output)
            if not isinstance(items, list):
                raise ValueError("Unexpected native discovery output")
            for name in TASKS:
                matches = [x for x in items if isinstance(x, dict) and x.get("name") == name]
                # Verify the actual loaded content, not only a matching name.
                local = (ROOT / ".agents/skills" / name / "SKILL.md").read_text(encoding="utf-8")
                result[name]["native_discovery"] = (
                    "PASS" if len(matches) == 1 and
                    isinstance(matches[0].get("content"), str) and
                    matches[0]["content"].strip() in local and
                    len(matches[0]["content"].strip()) > 100 and
                    ("Mandatory factory policy" in matches[0]["content"] or
                     "Local factory safety policy" in matches[0]["content"])
                    else "NOT VERIFIED")
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(args.opencode and any(v["native_discovery"] != "PASS" for v in result.values()))

if __name__ == "__main__":
    sys.exit(main())
