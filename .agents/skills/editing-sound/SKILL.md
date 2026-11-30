---
name: editing-sound
description: FFmpeg/Remotion/HyperFrames/OpenCV/PySceneDetect editing + sound design.
---
# Editing & Sound
- Stack (documented): FFmpeg, FFprobe, Remotion, HyperFrames, OpenCV, PySceneDetect,
  Video Editing, Sound Designer, Foley, Audio Mixing, Dynamic Subtitles, Cinematic
  Editing, Retention Pass.
- Louis XIV: live selfie-vlog, palace room tone + clothes/dishes/foley. NO music.
- FFmpeg NOT available in Arena — scripts degrade to SRT/JSON checks (NOT VERIFIED).
- One final encode at export; never re-encode repeatedly.

## V7.0 real implementation
- Implementation: scripts/studio/media.py + ffmpeg 7.0.2 (imageio-ffmpeg 0.6.0)
- Launch: `python3 scripts/studio/media.py`
- Practical test: probe gray.mp4 → 4.0s, video+audio true
- Auto-activation: auto: pipeline gates 16-17
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
