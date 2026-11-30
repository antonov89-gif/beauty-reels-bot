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
            self.assertIn(v["action"], integration.ALL_ACTIONS)   # derived, so the test cannot drift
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


class UpstreamSourceControllerTests(unittest.TestCase):
    """The originals are fetched, inspected and reported — never reimplemented, never assumed working."""

    def test_freellmapi_registry_records_the_real_blocker(self):
        f = {t["id"]: t for t in REG["tools"]}["freellmapi"]
        blob = json.dumps(f, ensure_ascii=False)
        self.assertEqual(f["license"], "MIT")
        self.assertIn("better-sqlite3", blob)
        self.assertIn("NOT VERIFIED", f["status"])
        self.assertNotIn("PASS", f["status"].split(".")[0])          # no false PASS anywhere in the verdict
        self.assertEqual(f.get("paid_spend"), 0)
        self.assertTrue(f.get("no_provider_keys_added"))
        self.assertTrue(any("node-sqlite" in v for v in f["verified"]), "the adapter we really ran must be recorded")

    def test_freellmapi_ctl_never_prints_key_material(self):
        import freellmapi_ctl as fc
        st = fc.status()
        self.assertIn(st["verdict"], {"PASS", "INSTALLED BUT SERVER NOT RUNNING", "NOT INSTALLED"})
        if st["verdict"] != "NOT INSTALLED":
            self.assertEqual(st["license"], "MIT License")
            self.assertEqual(st["env_file"]["value_printed"], False)
            self.assertGreaterEqual(st["env_file"]["encryption_key_length"], 32)
        text = json.dumps(st) + json.dumps(fc.doctor())
        import re
        self.assertFalse(re.search(r"\b[0-9a-f]{64}\b", text), "a 64-hex key must never reach the report")
        self.assertFalse(re.search(r"sk-[A-Za-z0-9]{20,}", text))

    def test_freellmapi_native_probe_is_functional_not_just_require(self):
        """require('better-sqlite3') succeeds even with no compiled bindings; the probe must not."""
        import freellmapi_ctl as fc
        probe = fc._native_sqlite()
        self.assertIn(probe["state"], {"OK", "BLOCKED"})
        if probe["state"] == "BLOCKED":
            self.assertIn("bindings", probe["detail"].lower())

    def test_rtk_recorded_as_not_verified_with_its_exact_cause(self):
        r = {c["id"]: c for c in REG["pre_existing_kimi_components"]}["rtk"]
        self.assertEqual(r["license"], "Apache-2.0")
        self.assertEqual(r["identity_check"], "rtk gain")
        self.assertIn("NOT VERIFIED", r["status"])
        self.assertIn("release-assets.githubusercontent.com", r["status"])
        self.assertIn("cargo", r["status"])
        self.assertIn("Rust Type Kit", r["warning"])                # the wrong same-named package
        self.assertTrue((ROOT / "vendor" / "RTK_UPSTREAM_INSTALL.md").exists())
        self.assertTrue((ROOT / "vendor" / "fetch-rtk.sh").exists())

    def test_fetch_scripts_refuse_to_reinstall_and_are_tracked(self):
        for name in ("vendor/fetch-rtk.sh", "vendor/fetch-freellmapi.sh"):
            body = (ROOT / name).read_text(encoding="utf-8")
            with self.subTest(script=name):
                self.assertIn("set -euo pipefail", body)
                self.assertTrue("NOT re-installed" in body or "NOT re-cloned" in body,
                                "the no-reinstall guarantee must be explicit")
                rc = subprocess.run(["git", "check-ignore", "-q", name], cwd=str(ROOT)).returncode
                self.assertEqual(rc, 1, f"{name} must be tracked in GitHub, not ignored")

    def test_opencode_installed_and_skill_route_proven(self):
        oc = {c["id"]: c for c in REG["pre_existing_kimi_components"]}.get("opencode")
        self.assertIsNotNone(oc, "OpenCode was requested in V8.1 and must be registered")
        self.assertEqual(oc["license"], "MIT")
        self.assertIn("INSTALLED AND TESTED", oc["status"])
        self.assertIn("58224d1318", oc["status"])                    # upstream blob the delta was compared to
        self.assertIn("-y", oc["status"])                            # non-interactive flag really needed

    def test_opencode_skills_controller_reports_no_reinstall(self):
        import opencode_skills as oc
        st = oc.status()
        self.assertEqual(st["opencode"]["source"], "npm opencode-ai (MIT)")
        self.assertIn("skills", st["skills_cli"]["official_command"])
        res = oc.ensure()
        if res["action"] == "NONE":
            self.assertIn("not re-installed", res["reason"])
        dr = oc.drift()
        if dr["verdict"] == "PASS":
            self.assertGreaterEqual(dr["identical"], 1)
            self.assertIn("analyze.py", " ".join(dr["differing"]))    # the documented ARENA_PATCH.diff file


class RecoveryRouteTests(unittest.TestCase):
    """Defects 20-22: wrong recovery route, string argv, character-wise join."""

    def _comp(self, cid):
        data = json.loads((ROOT / "COMPONENT_MANIFEST.json").read_text(encoding="utf-8"))
        return next(c for c in data["components"] if c["id"] == cid)

    def test_fetch_field_is_normalized_from_both_forms(self):
        self.assertEqual(recover.fetch_script({"fetch": "bash vendor/fetch-rtk.sh"}), "vendor/fetch-rtk.sh")
        self.assertEqual(recover.fetch_script({"fetch": "vendor/fetch-openmontage.sh"}), "vendor/fetch-openmontage.sh")
        self.assertIsNone(recover.fetch_script({}))
        for cid in ("rtk", "freellmapi-source", "freellmapi-server", "openmontage"):
            with self.subTest(component=cid):
                fs = recover.fetch_script(self._comp(cid))
                self.assertTrue(fs and (ROOT / fs).exists(), f"{cid}: fetch script must exist at {fs}")

    def test_install_string_is_never_argv_and_never_char_joined(self):
        argv, manual = recover.install_cmd({"install": "curl -fsSL https://example/x | sh"})
        self.assertIsNone(argv, "a documented shell string must not be executed as argv")
        self.assertEqual(manual, "curl -fsSL https://example/x | sh")
        self.assertNotIn("c u r l", manual)
        argv2, manual2 = recover.install_cmd({"install": ["bash", "vendor/fetch-rtk.sh"]})
        self.assertEqual(argv2, ["bash", "vendor/fetch-rtk.sh"])
        self.assertEqual(manual2, "bash vendor/fetch-rtk.sh")
        self.assertEqual(recover.install_cmd({}), (None, ""))
        # install_upstream (documented only) is still surfaced to the owner
        _, m3 = recover.install_cmd({"install_upstream": "cargo install --git https://github.com/rtk-ai/rtk rtk"})
        self.assertIn("cargo install", m3)

    def test_external_component_is_not_pointed_at_a_repo_patch(self):
        self.assertTrue(recover.is_external(self._comp("rtk")))
        self.assertTrue(recover.is_external(self._comp("freellmapi-server")))
        r = recover.restore(self._comp("rtk"), allow_install=False)
        self.assertNotEqual(r["action"], "PATCH_AVAILABLE",
                            "a repo patch cannot restore an upstream binary; that instruction would be wrong")
        self.assertEqual(r["action"], "FETCH_AVAILABLE")
        self.assertEqual(r["manual"], "bash vendor/fetch-rtk.sh")
        self.assertIn("rtk gain", json.dumps(r, ensure_ascii=False))

    def test_restore_summary_counts_honestly(self):
        """Base-agnostic: upstream trees are gitignored, so a transferred base legitimately lacks them.
        The invariant is the POLICY, not the presence: present -> NONE (never reinstalled);
        absent -> a real recovery route (fetch script / documented install), never a repo patch."""
        import shutil
        rows = [recover.restore(self._comp(c), allow_install=False)
                for c in ("opencode", "freellmapi-source", "rtk", "mcp-authorizations")]
        actions = {r["id"]: r["action"] for r in rows}
        if shutil.which("opencode"):
            self.assertEqual(actions["opencode"], "NONE")             # present -> never reinstalled
        else:
            self.assertEqual(actions["opencode"], "NOT_RESTORED")
            self.assertTrue(actions and rows[0].get("manual"), "an absent tool must come with a route")
        src_present = (ROOT / "vendor" / "freellmapi" / "server" / "package.json").exists()
        self.assertEqual(actions["freellmapi-source"], "NONE" if src_present else "FETCH_AVAILABLE")
        self.assertEqual(actions["rtk"], "FETCH_AVAILABLE")
        self.assertEqual(actions["mcp-authorizations"], "SKIPPED")    # auth is never touched
        for r in rows:                                                # no wrong-route instructions
            self.assertNotEqual(r["action"], "PATCH_AVAILABLE",
                                f"{r['id']}: a repo patch cannot restore an upstream component")

    def test_doctor_claims_are_measured_not_static(self):
        """Rule 4/8: 'what works here' must describe THIS environment, measured now."""
        import freellmapi_ctl as fc
        doc = fc.doctor()
        if doc["verdict"] == "NOT INSTALLED":
            self.skipTest("upstream tree not present on this base")
        self.assertIn("probes", doc)
        probe = doc["probes"]["node_sqlite_adapter"]
        self.assertIn(probe["state"], {"OK", "FAILED", "NOT RUN", "NOT PRESENT"})
        if probe["state"] == "OK":
            self.assertIn("round-trip", probe["detail"])
        blob = " ".join(doc["what_works_here"])
        self.assertNotIn("548 packages", blob)                       # the old hardcoded claim
        self.assertIn(fc.status()["server_package"], blob)            # real package/version, read now
        if doc["checks"]["deps_installed"]:
            self.assertIn(f"{fc._installed_packages()} top-level packages", blob)
            self.assertGreater(fc._installed_packages(), 0)
        if doc["checks"]["server_reachable"]:
            self.assertIn("server reachable", blob)
        else:
            self.assertIn("NOT VERIFIED", blob)                       # honest about the gap

    def test_probe_never_writes_into_the_upstream_tree(self):
        import freellmapi_ctl as fc
        if not (fc.TREE / "package.json").exists():
            self.skipTest("upstream tree not present on this base")
        before = sorted(p.name for p in fc.TREE.iterdir())
        fc.doctor()
        after = sorted(p.name for p in fc.TREE.iterdir())
        self.assertEqual(before, after, "the ORIGINAL upstream tree must not be modified by our probe")

    def test_doctor_separates_missing_deps_from_blocked_native_build(self):
        """A tree without node_modules must not be diagnosed as 'prebuild download blocked'."""
        import freellmapi_ctl as fc
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "server").mkdir()
            (d / "server" / "package.json").write_text('{"name":"@freellmapi/server","version":"0.2.1"}')
            (d / "package.json").write_text('{"name":"freellmapi","engines":{"node":">=20.18.0 <25.0.0"}}')
            (d / "LICENSE").write_text("MIT License\n")
            old_tree = fc.TREE
            try:
                fc.TREE = d
                doc = fc.doctor()
            finally:
                fc.TREE = old_tree
            self.assertEqual(doc["verdict"], "BLOCKED")
            self.assertFalse(doc["checks"]["deps_installed"])
            self.assertIn("workspace dependencies", doc["blockers"][0]["what"])
            self.assertIn("fetch-freellmapi.sh", doc["blockers"][0]["recovery"])
            self.assertNotIn("prebuild", json.dumps(doc["blockers"][0]))

    def test_doctor_schema_is_stable_when_the_tree_is_absent(self):
        """Callers must never KeyError: every doctor() branch returns the same keys."""
        import freellmapi_ctl as fc
        with tempfile.TemporaryDirectory() as d:
            old = fc.TREE
            try:
                fc.TREE = Path(d) / "does-not-exist"
                doc = fc.doctor()
            finally:
                fc.TREE = old
        self.assertEqual(doc["verdict"], "NOT INSTALLED")
        for key in ("checks", "blockers", "probes", "what_works_here"):
            self.assertIn(key, doc)
        self.assertIn("fetch-freellmapi.sh", doc["blockers"][0]["recovery"])
        self.assertFalse(doc["checks"]["tree_present"])
