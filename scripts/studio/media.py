#!/usr/bin/env python3
"""Shared media layer: FFmpeg discovery, probe, frame/audio extraction. Real tools only.
FFmpeg comes from imageio-ffmpeg (pip, pinned). ffprobe is emulated via `ffmpeg -i`.
If FFmpeg is missing, every function raises MediaUnavailable (callers → NOT VERIFIED)."""
import json, shutil, subprocess, sys
from pathlib import Path

class MediaUnavailable(RuntimeError):
    pass

def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:
        raise MediaUnavailable(f"ffmpeg not found: {e}")

def probe(path: str) -> dict:
    """Probe duration/streams via `ffmpeg -i` stderr (no ffprobe binary needed)."""
    exe = ffmpeg_exe()
    r = subprocess.run([exe, "-hide_banner", "-i", path],
                       capture_output=True, text=True, timeout=60)
    err = r.stderr
    info = {"path": path, "duration_sec": None, "has_video": "Video:" in err,
            "has_audio": "Audio:" in err, "raw": err.splitlines()[:8]}
    for line in err.splitlines():
        if "Duration:" in line:
            try:
                t = line.split("Duration:")[1].split(",")[0].strip()
                h, m, s = t.split(":")
                info["duration_sec"] = int(h)*3600 + int(m)*60 + float(s)
            except Exception:
                pass
    return info

def extract_frames(video: str, out_dir: str, fps: int = 1, max_frames: int = 30) -> list[str]:
    exe = ffmpeg_exe()
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-y",
                        "-i", video, "-vf", f"fps={fps}", "-frames:v", str(max_frames),
                        str(out / "frame_%03d.png")],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise MediaUnavailable(f"frame extraction failed: {r.stderr[:300]}")
    return sorted(str(p) for p in out.glob("frame_*.png"))

def extract_audio(video: str, out_wav: str) -> str:
    exe = ffmpeg_exe()
    r = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-y",
                        "-i", video, "-vn", "-ac", "1", "-ar", "16000", out_wav],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise MediaUnavailable(f"audio extraction failed: {r.stderr[:300]}")
    return out_wav

def audio_stats(wav: str) -> dict:
    """RMS/peak/silence via ffmpeg astats + silencedetect (real measurement)."""
    exe = ffmpeg_exe()
    r = subprocess.run([exe, "-hide_banner", "-i", wav,
                        "-af", "astats=metadata=1:reset=0", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=60)
    txt = r.stderr
    def grab(key):
        for line in txt.splitlines():
            if key in line:
                try:
                    return float(line.split(":")[-1].strip())
                except Exception:
                    return None
        return None
    sil = subprocess.run([exe, "-hide_banner", "-i", wav,
                          "-af", "silencedetect=noise=-40dB:d=0.5", "-f", "null", "-"],
                         capture_output=True, text=True, timeout=60)
    silence_n = sil.stderr.count("silence_end")
    return {"rms_db": grab("RMS level dB"), "peak_db": grab("Peak level dB"),
            "silence_segments": silence_n, "wav": wav}

if __name__ == "__main__":
    print(json.dumps({"ffmpeg": ffmpeg_exe()}, indent=2))
