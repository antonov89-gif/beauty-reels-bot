---
name: color-grading
description: Color grading, COLOR_LOCK, waveform/vectorscope/RGB parade, shot matching.
---
# Color Grading
- Lock: COLOR_LOCK.json (candlelight, natural skin, no orange/yellow cast).
- Skills: Color Grading, Colorist, Color Management, Cinematic Lighting, Exposure/Skin
  Tone Correction, Shot Matching, Compositing, Visual Continuity.
- Check: `python3 scripts/studio/color_check.py <image.ppm>` (stdlib PPM stats).
  JPEG scopes NOT VERIFIED in Arena (needs Pillow/ffmpeg host).
- Match adjacent scenes; report numbers, never eyeball-only PASS.

## V7.0 real implementation
- Implementation: scripts/studio/color_check.py + Pillow 11.3.0 + numpy 2.2.6
- Launch: `python3 scripts/studio/color_check.py <frames>`
- Practical test: gray PASS, white FAIL (100% highlights), testsrc FAIL (11%)
- Auto-activation: auto: pipeline gate 15
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
