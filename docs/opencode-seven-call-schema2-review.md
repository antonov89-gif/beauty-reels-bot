# Schema 2: renewed owner approval required

Production reconciliation has not begun. The schema-1 authorization for plan `19f2b5f5...` was superseded by the owner's stop instruction. The production writer main entrypoint now refuses execution; the schema-1 apply and superseded test workflows are disabled. No original tool was replayed and no production PATCH was sent.

## Independent verification of Arena's finding

Source: `antonov89-gif/youtube-content-factory`, branch `arena/cf551804-youtube-content-factory`, commit `9ed1eaf79e47830c25065c9edb6cb96cd278e867`. GitHub branch HEAD matched this SHA when checked. All eight files listed in its SHA256SUMS were fetched at this immutable commit and matched their checksums. The commit is not GitHub-signature-verified; no signature claim is made.

INTEGRATION.md, FINDINGS.md, the schema-2 module, tests and recorded result were inspected. The recorded log contains 48 PASS and zero failures. Those are Arena's independent synthetic-fixture results, not a claim that its fixture is our private database or that we reran its entire suite.

The defect is confirmed independently in exact upstream OpenCode 1.19.6 commit `f4e363c8295fa90a03dddc451882fffe8fbce357`, `packages/opencode/src/session/message-v2.ts`, around lines 343–365:

```
status == error && metadata.interrupted == true && typeof metadata.output == string
    => state: output-available
otherwise => state: output-error
```

This includes an empty string. Schema 1's database transitions were truthful error states, but our earlier verification omitted this model-context projection. That was a semantic gap in the earlier test coverage.

On our actual seven records, exactly **two** have string metadata.output: the partial ACP launch output and the empty FFmpeg output. Arena's fixture has a different affected count; it must not be substituted for our measured count.

## Minimal change adopted

Only the relevant Arena correction was adopted into the existing plan module:

- Remove the top-level metadata.output key when constructing the after-state.
- Preserve its exact value at metadata.orphan_recovery.partial_output, including an empty string or null when absent.
- Retain the complete original_state, which also retains the original metadata/output and raw pending input.
- Set schema=2 and projection=output-error.
- Reject any proposed payload that restores a string metadata.output; validate original state, input, identity and schema explicitly.

All seven before-images, IDs, call IDs, input, original timestamps and error text remain tied to the prior frozen plan. The new plan uses the same planned time.end values and evidence references; this keeps the change limited to recovery metadata. time.end is a planned reconciliation marker, not an invented precise historical process-death time.

No global fs.realPath behavior, installed binary, authentication, models, Skills, MCP or memory was changed.

## New private plan

Path in the existing Codespace:

`/home/codespace/.local/state/opencode-archive-diagnostics/47097448940/recovery-plan-v2.json`

**SHA-256: `d0ab4bad90cb9663a8832e104a6aa50f0ccf65c833e303777a368321467c52b9`**

The previous plan remains preserved as a separate control version at its original path; its bytes were not overwritten.

Before generating the revised plan, read-only inspection of the actual production database confirmed:

- All seven current rows match their original approved before-images.
- Zero rows match a schema-1 applied after-image; zero unknown target rows.
- 135 sessions.

No corrective database rollback or already-applied-row rewrite is needed. The new approval must authorize the seven revised transitions, not reuse the prior authorization.

## Independent tests on the private copy

Passing run: **47097448940**, tested code **c1d3b932a4e910a4921ce5ae8af38e9103fec251**.

The database and its isolated copy remained inside the existing Codespace. The verified original stock ELF was copied for the fixture, not rebuilt or reinstalled. Tests used separate network/PID/proc namespaces, separate HOME/database, only loopback, no provider credentials and tool permission deny. No inference, ACP launch, original shell command or render was executed. Only new schema/projection/transport tests ran; the previously passed full installation suite was not repeated.

Passed:

1. Execute the **exact upstream projection branch**, after Node's built-in TypeScript stripping, on the actual seven schema-1/schema-2 after-images. Whole upstream source SHA-256 was pinned to `b85e4314c68ae466113672e50f20fba622d07bace85e639818f21ed52ee1d166`.
2. Schema 1: two output-available results. Schema 2: zero output-available and seven output-error results, each carrying the intended error text. This tests the model-context preparation branch, without sending a request to a model.
3. Full original state and partial output preserved for all seven. Both empty and nonempty success-shaped metadata.output strings are rejected by validation.
4. A continuously trickling HTTP response cannot evade the absolute wall-clock deadline.
5. An unchanged/unknown read-back after one transport attempt stops without authorizing another PATCH.
6. Apply the exact new private plan through the real stock binary's native API in the isolated copy: seven changed target parts and exactly seven append-only native events.
7. Simulate a lost transport response after the third accepted PATCH; factual read-back recognizes acceptance. No duplicate PATCH/event or tool replay occurs.
8. Original event history, all unrelated rows/tables, parents, sessions, source backup and fixture artifact unchanged. SQLite integrity and HTTP authorization 401/200 pass.

## Bounded transport and retained safety

New shared transport enforces an absolute 15-second HTTP wall deadline, a 5-second socket timeout and a 45-second subprocess bound. The tests shorten these bounds to inject failures. A read-only SQLite result check resolves transport timeout/failure; it never edits SQLite. Only an exact planned after-hash confirms acceptance. An unchanged or unknown row after timeout is not treated as permission to resend because a delayed server operation may still be completing.

The existing controller/guardian lock ordering, independent admission keeper, original authorization, fresh verified-backup requirement, exact-seven preimage scope, per-ID ledger and native-event audit are retained. Unknown outcomes stop without restoring an old database over newer data. The global no-unfinished-work maintenance check was not weakened.

Creation of new private controller files now uses explicit 0600 plus fsync/atomic replacement. This retains strict private-file checks rather than relaxing them after the test temporary filesystem produced an unexpected file mode. Existing authorization/configuration file modes were not changed.

The replay_allowed marker remains advisory metadata. Actual enforcement is the controller's endpoint scope: no prompt, prompt_async, shell, command, model or MCP execution request. Future task continuation must review preserved artifacts/checkpoints.

## Preservation and next boundary

Previously verified originals remain intact:

- SQLite backup SHA-256 `d6f93f2459a997533e0b191287dba988be2ab51e843b55335f611959eb6e4da5`.
- Database/state manifest SHA-256 `e64c44d7d805ca7c93bfcdae7d24f083d94096aca1220b658ba9e72290229551`.
- Complete shared-memory state archive, including all seven snapshots, and configuration/Skills/agents/MCP/project checkpoints retained.
- Animation Pilot source/artifact manifest SHA-256 `43675275a796804e2565ba2d5fa5a4595e0a4858242cbcd78c989346b62ae87e` retained. Original video/render commands were not replayed.
- Schema-1 plan and all prior patches retained.
- Signed package 46990012307 unchanged; no rebuild or installation occurred.

The current production writer remains paused and still has no schema-2 authorization. Renewed owner approval of the new plan SHA is required before preparing/invoking production application. Immediately before an approved application, repeat scoped idleness/executor checks under the existing locks/fence and create a fresh verified backup. Only after the seven verified schema-2 transitions may the previously authorized managed-binary installation and single controlled cold-cycle verification continue.
