---
name: authenticity-check
description: Mandatory pre-final authenticity audit. Adapter to king-branch skill.
---
# Authenticity Check (adapter)
- Canonical skill lives on king branch: `.claude/skills/authenticity-check/SKILL.md`.
- This adapter exists so portable agents (Arena/Kimi/Codex) find the rule without copying it.
- Rule: run audit on final file, write `authenticity_audit_<date>.md`, then deliver.
  Re-render re-runs affected checks. Unverified = NOT VERIFIED, never PASS.
- See AGENTS.md §2. Full checklist: king-branch skill + CLAUDE.md.

## V7.0 real implementation
- Implementation: king-branch .claude/skills/authenticity-check (referenced, preserved)
- Launch: `n/a (king branch)`
- Practical test: NOT VERIFIED in Arena (needs king tree)
- Auto-activation: auto: before final
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
