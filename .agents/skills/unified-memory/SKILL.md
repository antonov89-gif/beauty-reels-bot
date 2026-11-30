---
name: unified-memory
description: Unified memory — Graphify graph + Memory Engine state + ASSETS SHA-256 reuse.
---
# Unified Memory
- Implementation: `scripts/studio/memory_unified.py` + `graph.py` + `memory/` (global/channels/projects).
- Launch: `python3 scripts/studio/memory_unified.py init|add-asset|verify-assets`.
- Practical test: AGENTS.md asset SHA-256 added + verified PASS.
- Auto-activation: session start (bootstrap) + after significant changes.
- Roles: Graphify = links graph; Memory Engine = state/decisions/tasks/lessons/recovery;
  ASSETS.json = reuse + SHA-256 verification. No competing memory systems.
- Kimi factory files inaccessible from Arena (403) — same interface, mechanical merge later.
## V7.0 real implementation
- Implementation: scripts/studio/memory_unified.py + memory/ + ASSETS.json
- Launch: `python3 scripts/studio/memory_unified.py init`
- Practical test: SHA-256 add/verify PASS
- Auto-activation: session start
- Status: see TOOL_STATUS.json
