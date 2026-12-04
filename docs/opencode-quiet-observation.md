# Transport observation during approved maintenance

Managed stock migration 47159877326 passed with all 135 sessions. Signed
installation 47161220197 verified the package, passed catalog preflight and
created a full backup, but failed the strict process audit after candidate
startup. The existing keeper rolled back to managed stock. Authenticated health,
database tables and protected files were independently verified after rollback.

Read-only probe 47164395225 identified an EACCES on the connecting SSH daemon's
`/proc/PID/cwd`. A privileged read-only probe could inspect that same UID and
found no archived references. No process permissions or production guards changed.
Run 47167498795 then exercised the original unmodified strict guard: one unknown
source while SSH was connected, zero unknown sources and zero archive references
in all three samples after SSH disconnected. Private reports remain in Codespace.

The additional staging changes transport timing only. The detached launcher waits
three seconds before controller execution. The Actions runner waits ten minutes
after the launching SSH exits before it opens a result-observation SSH. This is
longer than the existing 540-second fenced keeper bound; the 480-second catalog
lease and all runtime timeouts, locks, fences, strict process audits and rollback
logic remain unchanged. There is no Codespace keepalive during this runner wait.
Pre-fence work is not claimed to have a new hard bound: if observation overlaps an
unexpectedly slow transaction, the unchanged strict audit still fails closed.

Only the failed signed installation may be retried after this diagnosed fix.
The successful managed stock transition is not repeated. No binary rebuild,
database replay, process whitelist or comparison exclusion is introduced.
