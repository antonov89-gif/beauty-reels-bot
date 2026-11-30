---
name: pipeline-gate
description: 23-step production pipeline with hard gates. SDD-style (Spec Kit adapted, MIT).
---
# Pipeline Gate (23 steps)
1 Market → 2 References → 3 Topic → 4 History → 5 Script → 6 Retention → 7 Storyboard →
8 Characters → 9 Voice → 10 Timing → 11 Visuals → 12 Generation → 13 Clip check →
14 Lip-sync → 15 Color → 16 Edit → 17 Sound → 18 Subtitles → 19 Independent check →
20 Self-fix → 21 Export → 22 YouTube pack → 23 Learn.
- Check: `python3 scripts/studio/pipeline.py --state SESSION_STATE.json`
- Never advance past a failed gate. Record each gate in SESSION_STATE.json.
- Spec Kit CLI NOT installed; SDD gates adapted here (MIT).

## V7.0 real implementation
- Implementation: scripts/studio/pipeline.py (23 gates)
- Launch: `python3 scripts/studio/pipeline.py --state SESSION_STATE.json`
- Practical test: fresh state ok, skipped gate detected
- Auto-activation: auto: every stage
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
