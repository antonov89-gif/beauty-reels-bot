#!/usr/bin/env python3
"""Color check (stdlib PPM stats + COLOR_LOCK). JPEG/scopes NOT VERIFIED in Arena.
Usage: color_check.py <image.ppm>"""
import argparse, json, sys
from pathlib import Path

def read_ppm(path: Path):
    data = path.read_bytes()
    # minimal P6/P3 parser
    tokens, i = [], 0
    while len(tokens) < 4 and i < len(data):
        while i < len(data) and chr(data[i]) in " \t\n\r":
            i += 1
        if i < len(data) and chr(data[i]) == "#":
            while i < len(data) and chr(data[i]) != "\n":
                i += 1
            continue
        j = i
        while j < len(data) and chr(data[j]) not in " \t\n\r":
            j += 1
        tokens.append(data[i:j].decode()); i = j
    magic, w, h, maxv = tokens[0], int(tokens[1]), int(tokens[2]), int(tokens[3])
    i += 1  # single whitespace after maxval
    if magic == "P6":
        raw = data[i:i + w*h*3]
        px = [(raw[k], raw[k+1], raw[k+2]) for k in range(0, len(raw)-2, 3)]
    else:  # P3
        nums = list(map(int, data[i:].split()))
        px = [(nums[k], nums[k+1], nums[k+2]) for k in range(0, len(nums)-2, 3)]
    return w, h, px

def check(path: Path) -> dict:
    w, h, px = read_ppm(path)
    n = len(px) or 1
    mr = sum(p[0] for p in px)/n; mg = sum(p[1] for p in px)/n; mb = sum(p[2] for p in px)/n
    # orange/yellow cast heuristic: red dominant + green close, blue low
    cast = "orange/yellow risk" if (mr > mg + 15 and mr > mb + 30) else "no cast detected"
    return {"file": str(path), "size": f"{w}x{h}", "pixels": n,
            "mean_rgb": [round(mr,1), round(mg,1), round(mb,1)],
            "cast": cast, "scopes": "NOT VERIFIED (needs Pillow/ffmpeg host)",
            "verdict": "PASS" if cast == "no cast detected" else "REVIEW"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Color check (PPM)")
    ap.add_argument("image")
    args = ap.parse_args()
    print(json.dumps(check(Path(args.image)), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
