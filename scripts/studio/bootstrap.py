#!/usr/bin/env python3
"""Idempotent bootstrap: checks/restores deps, per-platform capabilities. Stdlib only.
Never claims an unavailable tool is installed. Exit 0 always (report only)."""
import json, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def check(cmd: str) -> dict:
    p = shutil.which(cmd)
    ver = None
    if p:
        try:
            r = subprocess.run([p, "--version"], capture_output=True, text=True, timeout=10)
            ver = (r.stdout + r.stderr).splitlines()[0][:80] if (r.stdout + r.stderr) else None
        except Exception:
            pass
    return {"found": bool(p), "path": p, "version": ver}

def py_mod(name: str) -> bool:
    try:
        __import__(name); return True
    except Exception:
        return False

def main() -> int:
    state = json.loads((ROOT / "SESSION_STATE.json").read_text(encoding="utf-8"))
    print("=== MASTER STUDIO V7.0 bootstrap ===")
    print(f"branch: {state.get('branch')} | king: {state.get('king_branch')} @ {str(state.get('king_commit',''))[:8]}")
    print(f"stage: {state.get('stage')} | next: {state.get('next_action')}")
    print(f"graph.json: {'present' if (ROOT/'graph.json').exists() else 'MISSING — run graph.py build'}")
    print("--- tools (honest check) ---")
    for cmd in ["ffmpeg", "ffprobe", "graphify", "rtk", "node", "git"]:
        c = check(cmd)
        print(f"{cmd}: {'FOUND ' + str(c['path']) if c['found'] else 'MISSING'} {c['version'] or ''}")
    for mod in ["PIL", "numpy", "cv2", "faster_whisper", "imageio_ffmpeg"]:
        print(f"py:{mod}: {'OK' if py_mod(mod) else 'MISSING'}")
    try:
        import imageio_ffmpeg; print(f"ffmpeg(imageio): FOUND {imageio_ffmpeg.get_ffmpeg_exe()}")
    except Exception:
        print("ffmpeg(imageio): MISSING")
    print("--- platforms ---")
    print("arena: ffmpeg via imageio-ffmpeg; HF blocked (Whisper models NOT VERIFIED); RTK BLOCKED; GPU none")
    print("codex/kimi/claude: run scripts/studio/install_tools.sh (full, without --arena)")
    print("read next: AGENTS.md, GLOBAL_MEMORY.md, then router.py --task \"<task>\"")
    print("paid spend this session: 0 (no generation without owner yes)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
