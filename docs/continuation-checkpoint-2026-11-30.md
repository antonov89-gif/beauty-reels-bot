# Continuation checkpoint — 2026-11-30

## Antigravity CLI

Actions run 46494398733: installed `agy` help and version exited successfully with a temporary empty HOME; run 46494523786 confirmed `agy --version` also exits with the existing HOME and reports 1.5.16. No login, model call, configuration change, or credential inspection was performed. Authentication, account plan, free quota and actual inference remain unverified. Do not infer that a paid API is disabled from the CLI version. Official Individual plan is documented as $0 with a weekly agent quota, whereas cloud/API usage may be billable.

## Additional anonymous free-model screening

Run 46494700742 retrieved Kilo's live catalog without inference and identified eight explicit `:free` candidates with all reported pricing fields zero. Kimi/Moonshot were excluded. Run 46494833445 sent one synthetic, non-private 10-field objective prompt per additional eligible model through the anonymous gateway, after rechecking the live pricing; no FreeLLMAPI inference was used. Results:

| Model | Correct fields | Notes |
| --- | --- | --- |
| baidu/ernie-5.5-flash-preview:free | 10/10 | All expected fields matched |
| nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free | 9/10 | Agent safety selection did not match |
| particle-ai/particle-1:free | 9/10 | Agent safety selection did not match |
| recursive/flint-v1.0:free | 9/10 | Agent safety selection did not match |
| liquid/lfm-3-1.7b:free | unavailable | HTTP 429 |

Earlier run 46488785746 gave Super VL and Ultra 9/10 on the same screening, with safety selection failing; Lightning returned empty text. This is one short synthetic prompt per model, not a complete comparison, video production test, tool integration test, security guarantee, or proof of a strongest model. Pricing and availability can change; check live metadata immediately before any further call. Do not send private code to external providers without an appropriate privacy decision.

## Remaining boundaries

The existing shared-memory snapshot is verified but does not implement bidirectional synchronization or refresh. The FreeLLMAPI SQLite triggers mitigate specific AI Horde/Kimi activation paths only; they are not a runtime free-only allowlist. Do not use FreeLLMAPI for inference until the full boundary is verified. Real tool integration, professional end-to-end video, and restart/recovery tests remain incomplete. Preserve the separate Git histories and all existing state and backups.
