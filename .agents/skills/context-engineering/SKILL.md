---
name: context-engineering
description: Context windows, compaction, lazy loading. Adapted from MIT Agent-Skills-for-Context-Engineering.
---
# Context Engineering
- Lazy-load skills; prefer graph.json + router over full scans.
- Strategic compact: summarize completed stages into GLOBAL_MEMORY.md, drop raw logs.
- Token budget: see token-economy skill. Estimate before long tasks.
- Context-mode (mksglu) documented but NOT installed (license NOASSERTION).

## V7.0 real implementation
- Implementation: scripts/studio/router.py (lazy) + context-mode CLI 2.2.4
- Launch: `context-mode doctor`
- Practical test: doctor runs (no agents in sandbox = honest empty)
- Auto-activation: auto: session start
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
