# Managed OpenCode: deployment checkpoint and lifecycle review

Recorded 2026-12-03 UTC. This is a blocked deployment checkpoint, not an installation success report.

## Immutable inputs

- Approved bootstrap procedure: `5715903740a571f8b1fe2452b09d768cd6c5f378` on `chatgpt/opencode-stability-engine-review` (unchanged).
- Initial managed-transition controller tested at `2242d21a80a29198910a05803cf51044438b83c6`; final concurrency/recovery and managed-target revision tested at `7cf5a7eb82967161132499849e833f07965346a8`, on the same existing `chatgpt/opencode-archive-diagnostic` branch.
- Existing signed package: Actions `46990012307`, OpenCode 1.19.6, SHA-256 `938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478`.
- Original npm ELF: SHA-256 `aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`; two hard links, owner uid 1000, mode 0755.
- Intended managed target: `/home/codespace/.local/share/opencode-managed/opencode`.

No binary was rebuilt, package reinstalled, public port opened, financial setting changed, or provider inference requested.

## Completed isolated tests

Actions `47022507373` and the test job of `47023202179` passed using the actual original and signed candidate ELF in isolated network/PID namespaces:

1. Verified package digest, GitHub attestation and version.
2. Rollback after guardian change, original process shutdown, and managed process startup.
3. Independent keeper recovery after controller death.
4. Successful byte-identical managed-copy transition, with both npm hard links unchanged.
5. Unchanged approved installer applied the signed candidate to the managed target.
6. Guardian selected the managed binary and refused a policy mismatch without npm fallback or stopping the healthy server.
7. SQLite contents, 135 fixture sessions, Skills and seven complete shared-memory snapshots remained unchanged through successful transactions and rollback tests.

These are CI results. They do not establish installation, mobile access or a cold Codespace restart in production.

Actions `47024795406` additionally proved that seven unfinished durable tools block migration before journal, backup, managed copy or shutdown, without changing the database. Actions `47025547960` proved the first concurrency/journal hardening version. Actions `47025947164` passed the authenticated keeper-closure revision (`771f4875...`).

Final full isolated regression Actions **47026420364** passed at `7cf5a7eb82967161132499849e833f07965346a8`, including signed package verification, all migration/rollback/concurrency/startup reconciliation scenarios above. The additional unprivileged policy unit test `python3 -B tests/test-managed-admission-policy.py` passed locally: an attempted npm target is rejected before any privileged command. That unit test is preserved separately; it is not presented as a real Codespace operation.

## Production gate: no mutation started

The migrate job of Actions `47023202179` stopped at:

```
Unfinished work: 7 tools, 0 inputs; no work interrupted
```

The early gate runs before journal creation, admission fencing, backup, guardian replacement, managed copy creation or server shutdown. A new full consistent installation backup was therefore not created; existing backups were retained.

Narrow read-only diagnostic Actions `47023934797` confirmed:

- Exactly 135 sessions; SQLite `quick_check = ok`.
- Seven shared-memory snapshots.
- One OpenCode server, pid 7456, still using the original npm ELF with two hard links.
- All API context states idle, but six durable tool records `running` and one `pending`.
- These records date from 2026-11-29 through 2026-12-02. Their assistant messages have no completed/finish marker. Age and idle API status do not prove they may be discarded.
- Zero queued inputs.
- The managed executable does not exist yet.
- All three rollout directories contain only `result.json`; none has an unfinished `journal.json` or mutation/backup record.
- No kernel-held controller, guardian or startup locks at the diagnostic instant. This observation is not a concurrency guarantee.
- No Browser Gateway process at the diagnostic instant.

Private metadata report:

`~/.local/state/opencode-archive-diagnostics/47023934797/report.json`

SHA-256: `836007fcb1af234938f454c8227422981af58e975531541fe86c359c51a81bd6`.

The report omits prompts, tool arguments/output, session titles and credentials. Its detailed metadata is transported only encrypted. No tool state was rewritten or cancelled. No old database was restored over current data.

## Arena availability and comparison

The requested `codex-handoff/opencode-lifecycle-engine/` directory was absent in both the repository default branch `main` (`af27ac48e46dc90b98291a89ff76b347b4df0346`) and current PR #3 HEAD `f823ac426e6b73a90eea111fcb18e8cd6b412654`. Both Git trees were complete (`truncated=false`) and contained no matching path. The direct directory API returned 404.

Consequently the proposed files, SHA256SUMS, patch and claimed tests could not be independently authenticated or executed. No content from that unavailable kit was integrated; PR #3 was not merged. The owner's list of findings was used as a review checklist, not as proof that an unseen implementation is correct.

| Finding supplied by owner | Existing implementation/evidence | Remaining action |
| --- | --- | --- |
| Fake user-systemd success | Native existing ssh-init chain and existing guardian used; no dependency on the shim | Verify once during the authorized cold cycle |
| No container startup hook; interactive Bash dependency | Existing recovery entrypoint invoked from existing container init; duplicate interactive calls removed | Cold cycle pending |
| Incorrect ss exit-code check | Existing entrypoint replaced false-positive listener test with protected health | Already repaired; no duplicate patch needed |
| Missing NVM PATH | Existing guardian and recovery entrypoint load the existing NVM runtime | Already repaired and CI tested |
| No readiness before bootstrap | Dispatcher proves SSH; controller proves authenticated health and all-project idle | A bounded health readiness wait remains a useful controller improvement; do not treat SSH as service readiness |
| Two hard links | Approved singly-linked managed copy; strict original installer link-count check unchanged | CI proven; production blocked by unfinished work |
| Lock conflict and check/start race | Review revision adds shared exclusion across existing controller, guardian and keeper; atomic ELF helper retains its maintenance lock | Additional real CI concurrency tests below; production deployment remains blocked by unfinished work |
| Incomplete recover-services | Existing recovery entrypoint invokes existing OpenCode, FreeLLMAPI and OmniRoute guardians | Gateway and any installed Factory MCP/Relay need independent readiness/startup verification |

The prior production startup repair was Actions `47017399370`, source `f567e5b657bca2003abd5a58a730cb7c572d69d9`. Its private verified backup remains in `~/.local/state/opencode-startup-backups/47017399370/`, manifest SHA-256 `eed42ef69b03b7283eec7990f013ac82090114c60fc66457961155cf6bd2e9a4`. No additional production startup change was made during the blocked managed transition.

## Required lock/recovery closure

The original sequential tests did not prove concurrent guardian exclusion. The review revision adds the following narrowly scoped changes, with no new engine, daemon or keepalive:

- Lock acquisition order: existing caller startup lock (when present), controller lock, guardian lock, atomic binary maintenance lock. Operations fail without mutation when exclusion is unavailable. Guardian holds controller and guardian locks through readiness; both descriptors are closed in the launched server.
- The independent privileged admission keeper holds the existing guardian lock throughout fencing, stop/switch/start, rollback and rule cleanup. Controller or SSH death therefore does not release guardian exclusion before keeper recovery.
- Before launching a new process, guardian checks private transaction evidence and the actual hash for the latest confirmed outcome per executable. A durable commit may legitimately lack a final result; unresolved journals refuse launch. It never restores an old database or copies an old binary merely because a result is missing.
- After verified rollback, keeper writes and fsyncs `keeper-closed.json` only after protected authenticated health. This survives a generic controller result or missing controller result and permits ordinary startup after confirmed recovery. A generic blocked result alone is not recovery proof.
- Successful historical transactions cannot force their older version over a later confirmed installation.
- The package binary and approved bootstrap controller remain unchanged. The review workflow stages the original helper sources from `571590...` plus the independently tested admission-keeper change; migration stages the same keeper revision.
- Keeper refuses every actual binary version switch outside `/home/codespace/.local/share/opencode-managed/opencode`, before installing a fence or allowing mutation. The byte-identical initial path migration is a separate operation.

Real CI checks now cover an already-held guardian lock, attempted guardian startup during the stopped-server interval in both migration and installation, three simultaneous ordinary guardian starts, one resulting managed server, no inherited launch locks, committed journals without results, unresolved journals, wrong actual hashes, confirmed rollback and historical/latest-version reconciliation. The original rollback and independent-keeper tests remain included.

This has not been deployed to production. Killing both controller and independent keeper together, stopping the host mid-transaction, or external mutation of recovery evidence is not claimed as a successfully recovered scenario; unknown/conflicting evidence requires safe recovery rather than an automatic assertion of health.

The full proposed Lifecycle Engine is not currently justified: the existing startup chain already addresses most listed root causes, and the unavailable kit cannot be audited. This is a decision to avoid a blind replacement, not a rejection of specific unseen code.

## Remaining admission conditions

1. Resolve the seven unfinished works through an explicitly safe work-recovery procedure; do not falsify their state to satisfy the maintenance gate.
2. Require passing evidence for the final keeper-closure/concurrency revision above before deployment.
3. Obtain a successful fenced migration and full verified backup, then run the approved signed-package installation and required regressions.
4. Only after successful installation and no unfinished work: perform the one authorized ordinary Codespace stop/start, verify the running managed path and SHA, authorization 401/200, all-context PTY, command/SSE/MCP, services and preservation manifests.
5. Keep gateway authorization, private port visibility and expiry enforcement. A server health probe is not Safari validation. A real iPhone/Safari check remains an owner action.
6. Start the three separate Arena integration stages only after base stability is established; do not enable paid or unverified routes.

No additional confirmation to perform read-only diagnostics is needed. Existing installation/cold-cycle authorization remains recorded, but cannot override the mandatory no-unfinished-work condition.

## Changed review files

- `.github/workflows/opencode-managed-path.yml`: isolated tests, separately gated managed transition and installation actions.
- `scripts/opencode-managed-transition.py`: byte-identical migration, managed guardian selection, shared locking and startup journal reconciliation.
- `scripts/opencode-bootstrap-maintenance.py`: recovery adapter for the migration only; the approved controller is fetched unchanged as `opencode-bootstrap-approved.py`.
- `scripts/opencode-admission-fence.py`: guardian exclusion retained by keeper, authenticated durable recovery closure, managed-target restriction.
- `scripts/dispatch-managed-transition.sh`: immutable original helper inputs and tested keeper staging.
- `scripts/opencode-maintenance-preflight-inspect.py`: narrow private read-only work/lock/transaction metadata diagnostic.
- `tests/test-managed-transition.py`: actual ELF migration, no-unfinished-work gate, concurrency, rollback and startup reconciliation tests.
- `tests/test-managed-admission-policy.py`: unprivileged negative test for the npm-target prohibition.
- This checkpoint report.

No production task, session, memory, model, provider or authorization file was changed by this review work. The disposable fixture inserts/deletes in the CI test never run against the Codespace database.

## Source checksums for the final tested code

| File | SHA-256 |
| --- | --- |
| `scripts/opencode-managed-transition.py` | `fb737fb5f7220f5c07e914d1a62631cd25219937bc60de343460eacbd8912813` |
| `scripts/opencode-admission-fence.py` | `ed8fc626953d1a7546d1bb08c8a8e3d680d25166283f2de2efdf4c7bd4dd4acb` |
| `scripts/dispatch-managed-transition.sh` | `decee5f52f83dfbe7a2e50b02f63cceea5aaab286946849d8652e268f02aaac8` |
| `tests/test-managed-transition.py` | `bdd0922ac1e0d0952aaa0242af059c3610cc76eeee5ce53f1994d89dc355e3e6` |
| `tests/test-managed-admission-policy.py` | `62c88fc54f8b9412dd4608945e80947a59f07cb988707da489e051d86b7692c0` |

Prepared managed guardian SHA-256: `536b0a704c69f4d2be37fb10f6ef8e4be02ae9bc00e6bc4f281cb2942eb720f0` (generated and tested, not installed). Live repaired guardian remains `0128e0101c7199d5828bea7b41b24685298624b86f78e9e84b4c8563f3c9058d`.
