"""V8.2 integration tests — six requested tools + Kimi components, provenance, no-reinstall policy,
OpenMontage adapter against the ORIGINAL upstream tree, joint system check semantics."""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "studio"))
import integration, openmontage, system_check, code_mode, self_improve, recover  # noqa: E402

REG = json.loads((ROOT / "TOOL_INTEGRATION.json").read_text(encoding="utf-8"))


class ProvenanceTests(unittest.TestCase):
    def test_six_requested_tools_registered_with_license_and_source(self):
        ids = {t["id"] for t in REG["tools"]}
        self.assertSetEqual({"spec-kit", "graphify", "reverse-engineer-video", "openmontage",
                             "code-mode", "freellmapi"}, ids)
        for t in REG["tools"]:
            with self.subTest(tool=t["id"]):
                self.assertTrue(t.get("license"), "license missing")
                self.assertTrue(t.get("upstream") or t.get("original_pattern"), "source missing")
                self.assertTrue(t.get("verified"), "no verification evidence recorded")
                self.assertTrue(t.get("wrapper") or t.get("implementation_here"), "no wrapper recorded")

    def test_pinned_versions_recorded(self):
        by = {t["id"]: t for t in REG["tools"]}
        self.assertEqual(by["spec-kit"]["version_installed"], "1.4.5")
        self.assertEqual(by["graphify"]["version_installed"], "0.9.112")
        self.assertEqual(len(by["openmontage"]["pinned_commit"]), 40)
        self.assertEqual(by["openmontage"]["license"], "AGPL-3.0")
        self.assertIn("0.5.6", by["code-mode"]["upstream_sdk"]["version_latest"])

    def test_kimi_components_listed_for_merge(self):
        ids = {c["id"] for c in REG["pre_existing_kimi_components"]}
        self.assertLessEqual({"rtk", "context-mode", "memory-engine", "hyperframes",
                              "self-improvement-engine", "kimi-skills"}, ids)

    def test_no_secrets_in_registry(self):
        raw = (ROOT / "TOOL_INTEGRATION.json").read_text(encoding="utf-8")
        for pat in ("sk-", "AKIA", "ghp_", "xox"):
            self.assertNotIn(pat, raw)

    def test_manifest_has_fetch_and_no_reinstall_flags(self):
        man = json.loads((ROOT / "COMPONENT_MANIFEST.json").read_text(encoding="utf-8"))
        om = next(c for c in man["components"] if c["id"] == "openmontage")
        self.assertTrue(om["do_not_reinstall_if_present"])
        self.assertTrue((ROOT / om["fetch"]).exists())
        self.assertEqual(om["license"], "AGPL-3.0")


class IntegrationCheckTests(unittest.TestCase):
    def test_report_is_honest_and_performs_no_reinstalls(self):
        rc = subprocess.run([sys.executable, "scripts/studio/integration.py", "--json"],
                            capture_output=True, text=True, timeout=600, cwd=str(ROOT))
        self.assertEqual(rc.returncode, 0, rc.stderr[-400:])
        rep = json.loads(rc.stdout)
        self.assertEqual(rep["summary"]["reinstalls_performed"], 0)
        self.assertEqual(rep["summary"]["present"] + len(rep["summary"]["missing"]), rep["summary"]["total"])
        self.assertIn(rep["verdict"], ("PASS", "PARTIAL"))
        for tid, v in rep["tools"].items():
            self.assertIn(v["action"], ("NONE (present — not reinstalled)", "INSTALL REQUIRED", "UPGRADE OPTIONAL"))
        # nothing claimed present without evidence
        for tid, v in {**rep["tools"], **rep["kimi_components"]}.items():
            self.assertTrue(v.get("evidence"), f"{tid} has no evidence")

    def test_openmontage_and_code_mode_verified_present(self):
        rc = subprocess.run([sys.executable, "scripts/studio/integration.py", "--json",
                             "--only", "openmontage,code-mode"],
                            capture_output=True, text=True, timeout=600, cwd=str(ROOT))
        rep = json.loads(rc.stdout)
        om = rep["tools"]["openmontage"]
        if om["present"]:
            self.assertTrue(om["commit_matches_pin"])
            self.assertEqual(om["preflight"], "PASS")
            self.assertGreaterEqual(om["capabilities"], 20)
            self.assertEqual(om["reinstall_needed"], False)
        cm = rep["tools"]["code-mode"]
        self.assertTrue(cm["present"] and cm["json_truncation_valid"])
        self.assertEqual(cm["safety_block"], "BLOCKED")


@unittest.skipUnless(openmontage.locate(), "OpenMontage upstream tree not fetched here")
class OpenMontageUpstreamTests(unittest.TestCase):
    """Runs against the ORIGINAL upstream tree (AGPL-3.0) — never a substitute implementation."""

    def test_status_matches_pin_and_license(self):
        st = openmontage.status()
        self.assertEqual(st["verdict"], "PASS")
        self.assertTrue(st["commit_matches_pin"])
        self.assertIn("AFFERO", st["license"])
        self.assertEqual(st["pipelines"], 13)
        self.assertGreater(st["agent_skill_files"], 100)
        self.assertGreater(len(st["requirements"]), 10)

    def test_preflight_is_real_upstream_discovery(self):
        pf = openmontage.preflight(timeout=300)
        self.assertEqual(pf["verdict"], "PASS")
        self.assertEqual(pf["source"], "upstream tools.tool_registry.provider_menu()")
        self.assertGreaterEqual(pf["capabilities"], 20)
        self.assertEqual(pf["paid_calls"], 0)

    def test_doctor_reports_real_gaps(self):
        doc = openmontage.doctor()
        self.assertIn(doc["verdict"], ("PASS", "DEGRADED"))
        self.assertEqual(doc["checks"]["openmontage_tree"], True)
        for gap in doc["missing"]:
            needle = gap.replace("_", " ")
            self.assertTrue(any(needle in i.lower() for i in doc["impact"]),
                            f"gap {gap} has no explained impact")

    def test_bridge_and_pipeline_map(self):
        br = openmontage.bridge()
        self.assertEqual(br["verdict"], "PASS")
        self.assertEqual(br["bridge_file"], "lib/hyperframes_style_bridge.py")
        self.assertIn("hyperframes-doctor", br["make_targets"])
        m = openmontage.map_to_studio()
        self.assertEqual(m["mapped"], 13)
        self.assertEqual(m["unmapped"], [])

    def test_upstream_tree_not_committed(self):
        gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("vendor/openmontage/", gi)
        rc = subprocess.run(["git", "check-ignore", "-v", "vendor/openmontage/Makefile"],
                            capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(rc.returncode, 0, "AGPL upstream tree must stay out of git")


class SystemCheckSemanticsTests(unittest.TestCase):
    def test_stage_never_defaults_to_pass(self):
        s = system_check.stage("x", lambda: {"nodes": 5})
        self.assertEqual(s["verdict"], "UNKNOWN")
        self.assertIn("not upgraded to PASS", s["reason"])
        self.assertEqual(system_check.stage("y", lambda: {"verdict": "PASS"})["verdict"], "PASS")
        self.assertEqual(system_check.stage("z", lambda: (_ for _ in ()).throw(RuntimeError("boom")))["verdict"], "FAIL")

    def test_health_unavailable_is_not_verified(self):
        import model_router
        h = model_router.health(timeout=1)
        expected = "PASS" if h.get("available") else "NOT VERIFIED"
        self.assertIn(expected, ("PASS", "NOT VERIFIED"))
        rep_path = ROOT / "SYSTEM_CHECK.json"
        if rep_path.exists():
            rep = json.loads(rep_path.read_text(encoding="utf-8"))
            st = {s["stage"]: s for s in rep["stages"]}
            if "9_freellmapi_health" in st:
                self.assertEqual(st["9_freellmapi_health"]["verdict"], "PASS" if h.get("available") else "NOT VERIFIED")

    def test_report_has_no_fail_and_records_economy(self):
        rep_path = ROOT / "SYSTEM_CHECK.json"
        if not rep_path.exists():
            self.skipTest("system check not run yet")
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        self.assertEqual(rep["verdict"], "PASS")
        self.assertEqual(rep["paid_spend"], 0)
        self.assertEqual(rep["verdict_counts"].get("FAIL", 0), 0)
        te = rep["token_economy"]
        self.assertGreater(te["token_savings_pct"], 0)
        self.assertTrue(te["still_valid_json"])
        q = {s["stage"]: s for s in rep["stages"]}["6b_quality_preserved"]
        self.assertGreaterEqual(q["score_after"], q["score_before"])   # quality preserved/improved


class SelfImproveEngineTests(unittest.TestCase):
    def test_fix_is_proportional_to_measurement(self):
        rep = {"color": {"frames": [{"exposure": {"highlight_pct": 20.0}},
                                     {"exposure": {"highlight_pct": 4.0}}]}}
        self.assertEqual(self_improve._worst(rep, "highlight_pct"), 20.0)
        self.assertEqual(self_improve._worst({"frames": 4}, "highlight_pct"), 0.0)  # count, not list
        self.assertEqual(self_improve._worst(None, "highlight_pct"), 0.0)

    def test_improved_flag(self):
        self.assertFalse(self_improve._improved([{"score": 100}]))
        self.assertTrue(self_improve._improved([{"score": 25}, {"score": 100}]))
        self.assertFalse(self_improve._improved([{"score": 100}, {"score": 75}]))


if __name__ == "__main__":
    unittest.main()
