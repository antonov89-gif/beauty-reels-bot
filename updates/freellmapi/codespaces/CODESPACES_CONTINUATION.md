# FreeLLMAPI Codespaces continuation — PARTIAL, not deployed

V9.7 remains frozen. The requested full package is **not complete**. No Codespace was created or started, no API request to Google was made, no payment or GPU used, and existing OpenCode/config/memory were not changed. `gh codespace list` previously returned `[]` and secret metadata returned 403; access to the user's existing Codespace remains unverified.

## Secret flow change

The optional manual diagnostic workflow no longer reads or transfers `GEMINI_API_KEY` through GitHub Actions. It sends only the non-secret probe script to an already running Codespace; the probe reads the Codespaces environment secret locally via `--codespaces-secret`. Whether Codespaces injects this secret into this specific non-interactive `gh codespace ssh` process has not been tested; absence produces BLOCKED, with no request. The previous workflow's use of an Actions Gemini secret is superseded. GitHub Actions remains optional for this one-off diagnostic, not the intended serving path. `CODESPACES_PAT` remains a separate pre-existing Actions secret for the existing Codespace controller; no token is requested in chat.

The direct probe permits only `gemini-4-hydrogen` and `gemini-3.8-flash`, sends a single short request to the official HTTPS endpoint, rejects redirects and has no retries. Its SQLite reservations persist in the Codespace home directory across normal restarts where that directory is preserved. **They count only requests made by this probe**, not other users, apps, machines or API keys in the same project; deleting/rebuilding the DB loses history. It does not enforce the shared project's quota or TPM. The provided project limits and no-billing status are user statements, not checked from Google. Confirmation is an assertion, not a billing lock. Do not run when billing or Codespaces/Actions allowances are uncertain. Data sent on Google Free tier may be used to improve Google products.

## Original FreeLLMAPI policy prototype

`policy.mts` uses the original project's `applyDeclarativeConfig` with two exact Google IDs, supplied RPM/RPD/TPM settings, a single Google credential, disabled other models/providers, and SQLite triggers that reject enabling other model/provider keys. `guardedApp` accepts only authenticated `/v1/models` and `/v1/chat/completions` requests pinned to one of the two models; `auto`, fusion, paid IDs, other endpoints and provider-native tools are rejected. It is an **experimental library, not an installer, not started in the Codespace and not production ready**. There is no automatic model fallback. It never touches OpenCode configuration.

Important security boundaries: use ONLY a new dedicated database; the prototype changes model and key state and is unsafe for an existing FreeLLMAPI database. Trigger protection and a loopback HTTP wrapper are not isolation against arbitrary same-user processes, a client bypassing the wrapper, privileged DB changes, or a compromised agent reading Codespaces environment secrets. The wrapper has not been assessed against all FreeLLMAPI API surfaces, streaming, tool formats or adversarial inputs. The original Google API key itself may permit other endpoints outside this wrapper. No client or server is wired to it. Consequently it is **not a demonstrated blanket paid-route ban**; no inference or persistent serving should be enabled until a separately audited isolation, strict provider-level budget policy and a no-billing project are confirmed.

## Real tests

Against the original checkout `6a5705a844b689d7138c5ca7891d7233de1fdce6`, the isolated `policy_test.mts` creates an in-memory database with a disposable test-only non-provider value, applies the original config API twice, then exercises the guarded original Express app over local HTTP. Actual observations in `policy-test-result.json`: exactly two enabled Google models and one enabled Google key; unauthorized 401; model list 200; `auto`, Argon, embeddings and Google-native Search each 403. An allowed Hydrogen request reached exactly the original Google adapter but failed with HTTP 502 inside the offline network namespace; **no real model reply was received**. SQLite triggers rejected attempts to enable a non-Google route, rename the allowed model to Argon, or remove the credential label. This is an offline security regression test, not actual billing control or tool-calling success.

Direct-probe unit tests: 5/5 passed, with fake transport explicitly used only in unit testing; workflow YAML parsed. No real Gemini direct, JSON, programming, tool-calling, OpenCode agent loop, live fallback, Codespaces restart, cross-process quota or billing tests have passed. Original upstream mocked tests are recorded in `HANDOFF.md`.

## Antigravity, separately

Google documents `antigravity-preview-09-2026` as a managed Interactions API agent with a remote sandbox, file and code tools, Search and URL context; an empty `tools` array leaves defaults enabled. It is not a chat-completions model. The original FreeLLMAPI source examined here has no verified bridge for this managed-agent workflow. No Antigravity route is registered or called, nor is its quota treated as chat capacity. Source: https://ai.google.dev/gemini-api/docs/antigravity-agent .

## iPhone and ChatGPT handoff

A fully automatic installation/recovery and iPhone management interface are **not prepared or verified**. The safe next step is a review by ChatGPT/Codex of the current diff, with a backup of all existing config, then development and validation of dedicated isolated runtime, protected persistent encryption key and SQLite, secure local-only OpenCode integration without clobbering providers, project-wide budget accounting, full live tests, and a no-terminal interface. The existing manual probe workflow can be considered after review and only after it is present on the GitHub default branch; never start a Codespace just to test without confirming no paid infrastructure usage. The user need not enter terminal commands. Keep the Gemini key in the Codespaces secret store, never chat or Git.

Changed/new files in this continuation relative to `696730e03143da44b8f6dec160e827f2e6c302fc`:

- `.github/workflows/freellmapi-gemini-probe.yml` — modified.
- `updates/freellmapi/codespaces/direct_probe.py` — modified.
- `updates/freellmapi/codespaces/test_direct_probe.py` — modified.
- `updates/freellmapi/codespaces/HANDOFF.md` — modified to reflect secret scope.
- `updates/freellmapi/codespaces/SHA256SUMS` — modified to refresh prior hashes.
- `updates/freellmapi/codespaces/policy.mts` — new prototype.
- `updates/freellmapi/codespaces/policy_test.mts` — new offline original-source test.
- `updates/freellmapi/codespaces/policy-test-result.json` — new actual test result.
- `updates/freellmapi/codespaces/CODESPACES_CONTINUATION.md` — new.
- `updates/freellmapi/codespaces/CONTINUATION_SHA256SUMS` — new, hashes the other nine files.

Transfer with reviewed three-way application, not blind replacement, and preserve target secrets/config. Do not claim this prototype is a deployed or fully safe route.
