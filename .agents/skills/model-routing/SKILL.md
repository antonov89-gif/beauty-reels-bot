---
name: model-routing
description: FreeLLMAPI model router — complexity-based selection, fallback, token/cost logging.
---
# Model Routing (FreeLLMAPI)
- Implementation: `scripts/studio/model_router.py` (OpenAI-compatible /v1, 127.0.0.1:3001).
- Launch: `python3 scripts/studio/model_router.py health|route|call --task "..."`.
- Practical test: health → NOT VERIFIED in Arena (server refused, honest); route classifies simple/medium/complex.
- Auto-activation: before any LLM call; free models for simple tasks if quality holds.
- Status: CONFIGURED ONLY in Arena (server not running); INSTALLED AND TESTED on factory host.
- Rules: fallback on rate-limit, max retries (loop guard), log tokens/cost to model_usage.jsonl,
  never send secrets/confidential data to unknown providers.
## V7.0 real implementation
- Implementation: scripts/studio/model_router.py + FreeLLMAPI (tashfeenahmed/freellmapi, MIT)
- Launch: `python3 scripts/studio/model_router.py health`
- Practical test: health NOT VERIFIED (connection refused) in Arena
- Auto-activation: before LLM calls
- Status: see TOOL_STATUS.json
