"""MASTER STUDIO V6.0 tests — stdlib unittest only (no pytest needed)."""
import json, re, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "studio"))
import router as router_mod
import graph as graph_mod
import pipeline as pipeline_mod
import lipsync_check as lip_mod
import color_check as color_mod
import self_improve as si_mod

REGISTRIES = ["GLOBAL_SKILL_REGISTRY.json","TOOL_REGISTRY.json","MCP_REGISTRY.json",
              "AGENT_REGISTRY.json","SKILL_ROUTER.json","CAPABILITY_MATRIX.json",
              "SESSION_STATE.json","ERROR_REGISTRY.json","QUALITY_HISTORY.json",
              "REGRESSION_TESTS.json","STYLE_DNA.json","BRAND_LOCK.json",
              "FACE_LOCK.json","VOICE_LOCK.json","COLOR_LOCK.json"]

class RegistryTests(unittest.TestCase):
    def test_registries_valid_json(self):
        for f in REGISTRIES:
            with self.subTest(f=f):
                json.loads((ROOT / f).read_text(encoding="utf-8"))
    def test_agents_md_exists(self):
        self.assertTrue((ROOT / "AGENTS.md").exists())
    def test_skills_on_disk(self):
        reg = json.loads((ROOT / "GLOBAL_SKILL_REGISTRY.json").read_text(encoding="utf-8"))
        for s in reg["skills"]:
            if s["status"] == "existing-on-king-branch":
                continue
            with self.subTest(skill=s["name"]):
                self.assertTrue((ROOT / s["path"]).exists(), s["path"])

class RouterTests(unittest.TestCase):
    def setUp(self):
        self.router = json.loads((ROOT / "SKILL_ROUTER.json").read_text(encoding="utf-8"))
    def test_voice_task(self):
        skills = router_mod.route("voice lip sync check", self.router)
        self.assertIn("voice-lipsync", skills)
        self.assertLessEqual(len(skills), 4)
    def test_color_task(self):
        skills = router_mod.route("color grading skin tone", self.router)
        self.assertIn("color-grading", skills)
    def test_unknown_uses_default(self):
        skills = router_mod.route("zzzqqq unknown", self.router)
        self.assertIn("master-orchestrator", skills)

class GraphTests(unittest.TestCase):
    def test_build_excludes_secrets(self):
        g = graph_mod.build()
        self.assertGreater(len(g["nodes"]), 10)
        for n in g["nodes"]:
            self.assertNotRegex(n["label"], r"(?i)api[_-]?key|password")
    def test_query(self):
        g = graph_mod.build()
        hits = graph_mod.query("voice", g)
        self.assertTrue(any("voice" in h["label"] for h in hits))

class PipelineTests(unittest.TestCase):
    def test_fresh_state_ok(self):
        state = json.loads((ROOT / "SESSION_STATE.json").read_text(encoding="utf-8"))
        r = pipeline_mod.check(state)
        self.assertTrue(r["ok"])
        self.assertEqual(r["current"], "1_market")
    def test_skip_gate_detected(self):
        state = {"pipeline": {s: "todo" for s in pipeline_mod.STEPS}}
        state["pipeline"]["5_script"] = "done"
        r = pipeline_mod.check(state)
        self.assertFalse(r["ok"])
        self.assertIn("5_script", r["violations"])

class LipsyncTests(unittest.TestCase):
    def test_good_srt(self):
        cues = lip_mod.parse_srt("1\n00:00:00,000 --> 00:00:02,000\nHello\n\n2\n00:00:02,500 --> 00:00:04,000\nWorld\n")
        r = lip_mod.check(cues, 4.0)
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["av_sync"], "NOT VERIFIED (needs Whisper/ffmpeg host)")
    def test_bad_srt_overlap(self):
        cues = lip_mod.parse_srt("1\n00:00:00,000 --> 00:00:03,000\nHello\n\n2\n00:00:02,000 --> 00:00:04,000\nWorld\n")
        r = lip_mod.check(cues, 4.0)
        self.assertEqual(r["verdict"], "FAIL")

class ColorTests(unittest.TestCase):
    def test_ppm_no_cast(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.ppm"
            p.write_bytes(b"P6\n2 2\n255\n" + bytes([100,100,100]*4))
            r = color_mod.check(p)
            self.assertEqual(r["verdict"], "PASS")
            self.assertEqual(r["scopes"], "NOT VERIFIED (needs Pillow/ffmpeg host)")

class SelfImproveTests(unittest.TestCase):
    def test_valid_report(self):
        r = si_mod.run({"defects": ["lip_desync"], "cycles": 2})
        self.assertEqual(r["verdict"], "PASS")
    def test_cycle_cap(self):
        r = si_mod.run({"defects": [], "cycles": 99})
        self.assertEqual(r["cycles"], 3)

class MemoryTests(unittest.TestCase):
    def test_memory_files_exist(self):
        for f in ["GLOBAL_MEMORY.md","LEARNED_RULES.md","BEST_PRACTICES.md","FAILED_APPROACHES.md"]:
            self.assertTrue((ROOT / f).exists(), f)

class SecretScanTests(unittest.TestCase):
    def test_no_secrets_in_studio_files(self):
        pat = re.compile(r"(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[bap]-[A-Za-z0-9-]+|ghp_[A-Za-z0-9]{20,})")
        checked = 0
        for p in list((ROOT / "scripts" / "studio").glob("*")) + list((ROOT / ".agents").rglob("*")):
            if p.is_file():
                checked += 1
                self.assertIsNone(pat.search(p.read_text(encoding="utf-8", errors="ignore")), str(p))
        self.assertGreater(checked, 10)

if __name__ == "__main__":
    unittest.main()
