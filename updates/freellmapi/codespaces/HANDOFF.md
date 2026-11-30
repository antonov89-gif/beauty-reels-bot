> Current blank-template caveat and read-only preflight: see `BLANK_TEMPLATE_HANDOFF.md`. No live inference confirmed.

> Updated: the Gemini secret is read only inside Codespaces, not through Actions. See `CODESPACES_CONTINUATION.md` for current scope and limitations.

# Gemini + FreeLLMAPI — Codespaces preparation (blocked, not deployed)

V9.7 remains frozen. This package is only the **first direct-Gemini probe**, not a deployment or a working FreeLLMAPI/OpenCode integration. No Codespace was created, started or modified. No provider request was executed here; Arena's egress restrictions remain in force.

## Official model identities and API boundaries

As of 2026-11-30, Google's official documentation identifies:

| Service | ID / endpoint | Scope |
| --- | --- | --- |
| Gemini 4 Hydrogen | `gemini-4-hydrogen` | Text generation, function calling and structured outputs supported; standard Free tier input/output free according to Google. [Model and pricing](https://ai.google.dev/gemini-api/docs/models/gemini-4-hydrogen). |
| Gemini 3.8 Flash | `gemini-3.8-flash` | Text generation, function calling and structured outputs supported; standard Free tier input/output free according to Google. [Model and pricing](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash). |
| Gemini Decision 1 | `gemini-decision-1` | Separate [Decisions API](https://ai.google.dev/gemini-api/docs/models/gemini-decision-1): typed yes/no, choice and score probabilities, no text generation or function calling. Not an OpenCode chat fallback. |
| Antigravity | agent `antigravity-preview-09-2026` | [Managed agent](https://ai.google.dev/gemini-api/docs/antigravity-agent) through Interactions API with a Google-hosted execution environment and tools, not an ordinary chat model. `tools: []` does not disable default tools. No call made. |

Google's [rate-limit documentation](https://ai.google.dev/gemini-api/docs/rate-limits) confirms project-wide limits and midnight Pacific reset; project-specific Hydrogen/Flash quotas were supplied by the user and not independently inspected. It lists Decision Free tier as 200 RPM, 50,000 TPM, 10,000 RPD. Google states free-tier content can be used to improve products; don't send private code or secrets without reviewing current terms. Free-tier Search/Maps grounding is unavailable for the two chat models; no grounding, paid features or managed agents are invoked by this probe.

Original FreeLLMAPI source at commit `6a5705a844b689d7138c5ca7891d7233de1fdce6` has a Google `generateContent` adapter with function-call and JSON mapping, plus a separate Google Decisions adapter. That is source-level compatibility, **not** proof the two models are in its active catalog or work in this user's project. Upstream Google adapter/schema/parameter tests 61/61 and Decisions-related tests 26/26 passed using mocked responses in a network-isolated namespace; they do not verify inference or these IDs end-to-end.

## Opt-in direct probe from the existing Codespace

`.github/workflows/freellmapi-gemini-probe.yml` is a manually dispatched GitHub Actions workflow. It **only** makes one direct, fixed-prompt request to the selected Hydrogen or Flash ID; it does not install or start FreeLLMAPI or OpenCode, configure failover, or open any ports. It checks that the named Codespace is already `Available`, and never explicitly creates or starts one. A CLI SSH operation's behavior and the full workflow are **untested against the user's Codespace**. The existing Codespace name in the older OpenCode workflow is used only as a default and was not independently confirmed. In this Arena session `gh codespace list` returned an empty list and the Codespaces secrets metadata query returned 403; existing Codespace and secret access were not verified.

Before dispatching, ChatGPT must review this workflow and get it into the repository's default branch via the user's normal reviewed process: GitHub only exposes a `workflow_dispatch` workflow when the workflow file exists on the default branch. This agent did not open a PR or change main. The iPhone user can then open the workflow in GitHub Actions, choose the existing Codespace and model and select Run workflow. It requires the existing `CODESPACES_PAT` **Actions secret** (as used by the existing workflow) and `GEMINI_API_KEY` **Codespaces secret** available to the remote process. Codespaces secrets and Actions secrets are different scopes; the Gemini key is not sent through Actions. No one should paste a secret into chat, logs, a command, or Git. This agent neither created nor checked the values of secrets. `CODESPACES_PAT` must have the minimum permissions required for the existing Codespace. The probe reads the existing Codespaces environment secret; it is not sent through Actions, written to a file or included in command arguments. Whether this existing Codespace exposes its secret to the non-interactive SSH environment has not been tested; the probe fails closed if it does not. A compromised Codespace can read it; trust and access controls remain essential.

The workflow refuses to proceed unless its confirmation is selected. That is a user assertion, **not programmatic billing verification**. Use it only after verifying the key belongs to the intended project, the project has no linked paid billing, and existing Codespace **and GitHub Actions** usage are within free allowances. The workflow cannot establish those facts and cannot guarantee zero infrastructure cost; don't run if uncertain. Check current rates and account/organization policies first. No automatic billing configuration is performed.

The probe persists reservations in `~/.local/share/freellmapi-gemini-probe/quota.sqlite3` with restricted permissions and counts attempts (including errors), limiting each model locally to 5 per rolling minute and 20 per Pacific day. It does not count calls made by other applications, Codespaces, users, machines or before it was installed; it does not implement TPM metering, shared-project coordination, a general model gateway, failover, or provider-side billing controls. A reset/deletion/rebuild of the local DB loses the count. It cannot safely enforce the user's full project quota. If accounting is uncertain, **stop**, do not reset the counter to bypass limits. No automatic second request or model switching is configured. The real provider may enforce a lower limit or reject a request; 429 or any other error stops. On success the workflow prints only a boolean check, not the key or model output.

## Tests and next required implementation

Local Python tests 4/4 passed, using **fake transport only** to test allowlist, local quota reservation, failed-attempt accounting and redirect denial. Workflow YAML parsed locally. No real Gemini test, iPhone workflow run, Codespace SSH/secret test, deployment or restart test was performed.

Once a direct probe is actually successful in a permitted environment, an agent must still: (1) build an isolated original FreeLLMAPI installation with persistent encrypted state, backup and no takeover of existing config; (2) implement and test a fail-closed gateway and account-level budget control blocking every non-allowed model/provider/endpoint, paid routes, automatic catalog escapes and Kimi, with restart-safe shared quota coordination; (3) test the direct models then the FreeLLMAPI route including function-call round trips, JSON and coding; (4) integrate OpenCode without exposing upstream keys to agent tools or overwriting existing config, and test a real bounded tool-using agent cycle; (5) test fallback only between independently verified free, tool-capable models; and (6) validate persistence, private access, cost and recovery. None of this is claimed complete.

## Transfer and checksums

Added files relative to `8a32a1afac66df0c30531b6b61933d10e913dc2b`:

- `.github/workflows/freellmapi-gemini-probe.yml`
- `updates/freellmapi/codespaces/direct_probe.py`
- `updates/freellmapi/codespaces/test_direct_probe.py`
- `updates/freellmapi/codespaces/HANDOFF.md`
- `updates/freellmapi/codespaces/SHA256SUMS` (hashes the other four)

Review before adding to the destination. Preserve existing workflows, OpenCode configuration, credentials, content factory and memory; do not blindly copy over existing files. Tests and hashes can be rechecked by the agent, not by requiring the iPhone user to use a terminal.
