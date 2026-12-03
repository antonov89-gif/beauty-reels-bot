# One authorized live managed-copy attempt: rejected safely

Branch: `chatgpt/opencode-archive-diagnostic`.

The owner authorized one diagnostic production transition after accepting the State Diff audit. It ran exactly once in [47116701465](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47116701465), source `0f1288b95a8f3dd9526c20d81cc12083029bf1e8`. The unchanged controller and diagnostic patch were verified against successful prior test commits. Two new dispatcher-staging tests passed. No binary was rebuilt.

The gate rejected the managed stock process. Signed package **46990012307 was not installed**. There was no second working transition or deliberate post-install Codespace stop/start test.

## Concrete cause of this rejection

All **89,920** differing fields belong to **`/provider`**, across four contexts. Database, protected-file and other compared endpoint differences are empty. HOME/environment, cwd and process limits matched.

This is not merely array ordering. Each response has 329 unique provider IDs, but comparing the complete providers by ID still shows actual catalog changes. Examples from the private diagnostic:

* `/provider`, `/all/0/id`: expected `ainetcafe`, actual `tencent-token-plan` (ordering change).
* After matching providers by ID, `aimlapi/models/stepfun/step-5-preview`: expected model present, actual absent.
* After matching providers by ID, `amazon-bedrock/models/global.openai.gpt-5.6-sol/cost/cache/read`: expected `0.4`, actual `0.5`.
* The same model's `cost/cache/write`: expected `5`, actual `6.25`.

The controller treats this complete, mutable model-catalog response as a preservation invariant. Different catalog snapshots therefore block a byte-identical binary transition even when durable user state is identical. Reordering alone cannot fix this failure and would leave meaningful metadata differences.

OpenCode 1.19.6 source, tag commit `f4e363c8295fa90a03dddc451882fffe8fbce357`, explains why the live/offline cases differ:

* `packages/core/src/models-dev.ts` reads `Global.Path.cache/models.json` (or the configured source-specific cache), with a 5-minute freshness test.
* `get()` memoizes populated data with infinite TTL. `refresh()` fetches `/api.json`, atomically rewrites the cache and invalidates the memoized catalog.
* The scoped refresh starts immediately and repeats every 60 minutes unless `OPENCODE_DISABLE_MODELS_FETCH` is set.
* `packages/opencode/src/server/routes/instance/httpapi/handlers/provider.ts` combines the catalog with connected provider data and returns `Object.values(providers)`.

Thus a production restart is not guaranteed to expose the same catalog version as the preceding warm process. The private namespace tests blocked external networking and could not exercise a successful startup catalog refresh. The captured API snapshots prove the catalog-version mismatch; the exact upstream HTTP response body/refresh event was not separately recorded, so its precise request chronology is not asserted. This finding concerns this new attempt; it does not retroactively prove the unrecorded historical failure's cause.

## Recovery and preservation evidence

The preserved keeper result is `rolled-back`, `authenticated_health: true`, stock SHA-256:

`aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`.

Read-only verification confirmed:

* Backup checksums valid.
* Session-table snapshots match the new backup.
* Protected files match the backup, including the complete memory/snapshot scope, Skills, configuration, projects and prior patches.
* Original executable identity, including both hard links, unchanged.
* Current executable is the original npm ELF; anonymous/authenticated health returns 401/200.
* No restored tool calls were edited or replayed. No old database was written over current data.

Private transaction directory:

`~/.local/state/opencode-rollout/47116701465/`

SHA-256 checksums:

| Evidence | SHA-256 |
| --- | --- |
| Full `state-diff.json`, saved before rollback | `2da290654cdebc8f4b7fa777c51336310412692ce80ee49fc7e1356b10281cb7` |
| Fresh `opencode.db` backup | `27910e0df983705dd6d4f3c163be794c3f7cea007540ad18abec81b423bf02bb` |
| `private-files.tar` | `7c299e177b9ecabdeaca1d694d8858f37d8ebe69cb7f04b8dfe7225eac76d09b` |
| `private-files-index.json` | `b0895161d0ac8a87b48ad4c29a82bc89fc5025fe5ff19a9f6a4c994dbaec0cd5` |

[47139143073](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47139143073) saved the full private verification report. Its encrypted export exceeded the reader's size bound; the full report remained in Codespace. [47140199635](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47140199635) exported only a narrow encrypted summary and reused that verification rather than repeating backup scans. No raw memory, credentials or database artifact was published or transferred to an external runner.

## Required next correction

The maintenance procedure needs a reproducible, identical catalog snapshot for the warm baseline and cold candidate **while retaining every catalog field in the equality check**. An isolated preflight must prove snapshot equality before a working transition. Merely sorting providers, ignoring costs/models, or accepting the endpoint difference is insufficient.

A catalog-pinning procedure has not yet been implemented or tested. No model/provider configuration, refresh setting or security setting was changed on the working server. No second production attempt is authorized by this report. Installation and end-to-end checks remain pending until this deployment defect is corrected and validated.
