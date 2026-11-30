---
name: tool-integration
description: Tool provenance, integration check and recovery without reinstall — versions, licenses, deps, no duplicates.
---
# Tool Integration & Recovery

Keeps the six requested tools (Spec Kit, Graphify, Reverse Engineer Video, OpenMontage, Code Mode,
FreeLLMAPI) and the pre-existing Kimi components (RTK, Context Mode, Memory Engine, HyperFrames,
Self-Improvement Engine, Kimi skills) in ONE verified registry — with provenance, and without ever
reinstalling something that already works.

## Implementation
- `TOOL_INTEGRATION.json` — upstream URL, pinned version/commit, license, deps, verified evidence,
  install command, integration notes for every component
- `scripts/studio/integration.py` — real verification pass, dedupe report, no-reinstall policy
- `COMPONENT_MANIFEST.json` + `scripts/studio/recover.py` — recovery order: repo files → vendor copy →
  local cache → transfer patch → upstream fetch script → pinned install (only with `--allow-install`)
- `INTEGRATION_REPORT.json`, `RECOVERY_REPORT.json` — generated evidence

## Launch
```bash
python3 scripts/studio/integration.py            # one-line-per-component honest report
python3 scripts/studio/integration.py --only openmontage,graphify
python3 scripts/studio/recover.py --report       # what is missing, and why
python3 scripts/studio/recover.py --restore      # restore without network installs
```

## Practical test (this environment)
- integration: 8/12 present, **0 reinstalls performed**; FreeLLMAPI server → INSTALL REQUIRED
  (service not running here); RTK / Memory Engine / HyperFrames / Kimi skills → NOT VERIFIED
  (factory repo 403) with the exact restore command for the factory host
- duplicates: 11 domains report merged duplicates → one implementation per function
- recovery: auth/MCP component → SKIPPED even with `--allow-install`; Kimi-owned components are
  never reinstalled (BLOCKED + manual command instead)

## Rules
- Never declare a component working without a real verify run; anything unproven = NOT VERIFIED.
- Never reinstall over a working component; never create a second copy of a skill or tool.
- Never print, log or commit keys; credentials are refused by Code Mode's plan guard.
- AGPL/GPL upstreams stay in their own tree (see video-production-system).

## V7.0 real implementation
- Implementation: TOOL_INTEGRATION.json + scripts/studio/integration.py + recover.py
- Launch: `python3 scripts/studio/integration.py`
- Practical test: 8/12 present, 0 reinstalls, honest NOT VERIFIED for factory-only components
- Auto-activation: missing/not installed/dependency/recover triggers
- Status: see TOOL_STATUS.json
