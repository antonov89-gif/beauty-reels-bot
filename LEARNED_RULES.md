# LEARNED_RULES — confirmed fixes (Learning Agent writes here)

- 2026-11-30: Arena sandbox has no ffmpeg/ffprobe/pytest/PIL/cv2. Studio scripts must be
  stdlib-only and degrade to NOT VERIFIED instead of failing. Tests use unittest.
- 2026-11-30: King branch has 33 skills + 6 agents + ECC plugin but NO AGENTS.md / .agents/.
  Portable layer must reference, not duplicate, king skills.
- 2026-11-30: Copying map_shorts/history_channel (~1400 files, hundreds of MB) into arena branch
  exceeds patch limits. Reference by path + GitHub links instead.
- 2026-11-30: Outbound hosts in Arena: github.com, api.github.com, registry.npmjs.org, pypi.org only.
  YouTube/Instagram/Firecrawl hosts unreachable here — record as limitation.
