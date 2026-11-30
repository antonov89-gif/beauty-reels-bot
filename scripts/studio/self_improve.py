#!/usr/bin/env python3
"""REAL Self-Improvement Engine: CREATE→RENDER→INSPECT→COMPARE→DIAGNOSE→IMPROVE→RETEST→LEARN.
- Input: real video file. Extracts frames + audio, runs color + subtitle checks.
- Critical defect (overexposure, crushed shadows, cast, subtitle FAIL, no audio) BLOCKS PASS.
- Fix: real FFmpeg filters (loudnorm, eq/colorbalance, trim) → re-render → re-check.
- Compare versions; rollback if worse. Unverifiable → NOT VERIFIED (never PASS).
Usage: self_improve.py <video> <srt> [--cycles 1] [--out fixed.mp4]"""
import argparse, json, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import media, subtitle_check, color_check

CRITICAL = {"overexposed", "crushed", "cast", "subtitle FAIL", "no audio"}

def inspect(video: str, srt: str, workdir: str) -> dict:
    info = media.probe(video)
    frames = media.extract_frames(video, workdir, fps=1, max_frames=10)
    col = color_check.check(frames) if frames else {"verdict": "NOT VERIFIED", "issues": ["no frames"]}
    cues = subtitle_check.parse_srt(Path(srt).read_text(encoding="utf-8-sig"))
    sub = subtitle_check.check(cues, info["duration_sec"])
    defects = []
    if not info["has_audio"]:
        defects.append({"kind": "no audio", "severity": "critical"})
    for i in col.get("issues", []):
        sev = "critical" if any(k in i for k in ("overexposed", "crushed", "cast")) else "minor"
        defects.append({"kind": i, "severity": sev})
    if sub["verdict"] == "FAIL":
        defects.append({"kind": "subtitle FAIL: " + "; ".join(sub["issues"]), "severity": "critical"})
    return {"probe": info, "frames": len(frames), "color": col, "subtitle": sub, "defects": defects}

def fix(video: str, out: str, defects: list[dict]) -> str:
    """Real fixes via FFmpeg: loudnorm (audio), eq (exposure/saturation), colorbalance (cast)."""
    exe = media.ffmpeg_exe()
    vf, af = [], []
    kinds = " ".join(d["kind"] for d in defects)
    if "overexposed" in kinds or "crushed" in kinds:
        vf.append("eq=brightness=-0.05:contrast=0.95:saturation=0.95")
    if "cast" in kinds:
        vf.append("colorbalance=rs=0.03:gs=0.02:bs=-0.03")
    if "no audio" in kinds:
        raise RuntimeError("cannot fix missing audio stream — needs re-generation (owner yes)")
    af.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    cmd = [exe, "-hide_banner", "-loglevel", "error", "-y", "-i", video]
    if vf: cmd += ["-vf", ",".join(vf)]
    if af: cmd += ["-af", ",".join(af)]
    cmd += ["-c:v", "libx264", "-crf", "16", "-c:a", "aac", "-b:a", "192k", out]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"fix render failed: {r.stderr[:300]}")
    return out

def score(report: dict) -> float:
    crit = sum(1 for d in report["defects"] if d["severity"] == "critical")
    minor = sum(1 for d in report["defects"] if d["severity"] != "critical")
    return 100 - 25*crit - 5*minor

def run(video: str, srt: str, cycles: int = 1, out: str = "fixed.mp4") -> dict:
    cycles = max(1, min(int(cycles), 3))
    history = []
    with tempfile.TemporaryDirectory() as d:
        cur = video
        for cyc in range(1, cycles + 1):
            rep = inspect(cur, srt, f"{d}/c{cyc}")
            rep["cycle"] = cyc; rep["score"] = score(rep)
            history.append(rep)
            if not rep["defects"]:
                return {"verdict": "PASS", "cycles": cyc, "history": history,
                        "final": cur, "learned": "no defects found"}
            if cyc == cycles:
                break
            fixed = f"{d}/fixed_c{cyc}.mp4"
            try:
                fix(cur, fixed, rep["defects"])
            except Exception as e:
                return {"verdict": "NOT VERIFIED", "reason": f"fix failed: {e}",
                        "cycles": cyc, "history": history}
            rep2 = inspect(fixed, srt, f"{d}/c{cyc}b")
            rep2["cycle"] = cyc; rep2["score"] = score(rep2)
            if rep2["score"] < rep["score"]:
                return {"verdict": "FAIL", "reason": "fix made it worse — rolled back",
                        "cycles": cyc, "history": history + [rep2], "final": cur}
            cur = fixed
    last = history[-1]
    crit = [d for d in last["defects"] if d["severity"] == "critical"]
    if crit:
        return {"verdict": "FAIL", "reason": f"{len(crit)} critical defects remain (blocks PASS)",
                "cycles": cycles, "history": history, "final": cur}
    return {"verdict": "NOT VERIFIED", "reason": "defects remain but unverifiable fix path",
            "cycles": cycles, "history": history, "final": cur}

def main() -> int:
    ap = argparse.ArgumentParser(description="Self-Improvement Engine (real)")
    ap.add_argument("video"); ap.add_argument("srt")
    ap.add_argument("--cycles", type=int, default=1); ap.add_argument("--out", default="fixed.mp4")
    args = ap.parse_args()
    r = run(args.video, args.srt, args.cycles, args.out)
    # strip heavy color frames for output
    for h in r.get("history", []):
        if "color" in h and "frames" in h["color"]:
            h["color"]["frames"] = f"{len(h['color']['frames'])} frames analyzed"
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["verdict"] == "PASS" else (2 if r["verdict"] == "NOT VERIFIED" else 1)

if __name__ == "__main__":
    sys.exit(main())
