# FreeLLMAPI priority investigation — 2026-11-30

Status: **BLOCKED — no real model inference verified**. V9.7 work is frozen until the user authorizes resumption. No paid API, Kimi, GPU, external inference, provider account, browser auth change, TLS bypass, proxy, or mock model response was used.

## Source and existing installation

Original repository: https://github.com/tashfeenahmed/freellmapi, MIT. GitHub API reported main HEAD `6a5705a844b689d7138c5ca7891d7233de1fdce6`, matching `/tmp/v94-freellmapi`. This checkout is temporary, not a durable installation, and its `package.json` and lockfile have local dependency changes from the earlier SQLite build; application source was not changed in this investigation. Node 22.22.3. Previously started server is stopped. OpenCode 1.19.6 native baseline binary exists under `/tmp/v92-opencode/node_modules/opencode-linux-x64-baseline/bin/opencode`; npm wrapper reports its postinstall was not run. No reinstall was performed.

## Actual diagnosis

`diagnose.mts` starts original FreeLLMAPI's Express app against an in-memory SQLite database in an isolated network namespace, obtains fresh temporary admin/unified credentials without printing them, then runs real local HTTP requests. It does not configure the user's server or OpenCode, save any credentials, or contact providers. Evidence: `isolated-result.json`.

- Authenticated `/v1/models` returned HTTP 200 and 82 IDs; this is a catalog listing, **not** evidence of working inference or free pricing. No provider credentials were in the disposable database.
- `/v1/chat/completions` with `model=auto` returned HTTP 503 `no_providers_configured`. Previous server was stopped; that explains the earlier connection-refused result. A listed model alone does not make it routable.
- Enabled the original keyless Kilo provider **only in the temporary in-memory DB** (HTTP 201). Immediately after a prior no-key request, a pinned free-named Kilo model still returned 503. Original `router.ts` caches usable-key counts for 5 seconds; after waiting 5.5 seconds, the same request reached an upstream attempt and returned HTTP 502 `upstream_failed`; the request log recorded `EAI_AGAIN api.kilo.ai`. The namespace intentionally blocks all external networking; this is not evidence that the provider is down. It proves that the short-lived stale key-count cache can mask a newly added provider, and that the isolated test cannot reach an upstream model.
- The sandbox permits outbound internet only to GitHub and package registries, not model providers including `api.kilo.ai`, OVH, AI Horde, OpenRouter, Groq, or Google AI Studio. We did not try to circumvent this restriction. An environment with explicitly authorized provider egress is necessary before genuine inference and tool-calling can be verified. A free API key alone will not solve the network restriction.
- Source code documents anonymous providers Kilo, OVH AI Endpoints and AI Horde. The temporary seeded catalog contained four Kilo `:free` IDs; no OVH or AI Horde chat rows were present. One Kilo row is marked `supports_tools=1`, three are marked `0`. Two rows also carry nonzero `paid_*` metadata despite `:free` names; this metadata is insufficient to establish actual request pricing. Kilo's source notes prompts/outputs may be logged for training. AI Horde's adapter says no tool calling. These are source/catalog claims, not independently verified present-day provider terms or availability. Do not rank any as working without live tests.
- The original upstream code contains retry/cooldown/fallback logic, but `auto` is not a verified free-only allowlist and a pinned model can route across a unified provider group. Paid `custom`/named routes, Kimi and evolving catalog prices must be explicitly blocked. There is **no verified paid-route enforcement or configured failover** in this workspace; do not run an agent against it as if it were safe.
- Original upstream isolated tests: 102 passed across `keyless-defaults.test.ts`, `keyless-bearer-1331.test.ts`, `fallback-loop.test.ts`. These are unit tests with in-memory data/mocked upstreams, not live inference or evidence that an allowed-free-only fallback policy is enforced. A first test invocation pointed at the wrong vitest path and failed; the server workspace's existing vitest then ran successfully.

## What remains and registration links

No strongest working model can be selected: zero real provider responses were received. OpenCode was not connected, no real agent/tool cycle was run, and persistent safe settings or automatic free-only switching were not installed. The installed original OpenCode configuration generator exists upstream (`setup-opencode`), but running it before proving the route and cost policy could change existing client config or write credentials, so it was not run. Existing user memory/configuration is untouched.

For an environment where authorized network access is available, candidates for **optional free account registration** (free access, current model prices, geographic availability and card/billing requirements must be verified on each provider's current pages before use):

- https://openrouter.ai/keys — only explicitly zero-priced routes after verifying current terms.
- https://console.groq.com/keys — verify free-tier model, quota and billing account configuration.
- https://aistudio.google.com/apikey — verify free tier, data terms and that billing cannot be charged.
- https://cloud.cerebras.ai — verify free tier and current quotas.

These URLs are also listed in the original repository's `client/src/components/keys/shared.tsx`. Do not paste keys into chat or commit keys, cookies, `.env`, auth files, DBs or logs. A securely configured runtime secret store is needed; the Arena agent cannot request credentials in chat. Before live testing, implement and test a fail-closed allowlist of exact provider/model routes, exclude Kimi, prohibit custom/auto/fusion escapes or uncontrolled catalog changes, verify provider-level zero-cost enforcement and tool capability, then test limits/failover with a no-billing account. The FreeLLMAPI database and its encryption key require secure persistent storage and backup outside Git. A router-only free label is not a hard billing guarantee.

## Reproducing this restricted diagnostic

For another agent with the existing checkout and dependencies, the test deliberately runs in a network namespace (requires Linux user namespaces and `ip`):

```
FREEAPI_ROOT=/path/to/original/freellmapi FREEAPI_PARENT_NETNS="$(readlink /proc/self/ns/net)" \
  unshare -Urn sh -c 'ip link set lo up && exec "$@"' sh \
  /path/to/original/freellmapi/node_modules/.bin/tsx updates/freellmapi/diagnose.mts
```

The script uses in-memory data, disposable generated credentials and a loopback-only server. This validates the local route and its blocked upstream failure, **not** live inference. It is not an installation or production configuration. The exact files in this handoff are `diagnose.mts`, `isolated-result.json`, `README.md`, and `SHA256SUMS`; the latter hashes the other three.
