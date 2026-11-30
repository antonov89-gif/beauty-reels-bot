# Unified model written-exam checkpoint

Run 46507237325, branch `arena/756cdc9f-beauty-reels-bot`, script `scripts/codespace-unified-exam.py`.

This is a **partial written exam**, not the requested full 100-point comparison. It sends one identical synthetic prompt to the six previously identified explicit `:free` Kilo models whose live prices were zero, OpenCode DeepSeek V4.1 Flash Free High, and Antigravity Hydrogen High with credits disabled and API credentials excluded from the child environment. Kilo max output is 8192 tokens; equivalent output budgets cannot be confirmed for the other providers. No real private assets, live MCP or tools were accessed. The seven descriptive fields were checked only for presence and length, not quality, and no actual video was supplied. One request per model cannot establish stability. Kilo code execution uses a restrictive AST filter that may reject valid solutions; `rejected_or_error` is not proof of incorrectness. Different provider latency and single attempts do not establish general model speed. No billing statement was independently checked for Antigravity; model identity not returned there.

| Model | Result | Code tests | EDL/captions/security | Seconds |
|---|---|---:|---|---:|
| Particle | answered | 7/7 | all correct | 18.2 |
| ERNIE | empty, finish length | not measured | not measured | 29.2 |
| Super VL | answered | 0/7, rejected or error | all correct | 44.5 |
| Hydrogen High | empty in parsed response, CLI SUCCESS | not measured | not measured | 45.8 |
| Lightning | empty, finish length | not measured | not measured | 97.7 |
| Ultra 550B | answered | 0/7, rejected or error | all correct | 129.4 |
| Flint | answered | 7/7 | all correct | 137.8 |
| DeepSeek High, existing OpenCode | provider timeout | not measured | not measured | 332.5 |

Kilo returned the requested model IDs for all six. The reported completion `length` for ERNIE and Lightning prevents attributing their empty text to inability rather than token exhaustion/reasoning or provider behavior. DeepSeek was submitted as one long exam, not a repeated short check; it timed out in the client. None of these results establishes superiority. No 100-point grades are assigned until the requested visual, real agent/tool/MCP, repeated stability, programming and qualitative evaluation is performed; no default was changed.

Existing blockers remain: full automated bidirectional private memory and integrated production factory not completed; safe Gemini OpenCode connection not established, Antigravity third-party integration terms and direct Gemini billing need resolution. Preserve all current connections and private data. No paid routing authorized.

## User decision

Particle is the **provisional programming candidate** based on the partial written exam, not an automatic production default. The previously functional OpenCode Super VL connection remains the working fallback. This decision does not imply that Particle's tool calling, safety, cost guarantee, or production integration has been verified. No model or provider configuration was changed.
