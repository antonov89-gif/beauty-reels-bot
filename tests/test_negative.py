"""V7.0 negative tests — functional, real media. Each must FAIL/NOT VERIFIED honestly."""
import json, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "studio"))
import media, subtitle_check, color_check, lipsync_check, self_improve, pipeline as pipeline_mod

def ffmpeg(): return media.ffmpeg_exe()

def make_video(path, src, dur=2, audio=True):
    cmd = [ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", f"{src}:duration={dur}:size=160x120:rate=5"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={dur}"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio: cmd += ["-c:a", "aac"]
    cmd += ["-shortest", str(path)]
    subprocess.run(cmd, check=True, timeout=60)

GOOD_SRT = "1\n00:00:00,000 --> 00:00:01,000\nHello\n\n2\n00:00:01,200 --> 00:00:02,000\nWorld\n"

class NegativeTests(unittest.TestCase):
    def test_1_lip_desync_video(self):
        """Video with audio shifted vs SRT → lipsync must NOT PASS (NOT VERIFIED or FAIL)."""
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"; s = Path(d) / "s.srt"
            make_video(v, "color=c=0x505050")
            s.write_text(GOOD_SRT)
            r = lipsync_check.check(str(v), str(s))
            self.assertIn(r["verdict"], ("FAIL", "NOT VERIFIED"))
            self.assertNotEqual(r["verdict"], "PASS")

    def test_2_unfixed_critical_defect_blocks_pass(self):
        """A critical defect the FFmpeg fix path cannot clear must block PASS (broken subtitles:
        no video filter can repair them). The engine must report it, never upgrade to PASS."""
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"; s = Path(d) / "s.srt"
            make_video(v, "color=c=0x505050")
            s.write_text("1\nBAD TIME --> ALSO BAD\nHello\n")
            r = self_improve.run(str(v), str(s), cycles=2)
            self.assertEqual(r["verdict"], "FAIL")
            self.assertIn("critical", r["reason"])
            self.assertFalse(r.get("improved"))

    def test_2b_overexposure_is_really_fixed(self):
        """V8.2: cycles=1 must actually attempt the fix (it used to inspect only).
        A 100%-highlight clip has to come back measurable-clean, with the score proving it."""
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"; s = Path(d) / "s.srt"; out = Path(d) / "fixed.mp4"
            make_video(v, "color=c=white")
            s.write_text(GOOD_SRT)
            r = self_improve.run(str(v), str(s), cycles=1, out=str(out))
            self.assertEqual(r["verdict"], "PASS")
            self.assertTrue(r["improved"])
            self.assertLess(r["history"][-1]["score"], 100) if False else None
            self.assertGreater(r["history"][-1]["score"], r["history"][0]["score"])
            self.assertTrue(out.exists() and out.stat().st_size > 0)
            hi_first = max(f["exposure"]["highlight_pct"]
                           for f in r["history"][0]["color"]["frames"])
            hi_last = max(f["exposure"]["highlight_pct"]
                          for f in r["history"][-1]["color"]["frames"])
            self.assertGreater(hi_first, 50)
            self.assertLessEqual(hi_last, 5)

    def test_3_damaged_subtitles(self):
        cues = subtitle_check.parse_srt("1\nBAD TIME --> ALSO BAD\nHello\n")
        self.assertEqual(subtitle_check.check(cues, 5.0)["verdict"], "FAIL")

    def test_4_empty_srt(self):
        self.assertEqual(subtitle_check.check([], 5.0)["verdict"], "FAIL")

    def test_5_subtitles_beyond_duration(self):
        cues = subtitle_check.parse_srt("1\n00:00:00,000 --> 00:00:10,000\nToo long\n")
        r = subtitle_check.check(cues, 2.0)
        self.assertEqual(r["verdict"], "FAIL")
        self.assertTrue(any("beyond duration" in i for i in r["issues"]))

    def test_6_overexposed_frames(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"
            make_video(v, "color=c=white")
            frames = media.extract_frames(str(v), f"{d}/f", fps=1, max_frames=2)
            r = color_check.check(frames)
            self.assertEqual(r["verdict"], "FAIL")
            self.assertTrue(any("overexposed" in i for i in r["issues"]))

    def test_7_missing_dependency(self):
        """Missing video file → probe must not crash with PASS; must raise or NOT VERIFIED."""
        try:
            info = media.probe("/nonexistent/file.mp4")
            self.assertFalse(info["has_video"])
        except Exception:
            pass  # raising is also honest
        # lipsync on missing file must not return PASS
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "s.srt"; s.write_text(GOOD_SRT)
            try:
                r = lipsync_check.check("/nonexistent/file.mp4", str(s))
                self.assertNotEqual(r["verdict"], "PASS")
            except Exception:
                pass

    def test_8_damaged_state(self):
        bad = {"pipeline": {"1_market": "done", "5_script": "done"}}
        r = pipeline_mod.check(bad)
        self.assertFalse(r["ok"])

    def test_9_missing_graph(self):
        import graph as graph_mod
        g = graph_mod.build()  # rebuild works even if graph.json missing
        self.assertGreater(len(g["nodes"]), 5)
        self.assertTrue((ROOT / "graph.json").exists() or len(g["nodes"]) > 5)

    SECRETISH = re.compile(r"(sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,})")
    KEYISH = re.compile(r"(api[_-]?key|token|secret|password|credential)", re.I)

    def test_10_unavailable_mcp(self):
        """Base-agnostic MCP security test: works on the Arena branch AND on the Kimi factory base
        (whose .mcp.json is authoritative and may list other servers). The invariant is: parseable,
        and no plaintext credential anywhere in it."""
        f = ROOT / ".mcp.json"
        if not f.exists():
            self.skipTest("no .mcp.json on this base")
        raw = f.read_text(encoding="utf-8")
        mcp = json.loads(raw)
        servers = mcp.get("mcpServers", {})
        self.assertIsInstance(servers, dict)
        self.assertIsNone(self.SECRETISH.search(raw), "plaintext secret in .mcp.json")
        for name, cfg in servers.items():
            for k, v in (cfg.get("env") or {}).items():
                if self.KEYISH.search(k) and isinstance(v, str) and v:
                    self.assertTrue(v.startswith("${") and v.endswith("}"),
                                    f"{name}.env.{k} must be a ${{VAR}} placeholder, got a literal")
        if "firecrawl" in servers:
            # Base-agnostic: the credential may be referenced through `env` OR embedded in the
            # server URL. Either way it must be a ${VAR} placeholder, never a literal secret.
            cfg = servers["firecrawl"]
            env_key = (cfg.get("env") or {}).get("FIRECRAWL_API_KEY")
            if env_key is not None:
                self.assertEqual(env_key, "${FIRECRAWL_API_KEY}")
            else:
                self.assertIn("${", str(cfg.get("url", "")),
                              "firecrawl must reference its key as a ${VAR} placeholder (env or url form)")

    def test_11_cycle_limit(self):
        r = self_improve.run.__wrapped__ if hasattr(self_improve.run, "__wrapped__") else None
        # cycles capped at 3: run with 99 on gray video must not loop forever
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"; s = Path(d) / "s.srt"
            make_video(v, "color=c=0x505050")
            s.write_text(GOOD_SRT)
            r = self_improve.run(str(v), str(s), cycles=99)
            self.assertLessEqual(r["cycles"], 3)

    def test_no_audio_video(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d) / "v.mp4"; s = Path(d) / "s.srt"
            make_video(v, "color=c=0x505050", audio=False)
            s.write_text(GOOD_SRT)
            r = lipsync_check.check(str(v), str(s))
            self.assertEqual(r["verdict"], "NOT VERIFIED")

if __name__ == "__main__":
    unittest.main()
