# Master Content Factory: implementation checkpoint

## Preserved state

This is an incremental change to the existing V9.4 sources, not a new factory. FreeLLMAPI, OpenCode, DeepSeek Free, the OpenAI OAuth configuration, Antigravity CLI and their existing sessions have not been changed. Particle remains a provisional programming candidate; Super VL remains the previously tested backup, not an automatic choice. The OmniRoute assessment in `docs/omniroute-isolated-assessment-2026-11-30.md` remains the current checkpoint; OmniRoute is not deployed in the Codespace and no migration was made. No Kimi requests were made. Paid or unknown-cost calls remain unauthorized.

## Model routing: partial, fail closed

`scripts/studio/model_router.py` now supports a structured, model-agnostic advisory plan: caller-supplied complexity, input/output token budget, required capabilities, quota/availability, billing classification, limits and evidence-backed quality observations. It reports rejected candidates with reasons, ranks by supplied observations rather than catalog order, and derives an output budget and bounded advisory timeout/attempt count. These are **not verified model capabilities**; callers must validate provenance and freshness. Unknown billing, quota, evidence or required capabilities are rejected. Kimi is deferred at this stage. Existing subscription handoff is advisory/manual only, not API access.

The old `call()` could choose unknown models and report zero cost without proof; it is now deliberately **blocked**, returns `cost_usd: null`, does not make requests or record prompts, and does not enable automatic fallback. This narrows only this previously unsafe wrapper; it does not alter the separately running FreeLLMAPI service. Production dispatch, paid-proof zero-cost enforcement, actual fallback, timeout execution, autonomous tools and quota refresh remain unimplemented. Legacy `classify` remains solely for compatibility with V9.4, clearly identified as a keyword heuristic; V9.4 `factory.py route` keeps that legacy display for compatibility and optionally accepts structured advisory input via `--plan-file`. The resulting recommendation never dispatches or changes the active model; current-agent handoff remains the route.

## Private local handoff primitives: partial

`scripts/studio/private_handoff.py` provides a local owner-only SQLite store outside any Git worktree, append-only API-level revisions with SHA-256 verification, per-task leases, stale-lease rejection, compare-and-swap, duplicate detection and atomic transactions. Tests cover synthetic two-participant continuation, race for a lease, stale writers, conflicts, size limits and tampering. Agent names in this test are labels, **not real model/platform connections**. A lease token is sensitive and must remain private. The store is not encrypted, a secrets vault, authenticated network service, automatic sync, a backup, or durable across loss of the machine. Do not store credentials, session tokens, cookies or API keys in it. Caller-supplied content has not been automatically classified.

The existing three-way merge proposal and snapshot refresh remain separate and are not connected to this store. GitHub is public; do not commit live private memory, scripts, media or task contents. Existing private factory state and independent Git histories remain separate. No automatic cross-platform handoff has been demonstrated. No real two-model continuation was executed in this change.

## Validation

- `test_model_router_policy.py`: 6/6; includes explicit live-call denial, non-fabricated cost, capability/quota/billing filtering and advisory ranking.
- `test_private_handoff.py`: 5/5; includes synthetic handoff and concurrent lease race.
- Existing `test_v8.py` ModelRouterTests: 3/3. V9.4 controller tests: 7/7, including the new structured-advisory integration and no-overwrite overlay test.
- Existing isolated three-way merge and snapshot refresh test suites: 6/6 each. Neither test proves live two-way synchronization.
- Full `test_v8.py` under system Python: 14/17; failures included unavailable imageio-ffmpeg and Spec Kit plus asset registry mismatches. The model-router registry hashes in `ASSETS.json` and `ASSETS.arena.json` were updated narrowly; the pre-existing `.gitignore` asset hash remains stale and was not rewritten blindly. Under the local `.venv`, other existing Code Mode tests also fail due to executable allowlist/environment differences. Do not declare the full suite passing.
- `updates/v9_4_integration/graph_meta.json` is a historical graph snapshot and is stale after this source change; no graph was silently regenerated or declared current.

## Actual component status / remaining work

Prior Blender, Graphify, original OpenMontage, Remotion and mini-pipeline tests are documented in `docs/integration-checkpoint-2026-11-30.md`; those component tests do not constitute factory integration or professional production. Full multi-agent orchestration, official subscription bridges, private cross-platform transport, durable shared memory, comprehensive cost enforcement, production 3D engine extension, original-tool integration, recovery of the actual services, visual/audio quality audit and requested 30–45 s professional Shorts remain **not completed**. No professional video or iPhone link is produced by this change. The prior V2 demo link is not a substitute.

## Platform handoff status

The desired interface is a portable private task checkpoint containing only the minimal authorized context, immutable revision and provenance, needed skills and tool capabilities, artifacts with hashes, unfinished stage and acceptance criteria. A receiving platform must explicitly have access to that private store or receive an approved redacted handoff; a web subscription alone does not imply filesystem, terminal, MCP or API access. GPT/Codex, Kimi, Arena, Gemini and OpenCode adapters have not been connected to this new store. Until an authenticated transport and per-platform official permissions are verified, handoffs remain manual/partial. Never extract OAuth or session tokens and never publish private context to the public repository.
