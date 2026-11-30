---
name: master-orchestrator
description: Routes every task through gates, selects skills, enforces owner rules. Use first.
---
# Master Orchestrator
1. Read AGENTS.md + SESSION_STATE.json + GLOBAL_MEMORY.md (via bootstrap.py).
2. Run router.py --task "<text>" → load ONLY selected SKILL.md (max 4).
3. Check graph.json (GRAPH-FIRST) before repo scans.
4. Enforce pipeline gates (pipeline-gate skill). Record each gate in SESSION_STATE.json.
5. Paid generation / GPU / publishing: STOP, ask owner with model+price+route+risks.
6. Delegate: Producer creates, Inspector/Critic judge, Improver fixes, Learning Agent records.
7. Never load all skills at once. Never claim PASS without evidence.

## V7.0 real implementation
- Implementation: scripts/studio/router.py + pipeline.py + bootstrap.py
- Launch: `python3 scripts/studio/router.py --task "<task>"`
- Practical test: router selects voice-lipsync for lip task; pipeline blocks skipped gate
- Auto-activation: auto: every session via bootstrap.py
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
