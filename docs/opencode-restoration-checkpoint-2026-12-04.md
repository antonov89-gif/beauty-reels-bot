# Existing Codespace: signed OpenCode restoration, 2026-12-03

Repository: `antonov89-gif/beauty-reels-bot`; review branch:
`chatgpt/opencode-archive-diagnostic`. No new repository or Codespace was created.
Existing Codespace: `special-halibut-777qqxv64w662xqgv`.

## Installation completed

Actions [47222285305](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47222285305),
commit `298c78019088d274db4e5fb04ce19b9479e1bacf`, completed successfully.
The previously built/attested package `46990012307` was used without rebuilding.
The actual running `/proc/PID/exe` and the managed file both matched:

```
938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478
```

Managed path: `/home/codespace/.local/share/opencode-managed/opencode`;
owner UID 1000, mode 0755, link count 1, one serving process. Authenticated health
was 200; anonymous health was 401. Installation retained the complete process
environment. The normal models catalog lease was released; no permanent
`OPENCODE_DISABLE_MODELS_FETCH` override was installed. Full provider comparison,
including pricing, remained in the protected procedure.

Fresh verified installation backup, private inside Codespace:
`~/.local/state/opencode-rollout/47222285305/`.

| File | SHA-256 |
|---|---|
| `opencode.db` | `c408f1f1d53814d18e7da67007c3cbc6a988735d3586482d3edbc8c1c47675f5` |
| `private-files-index.json` | `1f1428d8ae5d1061603c2736dd730b6fbd54f99709d8d04e595be6fe3f2b6c82` |
| `private-files.tar` | `52b194ab53525408311ec830fe8f9aabfb3dc30dd188a843f583f51058b444f3` |

All session/history table hashes matched this backup after installation. All
protected file hashes matched the expected baseline. SQLite quick_check was OK.
135 original sessions, 17 Skills, 7 agents and all 7 shared-memory snapshots
remained present. MCP `antigravity-gemini` was connected in all four accessible
project contexts. This is a connectivity result, not a paid model generation test.

## Real end-to-end test

Actions [47228210240](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47228210240),
commit `b60d192c55df37394c60c165d3fd69cf3e06b5fc`, passed.

* One native `/session/:id/shell` request executed once for 15.253 seconds.
  This path executes a shell directly and does not generate an LLM response;
  the returned cost and token counters were zero.
* Ten `/command` requests during the running tool all returned 200, taking
  0.0029–0.007 seconds. A deliberately disconnected read did not require
  replaying the accepted shell command.
* Two SSE connections received events while the shell was running.
* PTY WebSocket connected and reconnected with distinct single-use tickets:
  both returned 101 and replayed the real stdout marker from the same PTY PID.
  Reuse of the consumed ticket returned 403. Only the test PTY was removed.
* Original history rows in all seven session-related tables matched exactly
  before/after. The diagnostic session was retained: 135 originals + 1 new test
  session = 136. No original session was deleted or rewritten.

Private report:
`~/.local/state/opencode-archive-diagnostics/47228210240/report.json`,
SHA-256 `3606958064a053582c1641dc79c196c64996190ecffbdd8da3ca155bb7f90fd8`.

Post-install PTY and `/command` returned 200 in all ten registered contexts,
including the six absent historical temporary directories. No placeholder
directories or HTTP-500 exceptions were introduced. The seven repaired orphan
tool calls were not revisited or changed.

## One real host cycle: core autostart proven; strict catalog gate not passed

Actions [47229952449](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47229952449), commit `6252a30b356b5db6b461f3000b0275258d4eca94`, passed all 11 new handoff checks: seven readiness/backup-space tests and four privileged keeper EOF tests. The existing keeper was staged with one scoped host-handoff guard: after the handoff is armed, controller EOF cannot reopen admission before the Codespaces stop request. A confirmed cancellation before any stop request retains the original authenticated recovery path. No new supervisor or persistent guardian was installed.

A fresh consistent full state backup was verified at `~/.local/state/opencode-cold-validation/47229952449/`, including the retained 136th diagnostic session and complete shared memory. Exactly one explicit Codespaces stop POST was issued at approximately 23:44:37 UTC. GitHub remained `ShuttingDown` for more than the 150-second polling window, so this workflow failed before reaching its own start POST. No stop was retried. Subsequent official SSH/read-back access found the existing host `Available`. The new boot ID independently proves a real cold restart; this is not presented as a successful timing result for the original workflow. The metadata read-back workflow `47231098168` itself was green as a collector, while its enclosed verification explicitly returned `status=stopped`, `readback_exit=1`.

After the real restart, without a manual guardian call or VS Code:

* PID 808 was serving the managed executable with SHA `938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478`, UID 1000, mode 0755, one hard link. The container startup log names the managed path.
* Boot ID changed; no residual `OCM_` admission rules remained.
* All seven session/history tables matched the fresh pre-stop backup: 136 sessions, 2,265 messages, 8,291 parts. Protected files and all seven memory snapshots matched exactly. SQLite quick_check passed.
* Environment, CWD and launch arguments matched the original running process exactly. The original npm ELF retained stock SHA `aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173` and both hard links.
* Auth remained 401/200. PTY lists and `/command` succeeded in all ten contexts. All four accessible contexts retained 17 Skills, seven agents and connected `antigravity-gemini` MCP. Two post-boot SSE connections received events.
* FreeLLMAPI `/api/ping` and OmniRoute `/api/health` both returned 200. Gateway 4097 and optional 7801 remained absent.

Full cold API comparison deliberately stopped on differences. Read-only field diagnosis [47231605162](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47231605162) established that `/command` and `/skill` contained the same complete records in a different order. Agent permissions passed the existing narrowly scoped `comparable_agent` check; no general permission-rule sorting was introduced.

The provider response had 21 real field differences and one connected-list reorder: metadata for Mistral `zai-glm-5-4`, Superbot `superbot-fast`, and three Vercel fast-model entries changed, including Superbot input/output/cache prices, context limit, API IDs and service-tier metadata. These price fields were **not ignored or rewritten**. The connected provider set, default models, effective configuration, authorization and protected files remained unchanged. Native catalog origin evidence is checked separately. Further integrations remain gated; no second cold cycle, blind install retry or database rollback is authorized by a green metadata collector.

Private cold read-back report SHA: `10ec05ebc9c8f973ddfcea8ceab0c28f72a73afc95ea11d8bb9fc7a54a132796`. Private detailed field-diagnostic report SHA: `310a33b5144d2774221d3c865b03dc6ce574f4aab68ae47aac6a3a423508e244`; complete field-diff SHA: `ee22d93e8c08160283412c9ff02d5f94ccfc1d596ec55f9a56363aa154560322`. Expected/actual payloads and launch evidence remain in the private cold-validation folder. Latest measured free space after retaining this evidence was 141,393,920 bytes; no additional cleanup was performed.

## Disk capacity and Arena components

The imported Arena archive implementation and streaming verifier are retained
under `tools/diagnostic-archive/`, with original checksums. Its original 23
scenarios were independently exercised (21 ordinary + 2 privileged namespace
tests). A narrow single-file transaction in `tools/disk-recovery/` reuses that
verifier; it does not replace the complete eight diagnostic trees.

Seventeen explicitly verified diagnostic/staging files were losslessly packed
inside Codespace. They comprised four already-signed ELF staging copies,
diagnostic JSON captures and one duplicate offline diagnostic seed database.
Two independent identical raw seed copies remained. Working SQLite, real
rollout backups, memory, original creative projects, models and authorization
were outside this operation. All eight diagnostic directories and their other
files remain. There was no general disk cleanup.

The transaction used a kernel file lease plus a persisted ownership boundary,
not merely a network admission fence. It refused existing foreign open file
descriptions/writable mappings, ambiguous paths, hardlinked sources and rich
source xattrs requiring the whole-tree procedure. Each source's original data,
UID/GID/mode/mtime and archive SHA were journaled; each archive was verified
against the source before atomic single-file unlink. Parent default ACL bytes
were retained and checked. Recovery after eight injected SIGKILL boundaries was
tested. Seven new targeted file-transaction tests passed in isolated CI
`47214149793` and in the existing Codespace before archival.

Completed archival was verified by the installation's pre-mutation gate:
17 committed archives, matching archive/source hashes, absent unpacked sources.
Free space increased from about 84 MiB to 1,446,813,696 bytes before installation;
the original installer's own capacity guard then passed. After installation,
470,822,912 bytes remained before the later host-cycle backup.

### Restore a packed diagnostic file

Receipts and archives stay privately in
`/home/codespace/.local/state/opencode-file-archives/<source-path-sha-prefix>/`.
Read the exact `journal.json` and verify `archive.tar.gz` against its
`archive_sha256`. Require a committed `archived` state; confirm the exact source
path, original record and sufficient free space. Never overwrite an existing
source. A restore is a separate scoped operation, not a general extraction.

Under the same controller/guardian coordination and an exclusive parent boundary:
stream the single regular member named `basename(source)` into a new temporary
file on the source filesystem using `O_CREAT|O_EXCL|O_NOFOLLOW`; reject extra
members, links, path traversal and size mismatch. Verify its complete SHA-256
against `record.sha256` before publishing. Restore original UID/GID, mode and
nanosecond mtime from `record`, fsync the file, publish without replacement
(`link` with exclusive destination followed by temporary unlink), and fsync the
parent. Check the restored bytes and recorded metadata again. Restore and verify
the exact parent UID/GID/mode/default ACL from the journal; retain archive and
receipt. Do not use unrestricted `tar -x` as root. Recovery of an interrupted
packing transaction uses the existing `file_pack.recover`; it never overwrites
newer data or restores a database over current user state.

## Kimi and Antigravity preservation scope

MASTER CONTEXT was supplied in the main ChatGPT conversation; it is not expected
to exist as a file in Codespace. Kimi's authoritative repository/branch is
`antonov89-gif/youtube-content-factory`, `unified-content-factory-v8-review`,
commit `461c1f7300d398164bba39261fe52518c14933f8`, PR #1. Arena's preservation
registry is evidence, not a backup or proof that the original media are present.

`/mnt/agents/output/` belongs to Kimi's original cloud environment. Its absence
in Codespace is expected. The exact originals of the space scenes, planets,
dragon and architecture commit `ab13833` remain unlocated; they are **not declared
lost**. No replacement scenes were created. Arena's independent external search
and integration preparation were not duplicated. Local Git/memory-reference
audit is separate and read-only; filenames or reports do not prove authorship
or constitute complete original creative projects.

The additional live local provenance audit [47230334277](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47230334277) completed successfully. It inventoried six local Git repositories (refs, uncommitted/ignored status and local resolution of `ab13833`) and 354 shared-memory text/JSON files across seven snapshots. No local `ab13833` object was resolved. The seven matching memory files were copies of a previous independent-audit document, not identified original media. No matching creative archive filename was found in the bounded walk. These results do not search Kimi's external cloud, exhaust archive contents, or establish that original media are lost. Private report SHA-256: `19ae3d5c4d90a91747703305bab8ab248bd2f24629b2f0601633ff2953fcf172`.

The previous bounded private preservation audit `47184318953` retained manifests
of all eight diagnostic trees and 4,767 local candidate file hashes. The chosen
single-file packing did not recursively delete any creative project or diagnostic
tree and did not require pretending the registry was a complete media backup.

The next-day catalog-origin run `47305562319` started the naturally stopped existing Codespace through the authorized free-quota channel and reached SSH. Its first probe, roughly 13 seconds after SSH readiness, found no 4096 listener and stopped. This is not a second deliberate stop/start test (no stop request was issued), and it is not treated as proof of stable autostart. A bounded read-only follow-up preserves the existing guardian/startup logs even if the listener is absent; no manual guardian restart, reinstall or model call is used to hide the result.

The next-day follow-up [47306098482](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47306098482) confirmed healthy native startup without a manual guardian invocation: listener PID 731, unchanged guardian/entrypoint hashes, authenticated FreeLLMAPI models GET 200 with 329 catalog entries, and health 200 for both FreeLLMAPI and OmniRoute. The initial absent-listener probe was earlier than service readiness; no new persistent startup repair was applied, and the untimestamped log does not prove exact startup latency. Model inference calls remained zero.

The native later cache SHA is `c2a74016b15368c140e5081974363b0c635be935762ed7f393a2fd2614ca614f`; the initial installation snapshot remains `eded7d2791e6531c31799823cdd3444001f826198c50a170705a3f98fb5455a2`. All changed-provider IDs were unconnected, connected/default models were unchanged, and the diagnostic did not write the cache. It is nevertheless incorrect to attribute all API changes to native catalog refresh: the literal fast-model data already differs from generated aliases. See [PROVIDER-COLLISION.md](./opencode-provider-collision-review.md) for an independently reproduced one-line source proposal. This proposal is review-only; the signed package is not rebuilt or replaced. Full strict provider preservation is still a gate, with prices retained in the evidence. The isolated source tests do not substitute for full regression tests of a future binary.

## Remaining limits before declaring the whole factory ready

At the post-install checkpoint OmniRoute health was 200. FreeLLMAPI `/v1/models`
returned 401 (a protected listener, not authenticated inference proof). Gateway
4097 and optional Factory MCP 7801 had no listener. The saved gateway public
approval window had expired; it was not extended, and neither port visibility
nor authentication was weakened. Actual Safari access and Google Hub Relay
presence require separate evidence; a localhost health check is not that proof.

The full Antigravity / free-model / video integration sequence remains gated on
stable core startup and each prepared package's own compatibility, license and
verified zero-cost API conditions. No model/API inference was purchased or
invoked by these tests; no financial setting was changed. Existing paid-use
blocking and the owner's zero-dollar/free-quota-only authorization remained in
force.

## Rollback boundaries

The signed installation retained the original stock managed executable under
the successful operation's `binary/opencode.original`; do not copy it manually
over a running executable. Use the already reviewed owner-confirmed fenced
rollback procedure, which first proves idleness, takes a fresh backup of the
**current** database/files, verifies the stock hash
`aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`,
stops only the matching server and validates state after atomic binary rollback.
The npm original and its two hard links must remain unchanged. Never restore
an old SQLite image over the newer diagnostic session or subsequent user work.

Private reports and database/memory backups stay in Codespace. Only encrypted
diagnostic metadata was returned through Actions; credentials and raw private
database contents were not published.

## Review commits and validation additions

* `298c78019088d274db4e5fb04ce19b9479e1bacf`: successful signed installation and protected post-install evidence.
* `b60d192c55df37394c60c165d3fd69cf3e06b5fc`: native shell, concurrent `/command`, SSE and ticket WebSocket tests.
* `6252a30b356b5db6b461f3000b0275258d4eca94`: one host handoff, fresh backup and keeper EOF tests.
* `a6393d31e2762138a9488a0d2d525c2260e99800`: read-only local provenance search.
* `751b5555cf1e955a559db14e1c19ddc017ecdedc` and `b0ce57b6693ccc0d0197ffb6802dd88d16b06127`: precise cold-field/catalog/startup diagnostics.
* `da7f07b3e4052e9111f3119b776a06784dc84290`: preserve this checkpoint in AGENTS.md, retire the consumed host-cycle workflow, propose the isolated alias-collision fix and add passive current-state verification.

The proposed one-line patch SHA-256 is `86a21e8884e035d29f2eb92a1f0e838742d45f26f94e5c85e1f3fdabac51769b`. Sixteen scoped source-level assertions passed in isolated CI `47307892677`; this is not a new built binary or full SDK regression result. Retirement run `47307892698` skipped both jobs and issued no host operation. The standalone old metadata collector's future code now exits nonzero on a stopped enclosed verification rather than presenting a green collection result as a passed gate.

## Latest passive verification: 2026-12-04 09:35 UTC

[47307892693](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47307892693), code commit `da7f07b3e4052e9111f3119b776a06784dc84290`, passed with the explicit status `core-passed-catalog-gate-separately-blocked`. Private report SHA-256: `5a4feed9996aa9d61374b3c81608a4d738cdf8e974a9e010b595c9955020c01c`.

The current actual `/proc/731/exe` hash matches the signed package. One serving process, owner UID 1000, mode 0755 and link count 1 were confirmed. Web root returned HTTP 200, `text/html`, 2,884 bytes; authentication remained 401/200. All session/history table hashes and protected file hashes still matched the fresh cold backup, with 136 sessions and seven snapshots. There were zero unfinished tool calls and zero queued inputs. All ten contexts returned successful PTY, command and status responses; all four accessible contexts retained the 17 Skills, seven agents and connected MCP. Two SSE connections received events. FreeLLMAPI and OmniRoute health returned 200. Gateway 4097 and optional Factory MCP 7801 remained absent. No live database writes, model invocation or manual guardian launch occurred during this verification.

The owner's Safari check remains pending. The one-line provider proposal is not installed and no revised binary exists. New packet compilation/signing would change the approved artifact identity; the owner must separately authorize that candidate. Any later installation also needs its own reviewed artifact SHA, complete regression evidence, fresh capacity/backup checks and separately authorized maintenance. The old package, old signed control versions, all previous backups and restored historical tool states remain intact.
