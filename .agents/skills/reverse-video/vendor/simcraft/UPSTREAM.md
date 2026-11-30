# Vendored upstream: Simcraft `reverse-engineer-video`

| Field | Value |
|---|---|
| Upstream | https://github.com/dotslashsimran/simcraft |
| Path in upstream | `skills/video/reverse-engineer-video/` |
| License | **MIT** (`LICENSE`, "Copyright (c) 2026 Simran Sachdeva") — copy kept next to the code |
| Upstream HEAD at vendor time | `58224d1318` (2026-11-09) |
| Vendored files | `SKILL.md`, `reference.md`, `setup.sh`, `scripts/{analyze,audio,common,compare,cuts,motion,ocr,sheets}.py` |
| Runtime deps | `python3` + `numpy`; optional OpenCV (better motion), Whisper (transcript), `tesseract` (OCR), FFmpeg |
| Drift vs upstream | 7/8 scripts byte-identical (verified by git blob SHA); `analyze.py` carries one local adaptation |

## Local adaptation (ARENA_PATCH.diff)
The static FFmpeg shipped by `imageio-ffmpeg` has **no `drawtext` filter**, so upstream's
contact-sheet/detail-sheet/timeline rendering aborts the whole analysis. The patch wraps picture
generation in try/except: pictures are skipped with an honest log line, while `breakdown.json` and
`breakdown.md` (the actual measurements) are always written.

Re-apply after refreshing the vendor tree:
```bash
cd .agents/skills/reverse-video/vendor/simcraft
gh api "repos/dotslashsimran/simcraft/contents/skills/video/reverse-engineer-video/scripts/analyze.py" \
  -H "Accept: application/vnd.github.raw" > scripts/analyze.py
patch -p0 scripts/analyze.py < ARENA_PATCH.diff   # or apply by hand: 6 lines, see diff
```

## Refresh / recovery
`python3 scripts/studio/recover.py --report` reports this component as `simcraft-reverse-video`
(vendor cache = this directory, recoverable without reinstall). Never re-download over a working copy.
