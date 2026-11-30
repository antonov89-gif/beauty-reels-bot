---
name: skill-router
description: Maps task text to 1-4 skills via SKILL_ROUTER.json. Lazy loading only.
---
# Skill Router
- Command: `python3 scripts/studio/router.py --task "<task>"`
- Rules in SKILL_ROUTER.json (keyword → skills). Default: master-orchestrator + pipeline-gate.
- Load only returned SKILL.md files. If no route matches, use default + graphify-memory.
- Never load the whole registry. Log selected skills in SESSION_STATE.json.

## V7.0 real implementation
- Implementation: scripts/studio/router.py + SKILL_ROUTER.json
- Launch: `python3 scripts/studio/router.py --task "color grading" --json`
- Practical test: returns color-grading; unknown task → default
- Auto-activation: auto: on every task
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
