"""Regression checks for the existing skill activation paths. No API calls."""
import json
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = {"find-skills": "найди навык для Blender",
         "ponytail": "оптимизация кода",
         "unslop": "дизайн интерфейса",
         "agent-reach": "исследование конкурентов"}

class AddedSkills(unittest.TestCase):
    def test_both_selection_paths(self):
        router = runpy.run_path(str(ROOT / "scripts/studio/router.py"))
        auto = runpy.run_path(str(ROOT / "scripts/studio/autoactivate.py"))
        for name, task in TASKS.items():
            with self.subTest(name=name):
                self.assertIn(name, router["route"](task, router["load_router"]()))
                self.assertIn(name, {s for hit in auto["match"](task) for s in hit["skills"]})
    def test_union_external_not_duplicate(self):
        builder = runpy.run_path(str(ROOT / "scripts/studio/skill_union.py"))
        for union in (builder["build"](), json.loads((ROOT / "SKILL_UNION.json").read_text())):
            canonical = [d["canonical"] for d in union["domains"].values()]
            for name in TASKS:
                rows = [row for row in canonical if row["name"] == name]
                self.assertEqual(len(rows), 1, name)
                self.assertEqual(rows[0]["source"], "external")
                self.assertEqual(rows[0]["path"], f".agents/skills/{name}/SKILL.md")
                self.assertTrue((ROOT / rows[0]["path"]).is_file())
            self.assertEqual(set(TASKS), set(union["external_skills"]))
    def test_graph_cache_contains_routes(self):
        graph = json.loads((ROOT / "graph.json").read_text())
        for name in TASKS:
            self.assertEqual(sum(n["id"] == f"skill:{name}" for n in graph["nodes"]), 1)
            self.assertTrue(any(e["from"] == "registry:SKILL_ROUTER.json" and e["to"] == f"skill:{name}" for e in graph["edges"]))
    def test_no_new_tools_for_unrelated_task(self):
        router = runpy.run_path(str(ROOT / "scripts/studio/router.py"))
        self.assertFalse(set(TASKS) & set(router["route"]("render Blender", router["load_router"]())))

if __name__ == "__main__":
    unittest.main()
