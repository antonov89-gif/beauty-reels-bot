# Explicit model / generated alias collision: proposed fix, not installed

The accepted signed binary is installed and has not been rebuilt. Its SHA is
`938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478`.
This review-only addition addresses a separately demonstrated defect in original
OpenCode 1.19.6 source. No production model, price, authorization or database is
changed by this review or its tests.

## Evidence and scope

The real cold-start comparison retained 21 changed model fields (including
prices) and a connected-list reorder. Read-only diagnosis found that all affected
providers (`mistral`, `superbot-gg`, `vercel`) were **not connected**. The six
connected provider IDs, default models, effective configuration, credentials,
session/history tables and protected files matched. There was no inference call
to these providers or any new paid route.

ModelsDev's released installation snapshot has SHA
`eded7d2791e6531c31799823cdd3444001f826198c50a170705a3f98fb5455a2`.
The later native disk cache has SHA
`c2a74016b15368c140e5081974363b0c635be935762ed7f393a2fd2614ca614f`;
source is `https://models.opencode.ai`. The diagnostic never writes this cache.
The native source's refresh task runs on startup, skips a sufficiently fresh
cache, uses Flock, then repeats every 60 minutes. No model-fetch-disable flag was
left behind. Mistral's new image/attachment capabilities are present in the later
raw catalog and explain that particular metadata change.

It would be incorrect to attribute every difference to a catalog update. In the
installation raw snapshot the literal `superbot-fast` already has input/output
costs 1/5, while the pre-stop API response reported 2/10 and the base API ID
`superbot`. Several literal Vercel fast entries also differ from their API
representations. This is why prices were not ignored or normalized away.

The exact original `fromModelsDevProvider` loop in
`packages/opencode/src/provider/provider.ts` writes both:

1. Each explicit model to `models[key]`.
2. Each experimental mode to `models[model.id + '-' + mode]`.

An explicit model key can equal a generated alias. Whichever is enumerated last
overwrites the other. Reversing two entries with identical model contents changes
the final API ID, price, options and context limit. This is independently
reproduced with the exact source loop. The source function SHA-256 is
`b09bc42cc9f8887bf4efa8638dfcae32997ff9cc710022478a4c13b57f0c6eec`.

The historical in-memory input enumeration was not captured. The reproduction
proves the source defect and its ability to produce these kinds of differences;
it does not prove the exact historical enumeration for every observed field.
Complete original raw API responses and field differences remain private in
`~/.local/state/opencode-cold-validation/47229952449/`.

## Minimal proposal

The one-line review patch skips generation of an alias if the original catalog
already contains that explicit key:

```ts
if (Object.hasOwn(provider.models, id)) continue
```

An explicit catalog entry therefore wins in either enumeration order. Modes with
no collision remain unchanged. No provider is disabled; prices are read from the
explicit source record rather than rewritten. No comparison field is removed.
The package installer and its existing preservation gates remain unchanged.

This changes behavior of colliding entries and needs review before a new signed
build. The current package `46990012307` and its old signed control versions stay
intact. No new production attempt or stop/start is included in this proposal.

## Isolated validation

`test-provider-collision.mts` retains the exact source conversion functions and
executes original and proposed loops. TypeScript is stripped by an existing Node
runtime; there is no binary build, dependency installation or API request.
Reasoning-variant discovery is stubbed to an empty map to isolate the name/price
collision. No replacement merge implementation is executed. This is a scoped
source-level test, not a claim that the entire provider SDK or a new binary was
tested.

Sixteen assertions verify the original failure, both input orders after the fix,
literal API ID/prices/context/options, preservation of input, non-colliding
modes, slash-containing IDs and detection of real price changes. All pass
locally and in isolated GitHub Actions [47307892677](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47307892677), source commit `da7f07b3e4052e9111f3119b776a06784dc84290`. This CI job never connected to Codespace and performed no build or installation. The patch also passed `git apply --check` and apply against an isolated
copy of the exact 1.19.6 source file; resulting file SHA:
`e7f37aacd0da8011c26ae6b224863dca4e34ba077a95c689b4a4fbae207f8b6d`.

## Live operating status and remaining gates

The next-day read-only run `47306098482` confirmed native guardian startup,
OpenCode 1.19.6 authenticated health, FreeLLMAPI authenticated `/v1/models` 200
(329 entries), OmniRoute health 200 and the unchanged launch-script hashes.
The earlier probe ran before service readiness; no manual restart was used to
make the second result pass. Full guardian timing is not inferred from log files
that lack timestamps.

Gateway 4097 remains off with its expired saved approval window; no security
window or public port was opened. Safari device verification is pending. RTK,
Bun and `specify` were not found in the bounded common executable directories;
this is not proof that their original files are lost. Graphify, Antigravity,
FFmpeg and Node executable paths were found. Full tool/integration admission
is still pending, and Arena's content-factory integration work was not duplicated.

Latest disk free space is about 141 MB, above the 64 MiB floor but insufficient
to assume another complete state backup plus binary transaction fits. No further
cleanup was performed. The one intentional cold-cycle workflow is retired to
prevent a second stop; do not rerun its historical run. A new binary build,
installation or additional deliberate host cycle requires separate owner review
under the existing zero-cost and preservation requirements.

The final passive live check `47307892693` confirmed the running signed SHA, current protected-state equality, 136 sessions, all seven snapshots and a 200 HTML web root. Its status intentionally preserves the separate blocked catalog gate. No source change was applied to that server.

Review patch SHA-256: `86a21e8884e035d29f2eb92a1f0e838742d45f26f94e5c85e1f3fdabac51769b`.
