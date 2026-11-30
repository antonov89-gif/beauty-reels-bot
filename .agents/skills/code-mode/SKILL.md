---
name: code-mode
description: Sandboxed batch tool executor — filters large outputs, measures context savings.
---
# Code Mode
- Implementation: `scripts/studio/code_mode.py` (allowlist, timeouts, output caps, secret scrub).
- Launch: `python3 scripts/studio/code_mode.py --plan plan.json`.
- Practical test: ls capped 232→200 chars (13.8% saved); `rm` BLOCKED by allowlist.
- Auto-activation: when batching tool calls or filtering large outputs.
- Status: INSTALLED AND TESTED (real executor, not a text skill).
## V7.0 real implementation
- Implementation: scripts/studio/code_mode.py
- Launch: `python3 scripts/studio/code_mode.py --plan plan.json`
- Practical test: allowlist + savings measured
- Auto-activation: batched tool calls
- Status: see TOOL_STATUS.json
