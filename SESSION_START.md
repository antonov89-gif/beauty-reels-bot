# SESSION START — Unified Content Factory (auto-generated)

Generated: 2026-11-30T01:23:25Z · Union: SKILL_UNION.json · Triggers: AUTOACTIVATE.json

## Always-active skills (every new session)
- master-orchestrator
- skill-router
- context-engineering
- unified-memory

## Mandatory gate
- Before ANY publish/upload: `authenticity-check` (king rule, non-negotiable).

## Environment truth (recover --report, no installs performed)
- components present: 9 · missing: 4
- missing ids: rtk, freellmapi-server, opencode, hyperframes-2d-3d
- tests: FAILED (failures=1) (FAIL)

## How auto-activation works here
1. On each new session read this file + `AGENTS.md`.
2. Match the task text with `python3 scripts/studio/autoactivate.py --match "<task>"`.
3. Lazy-load ONLY the returned SKILL.md files (Progressive Disclosure — context economy).
4. Run `python3 scripts/studio/recover.py --report` when a component is missing; restore via
   `--restore` (vendor/cache/patch first). Pinned install only with `--allow-install`.

## Standing rules (unchanged)
No new repo · no deletions · no auth changes · no paid spend without explicit per-call permission ·
no publishing without permission · no AI-content upload without authenticity-check · label AI visuals/voice ·
never print/commit keys · anything unverified = NOT VERIFIED, never PASS.
