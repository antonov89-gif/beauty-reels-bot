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
    """Cloudflare Code Mode pattern: compact API (search) + sandboxed execute + token-budget
    truncation that keeps JSON valid. See TOOL_INTEGRATION.json -> tools[code-mode]."""

    def test_allowlist_blocks(self):
        r = code_mode.run_step({"name": "x", "cmd": ["rm", "-rf", "/"]})
        self.assertEqual(r["verdict"], "BLOCKED")

    def test_token_budget_cap_and_savings(self):
        r = code_mode.run_step({"name": "ls", "cmd": ["ls", "scripts/studio"], "max_tokens": 12})
        self.assertEqual(r["verdict"], "PASS")
        self.assertLessEqual(r["kept_tokens_est"], 12 + 8)   # cap + marker line
        self.assertGreaterEqual(r["saved_chars"], 0)
        self.assertIn("token_savings_pct", code_mode.run_plan([{"cmd": ["ls", "docs"]}]))

    def test_search_returns_compact_api(self):
        api = code_mode.search()
        self.assertIn("search(query)", api["operations"])
        self.assertGreaterEqual(len(api["api"]), 10)
        self.assertLess(api["tokens_est"], 1200)             # compact, not N full schemas
        self.assertTrue(any(t["tool"] == "reverse_video" for t in api["api"]))
        self.assertEqual([t["tool"] for t in code_mode.search("color")["api"]], ["color_check"])

    def test_json_truncation_stays_valid_and_marked(self):
        big = [{"i": i, "t": "y" * 300} for i in range(80)]
        out, cut = code_mode.truncate_json(big, 150)
        self.assertTrue(cut)
        self.assertEqual(out[-1], code_mode.TRUNC_MARK)
        json.dumps(out)                                       # still serializable
        self.assertLess(len(out), len(big))
        s, scut = code_mode.truncate_json("z" * 9000, 40)
        self.assertTrue(scut and s.endswith(code_mode.TRUNC_MARK))
        d, dcut = code_mode.truncate_json({"a": "y" * 4000, "b": 2}, 100)
        self.assertTrue(dcut and code_mode.TRUNC_MARK in d and "a" in d)  # never returns an empty result

    def test_execute_truncates_json_output_structurally(self):
        cmd = [sys.executable, "-c",
               "import json;print(json.dumps([{'i':i,'t':'y'*200} for i in range(200)]))"]
        r = code_mode.run_step({"name": "bigjson", "cmd": cmd, "json_output": True, "max_tokens": 150})
        self.assertEqual(r["verdict"], "PASS")
        self.assertIsInstance(r["output"], list)
        self.assertEqual(r["output"][-1], code_mode.TRUNC_MARK)
        plan = code_mode.run_plan([{"name": "bigjson", "cmd": cmd, "json_output": True, "max_tokens": 150}])
        self.assertGreater(plan["token_savings_pct"], 90)

    def test_credentials_refused_and_scrubbed(self):
        refused = code_mode.run_step({"cmd": ["echo", "--api-key", "sk-ABCDEFGHIJKLMNOPQRSTUVWX1234"]})
        self.assertEqual(refused["verdict"], "BLOCKED")
        leak = code_mode.run_step({"cmd": [sys.executable, "-c",
                                          "print('token sk-ABCDEFGHIJKLMNOPQRSTUVWX1234')"]})
        self.assertNotIn("sk-ABCDEFGHIJKLMNOP", str(leak["output"]))
        self.assertIn("[REDACTED]", str(leak["output"]))

    def test_blocked_is_not_fail(self):
        r = code_mode.run_plan([{"cmd": ["ls", "docs"]}, {"cmd": ["rm", "-rf", "/"]}])
        self.assertEqual(r["verdict"], "BLOCKED")
        self.assertEqual(code_mode.run_plan([{"cmd": ["ls", "docs"]}])["verdict"], "PASS")
        self.assertEqual(code_mode.run_plan([{"cmd": [sys.executable, "-c", "raise SystemExit(1)"]}])["verdict"], "FAIL")

class MemoryTests(unittest.TestCase):
    def test_init_and_sha(self):
        """Isolated: never writes into the base's own ASSETS.json (the Kimi factory owns that file)."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
            old_a, old_r, old_m = memory_unified.ASSETS, memory_unified.ROOT, memory_unified.MEM
            memory_unified.ASSETS, memory_unified.ROOT, memory_unified.MEM = d / "ASSETS.json", d, d / "memory"
            try:
                self.assertEqual(memory_unified.init()["verdict"], "PASS")
                r = memory_unified.add_asset("AGENTS.md")
                self.assertEqual(r["verdict"], "PASS")
                self.assertEqual(len(r["sha256"]), 64)
                v = memory_unified.verify_assets()
                self.assertEqual(v["verdict"], "PASS")
                self.assertTrue(all(a["status"] == "OK" for a in v["assets"]))
            finally:
                memory_unified.ASSETS, memory_unified.ROOT, memory_unified.MEM = old_a, old_r, old_m

    def test_repo_registry_verifies(self):
        """Read-only check of the checked-in registry (no mutation of base files)."""
        v = memory_unified.verify_assets()
        self.assertEqual(v["verdict"], "PASS")
        self.assertTrue(all(a["status"] == "OK" for a in v["assets"] if a["owner"] == "arena"))

    def test_foreign_assets_never_fail_default_and_never_rewritten(self):
        """Kimi factory owns ASSETS.json. Foreign entries are reported, not failed, not modified."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            foreign = d / "kimi_asset.bin"; foreign.write_bytes(b"KIMI-VIDEO-BYTES")
            assets = d / "ASSETS.json"
            assets.write_text(json.dumps({"version": "kimi", "index": {"channels": ["louis"]},
                                          "assets": [{"path": str(foreign), "sha256": "deadbeef"}]}), encoding="utf-8")
            old_assets, old_root = memory_unified.ASSETS, memory_unified.ROOT
            memory_unified.ASSETS, memory_unified.ROOT = assets, d
            try:
                v = memory_unified.verify_assets()
                self.assertEqual(v["verdict"], "PASS")           # foreign mismatch does not fail default
                self.assertEqual(v["attention_foreign"][0]["status"], "MISMATCH")
                vs = memory_unified.verify_assets(strict=True)
                self.assertEqual(vs["verdict"], "FAIL")          # strict mode still honest
                mine = d / "mine.md"; mine.write_text("# arena")
                r = memory_unified.add_asset(str(mine))
                self.assertEqual(r["verdict"], "PASS")
                after = json.loads(assets.read_text(encoding="utf-8"))
                self.assertEqual(after["version"], "kimi")       # foreign top-level keys preserved
                self.assertEqual(after["index"], {"channels": ["louis"]})
                self.assertTrue(any(a["sha256"] == "deadbeef" for a in after["assets"]))
            finally:
                memory_unified.ASSETS, memory_unified.ROOT = old_assets, old_root

    def test_register_all_creates_index(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            old_assets, old_root = memory_unified.ASSETS, memory_unified.ROOT
            memory_unified.ASSETS, memory_unified.ROOT = d / "ASSETS.json", d
            try:
                (d / "AGENTS.md").write_text("# x")
                r = memory_unified.register_all(["AGENTS.md"])
                self.assertEqual(r["verdict"], "PASS")
                self.assertTrue((d / "ASSETS.arena.json").exists())
            finally:
                memory_unified.ASSETS, memory_unified.ROOT = old_assets, old_root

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
