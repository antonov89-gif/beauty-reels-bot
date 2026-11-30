# AGENTS.md — MASTER STUDIO V6.0 (portable rules for Arena / Kimi / Codex / Claude Code / OpenCode)

> Single source of mandatory rules. Read this file FIRST in every new session.
> Language: chat with owner in Russian; production files (scripts, prompts, metadata) in English.
> King project: `map_shorts/history_channel/` on branch `claude/funny-bardeen-uj4fiv`
> (Louis XIV series). This branch (`arena/*`) holds the portable studio layer only;
> it does NOT copy the king's media binaries. Paths below are repo-relative.

## 1. Session start (lazy loading — do NOT load all skills)
1. Read this file.
2. Check `SESSION_STATE.json` + `GLOBAL_MEMORY.md` (last saved stage).
3. Run `python3 scripts/studio/bootstrap.py` — it prints the minimal context pack.
4. Check Graphify graph: `graph.json` (GRAPH-FIRST). If stale, rebuild: `python3 scripts/studio/graph.py build`.
5. Run `python3 scripts/studio/router.py --task "<task text>"` to select skills.
6. Load ONLY the selected `SKILL.md` files. Never load the whole registry.

## 2. Hard rules (from owner, inherited from CLAUDE.md on king branch)
- Ask before EVERY paid generation; name model + price + best route + alternative + risks.
  One "yes" = one call. No auto-chains, no silent retries.
- Never spend paid credits, rent GPU, or publish without explicit owner permission.
- Never print/commit secrets (API keys, tokens). `.mcp.json` uses `${VAR}` placeholders only.
- Never delete episodes, character cards, voice settings, or accumulated knowledge.
- Authenticity check is mandatory before any final/upload (see `authenticity-check` skill).
- Louis XIV: NO music (voice + room tone + foley only); signature opener/outro;
  self-praise ONCE per video in the opener; hand-held phone camera, never static.
- Anything not verified = `NOT VERIFIED`, never `PASS`. No high scores without evidence.
- Do not force-push, do not rewrite history, do not touch other projects in the repo.

## 3. Pipeline (23 gates, see `scripts/studio/pipeline.py`)
Market → References → Topic → History check → Script → Retention → Storyboard →
Characters → Voice → Timing → Visuals → Generation → Clip check → Lip-sync →
Color → Edit → Sound → Subtitles → Independent check → Self-fix → Export →
YouTube pack → Learn. Do not skip a gate; record each gate in `SESSION_STATE.json`.

## 4. Self-improvement loop (max 3 cycles per budget)
CREATE → RENDER → INSPECT → COMPARE → DIAGNOSE → IMPROVE → RETEST → LEARN.
Roles: Producer / Inspector / Critic / Improver / Learning Agent / Orchestrator.
Fix locally; keep best version + rollback. See `self-improvement` skill.

## 5. Token & cost economy
- Lazy-load skills; prefer `router.py` + `graph.json` over full-repo scans.
- Reuse cached analyses; never repeat identical paid requests.
- `token-economy` skill: budget advisor + cost-aware pipeline (estimate before spend).

## 6. Where things live
- Canonical portable skills: `.agents/skills/<name>/SKILL.md`
- Claude-compatible skills: `.claude/skills/<name>/SKILL.md` (thin adapters, no duplication)
- Agents: `.claude/agents/*.md` + `.agents/agents/*.md`
- Registries: `GLOBAL_SKILL_REGISTRY.json`, `TOOL_REGISTRY.json`, `MCP_REGISTRY.json`,
  `AGENT_REGISTRY.json`, `SKILL_ROUTER.json`, `CAPABILITY_MATRIX.json`
- Memory & locks: `GLOBAL_MEMORY.md`, `SESSION_STATE.json`, `LEARNED_RULES.md`,
  `ERROR_REGISTRY.json`, `QUALITY_HISTORY.json`, `STYLE_DNA.json`, `BRAND_LOCK.json`,
  `FACE_LOCK.json`, `VOICE_LOCK.json`, `COLOR_LOCK.json`
- Studio code: `scripts/studio/*.py` (stdlib only, no heavy installs)
- Tests: `tests/test_studio.py` (`python3 -m unittest discover -s tests -v`)

## 7. Compatibility honesty
Not every platform supports hooks/MCP/plugins identically. Check `CAPABILITY_MATRIX.json`
before assuming. If a hook is unsupported, use `bootstrap.py` + instructions instead.

## V8.2 — six tools integrated (Spec Kit · Graphify · Reverse Engineer Video · OpenMontage · Code Mode · FreeLLMAPI)

Provenance, pinned versions, licenses, dependencies and verified evidence for every component live in
**`TOOL_INTEGRATION.json`**. One command re-verifies all of them without reinstalling anything:

```bash
python3 scripts/studio/integration.py        # honest per-component report, 0 reinstalls
python3 scripts/studio/recover.py --report   # what is missing and how to restore it
python3 scripts/studio/system_check.py --brief   # joint end-to-end run on real media
```

Rules added in V8.2 (binding for every agent and session):
1. **Never reinstall** a component whose verify passes; never create a second copy of a tool or skill.
2. **Never imitate** a tool: a missing original is reported `NOT INSTALLED` with its exact install or
   fetch command (`vendor/fetch-openmontage.sh`, `pip install specify-cli==1.4.5`, …).
3. **License separation**: OpenMontage is AGPL-3.0 → its tree stays in `vendor/openmontage` (gitignored),
   LICENSE preserved, no upstream source copied into studio files, adapters invoke it by subprocess.
   Network-service deployment of AGPL code requires the owner's explicit decision.
4. **No fake PASS**: a stage or component without an explicit verdict is `UNKNOWN`; unavailable services
   are `NOT VERIFIED` with the reason (FreeLLMAPI server, Whisper weights, Kimi factory 403).
5. **Token economy is measured, not claimed**: Code Mode reports raw vs kept tokens per plan
   (`search()` ≈ 600 tokens for the whole tool API; results capped at a token budget while staying
   valid JSON with `--- TRUNCATED ---` markers).
6. **Video quality is preserved by measurement**: the Self-Improvement Engine fixes proportionally to the
   measured defect, re-checks, and rolls back if the score drops; an unfixable critical defect blocks PASS.
7. **No repeated work**: `ASSETS.json` + `ASSETS.arena.json` pin SHA-256 of studio artifacts, so drift is
   detected instead of re-derived; `memory/` scopes (global / channels / projects) hold accumulated knowledge.
8. **A functional probe, not an import**: `require('better-sqlite3')` succeeds with no compiled bindings, so
   availability is proven by doing the work (`new Database(':memory:')` + insert/select; `rtk gain`, not
   `rtk --version`; `specify --help`, `graphify --help`, a real clip through the pipeline). A module that loads
   but cannot run is `BLOCKED` with the exact cause — never "present".
9. **Upstream identity before install**: the same name can be a different project (`rtk` on crates.io/PyPI is
   Rust Type Kit / Ryanteck LTD, NOT `rtk-ai/rtk`; OpenMontage has 8+ look-alikes). Verify owner/repo, license,
   pinned commit, then install once. Official delivery routes are preferred over hand-copied files
   (`npx skills add dotslashsimran/simcraft --skill reverse-engineer-video -g -a opencode -y`).
10. **Recovery must name a route that can actually work**: an upstream binary/service/tree is restored by its
    pinned fetch script (`vendor/fetch-*.sh`), not by a repo patch; a documented shell one-liner is reported,
    never executed blindly as argv. `register-all` and `system_check.py` run LAST, after every edit.

### Controllers added with real installs (2026-11-30)

| Command | What it proves |
|---|---|
| `scripts/studio/freellmapi_ctl.py status \| doctor \| start-hint` | original FreeLLMAPI tree (MIT, pin `6a5705a`), deps, local `.env` key present but never printed, native-driver state, server health, exact blocker + recovery |
| `scripts/studio/opencode_skills.py status \| list \| ensure \| drift` | OpenCode 1.19.6 (MIT), official `skills` CLI route, installed-vs-vendor byte drift, `ensure` never re-installs |
| `vendor/fetch-rtk.sh` · `vendor/fetch-freellmapi.sh` | pinned upstream fetch, license/version printed, refuses to reinstall what already verifies |

## V9 execution preview (additive; no replacement of existing session rules)
For video tasks, after the existing session-start instructions, run the read-only task context:
`python3 updates/v9_production/session.py --studio-root . --task "<task>"`.
It reports existing memory hashes, agent paths and task-matched skill paths without rewriting them.
The local executable pipeline is `updates/v9_production/orchestrator.py` (see its `--help`).
It currently assembles supplied assets and leaves generation, true visual lip-sync and unsupported
original engines BLOCKED; a PARTIAL result is not production approval. Never call paid services or
publish without explicit per-call approval. These instructions do not prove a client loaded them.

V9.1 also provides `updates/v9_1_demo/run_demo.py`, a local Three.js/eSpeak demonstration.
It is a partial prototype, not an automatic replacement for existing project tools or memory.

## V9.3 continuation (additive)
For the experimental local science Shorts and current blockers, read
`updates/v9_3_production/SESSION_MEMORY.md` and `QUALITY_REPORT.md` after the existing
startup instructions. Preserve V9.2 and existing registries. V9.3 is PARTIAL, not
production ready; a supported client actually loading this file has not been verified.

## V9.4 continuation (additive)
For the original-tool evidence, bounded reference workflow and agent handoff, read
`updates/v9_4_integration/SESSION_MEMORY.md` and `QUALITY_REPORT.md`. The sanitized
code-only Graphify snapshot is `updates/v9_4_integration/graph.json`; inspect its
`graph_meta.json` for omissions and staleness. V9.4 is PARTIAL, not an autonomous
factory; client activation, cross-machine recovery and unavailable V8.7 are unverified.

## V9.5 continuation (additive)
For the current unified-runtime state use the `v95` entry in `SESSION_STATE.json`,
`memory/global/TASKS.json`, and `updates/v9_4_integration/SESSION_MEMORY.md`. Historical
instructions and older next actions are preserved, not automatically executed. Continue
with the existing V9.4 controller; keep model calls, tool execution and paid services
behind verified policies. Cross-client automatic startup is still NOT VERIFIED.
