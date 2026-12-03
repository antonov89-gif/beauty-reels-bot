# Managed OpenCode: deployment checkpoint and lifecycle review

Recorded 2026-12-03 UTC. This is a blocked deployment checkpoint, not an installation success report.

## Immutable inputs

- Approved bootstrap procedure: `5715903740a571f8b1fe2452b09d768cd6c5f378` on `chatgpt/opencode-stability-engine-review` (unchanged).
- Managed-transition controller tested at `2242d21a80a29198910a05803cf51044438b83c6` on the existing `chatgpt/opencode-archive-diagnostic` branch.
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
| Lock conflict and check/start race | `controller.lock`, guardian lock and startup lock exist independently; atomic ELF helper takes its own maintenance lock | A shared exclusion protocol between guardian, controller and independent recovery is still required before final concurrency clearance |
| Incomplete recover-services | Existing recovery entrypoint invokes existing OpenCode, FreeLLMAPI and OmniRoute guardians | Gateway and any installed Factory MCP/Relay need independent readiness/startup verification |

## Required lock/recovery closure

Current CI proves sequential transactions and independent keeper recovery. It does not yet prove that a concurrent guardian cannot enter the server-stop/binary-switch interval. Do not describe the current test set as proving that stronger property.

The minimum acceptable addition should reuse existing locks and guardian, rather than introducing another supervisor:

- Hold exclusion through validation, stop, switch, startup and recovery; merely testing a lock and releasing it before launch is insufficient.
- Define one acquisition order across startup, controller, guardian and binary maintenance. Do not leak launch locks into long-lived child servers.
- Include the independent keeper in the exclusion/reconciliation protocol after controller death.
- Interpret journals using actual executable, process identity, commit/recovery evidence and backup integrity. A missing result file alone is neither rollback authority nor proof of safety.
- Permit ordinary startup after a confirmed recovery; unresolved or conflicting evidence must block only the affected operation.
- Add real concurrency/fault tests before changing production startup components, and retain all previous regression coverage.

The full proposed Lifecycle Engine is not currently justified: the existing startup chain already addresses most listed root causes, and the unavailable kit cannot be audited. This is a decision to avoid a blind replacement, not a rejection of specific unseen code.

## Remaining admission conditions

1. Resolve the seven unfinished works through an explicitly safe work-recovery procedure; do not falsify their state to satisfy the maintenance gate.
2. Close and test the guardian/controller/keeper concurrency issue above.
3. Obtain a successful fenced migration and full verified backup, then run the approved signed-package installation and required regressions.
4. Only after successful installation and no unfinished work: perform the one authorized ordinary Codespace stop/start, verify the running managed path and SHA, authorization 401/200, all-context PTY, command/SSE/MCP, services and preservation manifests.
5. Keep gateway authorization, private port visibility and expiry enforcement. A server health probe is not Safari validation. A real iPhone/Safari check remains an owner action.
6. Start the three separate Arena integration stages only after base stability is established; do not enable paid or unverified routes.

No additional confirmation to perform read-only diagnostics is needed. Existing installation/cold-cycle authorization remains recorded, but cannot override the mandatory no-unfinished-work condition.
