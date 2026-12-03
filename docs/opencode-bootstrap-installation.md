# Owner-approved OpenCode bootstrap maintenance

Status: procedure prepared for approval; production has not been stopped or modified.
Package stays pinned to run 46990012307; no rebuild.
Binary SHA256: 938cf18046d56d445f7478cde3ebee3e7218094a5a84cc4472e9bcdcce496478.
Control package 46925470245 is retained separately.

## Procedure and proof

This is a separately authorized controller, not a modification of the existing
live rollout gates. It never writes an invented archived-contexts.json.

The old binary cannot list cold missing-directory PTYs. For those exact six
directories the bootstrap controller combines the pinned private provenance
report, exact nine-session ID correspondence, valid idle /session/status from
every registered context, no pending/running tool parts or queued inputs in the
database, a complete owner process/descriptor scan, and absence of PTY master
descriptors in the server. Any unknown source, active PTY or unfinished work
blocks before shutdown. HTTP 500 is never interpreted as an empty list.

After the initial no-work check, a separate privileged keeper temporarily denies
unmarked traffic to 4096 and 4097 with isolated IPv4 and IPv6 INPUT chains.
Only controller GETs marked by that keeper bypass the temporary deny rules.
OpenCode's normal Basic authentication remains mandatory. No public port, token,
model configuration or Codespace idle setting is changed.

The controller repeats the all-project work checks under the fence. Only after
idleness is proven does it close old HTTP sockets, preventing buffered keepalive
requests from replaying when access returns. It rechecks work and file/database
stability, creates a consistent SQLite backup and verified private file archive,
then sends SIGTERM to the exact PID/start identity. No automatic SIGKILL is used.
A changed listener or a supervisor race causes refusal/recovery, never an
unverified second server.

The backup includes every current session (at least the observed 135), both real
project state trees and AGENTS.md, complete global/project OpenCode configuration,
discovered Skills and agents, MCP, previous patch directories and the entire
/workspaces/.arena-shared-memory including all snapshots. At least seven
snapshots must be present. Sources and archive contents are hashed and checked
for changes; originals and earlier backups are never pruned.

The existing binary-maintenance helper preserves the actual installed executable
and attributes and atomically replaces only that executable. On the new server,
authenticated/anonymous health must be 200/401, all PTY lists must succeed,
command and SSE must respond, and complete session/database, memory, agent,
Skills, MCP, model/config inventories must match. Consecutive same-action
external-directory allow rules are compared independent of discovery ordering;
every rule and every deny boundary remains preserved. Actual permission files
and runtime rules are not rewritten.

Any validation failure restores the actual original executable without restoring
an old database over user work. A separate keeper handles controller EOF/death,
checks recovered authentication and publishes a durable recovery result before
opening admission. Unrecognized processes or inconsistent preserved data fail
closed and require review; no broad process killing or data overwrite occurs.

## Evidence

Isolated test run: https://github.com/antonov89-gif/beauty-reels-bot/actions/runs/46997588609
Tests use real original and signed combined executables inside a separate PID and
network namespace. No model inference and no calls to paid services.
Scenarios:
- queued input and running tool rejected with the original server left running;
- active terminal preserved and maintenance refused;
- an existing keepalive client blocked while authenticated controller GETs work;
- no buffered request replay after reopening;
- failures before stop, after replacement and after candidate start;
- independent keeper rollback after controller death;
- successful installation preserving 135 sessions, 17 Skills, seven agents,
  all seven shared snapshots and project checkpoint files;
- PTY, command, SSE, MCP and Basic authentication after restart;
- explicit rollback preserving current user data and original executable bytes.

The apply workflow verifies that controller, fence, dispatcher, helpers and test
file blobs match the successful test run before connecting for maintenance. The
package's SHA256, source version and GitHub attestation are independently checked.
The owner's confirmation must also name the exact current review commit.

## Owner approval and iPhone execution

Workflow: opencode-bootstrap-maintenance.yml
Branch: chatgpt/opencode-stability-engine-review

The intended single confirmation is approval to start the existing Codespace if
it is naturally stopped, perform the mandatory checks/backup, temporarily block
task admission, perform one managed replacement/restart and automatically roll
back on mandatory validation failure. Active work is not interrupted: if any
work or uncertainty is found, installation is refused and the owner gets the
reason. No new Codespace or container rebuild is used.

After approval:
- action: apply
- approval: I-APPROVE-OPENCODE-BOOTSTRAP-46990012307
- review_commit: exact owner-reviewed HEAD (must equal the dispatched GITHUB_SHA)
- package is fixed in the workflow; it cannot be replaced via inputs.

The workflow may start only the existing Codespace after explicit approval. It
does not bypass idle limits or hold it active. The last read-only attempt
observed Shutdown; live capability/work checks therefore remain mandatory after
startup and before the admission fence or shutdown. Existing noninteractive sudo,
SO_MARK, iptables/ip6tables and socket-destroy capabilities must be available.
No extra permissions, packages or weaker fallback are installed if they are not.

The detached worker, keeper source, private logs and journal survive SSH/Actions
exit in ~/.local/state/opencode-bootstrap-inputs/<run_id> and
~/.local/state/opencode-rollout/<run_id>. Result and backup manifests are private.

For an explicit later rollback:
- action: rollback
- approval: I-APPROVE-OPENCODE-BOOTSTRAP-ROLLBACK
- review_commit: exact reviewed HEAD
- backup_run_id: the successful APPLY run ID, not package or test run ID.

Rollback repeats work/admission/backup checks, preserves any new user data, and
restores only the executable from that installation's verified backup. Failure
of a rollback attempt restores its own pre-attempt executable. Current database
or memory files are never replaced with older copies.
