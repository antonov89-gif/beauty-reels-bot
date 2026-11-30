#!/usr/bin/env python3
"""Subtitle check ONLY (SRT validity). This is NOT lip-sync.
Usage: subtitle_check.py <file.srt> [duration_sec]"""
import argparse, json, re, sys
from pathlib import Path

SRT_TIME = re.compile(r"(\d+):(\d+):(\d+),(\d+)\s*-->\s*(\d+):(\d+):(\d+),(\d+)")

def to_sec(h, m, s, ms): return int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000.0

def parse_srt(text: str) -> list[dict]:
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.strip().splitlines()
        if len(lines) < 2:
            continue
        m = SRT_TIME.search(lines[1])
        if not m:
            continue
        g = m.groups()
        cues.append({"start": to_sec(*g[0:4]), "end": to_sec(*g[4:8]),
                     "text": " ".join(lines[2:])})
    return cues

def check(cues: list[dict], duration: float | None) -> dict:
    issues = []
    if not cues:
        issues.append("empty SRT: no cues")
    for i, c in enumerate(cues):
        if c["end"] <= c["start"]:
            issues.append(f"cue {i+1}: end<=start")
        if not c["text"].strip():
            issues.append(f"cue {i+1}: empty text")
        if i and c["start"] < cues[i-1]["end"]:
            issues.append(f"cue {i+1}: overlaps previous")
        if duration is not None and c["end"] > duration + 0.5:
            issues.append(f"cue {i+1}: ends at {c['end']:.2f}s beyond duration {duration:.2f}s")
    return {"cues": len(cues), "issues": issues,
            "verdict": "PASS" if not issues else "FAIL",
            "note": "subtitle validity only — NOT lip-sync"}

def main() -> int:
    ap = argparse.ArgumentParser(description="Subtitle (SRT) check")
    ap.add_argument("srt"); ap.add_argument("duration", nargs="?", type=float)
    args = ap.parse_args()
    text = Path(args.srt).read_text(encoding="utf-8-sig")
    r = check(parse_srt(text), args.duration)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["verdict"] == "PASS" else 1

if __name__ == "__main__":
    sys.exit(main())
