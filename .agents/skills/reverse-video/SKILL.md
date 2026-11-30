---
name: reverse-video
description: Reverse Engineer Video (Simcraft) — frame-by-frame breakdown into shots/camera/pacing.
---
# Reverse Engineer Video
- Implementation: vendored Simcraft (MIT) in `vendor/simcraft/` + `scripts/studio/reverse_video.py`.
- Launch: `python3 scripts/studio/reverse_video.py <video> -o out/` (needs FFMPEG env, set by wrapper).
- Practical test: gray.mp4 → breakdown.json (1 shot, pacing) PASS; sheets skipped honestly (no drawtext).
- Auto-activation: on "break down / reverse engineer / remake this video".
- Integrates with: Video DNA, YouTube Cinematic DNA, Channel Style DNA, Reference Comparator,
  HyperFrames, Three.js, Blender, Remotion, OpenCV, PySceneDetect, FFmpeg.
- Never invent analysis for unavailable video. Original remake from principles, not a copy.
## V7.0 real implementation
- Implementation: vendor/simcraft (MIT) + scripts/studio/reverse_video.py
- Launch: `python3 scripts/studio/reverse_video.py <video> -o out/`
- Practical test: breakdown.json PASS on synthetic video
- Auto-activation: reverse-engineer requests
- Status: see TOOL_STATUS.json
