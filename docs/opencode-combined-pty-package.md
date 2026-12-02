# OpenCode 1.19.6 combined package: deployment review

Build source: d224247d3eb13ef52a10d114df48c66631fff440
Workflow: https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/46990012307
Artifact: opencode-linux-x64-1.19.6, ID 15664561285
Binary SHA256: 938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478
Artifact zip digest: cfd18a66ad8d1b1608e58f777d40f17fde559a6edb908070ad58176bd85f636a
GitHub attestation: https://github.com/antonov89-gif/beauty-reels-bot/attestations/75479889
Control package 46925470245 is retained separately and was not overwritten.
Its binary SHA256 is 14d32b958639856404960d8428c6e1024652d3612240a79cc565ec28758c88de.

## Implementation

The original interrupted-instance-cache patch remains unchanged and is applied
first. Additional patch patches/opencode-v1.19.6-pty-lazy-list.patch
(SHA256 eaa9ea7ab0567021be782af2b6e899e762913579e9d5e05a25da61e1abb26643)
changes only the legacy PTY list handler and its Effect import.

RcMap.has(locations.rcMap, ref) checks whether the location resource exists.
No resource means no PTY service has been initialized in that location: the list
does not acquire location services merely to discover their empty initial state.
Existing resources, including pending acquisition, use the unchanged scoped
service path. Errors from that path are not caught or converted into empty
lists. No filesystem existence test or realPath change is introduced.
If a cached resource expires between the check and acquisition, normal acquisition
and its error semantics still apply; the handler does not hide uncertainty.

## Validation

Run 46990012307 succeeded:
- 11 Python unittest checks.
- New compiled-binary PTY tests: cold missing directory without creating it;
  unauthorized listing denied; concurrent isolated directory sessions; cancelled
  listing clients; retained terminal in deleted directory; two real WebSocket
  reconnect handshakes; command/MCP/SSE availability.
- Existing cancellation regression: stock returns persistent 499; combined binary
  returns 200 after cancellation.
- Existing long shell regression: /command returns 200 while shell is still
  running and shell completes.
- 54 OpenCode tests across seven files: instance state, authorization, instance
  route auth, events, sessions, prompt_async context, MCP. Zero failures.
- Embedded offline model catalog remains identical to the original executable.
- GitHub OIDC provenance attestation signed and published after tests.

The older Arena context-resolution process scan test previously failed closed in
hosted CI because two /proc sources were unreadable. This package run does not
claim that standalone test is now passing. No production restart occurred.

## Required backup scope and installation procedure

Use only existing special-halibut-777qqxv64w662xqgv. Keep ports/auth unchanged.
Before any server replacement:
1. Existing live checks must prove all contexts idle, no active PTYs, pending
   inputs or unfinished tools. Resolve the archived provenance confirmation from
   actual evidence and owner review; never fabricate a confirmation.
2. Create a fresh consistent SQLite backup and record the complete session ID
   set, at least the previously observed 135 sessions. Preserve any new sessions.
3. Both backup-opencode-instance.py and rollout memory_roots now automatically
   include the complete /workspaces/.arena-shared-memory tree, all seven observed
   snapshots and any additional snapshots. Preserve project state/AGENTS.md,
   config, 17 observed Skills, seven agents, MCP, previous patches, original
   executable and exact launch environment. Review backup manifest coverage and
   hashes before replacement.
4. Select workflow opencode-codespace.yml on the review branch, action check,
   package_run_id 46990012307 and the binary SHA256 above. The existing verifier
   verifies artifact hash, version, source digest, signer workflow and attestation.
5. Only after check and backup pass, request explicit owner approval for the
   concrete package and normal managed restart. Then action apply uses approval
   I-APPROVE-OPENCODE-APPLY and the same package coordinates. Do not dispatch apply
   merely because package tests passed.
6. Existing controller snapshots baseline, requires idleness again, replaces the
   executable under its maintenance lock, restarts with saved environment and
   verifies state. Compare full session IDs, memory/assets/configuration hashes,
   Skills/MCP, auth 401/200, command and PTY behavior.
7. Mandatory postchecks failing must use controller rollback, preserving new user
   work. Record the apply operation/run ID.

Rollback from iPhone: same workflow/branch, action rollback,
backup_run_id = the recorded APPLY run ID (not build run ID),
approval = I-APPROVE-OPENCODE-ROLLBACK. The original installed executable and
settings come from that apply backup. Control package 46925470245 is an additional
reference, not a substitute for the actual pre-installation backup.

## Current bootstrap blocker

The running stock binary still fails /pty for archived missing directories and
no valid owner-reviewed archived-contexts.json is installed. Existing apply must
therefore remain blocked. The new binary cannot change an already running old
process. No gate was weakened to bootstrap installation.

This is a tested, signed package ready for review, not final production clearance.
A separately approved maintenance transition still needs a provable all-project
idle baseline; unresolved status must stop the operation. Do not force-stop the
working server to make the checks pass.
