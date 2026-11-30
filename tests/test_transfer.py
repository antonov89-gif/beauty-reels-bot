"""V8.1 transfer tests — non-destructive merges, auto-activation, recovery, patch integrity."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "studio"))
import merge_json, merge_settings, autoactivate, skill_union, recover, memory_unified, ignore_rules

def run(cmd, cwd=None, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd or str(ROOT))

class MergeJsonTests(unittest.TestCase):
    def test_union_preserves_target_and_reports_conflicts(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            t = d / "t.json"; s = d / "s.json"
            t.write_text(json.dumps({"version": "kimi", "index": {"a": 1},
                                     "assets": [{"path": "x"}], "mcpServers": {"p": {"command": "npx"}}}))
            s.write_text(json.dumps({"version": "arena", "assets": [{"path": "y"}],
                                     "mcpServers": {"ctx7": {"command": "npx"}}}))
            rc = run([sys.executable, "scripts/studio/merge_json.py", "--target", str(t), "--source", str(s)])
            self.assertEqual(rc.returncode, 0, rc.stderr)
            out = json.loads(rc.stdout)
            self.assertEqual(out["verdict"], "PASS")
            self.assertEqual(len(out["conflicts_kept_from_target"]), 1)  # version: kimi wins
            merged = json.loads(t.read_text())
            self.assertEqual(merged["version"], "kimi")
            self.assertEqual(merged["index"], {"a": 1})
            self.assertEqual({a["path"] for a in merged["assets"]}, {"x", "y"})
            self.assertEqual(set(merged["mcpServers"]), {"p", "ctx7"})
            self.assertTrue(list(t.parent.glob("t.json.bak-*")))

class MergeSettingsTests(unittest.TestCase):
    def test_auth_untouched_and_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "settings.json"
            t.write_text(json.dumps({"permissions": {"allow": ["Bash(ffprobe *)"]},
                                     "enabledPlugins": {"ecc@local": True},
                                     "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 x.py"}]}]}}))
            r1 = merge_json and merge_settings.merge(t, dry=False)
            self.assertTrue(r1["changed"])
            d1 = json.loads(t.read_text())
            self.assertEqual(d1["permissions"], {"allow": ["Bash(ffprobe *)"]})
            self.assertEqual(d1["enabledPlugins"], {"ecc@local": True})
            self.assertEqual(len(d1["hooks"]["PreToolUse"]), 1)
            self.assertEqual(len(d1["hooks"]["SessionStart"]), 1)
            r2 = merge_settings.merge(t, dry=False)
            self.assertFalse(r2["changed"])  # idempotent
            self.assertEqual(len(json.loads(t.read_text())["hooks"]["SessionStart"]), 1)

class AutoActivateTests(unittest.TestCase):
    def test_build_and_match(self):
        d = autoactivate.build()
        self.assertGreaterEqual(len(d["rules"]), 10)
        hits = autoactivate.match("разбери это видео по DNA")
        self.assertTrue(any(h["trigger"] == "video_analysis" for h in hits))
        pub = autoactivate.match("перед публикацией финальная проверка")
        self.assertTrue(any(h["mode"] == "mandatory" and "authenticity-check" in h["skills"] for h in pub))
        self.assertEqual(autoactivate.match("привет"), [])  # no false activation

    def test_union_covers_all_sources_without_duplicates(self):
        u = skill_union.build()
        self.assertGreaterEqual(u["counts"]["king_skills"], 33)
        self.assertGreaterEqual(u["counts"]["arena_skills"], 20)
        self.assertEqual(u["missing_paths"], [])
        self.assertEqual(u["uncovered"], [])
        names = [d["canonical"]["name"] for d in u["domains"].values()]
        self.assertEqual(len(names), len(set(names)))  # one canonical per function

class RecoveryTests(unittest.TestCase):
    def test_report_is_honest(self):
        rep = json.loads(run([sys.executable, "scripts/studio/recover.py", "--report"]).stdout)
        self.assertEqual(rep["summary"]["present"] + rep["summary"]["missing"], len(rep["components"]))
        for c in rep["components"]:
            self.assertEqual(c["present"], c["verify_rc"] == 0)

    def test_auth_never_touched_and_kimi_never_reinstalled(self):
        man = json.loads((ROOT / "COMPONENT_MANIFEST.json").read_text())
        auth = next(c for c in man["components"] if c.get("never_touch"))
        self.assertEqual(recover.restore(auth, allow_install=True)["action"], "SKIPPED")
        kimi = next(c for c in man["components"] if c["id"] == "hyperframes-2d-3d")
        r = recover.restore(kimi, allow_install=True)
        self.assertIn(r["action"], ("NONE", "BLOCKED"))  # never "INSTALLED" over a Kimi component
        self.assertTrue(all(c["owner"] for c in man["components"]))

class BaseToleranceTests(unittest.TestCase):
    """The Arena layer must run on a foreign base (Kimi factory) without false failures."""

    def test_foreign_base_skills_reported_not_uncovered(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "hyperframes").mkdir()
            (d / "hyperframes" / "SKILL.md").write_text("# HyperFrames (KIMI owned)\n", encoding="utf-8")
            old = skill_union.ARENA
            skill_union.ARENA = d
            try:
                u = skill_union.build()
                self.assertEqual(u["foreign_base_skills"], ["hyperframes"])
                self.assertEqual(u["uncovered"], [])
                self.assertNotIn("hyperframes", [x["canonical"]["name"] for x in u["domains"].values()])
            finally:
                skill_union.ARENA = old

    def test_volatile_artifacts_not_hash_pinned(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "AUTOACTIVATE.json").write_text('{"generated":"t0"}', encoding="utf-8")
            (d / "stable.py").write_text("x = 1\n", encoding="utf-8")
            old_a, old_r = memory_unified.ASSETS, memory_unified.ROOT
            memory_unified.ASSETS, memory_unified.ROOT = d / "ASSETS.json", d
            try:
                r = memory_unified.register_all(["AUTOACTIVATE.json", "stable.py"])
                self.assertEqual(r["registered"], 2)
                (d / "AUTOACTIVATE.json").write_text('{"generated":"t1"}', encoding="utf-8")
                self.assertEqual(memory_unified.verify_assets()["verdict"], "PASS")  # regenerated -> still OK
                (d / "stable.py").write_text("x = 2\n", encoding="utf-8")
                v = memory_unified.verify_assets()
                self.assertEqual(v["verdict"], "FAIL")                              # real drift -> caught
                self.assertEqual([a["path"] for a in v["assets"] if a["status"] == "MISMATCH"], ["stable.py"])
            finally:
                memory_unified.ASSETS, memory_unified.ROOT = old_a, old_r


class IgnoreGuardTests(unittest.TestCase):
    """The AGPL upstream tree, backups, media and secrets must never reach a commit on any base."""

    def test_append_only_and_idempotent_on_foreign_base(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / ".gitignore"
            t.write_text("# KIMI factory ignores\npipeline/\n*.log\n", encoding="utf-8")
            r = ignore_rules.ensure(t)
            self.assertTrue(r["changed"])
            kept = t.read_text(encoding="utf-8")
            self.assertTrue(kept.startswith("# KIMI factory ignores"))   # foreign content preserved
            self.assertIn("pipeline/", kept)
            self.assertIn("vendor/openmontage/", kept)
            self.assertFalse(ignore_rules.ensure(t)["changed"])           # idempotent
            self.assertEqual(ignore_rules.check(t)["verdict"], "PASS")
            self.assertTrue(list(Path(d).glob(".gitignore.bak-*")))

    def test_comment_lines_count_as_present(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / ".gitignore"
            t.write_text("vendor/openmontage/  # AGPL tree\n.env  # secrets\n", encoding="utf-8")
            self.assertEqual(ignore_rules._rule_token("vendor/openmontage/  # AGPL tree"), "vendor/openmontage/")
            miss = [r for r, _ in ignore_rules.missing_rules(t.read_text())]
            self.assertNotIn("vendor/openmontage/", miss)
            self.assertNotIn(".env", miss)

    def test_no_inline_comments_and_block_is_single(self):
        """gitignore ignores a '#' only at line start: 'x/  # why' is an inert pattern.
        The managed block must therefore put explanations on their own lines and appear once."""
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / ".gitignore"
            ignore_rules.ensure(t)
            text = t.read_text(encoding="utf-8")
            self.assertEqual(text.count(ignore_rules.MARK_BEGIN), 1)
            for line in text.splitlines():
                st = line.strip()
                if st and not st.startswith("#"):
                    self.assertNotIn("#", st, f"inline comment makes the pattern inert: {line}")
            ignore_rules.ensure(t)
            self.assertEqual(t.read_text(encoding="utf-8").count(ignore_rules.MARK_BEGIN), 1)

    def test_rules_really_ignore_in_a_git_repo(self):
        """Functional proof with real git: the AGPL tree, backups and logs are ignored; tracked paths are not."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            run(["git", "init", "-q", str(d)])
            (d / ".gitignore").write_text("# foreign\npipeline/\n", encoding="utf-8")
            ignore_rules.ensure(d / ".gitignore")
            for rel in ["vendor/openmontage/Makefile", ".arena-backup/pre.tar.gz", "model_usage.jsonl",
                        "settings.json.bak-123", "vendor/otherupstream/f.bin"]:
                f = d / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("x")
                self.assertEqual(run(["git", "check-ignore", "-q", rel], cwd=d).returncode, 0,
                                 f"{rel} must be ignored")
            for rel in ["vendor/fetch-openmontage.sh", "transfer/apply.sh"]:
                f = d / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_text("x")
                self.assertNotEqual(run(["git", "check-ignore", "-q", rel], cwd=d).returncode, 0,
                                    f"{rel} must stay tracked")
            self.assertIn("pipeline/", (d / ".gitignore").read_text(encoding="utf-8"))  # foreign kept

    def test_repo_rules_complete_and_tracked_files_safe(self):
        self.assertEqual(ignore_rules.check(ROOT / ".gitignore")["verdict"], "PASS")
        for f in ["vendor/fetch-openmontage.sh",
                  ".agents/skills/reverse-video/vendor/simcraft/scripts/analyze.py",
                  "transfer/king-export/.claude/skills/idea-refine/SKILL.md"]:
            rc = run(["git", "check-ignore", "-q", f])
            self.assertNotEqual(rc.returncode, 0, f"{f} must stay tracked")
        if (ROOT / "vendor" / "openmontage").exists():
            rc = run(["git", "check-ignore", "-q", "vendor/openmontage/Makefile"])
            self.assertEqual(rc.returncode, 0, "AGPL upstream tree must be ignored")


class PatchIntegrityTests(unittest.TestCase):
    def test_patch_applies_to_empty_tree(self):
        patch = ROOT / "transfer" / "arena-additive.patch"
        self.assertTrue(patch.exists() and patch.stat().st_size > 100000)
        with tempfile.TemporaryDirectory() as d:
            run(["git", "init", "-q", d])
            rc = run(["git", "apply", "--check", str(patch)], cwd=d)
            self.assertEqual(rc.returncode, 0, rc.stderr)

    def test_scripts_syntax(self):
        for sh in ["transfer/apply.sh", "transfer/verify.sh"]:
            rc = run(["bash", "-n", sh])
            self.assertEqual(rc.returncode, 0, f"{sh}: {rc.stderr}")

if __name__ == "__main__":
    unittest.main()
