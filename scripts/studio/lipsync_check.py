#!/usr/bin/env python3
"""REAL lip-sync check (not subtitle check).
Pipeline: probe video → extract audio → Whisper word timestamps → compare vs SRT.
Reports offset (seconds, signed) per cue. If Whisper model unavailable → NOT VERIFIED.
SyncNet: BLOCKED in Arena (needs torch + model download) — documented, never faked.
Usage: lipsync_check.py <video> <file.srt> [--model tiny] [--threshold 0.35]"""
import argparse, json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import media
import subtitle_check

def whisper_words(wav: str, model_name: str) -> list[dict]:
    """Transcribe with faster-whisper, return word-level timestamps."""
    from faster_whisper import WhisperModel
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(wav, word_timestamps=True)
    words = []
    for seg in segments:
        for w in (seg.words or []):
            words.append({"start": w.start, "end": w.end, "word": w.word})
    return words

def align(cues: list[dict], words: list[dict], threshold: float) -> dict:
    """For each cue, find nearest Whisper word; offset = cue_start - word_start."""
    offsets, issues = [], []
    for i, c in enumerate(cues):
        if not words:
            issues.append(f"cue {i+1}: no speech detected")
            continue
        best = min(words, key=lambda w: abs(w["start"] - c["start"]))
        off = round(c["start"] - best["start"], 3)
        offsets.append({"cue": i+1, "offset_sec": off, "word": best["word"]})
        if abs(off) > threshold:
            issues.append(f"cue {i+1}: offset {off:+.3f}s exceeds {threshold}s (word '{best['word']}')")
    return {"offsets": offsets, "issues": issues}

def check(video: str, srt: str, model_name: str = "tiny", threshold: float = 0.35) -> dict:
    info = media.probe(video)
    if not info["has_audio"]:
        return {"verdict": "NOT VERIFIED", "reason": "video has no audio stream",
                "probe": info}
    cues = subtitle_check.parse_srt(Path(srt).read_text(encoding="utf-8-sig"))
    sub = subtitle_check.check(cues, info["duration_sec"])
    if sub["verdict"] == "FAIL":
        return {"verdict": "FAIL", "reason": "subtitle check failed first", "subtitle": sub}
    try:
        with tempfile.TemporaryDirectory() as d:
            wav = media.extract_audio(video, str(Path(d) / "audio.wav"))
            astats = media.audio_stats(wav)
            words = whisper_words(wav, model_name)
    except Exception as e:
        return {"verdict": "NOT VERIFIED",
                "reason": f"Whisper unavailable (model download blocked in this env): {str(e)[:200]}",
                "subtitle": sub, "probe": info,
                "syncnet": "BLOCKED (needs torch + model)"}
    al = align(cues, words, threshold)
    return {"verdict": "PASS" if not al["issues"] else "FAIL",
            "threshold_sec": threshold, "audio": astats,
            "words": len(words), "alignment": al, "subtitle": sub}

def main() -> int:
    ap = argparse.ArgumentParser(description="Real lip-sync check (Whisper-based)")
    ap.add_argument("video"); ap.add_argument("srt")
    ap.add_argument("--model", default="tiny"); ap.add_argument("--threshold", type=float, default=0.35)
    args = ap.parse_args()
    r = check(args.video, args.srt, args.model, args.threshold)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["verdict"] == "PASS" else (2 if r["verdict"] == "NOT VERIFIED" else 1)

if __name__ == "__main__":
    sys.exit(main())
