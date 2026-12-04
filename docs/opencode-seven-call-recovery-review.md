# Seven-call recovery: forensic evidence and owner review

**SUPERSEDED FOR APPLICATION:** schema 1 was not applied to production. Its
authorization was paused after a confirmed model-projection defect. See
[schema-2 review](opencode-seven-call-schema2-review.md) for the independently
tested replacement and new plan SHA requiring renewed owner approval. The
historical forensic evidence and original backups below remain preserved.

Production database has not been changed. No original tool command, prompt, model request, ACP launch or render was replayed. OpenCode package 46990012307 was neither rebuilt nor installed.

## Findings

Actions `47086581974` collected private evidence and a verified online SQLite/state backup. The existing Codespace was Shutdown; its already repaired native startup chain launched stock OpenCode pid 189 at 2026-12-03 10:30:04.880 UTC without VS Code. All seven target records predate this container startup. The all-context API states were idle and the durable input queue empty.

The private evidence contains each session ID, part ID, tool call ID, original row timestamps, parent message, original input/partial output, associated user task, process inventory and literal file metadata. This public report deliberately omits private session contents and identifiers.

| Record | Tool / old status | Task and outcome evidence | Classification |
| --- | --- | --- | --- |
| 1 | grep / running | Read-only Code Mode/OpenMontage bridge search; no result persisted | Historical interrupted attempt; result unknown |
| 2 | bash / running | Read Antigravity jetbox_state.pbtxt; requested file is absent | Historical interrupted attempt; result unknown |
| 3 | bash / running | Background ACP launch; only partial output `ACP PID: 9239` survived; old process and temporary log absent | Historical interrupted attempt; do not launch ACP again |
| 4 | bash / running | Copy dependencies and render Animation Pilot; command contains rm/cp and writes video | Historical interrupted attempt; do not replay destructive/overwriting steps |
| 5 | bash / running | FFmpeg writes pilot.mp4; later completed calls document an initially corrupt file and a subsequent good build | Historical interrupted attempt; preserve the later completed artifact |
| 6 | bash / pending | Free Stack continuation after compaction; input is an empty object and raw input empty | Incomplete streamed tool declaration; no executable command to resume |
| 7 | read / running | Read existing recovery startup script; the current file was modified after this old call | Historical interrupted attempt; do not substitute current contents for missing historical output |

None has a current associated executor. This conclusion uses the actual host/container lifecycle and process start times, not age alone. The one unreadable transient process in the sample was the parent of the diagnostic SSH shell, not an old tool execution. No original parent assistant message has time.completed, finish or error; these messages and the overall user tasks are not declared successful or complete.

The raw upstream task text and full per-record identifiers are available only in private reports. A separate owner-facing private Markdown report includes all requested identifiers and timestamps.

## Artifacts and verified backups

The database contains 135 sessions. Full shared memory with seven snapshots was included in the related-state archive, alongside configuration, Skills/agents/MCP directories, project state/checkpoints and known previous-patch roots. Database and related-state hashes matched before and after collection; the archive was verified against its file manifest.

Private directory: `~/.local/state/opencode-archive-diagnostics/47086581974/backup/`.

| Object | SHA-256 |
| --- | --- |
| SQLite backup | `d6f93f2459a997533e0b191287dba988be2ab51e843b55335f611959eb6e4da5` |
| Backup manifest | `e64c44d7d805ca7c93bfcdae7d24f083d94096aca1220b658ba9e72290229551` |
| Related-state archive | `a04b2e3571003568cd1f57855150060ad59d3a5691795c63224b070ac3496153` |
| Private forensic report | `64e32705b037862a8dc89689f3b37ba5d579521d5c425f43468382a81d67adfa` |

Actions `47088314552` separately preserved the Animation Pilot source/artifacts, 50,349,806 bytes, excluding unchanged node_modules/.git. The archive was verified and source hashes matched before/after. This did not render, reinstall or overwrite the project.

Artifact directory: `~/.local/state/opencode-archive-diagnostics/47088314552/artifact-backup/`.

Artifact manifest SHA-256: `43675275a796804e2565ba2d5fa5a4595e0a4858242cbcd78c989346b62ae87e`.

Read-only ffprobe confirmed the existing MP4: 1920×1080, H.264/AAC, 24 fps, 288 video frames, 12.000 seconds, 1,251,159 bytes. This verifies a usable container, not the creative quality or success of the two interrupted attempts. Later persisted tool output records a completed file SHA-256 `d40ba4eda125ee712fd533d8fd453878176c9c20138cba10289fa931b0611b18`; this is historical evidence, not a fresh file hash claim.

## Stock 1.19.6 recovery behavior

Source tag v1.19.6 resolves to upstream commit `f4e363c8295fa90a03dddc451882fffe8fbce357`. The only existing local source edit is the prior PTY patch; none of the recovery code cited here was modified.

- `packages/opencode/src/session/run-state.ts`: cancel acts on the current in-memory runner. With no runner, it only sets idle. It does not traverse and finalize historical tool rows.
- `packages/opencode/src/session/processor.ts`, cleanup: active toolcalls become error with metadata.interrupted=true; metadata/progress is preserved. Cleanup relies on that processor's in-memory toolcall map, lost with the prior instance.
- `packages/opencode/src/session/message-v2.ts`: pending/running historical calls are represented as interrupted tool results for model input; this conversion does not repair their durable rows. Existing partial output is retained for interrupted errors.
- `packages/opencode/src/session/prompt.ts`: recognizes interrupted errors. Starting a prompt/loop would invoke model-driven continuation; it is not a free, deterministic historical repair operation.
- `packages/opencode/src/server/routes/instance/httpapi/handlers/session.ts`, updatePart: authenticated native PATCH validates all three IDs and calls Session.updatePart.
- `packages/core/src/session/projector.ts`: native part updates project the row and append durable events through the event system.

Consequently no automatic safe resume of the lost processes exists here. Native part.update can express truthful interruption without inventing a successful result, executing tools, or writing SQLite directly.

## Exact proposed change, NOT applied to production

Private plan: `~/.local/state/opencode-archive-diagnostics/47088314552/recovery-plan.json`.

**Plan SHA-256: `19f2b5f5c5cd253cdac509456f5f3595d5d14ffd869f77045fec3b9567a6faf9`.**

The plan is restricted to the seven audited part IDs and original wire hashes. It requests seven native PATCH part.update transitions to **error**, with metadata.interrupted=true and a clear error explaining that the execution outcome is unconfirmed. Full original state, including raw pending input, timestamps and partial metadata/output, is retained in metadata.orphan_recovery.original_state and in the immutable original database backup. Top-level tool/call/part/session/message identities and input remain unchanged.

Parent messages, session contents, other calls and creative artifacts are not rewritten. There is no fake finish marker. A terminal failed attempt is not a declaration that the underlying user task was completed. The recorded new end time is reconciliation time, not an invented precise historical process-death time.

The custom replay_allowed=false marker documents intent; it is not a newly enforced OpenCode permission. This procedure never calls prompt, prompt_async, shell, model or tool execution endpoints. Subsequent task continuation must explicitly review preserved artifacts before repeating commands.

Production procedure after separate owner approval:

1. Verify the exact plan hash, source review commit, current stock server/auth identity and all seven before/after hashes. Reject unknown rows or changed parent evidence.
2. Acquire the existing controller/guardian exclusion and admission fence. Check all-context idle state, queued work, PTYs and process evidence twice. Permit only these exact proven historical orphans in the recovery-specific scope; do not modify the global maintenance no-unfinished-work check. Any new active work or ambiguity blocks mutation.
3. Take and verify a fresh consistent SQLite/state/artifact backup under exclusion. Retain the forensic backups above. Never restore an old database over newer data.
4. Use the existing privileged marked-loopback path and original Basic authorization for these seven native PATCH routes only. Record a private per-ID ledger. Compare all seven preimages before the first update and each result after acceptance.
5. On a lost response, read the resulting part; an exact planned after-hash is already applied and must not be resent. On an unknown change/error, stop with preserved originals and ledger; do not overwrite a changed row or restore the database file. A later resume applies only remaining exact before-images.
6. Verify exactly seven terminal interrupted errors and seven append-only native events, unchanged original events/parents/sessions/artifacts, SQLite integrity and authorization. Release admission only with a known protected server state. No installation is authorized by a partial repair ledger.
7. Only then return to the existing signed-package migration/install authorization and the single controlled cold-cycle verification. No model-based task continuation is included in this approval.

The repository currently provides preparation and isolated verification only; there is no workflow that applies this plan to the working database. Separate owner approval is still required before adding/invoking a production writer.

## New isolated tests and results

Final passing Actions run **47089642018**, code **c1fe179c564045c46910701d7bc9348a333f5fe4**.

The verified original installed ELF was copied byte-for-byte into a temporary fixture. A verified private database copy and the exact plan above remained inside the existing Codespace. Tests ran with separate network/PID/proc namespaces, only loopback enabled, a separate HOME/database, no provider credentials and tool permission deny. The working server and working database were not used for PATCH/abort tests. No package rebuild or repeat of the previous installation regression suite occurred.

Passed:

- Actual stock native abort leaves these seven historical records unchanged.
- All-seven optimistic preimage validation refuses stale work before any write.
- Exact native PATCH reconciliation, including injected lost response after the third accepted update.
- Resume and repeated verification issue each accepted PATCH exactly once.
- Exactly seven native part-update events appended; original event rows unchanged; session sequence increments exact.
- Exactly the seven target part rows changed; all unrelated rows/tables, parents and sessions unchanged.
- Original state/history preserved, source database backup and canary artifact unchanged, SQLite quick_check OK.
- Original HTTP authorization remains 401/200 inside the isolated test.

Earlier new-test failures were investigated rather than bypassed: fixture state directories needed private permissions; the initial overly strict comparison correctly detected the native event/event_sequence writes, which are now verified as exactly seven append-only events and matching sequence increments. No production protection was relaxed.

## Privacy and approval boundary

Automatic approval review rejected a workflow that would have copied the full private database to an Actions runner. That workflow was not published or executed. The safer implementation kept the database and isolated copy inside Codespace; only encrypted metadata and non-sensitive test outcomes returned to Actions. No broader transfer authorization is requested.

Production reconciliation, managed-binary migration, package installation, the controlled stop/start and subsequent Arena integrations remain pending. The next required approval concerns only the seven exact interrupted-state transitions above; it does not approve replay of any original tool.
