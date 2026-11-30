#!/usr/bin/env python3
"""REAL color analysis (Pillow + numpy): waveform, RGB parade, vectorscope,
exposure, white balance, highlights/shadows, saturation, skin tones, clip consistency.
Usage: color_check.py <image1> [image2 ...]  (JPEG/PNG via Pillow; PPM also works)"""
import argparse, json, sys
from pathlib import Path

def analyze(path: str) -> dict:
    from PIL import Image
    import numpy as np
    img = Image.open(path).convert("RGB")
    a = np.asarray(img, dtype=np.float32) / 255.0
    h, w, _ = a.shape
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = 0.2126*r + 0.7152*g + 0.0722*b
    # waveform: luma histogram stats
    wave = {"mean": round(float(lum.mean()), 4), "p10": round(float(np.percentile(lum, 10)), 4),
            "p50": round(float(np.percentile(lum, 50)), 4), "p90": round(float(np.percentile(lum, 90)), 4)}
    # RGB parade: per-channel means + spread
    parade = {c: {"mean": round(float(a[..., i].mean()), 4),
                  "std": round(float(a[..., i].std()), 4)} for i, c in enumerate("RGB")}
    # vectorscope: chroma saturation distribution (max-min per pixel)
    chroma = a.max(axis=2) - a.min(axis=2)
    vec = {"mean_saturation": round(float(chroma.mean()), 4),
           "p90_saturation": round(float(np.percentile(chroma, 90)), 4)}
    # exposure: clipped highlights/shadows
    expo = {"highlight_pct": round(float((lum > 0.95).mean() * 100), 2),
            "shadow_pct": round(float((lum < 0.05).mean() * 100), 2)}
    # white balance: channel ratio vs gray-world
    means = [float(a[..., i].mean()) for i in range(3)]
    gray = sum(means) / 3 or 1e-6
    wb = {"R/G": round(means[0]/max(means[1], 1e-6), 3),
          "B/G": round(means[2]/max(means[1], 1e-6), 3),
          "cast": "orange/yellow risk" if (means[0] > means[1]*1.15 and means[0] > means[2]*1.3) else "balanced"}
    # skin tones: pixels in skin hue range (R>G>B, moderate saturation, mid luma)
    skin = (r > g) & (g > b) & (chroma > 0.08) & (chroma < 0.55) & (lum > 0.15) & (lum < 0.85)
    skin_pct = round(float(skin.mean() * 100), 2)
    skin_mean = [round(float(a[..., i][skin].mean()), 3) if skin.any() else None for i in range(3)]
    return {"file": str(path), "size": f"{w}x{h}", "waveform": wave, "rgb_parade": parade,
            "vectorscope": vec, "exposure": expo, "white_balance": wb,
            "skin": {"pct": skin_pct, "mean_rgb": skin_mean}}

def check(paths: list[str]) -> dict:
    frames = [analyze(p) for p in paths]
    issues = []
    for f in frames:
        if f["exposure"]["highlight_pct"] > 5:
            issues.append(f"{f['file']}: overexposed {f['exposure']['highlight_pct']}% highlights")
        if f["exposure"]["shadow_pct"] > 20:
            issues.append(f"{f['file']}: crushed shadows {f['exposure']['shadow_pct']}%")
        if f["white_balance"]["cast"] != "balanced":
            issues.append(f"{f['file']}: {f['white_balance']['cast']}")
    # adjacent consistency: luma mean drift between consecutive frames
    drift = []
    for i in range(1, len(frames)):
        d = abs(frames[i]["waveform"]["mean"] - frames[i-1]["waveform"]["mean"])
        drift.append(round(d, 4))
        if d > 0.15:
            issues.append(f"frames {i}->{i+1}: luma drift {d:.3f} > 0.15 (shot mismatch)")
    return {"frames": frames, "luma_drift": drift, "issues": issues,
            "verdict": "PASS" if not issues else "FAIL"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Real color analysis")
    ap.add_argument("images", nargs="+")
    args = ap.parse_args()
    r = check(args.images)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["verdict"] == "PASS" else 1

if __name__ == "__main__":
    sys.exit(main())
