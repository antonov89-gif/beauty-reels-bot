---
name: self-improvement
description: CREATE→RENDER→INSPECT→COMPARE→DIAGNOSE→IMPROVE→RETEST→LEARN loop (max 3 cycles).
---
# Self-Improvement Engine
- Loop: CREATE → RENDER → INSPECT → COMPARE → DIAGNOSE → IMPROVE → RETEST → LEARN.
- Roles: Producer, Inspector, Critic, Improver, Learning Agent, Orchestrator.
- Auto-detect: lip desync, face drift, hand deform, instability, anim errors, foot slide,
  lighting/color errors, unnatural camera, weak edit/pauses/hook, subtitle/tech defects.
- Fix locally, keep best + rollback, max 3 cycles per budget. No high scores without proof.
- Run: `python3 scripts/studio/self_improve.py --report <json>` (scaffold + checks).

## V7.0 real implementation
- Implementation: scripts/studio/self_improve.py (real engine)
- Launch: `python3 scripts/studio/self_improve.py <video> <srt>`
- Practical test: gray PASS, overexposed FAIL (critical blocks PASS)
- Auto-activation: auto: pipeline gate 20
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
