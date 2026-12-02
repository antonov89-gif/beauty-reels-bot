# PTY absent-directory evidence and controlled maintenance plan

Status: production not modified; installation NOT authorized.
Evidence run: 46988228374. Signed binary package: 46925470245.
Review branch: chatgpt/opencode-archive-diagnostic.

## Proven cause

OpenCode 1.19.6 commit f4e363c8295fa90a03dddc451882fffe8fbce357:
- packages/opencode/src/server/routes/instance/httpapi/handlers/pty.ts: list obtains
  Pty.Service through LocationServiceMap, initializing location services.
- packages/core/src/location-services.ts includes FileSystem.node in that group.
- packages/core/src/filesystem.ts constructs root with
  fs.realPath(location.directory).pipe(Effect.orDie).
A missing directory raises ENOENT / PlatformError.NotFound; initialization dies,
and PtyHttpApi.list returns HTTP 500. Private production logs show this exact
error for all six archived directories.
The already signed interrupted-instance-cache patch does not fix this separate
absent-directory defect; CI reproduced it on the verified signed binary.

## Isolated observations

Fresh absent directory: /session/status 200, /pty 500, /command 200.
No directory created. A real PTY initialized in a real directory remains visible
via /pty (200) after that directory is deleted. Thus the earlier Arena regression
covers a warm location and does not establish cold missing-directory behavior.
An HTTP 500 cannot be interpreted as an empty PTY list.

## Preserved evidence and inventory

Private original report:
~/.local/state/opencode-archive-diagnostics/46986999248/report.json
SHA256 88bceead7270524413a5940c7b8cc5c3ef1d39af5eab279a6fbee930c535514f

Private PTY and file-hash inventory:
~/.local/state/opencode-archive-diagnostics/46988228374/report.json
SHA256 a9ceaf6dab30e38ce5c9841d21b2e74a670dad0972bebd1eedc102eb549f5598

602 file metadata entries, no reported per-root file cap reached. Depth-bounded
inventory is not a proof that every persistent directory has been discovered.
Shared memory snapshots contain GLOBAL_MEMORY.md, memory/global, agent and tool
registries and skills. Backing up only ACTIVE.json is insufficient: preserve
/workspaces/.arena-shared-memory in full, including all snapshots.
Also preserve both existing project state trees, their AGENTS.md, OpenCode config,
data/state, agents, plugins, commands, Skills and MCP configuration.
No .patch files were found in the scanned production roots; repository patch
patches/opencode-v1.19.6-interrupted-instance-cache.patch remains tracked.
This does not establish that no patches exist elsewhere. Include existing rollout
and backup directories and the installation directory in the next full backup.

## Owner-controlled maintenance plan (not executed)

The current live rollout must remain blocked. Do not manufacture paths or a
confirmation file to pass it. A restart alone does not fix cold missing-directory
PTY initialization.

1. Prepare and review a separate offline maintenance controller before requesting
   execution approval. Existing live apply is not compatible with this scenario.
   Controller must have an exclusive maintenance lock, exact PID/start identity,
   explicit owner approval and a durable recovery journal. No guardian may race it.
2. Read-only preflight: inventory every context, database pending/running tool
   parts and queued inputs, owner processes, descendants, cwd and all descriptors.
   Unreadable sources or any active job block ordinary maintenance. Do not kill
   active work. If unfinished work exists, owner must resolve/save it first.
3. Back up the consistent SQLite database using SQLite backup API; manifest every
   session ID and preserve all 135 sessions (or any newly added ones), memory and
   complete shared-memory snapshots, assets, existing binary, launch environment,
   configuration, guardians, patch and rollout history. Verify hashes and restore
   readability. Never print private content.
4. After separate owner approval and only after all work is saved, prevent new
   admission using an existing protected maintenance facility, preserving auth.
   If no reviewed admission facility exists, stop here for implementation review.
5. Gracefully terminate only the verified OpenCode process with SIGTERM; bound
   the wait. No automatic SIGKILL or broad process matching. If it does not exit,
   abort and report. Verify port 4096 closed and no owned OpenCode worker/PTY
   descendants remain; inspect all descriptors again. Recheck the persistent DB
   offline. This proves no running server tasks after shutdown; it does not prove
   that a task was idle before shutdown and cannot replace step 2.
6. Offline installation requires a separately reviewed controller and rollback
   tests. Retain the original binary; verify the already signed artifact again,
   atomically replace only it, and restart with the exact saved auth/environment.
7. Verify complete session ID sets, memory/assets/config hashes, Skills/MCP,
   protected 401/200 health, /command under a long shell call and reconnect.
   Failure restores the original binary and exact startup settings automatically;
   never restore an old DB over newly written user work.
8. The archived /pty 500 remains an independent product issue in this signed
   binary. Final approval requires either an upstream fix reviewed separately or
   a reviewed, explicit offline proof route. Do not weaken the current gate or
   claim that installing this binary alone removes the PTY defect.

No final installation clearance is issued by this document. Production remains
running with its current settings until the separate controller and owner
approval exist.
