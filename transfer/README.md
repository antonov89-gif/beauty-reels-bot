# Transfer package — Arena V7/V8 layer → Kimi base (`youtube-content-factory`)

Arena has **no write access** to `youtube-content-factory` (HTTP 403, "Write access to repository
not granted"), so the unification is delivered as a **compatible, non-destructive transfer package**
instead of a direct push. Nothing here recreates the Kimi system; it only adds the Arena/king layer
on top of it.

## Contents
| Path | What it is |
|---|---|
| `arena-additive.patch` | 135 Arena files (scripts/studio, tests, .agents skills, registries, docs). Additive: existing factory paths are excluded, factory version wins. |
| `king-export/.claude/skills/` | The king project's **original 33 skills**, verbatim from `claude/funny-bardeen-uj4fiv`. |
| `king-export/.claude/agents/` | 6 king agents (character-card-specialist, clip-inspector, model-economist, pregen-reviewer, reference-comparator, viewer). |
| `king-export/.claude/hooks/require_preflight.py` | King's PreToolUse gate (blocks unapproved paid generations). |
| `king-export/.claude/settings.json` | King settings **reference copy** — used only to prove the merge keeps permissions/plugins/hooks. |
| `shared-merge/*.json`, `AGENTS.arena.md` | Proposals for files the factory already owns. Merged by union; conflicts keep the factory value. |
| `apply.sh` | Safe applier (branch, backup, patch with excludes, king skills copy-if-absent, registry merges, SessionStart hook, union, recovery report, tests, deletion guard). Never commits, never pushes, never force-pushes. |
| `verify.sh` | 15 post-apply checks. Anything not proven is reported FAIL. |
| `bootstrap-in-factory.sh` | Downloads this package from the public arena branch and runs `apply.sh`. |
| `make_manifest.sh` / `MANIFEST.sha256` | Integrity checksums for the package itself. |

## How to run (inside the factory repo)
```bash
cd youtube-content-factory
bash transfer/bootstrap-in-factory.sh          # fetches package + applies
# or, if you copied transfer/ yourself:
bash transfer/apply.sh unified-content-factory-v8
bash transfer/verify.sh                        # 15 checks
git status && git diff --stat                  # review
git add -A && git commit -m "UNIFIED CONTENT FACTORY V8.0: Arena+king layer merged into Kimi base"
git push origin unified-content-factory-v8     # you push; the applier never does
```

## Guarantees encoded in `apply.sh`
- Refuses to run outside a repo whose `origin` is `youtube-content-factory`.
- Creates a **working branch** and writes a tar backup to `.arena-backup/` before touching anything.
- **No deletions** (guarded at step 8), **no history rewrite**, **no force-push**, **no commits/pushes**.
- Kimi-owned files keep their content: `AGENTS.md`, `ASSETS.json` (version/index/foreign entries),
  `.mcp.json`, `.claude/settings.json` (permissions, plugins, marketplaces, PreToolUse),
  `scripts/memory_engine.py`, `scripts/context_mode_store.py`, HyperFrames, 2D/3D libs, media files.
- King skills are copied **only if absent** (33 installed, existing skipped).
- Auth is never modified: `merge_settings.py` adds one SessionStart hook and nothing else.

## Verified by simulation (Arena sandbox, 2026-11-30)
A simulated factory base (Kimi-style `memory_engine.py`, `ASSETS.json` with a foreign asset,
`.claude/settings.json`, `hyperframes` skill, king `authenticity-check` copy, `.mcp.json`, video bytes)
was built and the real `apply.sh` was run against it:
- apply rc=0, **37/37 tests OK**, deletion guard OK
- `verify.sh`: **15 PASS / 0 FAIL**
- Kimi survival: AGENTS.md unchanged · ASSETS version `kimi` + index + foreign SHA kept · permissions 7 ·
  plugins intact · PreToolUse 1 · `.mcp.json` unchanged · hyperframes/memory_engine/video bytes intact
- second run (idempotency): king skills installed=0 skipped=33, SessionStart still 1 entry, no deletions

This proves the **mechanism**, not the real factory content — the real repo is still unreadable from
Arena (403). Kimi cloud-only components (RTK, HyperFrames, FreeLLMAPI server, OpenCode, Memory Engine
internals) are reported **NOT VERIFIED / BLOCKED** until checked inside the factory.
