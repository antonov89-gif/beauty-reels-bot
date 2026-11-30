---
name: token-economy
description: Token budget advisor + cost-aware LLM pipeline. RTK documented, not installed.
---
# Token Economy
- Budget advisor: router.py --budget <n> warns if selected skills exceed budget.
- Cost-aware pipeline: estimate tokens + paid calls BEFORE running; cache analyses;
  never repeat identical paid requests.
- RTK (rtk-ai/rtk, Apache-2.0) reduces dev-command tokens 60-90% but is a Rust binary —
  documented, NOT installed in Arena. Use router + graph + lazy loading instead.
- Report spend in QUALITY_HISTORY.json. Paid spend needs owner yes.

## V7.0 real implementation
- Implementation: scripts/studio/router.py --budget + RTK (BLOCKED in Arena)
- Launch: `python3 scripts/studio/router.py --task x --budget 1000`
- Practical test: budget flag accepted; RTK missing reported, not faked
- Auto-activation: auto: before long tasks
- Status: see TOOL_STATUS.json (honest: INSTALLED AND TESTED / CONFIGURED ONLY / BLOCKED / NOT INSTALLED)
