# OmniRoute — zero-cost boundary review (source only)

Reviewed 2026-11-30 from the public upstream repository, without installing or running it:

- upstream: [`cheaper-inference/OmniRoute`](https://github.com/cheaper-inference/OmniRoute)
- release ref: `release/v3.8.55`, commit `cc595e50e1186e5024cd33fe43d7a7ef8b4375dd`
- package version: `3.8.55`, MIT; Node engine `>=22.22.2 <23 || >=24.0.0 <27`
- source docs reviewed: `docs/routing/STRICT_ZERO_COST.md`, `docs/OMNIROUTE_ROUTING_POLICY.md`, `docs/security/ROUTE_GUARD_TIERS.md`; code reviewed: `open-sse/services/autoCombo/strictZeroCostFilter.ts` and `open-sse/services/autoCombo/virtualFactory.ts`.

## Finding: not safe as an all-routes paid-spend boundary by itself

OmniRoute contains a substantial, test-backed strict-zero-cost candidate filter. It is better than a `free` catalog label: under `freeAccessPolicy: "strict"`, it excludes paid/uncatalogued candidates, requires documented hard-stop guarantees and fresh per-connection quota evidence for quota-based free tiers, and fails closed for unknown quota state. The connection allowlist is narrowed to accounts verified safe. Its pure filter has unit tests for paid, unknown, exhausted, stale, and account-selection cases.

But the control is explicitly **opt-in and off by default**. In the reviewed source, `virtualFactory.ts::buildPreparedPool` applies it to the `auto/*` candidate pool. This does **not** establish that manual provider/model choices, all OpenAI/Anthropic-compatible API routes, subscription/API-key tiers, custom models, alternate combos, retries, or every fallback path are forced through that filter. OmniRoute's README describes a four-tier cascade (subscriptions → API keys → cheap → free), and its routing policy includes cost preference; these are not fail-closed zero-cost defaults.

`hidePaidModels` is not enough: it is a catalog classification, not proof of unused quota or a provider-enforced hard stop. A free tier may be exhausted or roll into paid usage. OmniRoute's own strict policy addresses this only for the filtered pool and requires opt-in.

## Safe integration gate (do not deploy yet)

A hard spend prohibition must be enforced outside a preference/ranking strategy:

1. Use a pinned and reviewed release; do not run `npx`/`npm install` on the live factory. The package runs build/postinstall/runtime setup code and has a large dependency surface.
2. In an isolated fixture, enable `freeAccessPolicy: "strict"`; verify unknown models, unknown/stale quota, exhausted quota, unverified connection IDs, paid-tier fallback, retries, and every protocol endpoint are denied **before egress**. Test each route family, not just `auto/*` candidate selection.
3. Make the policy immutable to the runtime/UI and fail startup if it is absent or not strict. Prove no alternate API, direct provider route, management setting, custom model, plugin, or fallback can bypass the gate.
4. Keep provider credentials out of OmniRoute unless the specific account has an explicit, verifiable provider hard stop and its quota adapter is tested. Catalog metadata or the word “free” is not enough. Do not connect any billable subscription or paid API key.
5. Add an independent egress/allowlist boundary where providers expose distinct free endpoints. Where a free/paid tier shares one endpoint or can silently bill past quota, network allowlisting alone cannot prove zero spend; that provider remains blocked.
6. Demonstrate using deterministic mocked adapters and outbound-request assertions. Only after all these tests pass should a controlled local deployment be considered; no live inference is needed for the negative security tests.

**Decision:** source review only; do not integrate OmniRoute into the production path yet. Its strict candidate filter is a useful existing component to study, not proof of a global hard no-paid guarantee. No OmniRoute package, database, or service was installed or modified.
