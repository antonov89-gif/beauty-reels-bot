# Approved live operation: preserved state, installation blocked by disk capacity

Approved review: `617de216a20a632b3cf234698ac6ded236d2d4f2`.
Existing Codespace: `special-halibut-777qqxv64w662xqgv`.
Review branch: `chatgpt/opencode-archive-diagnostic`.

## Verified outcomes

- Managed stock migration **47159877326** passed: 135 sessions, managed path
  `/home/codespace/.local/share/opencode-managed/opencode`, original npm binary
  retained with two hard links. Guardian SHA-256:
  `536b0a704c69f4d2be37fb10f6ef8e4be02ae9bc00e6bc4f281cb2942eb720f0`.
- Signed installation **47161220197** verified the existing signed artifact but
  failed a process audit after candidate start. The independent keeper restored
  managed stock. Backup and preserved state were independently verified.
- Normal/root read-only diagnostic **47164395225** isolated an unreadable SSH
  daemon cwd. Experiment **47167498795**, using the unchanged strict process
  guard, found one unknown source while SSH connected, and zero unknown sources
  and zero archived references in all three disconnected samples.
- Transport-only commit `caeeef83b66c24539607c1649160bf54ea655317` delays controller
  launch three seconds and result observation ten minutes. Five targeted tests
  passed locally and in the deployment workflow. Runtime guards, locks, fences,
  comparisons, rollback logic and controller timeouts were not relaxed.
- Signed installation **47168548805** passed cold catalog preflight, but stopped
  at the free-space gate **before stopping the original process or replacing its
  binary**. No full fresh file backup was completed in this operation; it must
  not be described as a completed backup or successful installation.
- Read-only result **47169604872** and capacity/preservation report
  **47171251041** confirm original PID **6933** and environment unchanged,
  authenticated health HTTP **401/200**, **135 sessions**, SQLite `quick_check=ok`.
  All session-table hashes and protected file hashes match the complete verified
  backup from **47161220197**. That backup's three checksums also still match.

Currently running ELF SHA-256 (managed **stock**, not the signed patch):

`aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`

Approved signed ELF remains unchanged and has not been rebuilt:

`938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478`

## Catalog evidence

Full warm/cold `/provider` comparison matched, including models, prices and
metadata. Production snapshot SHA-256:

`98e01d2febb212e24cc98f8175eb8f5fbfe76209c63e5a0ceda8976040905216`

Native catalog lease was released. `flags_overridden=false`; original
`OPENCODE_DISABLE_MODELS_FETCH`, `OPENCODE_MODELS_PATH` and
`OPENCODE_MODELS_URL` remain unset. No permanent update-disable flag was added.
The full private preflight diff is 71,728,171 bytes, SHA-256:

`68f25614c6332c46b2c238d7ec4deb80ed164bc17ec004d6a2a5565877f2c253`

## Last complete verified backup, retained inside Codespace

Operation **47161220197**, `~/.local/state/opencode-rollout/47161220197/`:

| File | SHA-256 |
|---|---|
| opencode.db | a9e1be9b24435ee3491bc3f14bcb965278b6f5b5564e578df18d1158b557b177 |
| private-files-index.json | 1f1428d8ae5d1061603c2736dd730b6fbd54f99709d8d04e595be6fe3f2b6c82 |
| private-files.tar | 52b194ab53525408311ec830fe8f9aabfb3dc30dd188a843f583f51058b444f3 |

Verification covers the original protected-file scope, including Skills,
agents, MCP/configuration, memory and complete shared-memory snapshots. No
SQLite restoration or direct row modifications occurred during these operations.
The previously repaired seven tool records were not changed.

## New capacity blocker and proposed archival, NOT applied

Free space measured **87,662,592 bytes** (about 84 MiB). Eight retained diagnostic
fixtures occupy **1,964,015,616 allocated bytes** in `/var/tmp`. These are additional
copies from previous isolated diagnostics; they are not original projects or the
verified maintenance backups. They are currently still present and unmodified.

Read-only dry run **47172353143** streamed each complete tar through compression
without writing archives or removing sources. Estimated compressed total:
**284,366,072 bytes**; estimated space recovered by approved archival:
**1,679,649,544 bytes** (about 1.56 GiB). The private plan remains at
`~/.local/state/opencode-archive-diagnostics/47172353143/report.json`, SHA-256:

`d35635aa72b8fdc201693e01da565d983e49e299b32115f784222b68f244d8da`

Exact proposed source roots, all under `/var/tmp`, ordered to reduce peak space:

| Source basename | Estimated compressed bytes |
|---|---:|
| opencode-state-diff-47109371455 | 18,615,398 |
| opencode-state-diff-47109733608 | 18,615,439 |
| catalog-preflight-gp3mrxyr | 21,740,909 |
| catalog-preflight-3rl036gx | 21,740,076 |
| catalog-preflight-jy0lyp09 | 21,740,935 |
| opencode-state-diff-47110161180 | 37,299,720 |
| opencode-state-diff-47112571036 | 72,240,508 |
| opencode-state-diff-47114326192 | 72,373,087 |

Proposed procedure requires **separate owner authorization** because it replaces
the unpacked copies of retained diagnostic evidence with lossless private
archives. It is outside the approved binary replacement itself:

1. Recheck exact root identities, ownership, process/fd/mount references and all
   relevant locks. Any active or uninspectable source blocks archival.
2. Before each archive, check current free space against its estimated size plus
   at least 64 MiB reserve. Abort safely if the reserve cannot be maintained.
3. Archive one root at a time inside Codespace to an owner-private destination,
   preserving data, modes, ownership, timestamps, ACL/xattrs and links without
   following symlinks outside the source. Keep the source until verification.
4. Verify the full gzip/tar stream, archive SHA-256 and `tar --compare` against
   the unchanged source; preserve a durable receipt and the exact restore path.
   Only then replace that unpacked diagnostic copy with its verified archive.
5. Leave original databases/projects, all maintenance backups, input packages,
   shared memory, snapshots, configuration and authentication untouched.
6. Recheck free space with the original installer capacity gate. The estimate is
   not permission to bypass that gate. Then create a new complete verified
   backup before the separately approved signed installation can proceed.

The isolated archive-format test passed preservation checks and rejected both a
changed source file and a truncated archive. It did not archive production data.
No archive replacement is currently authorized or applied. No private database
or memory content was transferred to an external runner.

## Still pending

Signed patch installation, live post-patch PTY/command/SSE/MCP verification, the
single deliberate Codespace stop/start, complete service recovery checks and
Safari/iPhone testing have **not** been completed. Server health is not a Safari
test. Arena integrations remain gated on stable OpenCode. No extra stop/start,
public port, binary rebuild, paid API or billing-setting change was performed.
