---
name: skill-router
description: Maps task text to 1-4 skills via SKILL_ROUTER.json. Lazy loading only.
---
# Skill Router
- Command: `python3 scripts/studio/router.py --task "<task>"`
- Rules in SKILL_ROUTER.json (keyword → skills). Default: master-orchestrator + pipeline-gate.
- Load only returned SKILL.md files. If no route matches, use default + graphify-memory.
- Never load the whole registry. Log selected skills in SESSION_STATE.json.
