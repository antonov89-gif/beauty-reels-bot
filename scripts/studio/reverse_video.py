#!/usr/bin/env python3
"""Reverse Engineer Video wrapper (Simcraft, MIT) + studio DNA integration.
Runs vendored simcraft analyze.py (needs FFMPEG env), returns breakdown paths.
Never invents analysis for unavailable video. Stdlib only.
Usage: reverse_video.py <video> [-o out_dir]"""
import argparse, json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / ".agents" / "skills" / "reverse-video" / "vendor" / "simcraft" / "scripts"

def run(video: str, out: str, sensitivity: float | None = None, min_shot: float | None = None) -> dict:
    if not Path(video).exists():
        return {"verdict": "NOT VERIFIED", "reason": f"video not found: {video}"}
    if str(ROOT / "scripts" / "studio") not in sys.path:
        sys.path.insert(0, str(ROOT / "scripts" / "studio"))
    import media
    env = dict(os.environ, FFMPEG=media.ffmpeg_exe())
    cmd = [sys.executable, str(VENDOR / "analyze.py"), video, "-o", out, "--no-transcript", "--no-ocr"]
    if sensitivity is not None:
        cmd += ["--sensitivity", str(sensitivity)]
    if min_shot is not None:
        cmd += ["--min-shot", str(min_shot)]
    r = subprocess.run(cmd,
                       capture_output=True, text=True, timeout=300, env=env)
    bj = Path(out) / "breakdown.json"
    if r.returncode != 0 or not bj.exists():
        return {"verdict": "FAIL", "reason": (r.stderr or r.stdout)[-500:]}
    data = json.loads(bj.read_text(encoding="utf-8"))
    return {"verdict": "PASS", "breakdown_json": str(bj),
            "breakdown_md": str(Path(out) / "breakdown.md"),
            "shots": len(data.get("shots", [])), "pacing": data.get("pacing", {}),
            "note": "integrate with Video DNA / Cinematic DNA / Channel Style DNA / Reference Comparator"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Reverse Engineer Video (Simcraft)")
    ap.add_argument("video"); ap.add_argument("-o", "--out", default="reverse-out")
    ap.add_argument("--sensitivity", type=float); ap.add_argument("--min-shot", type=float)
    args = ap.parse_args()
    print(json.dumps(run(args.video, args.out, args.sensitivity, args.min_shot), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
