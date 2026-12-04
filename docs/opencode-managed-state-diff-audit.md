# Managed-copy state preservation audit

Review branch: `chatgpt/opencode-archive-diagnostic`.

## Finding and decision

The historical failure in run **47105817490** is **not reproduced**. No data-loss defect in the copied ELF has been demonstrated. Its exact differing API field cannot be reconstructed: the old controller kept neither the API baseline nor the failed candidate snapshot, and raised one error for three independent comparisons.

This missing diagnostic evidence is a confirmed controller defect. The minimal correction adds durable owner-private evidence **before** the preservation gate and recovery. It does not relax any comparison, remove a field, change an authorization rule, or modify the executable.

Production remains on the original npm executable. The signed package **46990012307** has **not** been installed by this audit. No production stop/start or second managed-path transition was performed. Installation remains paused because the requested exact historical root cause has not been established.

## Exact comparison

The existing controller compares:

* `/session`: sorted session IDs for each existing directory/workspace context.
* `/agent`: all named agent fields, with the previously reviewed sorting of consecutive commutative `external_directory:allow` runs. Deny boundaries remain significant.
* `/skill`: every named Skill's complete API value, including content and location.
* `/mcp`, `/config`, `/provider`: complete JSON values; array order remains significant.
* SQLite: all columns of `session`, `message`, `part`, `todo`, `session_message`, `session_input`, and `session_context_epoch`, using ordered row hashes and counts. This includes every saved tool-call state, not just session IDs.
* Files: the existing complete protected manifests, including memory/snapshots, physical Skills, projects, configuration, previous patches and the explicitly expected guardian change.

Missing directories remain covered by the existing archive/idleness procedure and complete session-table comparison. Other SQLite tables are present in the full online backup; the existing seven-table preservation digest was not expanded or described as a whole-database digest. This audit changes neither that procedure nor the prior schema 2 and built-in Skill fixes.

## Minimal diagnostic patch

`scripts/patch-opencode-state-diff.py` applies exact, fail-closed anchors to the existing controller. It leaves the three preservation conditions intact. It is staged and exercised by the isolated diagnostic workflow; it is not deployed to the working server.

Private evidence includes:

* `state-before-api.json`, `state-after-api.json`: complete raw endpoint responses, query/context, HTTP status, duration; partial responses and error class survive a failed GET.
* `state-before-launch.json`: HOME/XDG/PATH and other environment values, cwd, argv, physical executable, process limits/status.
* `state-diff.json`: endpoint, context, project/session mappings, JSON Pointer field, expected/actual value, classification; independent file and database differences, and both launch snapshots.
* On a durable database difference, an online `state-after.db` image and per-row/per-field diagnostics with session and tool-call IDs. These images never leave Codespace.
* `state-diff-failure.json`: the failure recorded before recovery.

Files are atomically written with mode 0600 in validated 0700 directories, flushed and fsynced. Symlink targets and non-private parents are rejected. Reports remain outside backup sources. Full private responses, environment values, memory and credentials are not published in this repository or as Actions artifacts. A narrow report is RSA-OAEP encrypted for transport through Actions logs.

## Reproduction and provenance

Real installed ELF:

`aab0a58cd7fc5a1f17495b76c08e79989d331653d8b63156aca2f6e9e36d1173`

It was executed from both its original npm path (`st_nlink == 2`) and `/home/codespace/.local/share/opencode-managed/opencode` (`st_nlink == 1`). The signed target is unchanged:

`938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478`

No binary was rebuilt or reinstalled. Source inspection used OpenCode 1.19.6 tag commit `f4e363c8295fa90a03dddc451882fffe8fbce357`. `packages/core/src/global.ts` and `packages/opencode/src/config/paths.ts` derive data/configuration paths from HOME/XDG/project context. `process.execPath` is used by installation-method/update detection; the tested relocation did not change the compared API or durable state.

The private reproduction used mount, PID and network namespaces inside the existing Codespace. HOME/workspaces had read-only lower views and bounded tmpfs COW layers. An online SQLite backup was materialized with private WAL/shm files. Original absolute paths, uid/gid, HOME/XDG/PATH, cwd and launch arguments were retained. Only loopback was available; no model inference or tool execution was requested. The full controller test used the real admission fence, locks, consistent backups, stock managed copy and preservation checks. Its backups and evidence persist in a private directory outside the temporary COW layer.

The first two fixture attempts stopped before starting OpenCode because of nested-overlay upper support and SQLite sidecar materialization. These were fixture prerequisites, not successful reproduction runs. Both verified the working host was unchanged.

## Evidence

| Run | Result |
| --- | --- |
| [47110161180](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47110161180) | Original/managed cold captures plus bounded later samples: nine comparisons, zero API differences; all seven durable table snapshots identical; host PID/start identity, source executable identity and session-table snapshots unchanged. |
| [47111615077](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47111615077) | Read-only current host versus both private captures: zero differences. Eleven targeted diagnostic tests passed. |
| [47112571036](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47112571036) | Exact managed transition, including admission fence and full backup, passed only inside the private namespace: 135 sessions; zero API, database or protected-file differences; original two hard links preserved. |
| [47113567865](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47113567865) | Original application-log window 12:27:20–12:29:15 UTC captured privately: 138 entries. Existing ENOENT/realPath failures concern missing PTY directories; FFF rejects root/home or missing paths; config compatibility warns about native MCP fields. None identifies the lost comparison field. These messages were not treated as proof of a different root cause. |
| [47114326192](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47114326192) | Private fault-injection regression: one synthetic change in the in-memory comparison input was rejected by the unchanged preservation gate. All nine assertions passed: exact diff, report/failure evidence written before recovery, original process restarted, authenticated health, database/files unchanged and original hard links unchanged. The working host was unchanged. |
| [47115107483](https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/47115107483) | Read only already-captured environment/resource facts; no endpoint probes or regression reruns. |

The eleven targeted tests cover strict field/type/array comparison, endpoint and identity diagnostics, fsynced private files, symlink/permission rejection, failed GET capture, exact database row/tool-call identification, strict patch anchors, and evidence ordering before the gate/recovery.

The injected difference was `/config`, project `global`, field `/diagnostic_fixture_only`, expected absent, actual `intentional-preservation-gate-test`, classification `unexpected-field`. Its associated real session IDs remain in the private report. This is explicitly synthetic test input, not the missing historical production difference. Neither the remote API configuration nor any database row was edited.

Each of the four available contexts retained **17 Skills**, **7 agents**, built-in `customize-opencode`, and one MCP connection reporting `connected`. That is an inventory/status result, not a test of MCP tool execution. All protected-file comparisons were empty, including the complete shared-memory snapshot scope.

Environment, cwd and argument tails matched exactly between the two private processes. The complete limits matched between those processes. Compared with the current host, the fixture's sole limit difference was `Max core file size`: host soft/hard `unlimited/unlimited`, fixture `0/0`. This is retained as a reproduction limitation; no host limit was changed. No process crash was observed, and it was not declared the cause of the historical failure.

Initial full project/API captures took 7.831 s for the original and 6.612 s for managed stock. Later captures took 3.710–4.988 s and produced identical data. The 2 s/8 s waits were additional bounded waits before later captures, not guarantees that every component finishes initialization that quickly.

Private locations:

* `~/.local/state/opencode-archive-diagnostics/<run>/`
* `/var/tmp/opencode-state-diff-47110161180/`
* `/var/tmp/opencode-state-diff-47112571036/transaction/`
* `/var/tmp/opencode-state-diff-47114326192/transaction/`

SHA-256 of the exact-transition private result: `9bc45bfe8506304f578475881bd2e4ff4642fe2f42c504629b31c5fcab79f9f7`.

SHA-256 of the host-versus-copy detailed diff: `22d4d6986efd0568b110bf20d96c750e0529bdd5d68a2567556d9a1e5da954b5`.

SHA-256 of the captured historical application-log window: `7f431d9d221dfd02d6d8c827531c7c5e8dedd5d73d2b1e174580a3e83a98e906`.

SHA-256 of the private injected-failure/rollback result: `e3aa9fe9d358cb9d0e156d6be8a8ed3188f2ac7bbfbe6d1ac451582c9f71b22a`.

## Remaining limit

The pre-rollback API values from the original failed transition are unavailable. Cache staleness, ordering, initialization and resource differences must not be declared the historical cause without their exact differing values. Current cold/warm captures and the exact private transaction all agree; that is evidence against a reproducible location-dependent preservation failure, not proof of historical causation.

The namespace has no internet/relay access. Its matching current API snapshots do not establish end-to-end functionality of external MCP/model services, Safari access or the signed target. Those installation checks remain pending. No further working-server intervention is justified by this report alone.
