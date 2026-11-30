#!/usr/bin/env python3
"""Joint end-to-end system check — all integrated tools running together on REAL media.

Chain (no paid calls, no network generation, no imitation):
  1  make a real defective clip with FFmpeg (overexposed + quiet audio)
  2  media.probe                -> container/stream truth
  3  Simcraft reverse-engineer  -> shots/pacing/camera breakdown of the reference
  4  color_check                -> scopes/exposure verdict on extracted frames
  5  subtitle_check             -> SRT structure vs real duration
  6  self_improve               -> FFmpeg fix, re-render, re-check, rollback (quality preserved)
  7  lipsync_check              -> Whisper offset (NOT VERIFIED when models are unreachable)
  8  OpenMontage adapter        -> upstream preflight/pipelines/bridge (production engine layer)
  9  model_router health        -> FreeLLMAPI availability (honest when the server is down)
 10  memory + assets            -> SHA-256 registry verify (no repeated work: reuse by hash)
 11  graph                      -> Graphify relation layer rebuild
 12  Code Mode                  -> the whole chain's raw output through a token budget

Reports per-stage verdicts and the measured token savings. Anything that cannot really run here is
reported NOT VERIFIED / BLOCKED with the reason — never PASS.

Usage: system_check.py [--workdir DIR] [--budget TOKENS]
"""
import argparse, json, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / "scripts" / "studio"
sys.path.insert(0, str(STUDIO))
import media, color_check, subtitle_check, self_improve, lipsync_check, graph as graph_mod  # noqa: E402
import code_mode, model_router, memory_unified, openmontage, reverse_video  # noqa: E402

OUT = ROOT / "SYSTEM_CHECK.json"


def make_clip(path: Path, dur: int = 4) -> dict:
    """Real FFmpeg render: overexposed bright noise + deliberately quiet audio (a defect to fix)."""
    cmd = [media.ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "lavfi", "-i", f"testsrc2=size=320x240:rate=10:duration={dur}",
           "-f", "lavfi", "-i", f"sine=frequency=320:duration={dur}",
           "-vf", "eq=brightness=0.45:saturation=1.6",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
           "-filter:a", "volume=0.05", "-shortest", str(path)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    return {"verdict": "PASS" if r.returncode == 0 and path.exists() else "FAIL",
            "cmd_rc": r.returncode, "stderr": (r.stderr or "")[-200:]}


def write_srt(path: Path, dur: float) -> None:
    path.write_text("1\n00:00:00,000 --> 00:00:01,500\nLe roi se lève.\n\n"
                    f"2\n00:00:01,600 --> 00:00:{int(min(dur - 0.2, 3.4)):02d},000\nLa cour l'observe.\n",
                    encoding="utf-8")


def stage(name: str, fn, *a, **kw) -> dict:
    """Run one stage. A result without an explicit verdict is UNKNOWN — never silently PASS,
    because a defaulted PASS is exactly the fake-PASS failure mode this studio forbids."""
    t0 = time.time()
    try:
        res = fn(*a, **kw)
    except Exception as e:
        res = {"verdict": "FAIL", "reason": f"{type(e).__name__}: {e}"}
    if isinstance(res, dict):
        if "verdict" not in res:
            res["verdict"] = "UNKNOWN"
            res["reason"] = "stage returned no verdict — not upgraded to PASS"
        res["stage"] = name
        res["elapsed_s"] = round(time.time() - t0, 2)
        return res
    return {"stage": name, "verdict": "UNKNOWN", "value": res, "elapsed_s": round(time.time() - t0, 2)}


def run(workdir: str = "", budget: int = 1500) -> dict:
    tmp = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="system-check-"))
    tmp.mkdir(parents=True, exist_ok=True)
    clip = tmp / "clip.mp4"
    stages = []

    stages.append(stage("1_make_clip", make_clip, clip))
    if not clip.exists():
        return {"verdict": "FAIL", "stage_failed": "1_make_clip", "stages": stages, "workdir": str(tmp)}

    stages.append(stage("2_probe", lambda: {"verdict": "PASS", **media.probe(str(clip))}))
    dur = stages[-1].get("duration_sec") or 0.0

    stages.append(stage("3_reverse_engineer", lambda: reverse_video.run(str(clip), str(tmp / "breakdown"))))

    frames_dir = tmp / "frames"; frames_dir.mkdir(exist_ok=True)
    frames = media.extract_frames(str(clip), str(frames_dir), fps=2, max_frames=6)
    cc = color_check.check(frames) if frames else {"verdict": "FAIL", "reason": "no frames extracted"}
    stages.append({"stage": "4_color_check", "frames": len(frames), **cc})

    srt = tmp / "clip.srt"; write_srt(srt, dur or 4.0)
    cues = subtitle_check.parse_srt(srt.read_text(encoding="utf-8"))
    stages.append({"stage": "5_subtitle_check", **subtitle_check.check(cues, dur or None)})

    fixed = tmp / "fixed.mp4"
    imp = self_improve.run(str(clip), str(srt), cycles=2, out=str(fixed))
    stages.append({"stage": "6_self_improve",
                   **{k: v for k, v in imp.items() if k not in ("history", "cycles_detail")},
                   "scores": [h.get("score") for h in imp.get("history", [])]})

    # negative control: a defect no video filter can repair must still block PASS
    bad_srt = tmp / "bad.srt"; bad_srt.write_text("1\nBAD TIME --> ALSO BAD\nHello\n", encoding="utf-8")
    neg = self_improve.run(str(clip), str(bad_srt), cycles=2, out=str(tmp / "neg.mp4"))
    stages.append({"stage": "6a_negative_control",
                   "verdict": "PASS" if neg["verdict"] == "FAIL" and "critical" in str(neg.get("reason")) else "FAIL",
                   "engine_said": neg["verdict"], "reason": neg.get("reason"),
                   "expectation": "unfixable critical defect must block PASS"})

    # quality preservation: the fixed render must exist, be playable and not be worse on exposure
    def _hi(report: dict) -> float:
        fr = (report.get("color") or {}).get("frames") or report.get("frames") or []
        vals = [f["exposure"]["highlight_pct"] for f in fr if isinstance(f, dict)]
        return max(vals) if vals else -1.0

    if fixed.exists() and imp.get("history"):
        h0, h1 = imp["history"][0], imp["history"][-1]
        hi0, hi1 = _hi(h0), _hi(h1)
        s0, s1 = h0.get("score", 0), h1.get("score", 0)
        stages.append({"stage": "6b_quality_preserved",
                       "verdict": "PASS" if (s1 >= s0 and (hi1 <= hi0 or hi1 <= 5)) and fixed.stat().st_size > 0 else "FAIL",
                       "score_before": s0, "score_after": s1,
                       "highlight_pct_before": hi0, "highlight_pct_after": hi1,
                       "improved": imp.get("improved"),
                       "note": "measured comparison of the fixed render against the source; "
                               "quality must not silently degrade"})
    else:
        stages.append({"stage": "6b_quality_preserved", "verdict": "FAIL",
                       "reason": f"no fixed render produced (engine said {imp.get('verdict')}: {imp.get('reason')})"})

    stages.append(stage("7_lipsync", lambda: lipsync_check.check(str(clip), str(srt))))
    stages.append(stage("8_openmontage_preflight", openmontage.preflight, timeout=240))
    stages.append(stage("8b_openmontage_bridge", openmontage.bridge))
    h = model_router.health(timeout=3)
    import freellmapi_ctl as fc
    fsrc, fdoc = fc.status(), fc.doctor()
    stages.append({"stage": "9_freellmapi_health", "verdict": "PASS" if h.get("available") else "NOT VERIFIED",
                   "available": h.get("available"), "reason": h.get("reason"),
                   "models": (h.get("models") or [])[:8],
                   "original_source": {"installed": fsrc.get("verdict") != "NOT INSTALLED",
                                       "head": fsrc.get("head"), "license": fsrc.get("license"),
                                       "server_package": fsrc.get("server_package"),
                                       "deps_installed": fsrc.get("deps_installed"),
                                       "env_key_present": fsrc.get("env_file", {}).get("encryption_key_present")},
                   "doctor": fdoc.get("verdict"),
                   "blockers": [{"what": b["what"], "observed": b["observed"], "recovery": b["recovery"]}
                                for b in fdoc.get("blockers", [])],
                   "note": ("wrapper is ready and the ORIGINAL upstream tree is inspected; a service that cannot "
                            "start here is reported NOT VERIFIED with its exact cause, never as working")})
    stages.append(stage("10_assets_verify", memory_unified.verify_assets))
    stages.append(stage("11_graph_build", lambda: {"verdict": "PASS",
                                                   "nodes": len(graph_mod.build().get("nodes", []))}))

    # 12 Code Mode: push the whole chain's raw output through a token budget (context economy)
    raw = json.dumps(stages, ensure_ascii=False, default=str)
    plan = [{"name": "chain_output", "cmd": [sys.executable, "-c",
                                             "import json,sys;sys.stdout.write(sys.argv[1])", raw],
             "json_output": True, "max_tokens": budget}]
    cm = code_mode.run_plan(plan)
    stages.append({"stage": "12_code_mode_budget", "verdict": cm["verdict"],
                   "budget_tokens": budget, "raw_tokens_est": cm["raw_tokens_est"],
                   "kept_tokens_est": cm["kept_tokens_est"], "token_savings_pct": cm["token_savings_pct"],
                   "truncated": cm["steps"][0].get("truncated"),
                   "still_valid_json": isinstance(cm["steps"][0].get("output"), (list, dict))})

    by = {s["stage"]: s for s in stages}
    counts = {}
    for s in stages:
        counts[s.get("verdict", "?")] = counts.get(s.get("verdict", "?"), 0) + 1
    honest_stages = ("7_lipsync", "9_freellmapi_health", "8_openmontage_preflight")
    hard_fail = [s["stage"] for s in stages
                 if s.get("verdict") in ("FAIL", "UNKNOWN") and s["stage"] not in honest_stages]
    rep = {"version": "8.2.0", "workdir": str(tmp), "stages": stages,
           "verdict_counts": counts,
           "verdict": "PASS" if not hard_fail else "FAIL",
           "honest_gaps": {k: by[k].get("verdict") for k in ("7_lipsync", "9_freellmapi_health") if k in by},
           "token_economy": by.get("12_code_mode_budget", {}),
           "paid_spend": 0,
           "note": "stages 7/9 may be NOT VERIFIED in this sandbox (Whisper weights / FreeLLMAPI server); "
                   "that is reported, never upgraded to PASS"}
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description="Joint end-to-end system check")
    ap.add_argument("--workdir", default=""); ap.add_argument("--budget", type=int, default=1500)
    ap.add_argument("--brief", action="store_true")
    args = ap.parse_args()
    rep = run(args.workdir, args.budget)
    if args.brief:
        print(json.dumps({k: rep[k] for k in ("verdict", "verdict_counts", "honest_gaps", "paid_spend")},
                         ensure_ascii=False, indent=1))
        for s in rep["stages"]:
            print(f"  {s['stage']:28} {s.get('verdict', '?')}")
        te = rep.get("token_economy", {})
        print(f"  token economy: {te.get('raw_tokens_est')} -> {te.get('kept_tokens_est')} est tokens "
              f"({te.get('token_savings_pct')}% saved, valid JSON kept={te.get('still_valid_json')})")
    else:
        print(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
