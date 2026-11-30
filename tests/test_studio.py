"""MASTER STUDIO V7.0 tests — stdlib unittest, real media via ffmpeg (imageio-ffmpeg)."""
import json, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "studio"))
import router as router_mod
import graph as graph_mod
import pipeline as pipeline_mod
import subtitle_check as sub_mod
import color_check as color_mod
import media

REGISTRIES = ["GLOBAL_SKILL_REGISTRY.json","TOOL_REGISTRY.json","MCP_REGISTRY.json",
              "AGENT_REGISTRY.json","SKILL_ROUTER.json","CAPABILITY_MATRIX.json",
              "SESSION_STATE.json","ERROR_REGISTRY.json","QUALITY_HISTORY.json",
              "REGRESSION_TESTS.json","STYLE_DNA.json","BRAND_LOCK.json",
              "FACE_LOCK.json","VOICE_LOCK.json","COLOR_LOCK.json","TOOL_STATUS.json"]

def ffmpeg():
    return media.ffmpeg_exe()

def make_video(path, src, dur=2):
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"{src}:duration={dur}:size=160x120:rate=5",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
                   check=True, timeout=60)

class RegistryTests(unittest.TestCase):
    def test_registries_valid_json(self):
        for f in REGISTRIES:
            with self.subTest(f=f):
                json.loads((ROOT / f).read_text(encoding="utf-8"))
    def test_agents_md_exists(self):
        self.assertTrue((ROOT / "AGENTS.md").exists())
    def arena_owned_skills(self) -> set[str]:
        """Arena-authored skills per SKILL_UNION.json. Skills of another base (Kimi factory)
        are foreign: they must be preserved as-is, so they are not required to carry our block."""
        u = json.loads((ROOT / "SKILL_UNION.json").read_text(encoding="utf-8"))
        names = set()
        for dom in u["domains"].values():
            if dom["canonical"]["source"] == "arena":
                names.add(dom["canonical"]["name"])
            for m in dom["merged_duplicates"]:
                if m["source"] == "arena":
                    names.add(m["name"])
        return names

    def test_skills_have_v7_block(self):
        arena = self.arena_owned_skills()
        self.assertGreaterEqual(len(arena), 20, "arena skill union shrank")
        foreign = []
        for d in (ROOT / ".agents" / "skills").iterdir():
            if not d.is_dir():
                continue
            if d.name not in arena:
                foreign.append(d.name)
                continue
            with self.subTest(skill=d.name):
                self.assertIn("V7.0 real implementation", (d / "SKILL.md").read_text(encoding="utf-8"))
        self.foreign_skills = foreign  # reported, never rewritten

class RouterTests(unittest.TestCase):
    def setUp(self):
        self.router = json.loads((ROOT / "SKILL_ROUTER.json").read_text(encoding="utf-8"))
    def test_voice_task(self):
        self.assertIn("voice-lipsync", router_mod.route("voice lip sync check", self.router))
    def test_color_task(self):
        self.assertIn("color-grading", router_mod.route("color grading skin tone", self.router))
    def test_unknown_uses_default(self):
        self.assertIn("master-orchestrator", router_mod.route("zzzqqq unknown", self.router))

class GraphTests(unittest.TestCase):
    def test_build_excludes_secrets(self):
        g = graph_mod.build()
        self.assertGreater(len(g["nodes"]), 10)
        for n in g["nodes"]:
            self.assertNotRegex(n["label"], r"(?i)api[_-]?key|password")
    def test_query(self):
        g = graph_mod.build()
        self.assertTrue(any("voice" in h["label"] for h in graph_mod.query("voice", g)))

class PipelineTests(unittest.TestCase):
    def test_fresh_state_ok(self):
        state = json.loads((ROOT / "SESSION_STATE.json").read_text(encoding="utf-8"))
        r = pipeline_mod.check(state)
        self.assertTrue(r["ok"]); self.assertEqual(r["current"], "1_market")
    def test_skip_gate_detected(self):
        state = {"pipeline": {s: "todo" for s in pipeline_mod.STEPS}}
        state["pipeline"]["5_script"] = "done"
        self.assertFalse(pipeline_mod.check(state)["ok"])

class SubtitleTests(unittest.TestCase):
    def test_good_srt(self):
        cues = sub_mod.parse_srt("1\n00:00:00,000 --> 00:00:02,000\nHello\n")
        self.assertEqual(sub_mod.check(cues, 5.0)["verdict"], "PASS")
    def test_overlap_fails(self):
        cues = sub_mod.parse_srt("1\n00:00:00,000 --> 00:00:03,000\nA\n\n2\n00:00:02,000 --> 00:00:04,000\nB\n")
        self.assertEqual(sub_mod.check(cues, 5.0)["verdict"], "FAIL")

class ColorTests(unittest.TestCase):
    def test_real_gray_pass_white_fail(self):
        with tempfile.TemporaryDirectory() as d:
            gray = Path(d) / "gray.mp4"; white = Path(d) / "white.mp4"
            make_video(gray, "color=c=0x505050"); make_video(white, "color=c=white")
            fg = media.extract_frames(str(gray), f"{d}/fg", fps=1, max_frames=2)
            fw = media.extract_frames(str(white), f"{d}/fw", fps=1, max_frames=2)
            self.assertEqual(color_mod.check(fg)["verdict"], "PASS")
            self.assertEqual(color_mod.check(fw)["verdict"], "FAIL")

class SecretScanTests(unittest.TestCase):
    def test_no_secrets(self):
        pat = re.compile(r"(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})")
        n = 0
        for p in list((ROOT / "scripts" / "studio").glob("*")) + list((ROOT / ".agents").rglob("*")):
            if p.is_file():
                n += 1
                self.assertIsNone(pat.search(p.read_text(encoding="utf-8", errors="ignore")), str(p))
        self.assertGreater(n, 10)

if __name__ == "__main__":
    unittest.main()
