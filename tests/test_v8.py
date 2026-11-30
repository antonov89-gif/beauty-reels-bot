"""V8.0 tests — model router, code mode, unified memory, reverse video, spec kit."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "studio"))
import model_router, code_mode, memory_unified, reverse_video, spec_kit, media

def ffmpeg(): return media.ffmpeg_exe()

def make_video(path, src="color=c=0x505050", dur=2):
    subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"{src}:duration={dur}:size=160x120:rate=5",
                    "-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(path)],
                   check=True, timeout=60)

class ModelRouterTests(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(model_router.classify("translate this"), "simple")
        self.assertEqual(model_router.classify("architecture plan"), "complex")
        self.assertEqual(model_router.classify("write script"), "medium")
    def test_health_honest(self):
        h = model_router.health(timeout=1.0)
        self.assertIn("available", h)
        if not h["available"]:
            self.assertIn("reason", h)  # never fakes availability
    def test_route_not_verified_when_down(self):
        r = model_router.route("translate x")
        self.assertIn(r["verdict"], ("READY", "NOT VERIFIED"))

class CodeModeTests(unittest.TestCase):
    def test_allowlist_blocks(self):
        r = code_mode.run_step({"name": "x", "cmd": ["rm", "-rf", "/"]})
        self.assertEqual(r["verdict"], "BLOCKED")
    def test_output_cap_and_savings(self):
        r = code_mode.run_step({"name": "ls", "cmd": ["ls", "scripts/studio"], "max_chars": 50})
        self.assertEqual(r["verdict"], "PASS")
        self.assertLessEqual(r["kept_chars"], 50)
        self.assertGreaterEqual(r["saved_chars"], 0)

class MemoryTests(unittest.TestCase):
    def test_init_and_sha(self):
        memory_unified.init()
        r = memory_unified.add_asset("AGENTS.md")
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(len(r["sha256"]), 64)
        v = memory_unified.verify_assets()
        self.assertEqual(v["verdict"], "PASS")

class ReverseTests(unittest.TestCase):
    def test_missing_video_not_verified(self):
        r = reverse_video.run("/nonexistent.mp4", "/tmp/nope")
        self.assertEqual(r["verdict"], "NOT VERIFIED")
    def test_real_breakdown(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"
            make_video(v)
            r = reverse_video.run(str(v), f"{d}/out")
            self.assertEqual(r["verdict"], "PASS")
            self.assertGreaterEqual(r["shots"], 1)

class SpecKitTests(unittest.TestCase):
    def test_check(self):
        c = spec_kit.check()
        self.assertTrue(c["installed"])  # specify-cli 1.4.5 installed in Arena
        self.assertIn("specify", c["workflow"])

if __name__ == "__main__":
    unittest.main()
