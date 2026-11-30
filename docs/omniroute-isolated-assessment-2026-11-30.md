# OmniRoute isolated assessment (2026-11-30)

## Scope and safety

Original MIT repository `https://github.com/cheaper-inference/OmniRoute`, branch `release/v3.8.55`, commit `cc595e50e1186e5024cd33fe43d7a7ef8b4375dd`. Cloned to temporary `/tmp/omniroute-arena` on Arena's own sandbox, **not installed into the Codespace or production**. The temporary directory is not a durable backup. Node 22.22.3 satisfies upstream's runtime range. Installed locked npm packages with `npm ci --ignore-scripts --omit=optional`; added only the esbuild/rolldown native test bindings without lifecycle scripts. Optional native SQLite and the standard application build were not installed. `license-checker-rseidelsohn` warned that it needs Node >=24/npm >=11. This is an isolated test installation, not a functional deployed service. No existing OpenCode or FreeLLMAPI configuration, sessions, OAuth, ports or data were altered. No model API calls or provider credentials were used for this assessment. Gemini Antigravity CLI remains separate.

## STRICT_ZERO_COST: not a global guarantee

Upstream `docs/routing/STRICT_ZERO_COST.md`, `open-sse/services/autoCombo/virtualFactory.ts` and `src/lib/db/settings.ts` show that the setting `freeAccessPolicy: "strict"` is **off by default**. The documented and inspected enforcement is on the `auto/*` candidate-pool path. We have not demonstrated enforcement on every direct provider, custom model, manually assembled combo, MCP, A2A, fallback, or other invocation path. Do not connect OmniRoute to accounts or enable routing until a separately enforced fail-closed boundary has been proved for every dispatch path, including paid and unknown-price attempts, fallback, Kimi and AI Horde, with real runtime negative tests. Curated metadata and cache freshness alone cannot prove that a provider will never bill.

Original upstream pure offline tests, run in a clean environment and disposable data directory: strict filter, per-connection safety, and autodiscovery **31/31 pass**. They cover mock unknown, paid, quota exhaustion, stale/unknown state, no-auth and multiple-account cases for that filter, not all routes. Setting `excludeTosAvoid` is separate and defaults off. MCP scope enforcement also defaults off in upstream test; management capabilities must not be exposed without independently verified authorization.

## Routing, compression and protocols

- Upstream selected offline unit tests: **39/39** for compression fidelity / code stripping, exhausted-target predicates, selected combo source checks, A2A self-loop checks and MCP tool count. Separate selected tests: **75/75** for strategy registry/decisions/quota weighting, RTK engine, A2A enable/auth route behavior and MCP scope flag. These are unit/in-process tests with synthetic data, not proof of live failover, quality-preserving production compression, end-to-end multiagent operation or savings percentages.
- Upstream `a2a-enabled-route.test.ts`: 4/4 passed by directly exercising original handlers and isolated SQLite, including disabled behavior, auth check and enabled status. No agent-to-agent task was executed.
- Upstream `mcp-stdio-json-purity.test.ts`: **failed** in this deliberately minimal install. `better-sqlite3` was omitted and fallback warning reached stdout, corrupting the JSON-RPC stream; upstream test itself notes native SQLite environment issues. This means MCP is **not verified functional** in this installation, not proof that a fully provisioned upstream build always fails. Do not connect it to production.
- No listening HTTP service, actual routing to a provider, live real-world video analysis, production fallback or token-cost saving benchmark was performed. The installation lacks optional dependencies and has not been built or operated as a service.

## Provider catalog examination (not live availability)

Read original `FREE_MODEL_BUDGETS` and `grantsFreeAccess`, exclude Kimi/AI Horde and discontinued entries. Count rows whose model/provider matches the family; family matches can overlap. A stricter metadata-only column counts rows marked ToS `ok` and either keyless or `hardStopGuaranteed` (still **not** evidence of safe dispatch, freshness, credentials, usability or provider terms):

| family | catalog free-regime rows | stricter metadata-only rows |
|---|---:|---:|
| GLM | 17 | 0 |
| Qwen | 33 | 2 |
| DeepSeek | 23 | 0 |
| ERNIE | 2 | 0 |
| Particle | 1 | 0 |
| NVIDIA/Nemotron | 22 | 0 |

Counts are source snapshot metadata, not available actual connected models, not independently validated prices or provider authorization. `tos: caution`, `avoid`, other regimes and retired catalog entries must not be treated as free/live. Even the two metadata candidates require full eligibility and provider verification before use. Existing OpenCode DeepSeek Free and OpenAI OAuth were not touched. No TLS impersonation, stealth or third-party OAuth extraction was used.

## Comparison with existing FreeLLMAPI

| Dimension | OmniRoute 3.8.55 | Existing FreeLLMAPI |
|---|---|---|
| Isolation | Temporary test installation only | Existing live service retained |
| Zero-cost control | Opt-in strict filter on documented auto candidate pool; 31 pure tests pass; global runtime boundary not established | Existing narrow SQLite guards against Kimi/AI Horde; global runtime boundary not established |
| Routing | Upstream describes strategies, fallback and quota control; selected local unit tests pass | Existing service exposes models and auto, but prior isolated `auto` returned 503 |
| MCP/A2A | Upstream implements both; A2A in-process tests pass; MCP stdio failed in minimal environment | Not established as equivalent in prior audit |
| Compression | Upstream RTK and fidelity unit tests pass; no production token-savings or output-quality benchmark | No equivalent verified in prior audit |
| Provider costs | Catalog is not billing proof; no live credentials tested | Prior explicit Kilo free-price tests; runtime fail-closed allowlist not established |

No replacement, migration or promotion is justified by these tests.

## Future official Arena API (disabled, not connected)

Official documentation: `https://platform.arena.ai/docs/api` and `https://platform.arena.ai/docs/opencode` identify the OpenAI-compatible endpoint `https://api.arena.ai/v1`, `coding-router-preview` and OpenCode-compatible provider configuration. The API docs say requests are charged to the workspace balance; access approval is not proof of zero cost. **Do not add the route, import credentials, set it as a default, run setup, or send requests** under the current no-paid-API rule. After explicit user approval and independently verified zero-cost terms, use a separately scoped secret, preserve existing provider configuration and require the same per-dispatch fail-closed cost boundary. No key is requested or stored here.

## Remaining work

Bidirectional persistent private memory remains uncompleted: the existing public snapshot and isolated merge proposal do not constitute automatic secure synchronization. Original V9.4 tools, unified intelligent orchestrator, production restart/recovery, and full production video E2E remain incomplete. Previous component-level results are documented in `docs/integration-checkpoint-2026-11-30.md`; do not repeat them unnecessarily. Maintain previous backups and never overwrite existing content factory or working connections.
