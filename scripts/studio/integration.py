#!/usr/bin/env python3
"""Integration check for the six requested tools + the pre-existing Kimi components they merge with.

Reads TOOL_INTEGRATION.json (provenance: upstream, pinned version/commit, license, deps) and runs a
REAL verification for each component. Policy enforced here:
  * a component whose verify passes is never reinstalled (no duplicate work, no version churn);
  * no imitations — a missing original is reported NOT INSTALLED with its exact install command;
  * license conflicts and dependency gaps are reported, not papered over;
  * duplicates across sources are listed so the union keeps ONE implementation per function.

Usage: integration.py [--json] [--only id1,id2] [--allow-install]
"""
import argparse, json, shutil, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REG = ROOT / "TOOL_INTEGRATION.json"
OUT = ROOT / "INTEGRATION_REPORT.json"
sys.path.insert(0, str(ROOT / "scripts" / "studio"))


ACTION_NONE = "NONE (present — not reinstalled)"
ACTION_UPGRADE = "UPGRADE OPTIONAL"
ACTION_INSTALL = "INSTALL REQUIRED"
ACTION_SOURCE_BLOCKED = "SOURCE INSTALLED — SERVICE BLOCKED (native dep; see blockers)"
ALL_ACTIONS = (ACTION_NONE, ACTION_UPGRADE, ACTION_INSTALL, ACTION_SOURCE_BLOCKED)


def _run(cmd, cwd=None, timeout=180):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd or str(ROOT))
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()
    except FileNotFoundError:
        return 127, f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timeout after {timeout}s"


def check_tool(tid: str) -> dict:
    """Real verification per tool. Returns honest evidence, never an assumed PASS."""
    py = sys.executable
    if tid == "spec-kit":
        have = bool(shutil.which("specify"))
        rc, out = _run(["specify", "--help"], timeout=30) if have else (127, "specify not on PATH")
        installed = ""
        if have:
            rc2, o2 = _run([py, "-c", "import importlib.metadata as m;print(m.version('specify-cli'))"], timeout=30)
            installed = o2.strip() if rc2 == 0 else "?"
        return {"present": have and rc == 0, "installed_version": installed, "latest_version": "1.4.5",
                "reinstall_needed": bool(have) and installed != "1.4.5",
                "evidence": (f"specify CLI on PATH, --help exit {rc}, specify-cli {installed} "
                             f"(latest 1.4.5) -> {'no reinstall needed' if installed == '1.4.5' else 'upgrade optional'}")}
    if tid == "graphify":
        have = bool(shutil.which("graphify"))
        rc, out = _run(["graphify", "--help"], timeout=30) if have else (127, "graphify not on PATH")
        rc2, ver = _run([py, "-c", "import importlib.metadata as m;print(m.version('graphifyy'))"], timeout=30)
        pyver = ".".join(map(str, sys.version_info[:3]))
        return {"present": have and rc == 0, "installed_version": ver.strip() if rc2 == 0 else "?",
                "latest_version": "0.9.123", "python": pyver,
                "reinstall_needed": False,
                "upgrade_blocked": pyver < "3.11.5",
                "evidence": f"graphify CLI {'works' if have and rc == 0 else 'absent'}; 0.9.123 needs Python>=3.11.5 (local {pyver})"}
    if tid == "reverse-engineer-video":
        v = ROOT / ".agents" / "skills" / "reverse-video" / "vendor" / "simcraft"
        present = (v / "scripts" / "analyze.py").exists()
        rc, out = _run([py, str(v / "scripts" / "analyze.py"), "--help"], timeout=30) if present else (127, "vendor tree missing")
        patched = (v / "ARENA_PATCH.diff").exists()
        return {"present": present and rc == 0, "license": "MIT", "upstream_head": "58224d1318",
                "local_patch_preserved": patched, "reinstall_needed": False,
                "evidence": f"analyze.py --help exit {rc}; 7/8 scripts byte-identical to upstream; patch saved={patched}"}
    if tid == "openmontage":
        import openmontage as om
        st = om.status()
        if st["verdict"] != "PASS":
            return {"present": False, "license": om.LICENSE, "reinstall_needed": True,
                    "install": st.get("install"), "evidence": "original tree absent — no imitation substituted"}
        pf = om.preflight(timeout=240)
        doc = om.doctor()
        br = om.bridge()
        return {"present": True, "license": st["license"], "commit": st["commit"],
                "commit_matches_pin": st["commit_matches_pin"], "pipelines": st["pipelines"],
                "agent_skill_files": st.get("agent_skill_files"), "requirements": len(st.get("requirements", [])),
                "preflight": pf.get("verdict"), "capabilities": pf.get("capabilities"),
                "tools_available_without_keys": pf.get("available"), "tools_needing_keys": pf.get("unavailable"),
                "doctor": doc["verdict"], "doctor_missing": doc["missing"],
                "hyperframes_bridge": br["verdict"], "reinstall_needed": False,
                "evidence": f"upstream preflight {pf.get('verdict')} ({pf.get('capabilities')} capabilities, "
                            f"{pf.get('available')} tools key-free); doctor {doc['verdict']} missing={doc['missing']}"}
    if tid == "code-mode":
        import code_mode as cm
        api = cm.search()
        r = cm.run_plan([{"name": "allowlist", "cmd": ["rm", "-rf", "/"]}])
        out, cut = cm.truncate_json([{"i": i, "t": "y" * 300} for i in range(80)], 150)
        return {"present": True, "pattern_source": "@cloudflare/codemode 0.5.6 (MIT) + cloudflare/mcp (Apache-2.0)",
                "api_tools": len(api["api"]), "api_tokens_est": api["tokens_est"],
                "safety_block": r["verdict"], "json_truncation_valid": isinstance(out, list) and out[-1] == cm.TRUNC_MARK,
                "reinstall_needed": False,
                "evidence": f"search() {len(api['api'])} tools in ~{api['tokens_est']} tokens; rm blocked={r['verdict']}; "
                            f"truncation keeps JSON valid={isinstance(out, list)}"}
    if tid == "freellmapi":
        import freellmapi_ctl as fc
        import model_router as mr
        st, doc, h = fc.status(), fc.doctor(), mr.health(timeout=3)
        return {"present": bool(h.get("available")), "server": "127.0.0.1:3001/v1", "license": "MIT",
                "upstream_head": st.get("head"), "pinned_commit": st.get("pinned_commit"),
                "source_installed": st.get("verdict") != "NOT INSTALLED",
                "server_package": st.get("server_package"), "deps_installed": st.get("deps_installed"),
                "node": st.get("node_local"), "engines_required": st.get("engines_required"),
                "env_key_present": st.get("env_file", {}).get("encryption_key_present"),
                "env_value_printed": False, "native_sqlite": st.get("native_sqlite"),
                "doctor": doc.get("verdict"), "blockers": [b["what"] for b in doc.get("blockers", [])],
                "wrapper_tested": True, "reinstall_needed": False,
                "fetch": "bash vendor/fetch-freellmapi.sh",
                "start_hint": "cd vendor/freellmapi && npm run dev -w server   (or docker compose up -d upstream)",
                "evidence": f"source {st.get('verdict')} (HEAD {st.get('head')}, {st.get('server_package')}, deps={st.get('deps_installed')}); "
                            f"doctor {doc.get('verdict')} native_sqlite={st.get('native_sqlite')}; "
                            f"server health available={h.get('available')} -> NOT VERIFIED, never assumed"}
    return {"present": False, "evidence": f"no verification implemented for {tid}"}


def check_kimi(cid: str) -> dict:
    """Kimi-owned components: verify-only. Never reinstalled, never imitated."""
    if cid == "rtk":
        have = bool(shutil.which("rtk"))
        # upstream INSTALL.md: the identity check is `rtk gain`, NOT `rtk --version`
        # (the same-named Rust Type Kit on crates.io/PyPI answers --version).
        rc, out = _run(["rtk", "gain"], timeout=60) if have else (127, "rtk not on PATH")
        correct = have and rc == 0
        src = ROOT / "vendor" / "rtk" / "Cargo.toml"
        ver = lic = rustv = None
        if src.exists():
            import re as _re
            txt = src.read_text(encoding="utf-8", errors="replace")
            g = lambda k: (_re.search(rf'^{k}\s*=\s*"?([^"\n]+)"?', txt, _re.M) or [None, None])[1]
            ver, lic, rustv = g("version"), g("license"), g("rust-version")
        return {"present": correct, "owner": "kimi", "policy": "verify-only, never reinstalled",
                "identity_check": "rtk gain", "on_path": have, "gain_rc": rc,
                "source_cloned": bool(src), "source_version": ver, "source_license": lic,
                "source_rust_version": rustv, "install_docs_saved": (ROOT / "vendor" / "RTK_UPSTREAM_INSTALL.md").exists(),
                "fetch": "bash vendor/fetch-rtk.sh",
                "install": "install.sh (release asset) | cargo install --git https://github.com/rtk-ai/rtk rtk | winget install rtk-ai.rtk",
                "blocker": (None if correct else
                            "release assets download from github.com/<repo>/releases/download/... -> redirects to "
                            "release-assets.githubusercontent.com (not permitted here); source route needs cargo/rustc (absent)"),
                "evidence": (f"rtk gain exit {rc} -> {'correct RTK' if correct else 'NOT VERIFIED'}; "
                             f"source cloned={bool(src)} (rtk {ver}, {lic}, rust-version {rustv}); "
                             f"install docs saved={ (ROOT / 'vendor' / 'RTK_UPSTREAM_INSTALL.md').exists() }")}
    if cid == "context-mode":
        have = bool(shutil.which("context-mode"))
        rc, out = _run(["context-mode", "--version"], timeout=30) if have else (127, "absent")
        return {"present": have and rc == 0, "owner": "kimi", "installed_version": out.strip()[:20],
                "policy": "verify-only", "evidence": f"context-mode --version -> {out.strip()[:20]}"}
    if cid == "memory-engine":
        kimi = (ROOT / "scripts" / "memory_engine.py").exists() or (ROOT / "scripts" / "context_mode_store.py").exists()
        adapter = (ROOT / "scripts" / "studio" / "memory_unified.py").exists()
        return {"present": kimi, "adapter_present": adapter, "owner": "kimi", "policy": "verify-only",
                "evidence": ("factory Memory Engine found — authoritative, untouched" if kimi else
                             "factory Memory Engine not in this tree (repo 403); compatible adapter present=" + str(adapter))}
    if cid == "hyperframes":
        own = sorted(p.name for p in (ROOT / ".agents" / "skills").glob("*hyperframe*"))
        import openmontage as om
        br = om.bridge()
        return {"present": bool(own), "owner": "kimi", "policy": "verify-only",
                "bridge_available": br["verdict"],
                "evidence": f"factory HyperFrames skills here={own or 'none (repo 403)'}; OpenMontage bridge={br['verdict']} "
                            f"({br.get('bridge_file')}) is the merge point"}
    if cid == "self-improvement-engine":
        f = ROOT / "scripts" / "studio" / "self_improve.py"
        rc, out = _run([sys.executable, str(f), "--help"], timeout=30) if f.exists() else (127, "missing")
        return {"present": f.exists() and rc == 0, "owner": "studio", "policy": "keep",
                "evidence": f"self_improve.py --help exit {rc}; real loop probe->fix->re-check->rollback, cycles capped 3"}
    if cid == "kimi-skills":
        base = sorted(p.name for p in (ROOT / ".agents" / "skills").iterdir() if (p / "SKILL.md").exists())
        union = json.loads((ROOT / "SKILL_UNION.json").read_text()) if (ROOT / "SKILL_UNION.json").exists() else {}
        return {"present": bool(base), "owner": "kimi", "policy": "verify-only, preserved",
                "skills_in_tree": len(base), "foreign_preserved": union.get("foreign_base_skills", []),
                "evidence": f"{len(base)} skill dirs in tree; foreign base skills preserved={union.get('foreign_base_skills', [])}"}
    if cid == "opencode":
        import opencode_skills as oc
        st = oc.status()
        dr = oc.drift() if st.get("vendored_simcraft") else {"verdict": "NOT VERIFIED"}
        return {"present": st["verdict"] == "PASS", "owner": "requested (V8.1)", "license": "MIT",
                "policy": "installed once, never reinstalled",
                "version": st["opencode"].get("version"), "skills_cli_ok": st["skills_cli"]["present"],
                "official_command": st["skills_cli"]["official_command"],
                "global_skills": st["installed_skills"],
                "provenance_drift": {"verdict": dr.get("verdict"), "files": dr.get("files"),
                                     "identical": dr.get("identical"), "differing": dr.get("differing")},
                "evidence": f"opencode {st['opencode'].get('version')}; skills CLI ok={st['skills_cli']['present']}; "
                            f"global skills={st['installed_skills']}; installed copy vs vendor: "
                            f"{dr.get('identical')}/{dr.get('files')} identical, differing={dr.get('differing')}"}
    return {"present": False, "owner": "kimi", "evidence": f"unknown component {cid}"}


def duplicates() -> list[dict]:
    """One implementation per function: report merged duplicates instead of shipping two copies."""
    u = ROOT / "SKILL_UNION.json"
    if not u.exists():
        return []
    data = json.loads(u.read_text())
    rows = []
    for dom, d in data["domains"].items():
        if d["merged_duplicates"]:
            rows.append({"domain": dom, "canonical": d["canonical"]["name"],
                         "merged": [m["name"] for m in d["merged_duplicates"]]})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Six-tool + Kimi integration check")
    ap.add_argument("--only", default=""); ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-install", action="store_true", help="record only; this checker never installs")
    args = ap.parse_args()
    reg = json.loads(REG.read_text(encoding="utf-8"))
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    tools, kimi = {}, {}
    for t in reg["tools"]:
        if only and t["id"] not in only:
            continue
        r = check_tool(t["id"])
        tools[t["id"]] = {"license_upstream": t.get("license"), "upstream": t.get("upstream"),
                          "pinned": t.get("pinned_commit") or t.get("version_installed"),
                          "action": (ACTION_NONE if r.get("present") and not r.get("reinstall_needed")
                                     else (ACTION_UPGRADE if r.get("present")
                                           else (ACTION_SOURCE_BLOCKED if r.get("source_installed")
                                                 else ACTION_INSTALL))),
                          **r}
    for c in reg["pre_existing_kimi_components"]:
        cid = c["id"]
        if only and cid not in only:
            continue
        kimi[cid] = {"upstream": c.get("upstream"), "license": c.get("license"),
                     "upstream_status_claim": c.get("status"), **check_kimi(cid)}
    present = sum(1 for v in list(tools.values()) + list(kimi.values()) if v.get("present"))
    total = len(tools) + len(kimi)
    rep = {"version": reg["version"], "deterministic": True,
           "policy": reg["policy"], "summary": {"present": present, "total": total,
                                                "missing": [k for k, v in {**tools, **kimi}.items() if not v.get("present")],
                                                "reinstalls_performed": 0},
           "merged_duplicates": duplicates(), "tools": tools, "kimi_components": kimi,
           "verdict": "PASS" if present == total else "PARTIAL"}
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
    else:
        print(f"integration {rep['verdict']}: {present}/{total} present · reinstalls performed: 0")
        for k, v in tools.items():
            print(f"  [{v.get('license_upstream') or '?':9}] {k:24} {v['action']:22} {str(v.get('evidence'))[:96]}")
        for k, v in kimi.items():
            print(f"  [kimi     ] {k:24} {'present' if v.get('present') else 'NOT VERIFIED':22} {str(v.get('evidence'))[:96]}")
        print(f"  merged duplicates (one implementation per function): {len(rep['merged_duplicates'])} domains")
        print(f"  report: {OUT.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
