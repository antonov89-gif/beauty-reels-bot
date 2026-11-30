# GLOBAL_MEMORY — Unified Memory (MASTER STUDIO V6.0)

Updated: 2026-11-30. This file is the cross-session memory. Update after every significant change.
Secrets, API keys, large renders and temp files are NEVER stored here.

## Project identity
- Repo: antonov89-gif/beauty-reels-bot. King branch: `claude/funny-bardeen-uj4fiv`.
- Project: `map_shorts/history_channel/` — Louis XIV cinematic series for US audience.
- Studio layer branch: `arena/756cdc9f-beauty-reels-bot` (this branch, portable skills only).

## What already existed (king branch, audited 2026-11-30)
- `.claude/skills/` — 33 skills (authenticity-check, youtube-cinematic-dna, video-dna-analyzer,
  channel-style-dna, context-engineering, idea-refine, planning-and-task-breakdown, etc.)
- `.claude/agents/` — 6 agents (character-card-specialist, clip-inspector, model-economist,
  pregen-reviewer, reference-comparator, viewer)
- `.claude/plugins/ecc/` — Everything Claude Code plugin (large, ~1200 files under .claude/)
- `.claude/hooks/require_preflight.py`, `.mcp.json` (playwright, context7, firecrawl), `CLAUDE.md`
- `map_shorts/history_channel/` — louis_card (52 files), louis_ep1 (441), louis_ep2 (645),
  voice (91), louis_series_bible.md, quality_standard.md, tools/ (5 py), REFERENCE_RULES.md
- Missing on king branch: `AGENTS.md`, `.agents/` — added by MASTER STUDIO V6.0 on this branch.

## What MASTER STUDIO V6.0 added (this branch)
- `AGENTS.md` + 6 registries + 14 locks/memory files (see SESSION_STATE.json)
- `.agents/skills/` — 16 canonical portable skills (lazy-loaded)
- `.claude/skills/` — thin adapters for new studio skills (no duplication)
- `.claude/agents/` — 6 new loop agents (orchestrator/producer/inspector/critic/improver/learning-agent)
- `scripts/studio/*.py` — stdlib-only router, graph, memory, pipeline, self-improve, lipsync/color checks
- `tests/test_studio.py` — unittest suite (no pytest needed)
- `docs/` — audit, setup, capability limits, backup manifest, final report

## Locked decisions (owner)
- Louis XIV voice: ElevenLabs "The Young Heir" + French accent (voice_lock v3). See VOICE_LOCK.json.
- Face: face_master_v3. See FACE_LOCK.json. No music. Hand-held phone camera. See STYLE_DNA.json.
- Color: COLOR_LOCK.json (candlelight, no orange/yellow cast). See color-grading skill.
- Ask before every paid generation; one yes = one call. Never publish without permission.

## Graph
- `graph.json` built by `scripts/studio/graph.py` (GRAPH-FIRST). Rebuild after significant changes.
- Graph excludes: secrets, keys, tokens, passwords, large renders, temp files.

## Next steps (from SESSION_STATE.json)
- Merge studio layer into king branch (owner decision), then rebuild graph on merged tree.
- Install ffmpeg + pytest + Pillow on a host with GPU for full media checks (NOT in Arena).
- Run one short test scene end-to-end through pipeline gates (needs owner yes for generation).

## V9.5 continuation (2026-11-30)
V9.4 controller now runs an accepted agent script through existing Kokoro and Whisper with hash-checked resumable stages; no arbitrary scene-to-film integration. Current state is in the additive `v95` field of `SESSION_STATE.json`, open tasks in `memory/global/TASKS.json`, and detailed evidence in `updates/v9_4_integration/QUALITY_REPORT.md` and `SESSION_MEMORY.md`. Earlier notes are historical; do not ask the owner to run terminal commands. The real V8.7 checkout remains inaccessible, so its compatibility is NOT VERIFIED. No paid model calls or GPU used.
