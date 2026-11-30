# OpenCode recovery report — 2026-11-30 UTC

## Evidence and limits

The reported original disappearance of the Codespaces tunnel registration remains **unexplained**. The reproducible startup failure was a circular dependency in this branch: the workflow refused to start the server before port 4096 was registered private, but did not first attempt registration. Run 46538395608 recovered registration as private before invoking the guardian and completed successfully. This establishes a failure mode and a workaround, not the root cause of the earlier disappearance.

At 23:42–23:51 UTC, port 4096 was private, one OpenCode server was observed, and no Blender or FFmpeg processes were observed. The 24-hour kernel and user journals returned zero lines; absence of OOM or tunnel matches is therefore not historical proof. Cgroup counters observed zero OOM/kill events; the available server log tail contained zero classified OOM/provider/API/tunnel matches. This is a bounded, heuristic inspection, not a complete historical log. About 6.3 GiB disk and 6.3 GiB memory were available in the snapshots. Provider inference was not tested; no LLM request was made.

Run 46538959082 tested local authenticated health, session listing, SSE, and creation/read of an explicitly titled separate test session. Run 46539570494 repeated health, session, SSE, and UI route checks through authenticated GitHub SSH port forwarding. Test sessions are retained, not deleted. Run 46540001213 also reported zero non-idle sessions **in the test directory only**; this does not prove all directories are idle.

The direct `/session/<id>` API responded `application/json` with no Content-Disposition; the directory-qualified web route responded `text/html` with no Content-Disposition. Navigating to a raw API URL rather than the web route is a plausible explanation for Safari downloads, not proof of the user's actual browser request. The real Safari request/response and browser behavior have not been captured. Private SSH forwarding is not an end-to-end test of the authenticated github.dev browser proxy.

## Controls and actual tests

- Both guardian implementations share a flock. A healthy server is preserved; a busy port is never killed. Starts are capped at three attempts in a rolling 15 minutes; a renderer, FFmpeg, or another detected OpenCode process blocks a start. A failed or unreachable API cannot establish the global absence of active tasks, so no automatic kill/restart of an occupied server is attempted.
- The private tunnel can be recovered independently of server start with `opencode-port-recover`. Run 46539957399 verified the already-private idempotent path and did not restart the server; the absent-port registration path ran in 46538395608 and is covered by local tests. All implemented visibility changes request private only.
- Run 46539817941 exercised a real isolated loopback OpenCode in a separate PID namespace: initial start, healthy reuse, controlled termination of the isolated process, and restart succeeded. It did not terminate or restart the user's production process. The render process gate ran before the test.
- Updated shell Guardian was installed with a private backup in run 46539397974; the production server was not restarted. Run 46539324823 removed only the known continuous watchdog login hook with a private backup, without deleting its script or touching the server. No new continuous monitor or schedule was enabled. The existing Codespace idle policy was not changed.
- Separate Actions checks report tunnel registration, local API/SSE, and provider inference as distinct layers. An absent registration differs from an inaccessible port-list API. LLM provider inference is explicitly NOT TESTED; provider errors alone must not cause a server restart.

The workflow provides bounded, on-demand recovery; it does not prove that an iPhone browser can automatically repair a future GitHub tunnel outage without any external trigger. No production failover or long-term stability guarantee is claimed. A November film-render run had been active earlier; its checkpoints remain untouched and no final-resolution render was started here.
