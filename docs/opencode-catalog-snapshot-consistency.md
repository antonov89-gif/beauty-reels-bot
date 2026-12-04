# Catalog Snapshot Consistency — review package, no working deployment

Repository/branch: `antonov89-gif/beauty-reels-bot`, `chatgpt/opencode-archive-diagnostic`.

The working Codespace, its data, configuration, models and authorization were not changed by this work. Tests run on disposable GitHub-hosted CI with a synthetic HOME/database and loopback catalog server. No Codespaces PAT, private factory database or private memory is sent to CI. The signed package 46990012307 is reused, not rebuilt. Production workflows are not dispatched or enabled with this extension before owner approval.

## Exact upstream behavior

Reviewed OpenCode 1.19.6 source: `f4e363c8295fa90a03dddc451882fffe8fbce357`, `packages/core/src/models-dev.ts`, `packages/core/src/util/flock.ts`, `packages/core/src/util/hash.ts` and provider HTTP/service implementation.

* Source defaults to `https://models.opencode.ai`; `OPENCODE_MODELS_URL` overrides it. Cache is `$XDG_CACHE_HOME/opencode/models.json` for the exact default URL, otherwise `models-<SHA1(source URL)>.json`.
* `OPENCODE_MODELS_PATH` overrides the read path. It does not change the refresh write target or disable background refresh.
* Population reads the selected disk file, then the compiled snapshot, then may fetch. `get()` is cached with infinite TTL until this process invalidates it.
* Refresh checks a five-minute cache freshness window, acquires the native models-dev Flock, fetches `/api.json`, atomically replaces the cache, invalidates this process's memoized catalog and publishes an event. The background refresh begins immediately and repeats every 60 minutes.
* `OPENCODE_DISABLE_MODELS_FETCH=1` suppresses that background schedule and the final population fetch fallback. It does **not** prevent explicit `refresh(true)` used by `opencode models --refresh`.
* Per-context connected provider state can outlive a global cache refresh. A disk SHA alone therefore does not establish equality with a warm `/provider` response.

## Minimal correction

No flags, provider configuration, model routes, costs, authorization or paid-route restrictions are changed. Instead, the maintenance controller leases the **existing native catalog lock**:

`$XDG_STATE_HOME/opencode/locks/<SHA1("models-dev:" + absolute cache path)>.lock`

The helper uses the exact 1.19.6 directory/meta/heartbeat protocol. It claims the directory atomically and refuses an existing owner; it does not break stale locks or take over an active writer. The key uses Node-compatible lexical path normalization, not filesystem realpath. Explicit read-path overrides must literally name the same native cache target; empty or alias overrides are rejected. Heartbeat is bounded to a maximum 480-second maintenance operation. Token checks precede cleanup; unexpected contents/ownership stop cleanup. A dead owner stops heartbeats; native OpenCode can recover the lease after its normal approximately 60-second stale interval. No permanent guardian, refresh-disable flag or keepalive is added.

Lock order: existing startup lock where applicable → controller → guardian/admission keeper → native catalog lease → binary maintenance. The catalog updater does not acquire controller/guardian locks. The existing root keeper remains unchanged.

Under the lease:

1. Read the real cache, validate owner/type/link/mode and strict UTF-8 JSON provider-record shape, store an owner-private read-only raw snapshot and SHA-256 provenance manifest. `null`, lists, invalid numeric constants and malformed JSON are rejected: a compiled fallback is not falsely labelled as the captured raw catalog. Do not reconstruct models-dev JSON from `/provider` and do not pretend the disk bytes equal memory.
2. Capture complete warm `/provider` values in every available context. Start a **cold copy of the current original executable** in the previously audited mount/PID/network namespace, preserving absolute paths, HOME/XDG/env/config/project contexts and using an online private SQLite copy. Its network is loopback-only; inherited native lock evidence prevents its background writer from replacing the catalog.
3. Require identical raw cache SHA and full `/provider` equality, including array order, model membership, prices, defaults, connected list and all remaining metadata. Persist full expected/actual values and diff before any error. A warm-memory/disk mismatch aborts **before original shutdown**. No new baseline is silently accepted and no field is removed.
4. Only after successful preflight perform the existing consistent full backup and verified managed-copy transition or approved signed-binary replacement. Existing complete API, session-table and protected-file comparisons remain intact. Check catalog bytes/lease ownership/deadline before shutdown and after candidate capture.
5. On success, release the catalog lease before committing/reopening admission. The candidate was launched with exactly the original environment: no extra restart is needed to remove flags. Pending/native future updates may then update metadata normally; equality is a maintenance-phase guarantee, not a promise that dynamic public prices never change again.
6. On failure, preserve State Diff and use the existing recovery while the lease is held. After the original has recovered, release the lease and admission. Never restore an old user database. Controller death leaves only the bounded native lease, not a permanent refresh switch.

All leases and catalog files remain outside the protected user backup sources. The entire existing `/workspaces/.arena-shared-memory`, including every snapshot, remains included by the unchanged backup collector. Previous schema 2, Skill-source, managed hard-link and State Diff implementations are reused without editing them.

## Provenance and version

The catalog format has no trusted upstream release number in the cache. The manifest therefore uses `catalog_version: sha256:<digest>` and records `upstream_revision: null`, rather than inventing a version. It records OpenCode version, configured source URL, source path/inode/mtime, raw SHA, native lease protocol/token, original model-related environment values and preflight result. This establishes the captured file and its configured origin; it does not claim an upstream signature or an ETag that was not captured.

Controlled fixture revision **A**, raw SHA-256:

`928a2626196f4774f5861443e347260bb18678f35d06d5a1356bd5cbfcb32781`

This is the **synthetic CI catalog**, not the working factory's catalog. A fresh actual SHA will be captured and checked during the owner-approved preflight.

Stock ELF SHA: `aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`.

Unchanged signed package ELF SHA: `938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478`.

## Tests and limits

[47144136184](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47144136184), source `351ab875055fa227a698b2f8606ab41f890f1184`: seven catalog unit tests and native original→managed-stock tests passed. Real native CLI refresh was blocked under the lease and resumed after release. Cold preflight, warm-memory/disk mismatch, post-start failure recovery, full provider/session equality, native flag behavior and actual approximately 60-second orphan-lease expiry were exercised. No models were inferred against.

[47145683326](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47145683326): eight unit tests and signed artifact verification passed. The native signed-copy fixture stopped with ENOSPC while copying the second ELF into a 384 MiB tmpfs. This was fixture capacity, not a binary defect. The fixture cap was changed to a bounded 1 GiB; no rebuild followed.

Additional staging adapter tests pass locally: both existing dispatch formats retain a shell-valid, fail-closed, single-application staging path.

**Final validation:** [47154610223](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47154610223), tested source `dc161c9738d9f2d8b7fcb81072a71600d8fd2af3`, **passed**. It ran **12 catalog unit tests + 2 staging tests**, verified the unchanged signed package/attestation and exercised the real stock → managed stock → signed ELF sequence. Complete `/provider` and synthetic session-table snapshots remained equal under the lease. The test then covered the live-memory/disk mismatch without source shutdown, injected candidate failure with original restart, native refresh recovery after success/rollback and abrupt lease-owner exit followed by actual native 60-second stale recovery. Native flag tests confirmed explicit refresh bypasses the disable-background flag, and `MODELS_PATH` alone still allows native cache writes. The final fixture also exercised XDG `..` normalization, rejected empty/nonliteral read-path overrides, rejected compiled-fallback cache values, and rejected mutable paths outside COW or with ambiguous symlink/`..` resolution.

These are focused catalog-extension tests. The crash case is an abrupt fixture owner `os._exit(77)` with no cleanup, and the candidate failure is injected in the fixture driver around real ELF processes. It is not a new production SSH-loss/host-power-loss experiment or a claim that the entire working factory has been retested. The existing root keeper/fence/data-preservation implementation was not replaced.

Runtime helper Git blob identities at the tested source (not snapshot SHA-256 values):

| File | Git blob SHA-1 |
| --- | --- |
| `scripts/opencode-catalog-consistency.py` | `3acf980c7a9c16f538aa27841657a4417f6cc7ea` |
| `scripts/opencode-catalog-preflight.py` | `e33c264f8c3508f85a712aba614b567faeddd9d3` |
| `scripts/patch-opencode-catalog-consistency.py` | `0dae29f05e0c5b753a6a4a2fb1a1668ca76b408b` |
| `scripts/stage-opencode-catalog-consistency.py` | `9a5d0623002872805f2480cd7e67d138fa12ff0f` |

The tests use synthetic data and the real ELF. They do not establish that today's working in-memory catalog matches today's cache. That must remain a fresh preflight condition. A custom `OPENCODE_MODELS_PATH` different from the native cache is rejected until its external writer/immutability protocol is proven; it is not silently coerced or ignored.

Before cold-copy writes, both caller and cold helper resolve database/configuration/data/cache/state/project roots and require them inside the audited COW coverage. A symlink/`..` combination that makes Node's lexical path and the Python helper refer to different physical roots is rejected. This prevents a custom database/configuration path from escaping the private copy; no original database is unlinked by preflight.

Noncooperating writers are detected by catalog SHA checks and abort the operation; the lease coordinates native OpenCode writers. It is not a claim to prevent a malicious same-UID actor from altering files.

## Exact next working plan — requires new owner approval

1. Pin the approved review commit and successful catalog test run; verify runtime helper blobs against that tested source. Verify package 46990012307 attestation and SHA without rebuilding. Retain the original package and old signed control version.
2. For managed migration, stage the existing Skill-source and State Diff corrections, then run `python3 scripts/stage-opencode-catalog-consistency.py managed <dispatch-copy.sh>`. This copies the three catalog/COW helpers and applies only the catalog controller extension. Keep the same concurrency group and all current guards.
3. Require no active/unfinished work in every context, existing archive approvals, consistent lock ownership, private ports and admission fence. Acquire the catalog lease **after** guardian/fence exclusion. Capture provenance and run the cold preflight. If memory/cache mismatch remains, stop here, preserve evidence and leave the original process running. No automatic normalization or retry.
4. On matching snapshots, create and verify a fresh full backup, then make one controlled managed-stock transition. Preserve original npm files and both hard links; verify actual executable path/SHA/owner/mode/link count, complete state and authenticated health.
5. Only if that phase passes, perform signed installation as a separate guarded transaction with another fresh idle proof, catalog preflight and full backup. Stage the previously approved bootstrap plus the existing Skill correction; apply `python3 scripts/patch-opencode-catalog-consistency.py bootstrap <staged-bootstrap.py>`. Reuse the existing State Diff library and run `python3 scripts/stage-opencode-catalog-consistency.py bootstrap <dispatch-copy.sh>`. Stage the COW/managed helper dependencies listed by that adapter. No live config edit or updater flag is involved.
6. Require all original installer checks: session/tool state, SQLite integrity, complete files/memory/snapshots, PTY, `/command`, SSE/MCP and service/auth checks. A mismatch triggers the existing rollback and ends the attempt; no blind retries.
7. Only after stable installation and no active work, use the previously authorized single deliberate Codespace stop/start and validate actual signed executable SHA and service recovery. Safari testing requiring the owner's iPhone remains separate from server health.

The deployment workflow is intentionally not dispatched or changed to activate this extension in this review task. A fresh owner authorization should name this review commit, package 46990012307 and the bounded plan above. Any inability to match the warm snapshot is an abort condition, not permission to change connected models or relax comparisons.
